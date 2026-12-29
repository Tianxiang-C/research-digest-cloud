from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parents[1]
# The public source checkout must never hold production subscriptions or
# receipts. When provided, DIGEST_DATA_ROOT names a separate, private
# Git checkout. In ordinary local development this defaults to ROOT.
DATA_ROOT = Path(os.getenv("DIGEST_DATA_ROOT") or ROOT).expanduser().resolve()
CONFIG = DATA_ROOT / "config" / "subscriptions.yaml"
STATE = DATA_ROOT / "data" / "state.json"
REPORTS = DATA_ROOT / "reports"


# PyYAML's YAML 1.1 resolver interprets unquoted `10:15` as a base-60
# integer (615). The web editor emits YAML 1.2, where `10:15` is a
# perfectly valid string. Preserve HH:MM scalars as strings in our private
# loader rather than requiring users to hand-edit quotes after every save.
# Copy the resolver lists: never mutate PyYAML's global SafeLoader behavior.
class ConfigSafeLoader(yaml.SafeLoader):
    yaml_implicit_resolvers = {
        initial: list(resolvers)
        for initial, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }


_CLOCK_SCALAR = re.compile(r"^[0-9]{1,2}:[0-9]{2}$")
for _digit in "0123456789":
    ConfigSafeLoader.yaml_implicit_resolvers.setdefault(_digit, []).insert(
        0, ("tag:yaml.org,2002:str", _CLOCK_SCALAR))


def load_config(path: Path = CONFIG) -> dict:
    with path.open(encoding="utf-8") as f:
        cfg = yaml.load(f, Loader=ConfigSafeLoader)
    if not isinstance(cfg, dict) or not isinstance(cfg.get("settings"), dict):
        raise ValueError("配置文件需要 settings 和 subscriptions 字段")
    subs = cfg.get("subscriptions", [])
    if not isinstance(subs, list):
        raise ValueError("subscriptions 必须是列表")
    ids = [s.get("id") for s in subs]
    if len(ids) != len(set(ids)) or not all(isinstance(x, str) and x for x in ids):
        raise ValueError("订阅 id 必须非空且唯一")
    for sub in subs:
        if not sub.get("enabled", True):
            continue
        mode = sub.get("mode")
        if mode not in {"query", "journal", "both", "scholar", "multi"}:
            raise ValueError(f"{sub['id']} 的 mode 无效: {mode}")
        if mode == "multi":
            import re
            from .scholar import normalize_author_id
            sources = sub.get("sources")
            if (not isinstance(sources, list) or not 1 <= len(sources) <= 30):
                raise ValueError(f"{sub['id']} 的多来源专题需有 1–30 个检索来源")
            source_ids = set()
            active = 0
            for source in sources:
                if not isinstance(source, dict):
                    raise ValueError(f"{sub['id']} 的来源格式不合法")
                sid = source.get("id")
                if (not isinstance(sid, str) or not re.fullmatch(
                        r"[a-z][a-z0-9-]{1,63}", sid) or sid in source_ids):
                    raise ValueError(f"{sub['id']} 的来源 ID 必须合法且不重复")
                source_ids.add(sid)
                kind = source.get("type")
                if kind not in {"query", "journal", "scholar"}:
                    raise ValueError(f"{sid} 的来源类型不合法")
                if not isinstance(source.get("enabled", True), bool):
                    raise ValueError(f"{sid} 的 enabled 必须为布尔值")
                active += int(source.get("enabled", True))
                query = source.get("query") or ""
                if not isinstance(query, str) or len(query) > 1500:
                    raise ValueError(f"{sid} 的检索式格式不正确")
                if kind == "query" and not query.strip():
                    raise ValueError(f"{sid} 的关键词来源缺少检索式")
                if kind == "journal":
                    journals = source.get("journals")
                    if (not isinstance(journals, list) or
                            not 1 <= len(journals) <= 30 or
                            any(not isinstance(j, dict) or not re.fullmatch(
                                r"\d{4}-\d{3}[\dX]", str(j.get("issn") or ""),
                                re.I) for j in journals)):
                        raise ValueError(f"{sid} 的期刊来源必须填写有效 ISSN")
                if kind == "scholar":
                    people = source.get("scholars")
                    if (not isinstance(people, list) or
                            not 1 <= len(people) <= 10):
                        raise ValueError(f"{sid} 的学者来源必须填写 1–10 位学者")
                    for person in people:
                        if (not isinstance(person, dict) or
                                not str(person.get("name") or "").strip()):
                            raise ValueError(f"{sid} 的学者姓名不能为空")
                        normalize_author_id(person.get("openalex_id"))
                    for field, default in (("track_citations", True),
                                           ("track_citing_papers", False)):
                        if not isinstance(source.get(field, default), bool):
                            raise ValueError(f"{sid} 的 {field} 必须为布尔值")
            if not active:
                raise ValueError(f"{sub['id']} 的多来源专题至少需启用一个来源")
        if mode == "scholar":
            from .scholar import normalize_author_id
            scholars = sub.get("scholars")
            if not isinstance(scholars, list) or not 1 <= len(scholars) <= 10:
                raise ValueError(f"{sub['id']} 的 scholars 需要 1–10 位学者")
            for person in scholars:
                if (not isinstance(person, dict) or
                        not isinstance(person.get("name"), str) or
                        not person["name"].strip()):
                    raise ValueError(f"{sub['id']} 的学者必须填写名称")
                normalize_author_id(person.get("openalex_id"))
            if not isinstance(sub.get("track_citations", True), bool):
                raise ValueError(f"{sub['id']} 的 track_citations 应为布尔值")
            if not isinstance(sub.get("track_citing_papers", False), bool):
                raise ValueError(f"{sub['id']} 的 track_citing_papers 应为布尔值")
        if mode in {"scholar", "journal"}:
            # Scholar subscriptions are never restricted by a research topic.
            # Rules and linked topics supply labels, not retrieval filters.
            tags = sub.get("topic_tags") or []
            linked = sub.get("linked_topics") or []
            if (not isinstance(tags, list) or len(tags) > 20
                    or not isinstance(linked, list) or len(linked) > 20
                    or len(linked) != len(set(linked))
                    or any(not isinstance(t, str) or not t
                           or t == sub["id"] for t in linked)):
                raise ValueError(f"{sub['id']} 的学者专题关联数量或格式无效")
            seen_labels = set()
            for tag in tags:
                if not isinstance(tag, dict):
                    raise ValueError(f"{sub['id']} 的学者专题标签必须是对象")
                name = tag.get("name")
                words = tag.get("keywords")
                if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 80
                        or name.casefold() in seen_labels
                        or not isinstance(words, list) or not 1 <= len(words) <= 15
                        or any(not isinstance(w, str) or
                               not 1 <= len(w.strip()) <= 80 for w in words)):
                    raise ValueError(f"{sub['id']} 的学者专题标签需要名称和 1–15 个关键词")
                seen_labels.add(name.casefold())
        if mode in {"query", "both"} and not sub.get("query", "").strip():
            raise ValueError(f"{sub['id']} 缺少检索式")
        if mode in {"journal", "both"} and not sub.get("journals"):
            raise ValueError(f"{sub['id']} 缺少期刊 ISSN")
        schedule = sub.get("delivery", {})
        if schedule.get("frequency") not in {"daily", "weekly", "monthly"}:
            raise ValueError(f"{sub['id']} 的 frequency 无效")
        if schedule.get("frequency") == "weekly":
            from .schedule import WEEKDAYS
            selected = schedule.get("weekdays")
            if selected is not None:
                if (not isinstance(selected, list) or not selected
                        or len(selected) > 7 or
                        any(not isinstance(day, str) or day not in WEEKDAYS for day in selected) or
                        len(set(selected)) != len(selected)):
                    raise ValueError(f"{sub['id']} 的 weekdays 必须是 1–7 个不重复的英文星期")
            elif schedule.get("weekday", "sunday") not in WEEKDAYS:
                raise ValueError(f"{sub['id']} 的 weekday 无效")
        hour, minute = map(int, schedule.get("time", "09:15").split(":"))
        if hour not in range(24) or minute not in range(60):
            raise ValueError(f"{sub['id']} 的 time 无效")
    settings = cfg["settings"]
    scan_hours = settings.get("scan_interval_hours")
    if scan_hours is not None and (type(scan_hours) is not int or
                                   scan_hours not in {1, 3, 6, 12, 24}):
        raise ValueError("scan_interval_hours 仅可设置为 1、3、6、12、24")
    legacy_mode = settings.get("legacy_schedule_mode", "per_subscription")
    if legacy_mode not in {"per_subscription", "global"}:
        raise ValueError("legacy_schedule_mode 必须为 per_subscription 或 global")
    global_schedule = settings.get("legacy_global_delivery") or {
        "frequency": "weekly", "weekday": "sunday", "time": "09:15"}
    if not isinstance(global_schedule, dict):
        raise ValueError("legacy_global_delivery 必须是推送计划对象")
    frequency = global_schedule.get("frequency")
    if frequency not in {"daily", "weekly", "monthly"}:
        raise ValueError("legacy_global_delivery.frequency 无效")
    from .schedule import WEEKDAYS
    if frequency == "weekly":
        weekdays = global_schedule.get("weekdays") or [global_schedule.get("weekday", "sunday")]
        if (not isinstance(weekdays, list) or not weekdays or len(weekdays) > 7
                or len(set(weekdays)) != len(weekdays)
                or any(not isinstance(day, str) or day not in WEEKDAYS
                       for day in weekdays)):
            raise ValueError("legacy_global_delivery.weekdays 需要 1–7 个不重复的星期")
    if frequency == "monthly":
        day = global_schedule.get("month_day", 1)
        if type(day) is not int or not 1 <= day <= 28:
            raise ValueError("legacy_global_delivery.month_day 应为 1–28")
    global_time = global_schedule.get("time", "09:15")
    if (not isinstance(global_time, str) or len(global_time) != 5
            or global_time[2] != ":" or not global_time[:2].isdigit()
            or not global_time[3:].isdigit()
            or not 0 <= int(global_time[:2]) <= 23
            or not 0 <= int(global_time[3:]) <= 59):
        raise ValueError("legacy_global_delivery.time 应为 HH:MM")
    ft = settings.get("fulltext") or {}
    if not isinstance(ft, dict) or not isinstance(ft.get("enabled", False), bool):
        raise ValueError("fulltext.enabled 必须为布尔值")
    for name, min_value, max_value in (
            ("daily_max_chars", 2000, 30000),
            ("weekly_max_chars", 2000, 30000),
            ("daily_max_papers", 0, 30),
            ("weekly_max_papers", 0, 8),
            ("daily_fetch_seconds", 0, 300),
            ("weekly_fetch_seconds", 0, 300),
            ("openalex_max_content_files", 0, 60),
            ("max_oa_pdf_locations", 0, 10)):
        if name in ft and (type(ft[name]) is not int or
                           not min_value <= ft[name] <= max_value):
            raise ValueError(f"fulltext.{name} 必须在 {min_value}–{max_value} 之间")
    if (type(ft.get("allow_dynamic_oa_hosts", True)) is not bool):
        raise ValueError("fulltext.allow_dynamic_oa_hosts 必须为布尔值")
    strategy = settings.get("delivery_strategy", "legacy")
    if strategy not in {"legacy", "dual"}:
        raise ValueError("delivery_strategy 只能设置为 legacy 或 dual")
    options = settings.get("dual_delivery") or {}
    if not isinstance(options, dict):
        raise ValueError("dual_delivery 必须是对象")
    from .schedule import WEEKDAYS
    days = options.get("daily_weekdays", list(WEEKDAYS))
    if (not isinstance(days, list) or not days or
            any(not isinstance(day, str) or day not in WEEKDAYS for day in days) or
            len(set(days)) != len(days)):
        raise ValueError("dual_delivery.daily_weekdays 需要不重复的有效星期")
    if type(options.get("weekly_enabled", True)) is not bool:
        raise ValueError("dual_delivery.weekly_enabled 必须为布尔值")
    if options.get("weekly_weekday", "sunday") not in WEEKDAYS:
        raise ValueError("dual_delivery.weekly_weekday 无效")
    for field in ("daily_time", "weekly_time"):
        time_value = options.get(field, "09:15" if field == "daily_time" else "10:15")
        if (not isinstance(time_value, str) or len(time_value) != 5
                or time_value[2] != ":" or not time_value[:2].isdigit()
                or not time_value[3:].isdigit()
                or not 0 <= int(time_value[:2]) < 24
                or not 0 <= int(time_value[3:]) < 60):
            raise ValueError("dual_delivery." + field + " 必须是 HH:MM")
    if not isinstance(options.get("review_style", False), bool):
        raise ValueError("dual_delivery.review_style 必须为布尔值")
    editorial = settings.get("editorial_priority") or {}
    if not isinstance(editorial, dict) or any(type(editorial.get(k, False)) is not bool
            for k in ("enabled", "openalex_metrics")):
        raise ValueError("editorial_priority 的开关必须为布尔值")
    if not isinstance(editorial.get("journal_quartiles", {}), dict):
        raise ValueError("editorial_priority.journal_quartiles 必须为对象")
    if not isinstance(editorial.get("priority_author_ids", []), list):
        raise ValueError("editorial_priority.priority_author_ids 必须为列表")
    if not isinstance(options.get("daily_ai_enabled", False), bool):
        raise ValueError("dual_delivery.daily_ai_enabled 必须为布尔值")
    for field, lower, upper, default in (
            ("daily_ai_max_records", 0, 200, 30),
            ("daily_ai_batch_size", 1, 10, 8),
            ("daily_max_records", 1, 200, 30),
            ("review_daily_max_papers", 1, 30, 15),
            ("citation_growth_max_records", 1, 100, 20),
            ("weekly_max_detailed_papers", 1, 8, 8),
            ("weekly_lookback_days", 1, 30, 7),
            ("brief_excerpt_chars", 0, 500, 120)):
        number = options.get(field, default)
        if type(number) is not int or not lower <= number <= upper:
            raise ValueError(f"dual_delivery.{field} 必须在 {lower}–{upper} 之间")
    for key, low, high in (("max_detailed_papers", 1, 20),
                           ("max_records_per_digest", 1, 200),
                           ("brief_excerpt_chars", 0, 500),
                           ("max_crossref_lookups_per_digest", 0, 100)):
        if key in settings and (not isinstance(settings[key], int)
                                or isinstance(settings[key], bool)
                                or not low <= settings[key] <= high):
            raise ValueError(f"{key} 应为 {low}–{high} 之间的整数")
    if settings.get("scholar_citing_strategy", "snapshot") not in {"snapshot", "recent_window"}:
        raise ValueError("scholar_citing_strategy 应为 snapshot 或 recent_window")
    for key, low, high in (("scholar_citing_lookback_days", 7, 180),
                           ("scholar_recent_citing_targets", 1, 10)):
        if key in settings and (type(settings[key]) is not int or not low <= settings[key] <= high):
            raise ValueError(f"{key} 应为 {low}–{high} 之间的整数")
    for key, highest in (("scholar_max_citing_targets", 10),
                         ("scholar_max_citing_per_work", 100)):
        if key in settings and (not isinstance(settings[key], int) or
                                isinstance(settings[key], bool) or
                                not 0 <= settings[key] <= highest):
            raise ValueError(f"{key} 应为 0–{highest} 之间的整数")
    delivery = settings.get("email_delivery") or {}
    if not isinstance(delivery, dict) or delivery.get("mode", "per_subscription") not in {
            "per_subscription", "daily_bundle"}:
        raise ValueError("email_delivery.mode 应为 per_subscription 或 daily_bundle")
    at = delivery.get("time", "09:15")
    if (not isinstance(at, str) or len(at) != 5 or at[2] != ":" or
            not at[:2].isdigit() or not at[3:].isdigit() or
            not 0 <= int(at[:2]) <= 23 or not 0 <= int(at[3:]) <= 59):
        raise ValueError("email_delivery.time 应为 HH:MM")
    ZoneInfo(settings.get("timezone", "Asia/Shanghai"))
    from .catalog import attach
    attach(cfg, path.with_name("journal-catalog.json"))
    return cfg


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def local_now(cfg: dict) -> datetime:
    return datetime.now(ZoneInfo(cfg["settings"].get("timezone", "Asia/Shanghai")))
