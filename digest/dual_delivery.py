"""Opt-in daily discovery brief + weekly AI review.

Two independent receipts:
* global_delivered_at / daily_notified_at: discovery notification accepted by SMTP.
* weekly_reviewed_at: selected for an AI weekly review accepted by SMTP.

The existing legacy mode remains completely untouched unless the YAML setting
delivery_strategy is explicitly changed to "dual". Historical legacy receipts
are respected, and prior published papers do not automatically re-enter weekly
AI review. No work is ever marked delivered during previews or before SMTP.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
import logging

from .citation import apa7, apa7_html
from .metadata import clean_paper
from .publication import eligible_for_details
from .ranking import order_records
from .render import render_digest
from .schedule import WEEKDAYS, anchor_time
from .state import (
    balanced_pending, global_delivery_at, mark_delivered,
    pending, refresh_backlog, save_state,
)
from .topic_tags import labels_for_paper

LOG = logging.getLogger("research-digest")


def options(settings: dict) -> dict:
    base = {
        "daily_time": "09:15",
        "daily_weekdays": tuple(WEEKDAYS),
        "weekly_enabled": True,
        "daily_max_records": 30,
        "review_daily_max_papers": 15,
        "citation_growth_max_records": 20,
        "weekly_weekday": "sunday",
        "weekly_time": "10:15",
        "weekly_max_detailed_papers": 8,
        "weekly_lookback_days": 7,
        "brief_excerpt_chars": 120,
        "daily_ai_enabled": False,
        "daily_ai_max_records": 30,
        "daily_ai_batch_size": 8,
    }
    base.update(settings.get("dual_delivery") or {})
    return base


def ensure_activation(state: dict, now: datetime) -> bool:
    """Record the opt-in moment without changing old per-subscription receipts."""
    dual = state.setdefault("dual_delivery", {})
    if dual.get("activated_at"):
        return False
    dual["activated_at"] = now.isoformat()
    return True


def due(kind: str, state: dict, now: datetime, opts: dict,
        *, manual: bool = False) -> bool:
    """Catch up missed schedule checks while preventing duplicate sends.

    A new opt-in never retroactively triggers a weekly issue whose scheduled
    anchor is before the activation time. Explicit manual weekly sending is
    permitted after activation but still limited to once per schedule anchor.
    """
    dual = state.get("dual_delivery") or {}
    if kind == "daily":
        last = dual.get("last_daily_at")
        if last and str(last)[:10] == now.date().isoformat():
            return False
        return manual or (
            now.weekday() in {WEEKDAYS[day] for day in opts.get("daily_weekdays", WEEKDAYS)}
            and now.strftime("%H:%M") >= opts["daily_time"]
        )
    if kind != "weekly":
        raise ValueError("unknown dual delivery kind")
    anchor = anchor_time({
        "frequency": "weekly",
        "weekday": opts["weekly_weekday"],
        "time": opts["weekly_time"],
    }, now)
    last = dual.get("last_weekly_at")
    if last and datetime.fromisoformat(last) >= anchor:
        return False
    if manual:
        return True
    activated_at = dual.get("activated_at")
    if not activated_at:
        return False
    return datetime.fromisoformat(activated_at) <= anchor


def select_daily(state: dict, subs: list[dict], cap: int,
                 settings: dict | None = None, *,
                 diagnostics: dict | None = None,
                 source_citations: bool = False) -> dict[str, list[dict]]:
    """Reserve separate slots for papers and citation updates."""
    if not 1 <= cap <= 200:
        raise ValueError("daily_max_records 必须在 1–200 之间")
    queues = {s["id"]: balanced_pending(pending(state, s["id"])) for s in subs}
    from .editorial_priority import rank_queues
    review = ((settings or {}).get("dual_delivery") or {}).get("review_style") is True
    spec = (settings or {}).get("_catalog")
    total_cap = cap
    split = review or bool(spec) or source_citations
    event_types = {"citation_growth", "citing_work"} if source_citations else {"citation_growth"}
    shown_event = "citing_work" if source_citations else "citation_growth"
    events = {sid: [r for r in q if r["paper"].get("record_type") == shown_event
                    and (not source_citations or not r["paper"].get("is_retracted"))]
              for sid, q in queues.items()} if split else {}
    if source_citations:
        for queue in events.values():
            queue.sort(
                key=lambda record: (
                    record["paper"].get("citation_detected_on") or "",
                    record["paper"].get("citing_paper_publication_date") or "",
                ),
                reverse=True,
            )
    if split:
        queues = {sid: [r for r in q if r["paper"].get("record_type") not in event_types]
                  for sid, q in queues.items()}
    queues = rank_queues(queues, settings or {}, subs, preserve_backlog=True,
                         diagnostics=diagnostics)
    chosen = {s["id"]: [] for s in subs}
    seen: set[str] = set()

    def allocate(pool, limit):
        selected = 0
        while selected < limit:
            advanced = False
            for sub in subs:
                sid = sub["id"]
                queue = pool[sid]
                while queue and queue[0]["paper"]["key"] in seen:
                    queue.pop(0)
                if queue and selected < limit:
                    item = queue.pop(0)
                    chosen[sid].append(item)
                    seen.add(item["paper"]["key"])
                    selected += 1
                    advanced = True
            if not advanced:
                break

    if split:
        cap = min(cap, int(options(settings or {})["review_daily_max_papers"]))
    if spec:
        from .catalog import choose
        for sid, record in choose(queues, spec, cap):
            chosen[sid].append(record)
            seen.add(record["paper"]["key"])
    else:
        allocate(queues, cap)
    if diagnostics is not None and review:
        diagnostics["selected_papers"] = len(seen)
        diagnostics["paper_cap"] = cap
    if source_citations:
        allocate(events, min(5, total_cap - len(seen)))
    elif review:
        allocate(events, int(options(settings or {})["citation_growth_max_records"]))
    elif spec:
        allocate(events, min(total_cap - len(seen), int(options(settings)["citation_growth_max_records"])))
    return chosen


def select_recent_notified_for_ai_preview(
        state: dict, subs: list[dict], cap: int = 5) -> dict[str, list[dict]]:
    """Read-only demo selection after the live pending queue is exhausted.

    Only previously delivered journal articles, preferentially known OA works.
    This is NEVER used by mail sending, schedules, or normal daily previews.
    """
    from .publication import publication_kind

    chosen = {s["id"]: [] for s in subs}
    if cap <= 0:
        return chosen
    active = set(chosen)
    records = []
    for record in state.get("papers", {}).values():
        paper = record.get("paper") or {}
        if (not global_delivery_at(record) or
                publication_kind(paper) != "journal_article"):
            continue
        if not (paper.get("abstract") or paper.get("is_oa") is True or
                paper.get("pmcid")):
            continue
        owners = [sid for sid in record.get("subscriptions", []) if sid in active]
        if not owners:
            continue
        known_oa = bool(paper.get("is_oa") is True or paper.get("pmcid"))
        notified = str(record.get("daily_notified_at") or global_delivery_at(record))
        records.append((known_oa, notified, str(paper.get("publication_date") or ""),
                        owners, record))
    # Prefer known OA items to exercise the new feature, then recent reports.
    records.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    seen: set[str] = set()
    for _known_oa, _notified, _published, owners, record in records:
        key = record["paper"]["key"]
        if key in seen:
            continue
        chosen[owners[0]].append(record)
        seen.add(key)
        if len(seen) >= cap:
            break
    return chosen


def select_weekly(state: dict, subs: list[dict], now: datetime,
                  settings: dict, opts: dict) -> dict[str, list[dict]]:
    """Top relevant, eligible papers actually notified during the current period.

    Daily notification is a *source* for the weekly shortlist, not a blocker.
    Prior legacy deliveries without a daily notice stay outside the shortlist.
    Reviewed items can never enter again even if the publication is indexed
    by a new topic later. We exclude citation-count events from AI analysis.
    """
    review_cap = int(opts["weekly_max_detailed_papers"])
    window = now - timedelta(days=int(opts["weekly_lookback_days"]))
    last = (state.get("dual_delivery") or {}).get("last_weekly_at")
    if last:
        previous = datetime.fromisoformat(last)
        if previous > window:
            window = previous
    queues = {}
    for sub in subs:
        sid = sub["id"]
        candidates = []
        for item in state.get("papers", {}).values():
            if sid not in item.get("subscriptions", []):
                continue
            if item.get("weekly_reviewed_at"):
                continue
            notified = item.get("daily_notified_at")
            if not notified:
                continue
            try:
                observed = datetime.fromisoformat(notified)
            except (ValueError, TypeError):
                continue
            if not window <= observed <= now:
                continue
            paper = item.get("paper") or {}
            if not eligible_for_details(paper, settings):
                continue
            if (settings.get("require_abstract_for_details", True)
                    and not paper.get("abstract")
                    and not ((settings.get("fulltext") or {}).get("enabled", False)
                             and (paper.get("is_oa") is True or paper.get("pmcid")))):
                continue
            candidates.append(item)
        queues[sid] = [record for record, _, _ in order_records(
            candidates, sub, settings)]
    from .editorial_priority import rank_queues
    queues = rank_queues(queues, settings, subs, preserve_backlog=False)
    picked = {s["id"]: [] for s in subs}
    keys: set[str] = set()
    while len(keys) < review_cap:
        advanced = False
        for sub in subs:
            sid = sub["id"]
            items = queues[sid]
            while items and items[0]["paper"]["key"] in keys:
                items.pop(0)
            if items and len(keys) < review_cap:
                record = items.pop(0)
                picked[sid].append(record)
                keys.add(record["paper"]["key"])
                advanced = True
        if not advanced:
            break
    return picked


def _make_source_sections(chosen: dict[str, list[dict]], subs: list[dict],
                          all_subs: list[dict], opts: dict,
                          *, weekly_candidates: bool = False) -> list[tuple]:
    names = {s["id"]: s["name"] for s in all_subs if s.get("enabled", True)}
    sections = []
    for sub in subs:
        records = chosen[sub["id"]]
        if not records:
            continue
        papers = []
        for record in records:
            source = clean_paper(record["paper"])
            if opts.get("review_style") is True:
                source["_editorial_mode"] = True
            source["matched_subscriptions"] = list(dict.fromkeys(
                names[sid] for sid in record.get("subscriptions", [])
                if sid in names)) or [sub["name"]]
            labels = labels_for_paper(record, sub, all_subs)
            if labels is not None:
                source["topic_labels"] = labels
                source["scholar_classification" if sub.get("mode") == "scholar"
                       else "topic_classification"] = "matched" if labels else "unclassified"
            if source.get("record_type") != "citation_growth":
                source["apa7"] = apa7(source)
                source["apa7_html"] = apa7_html(source)
            papers.append(source)
        decorated = {
            **sub,
            "brief_only": True,
            "section_label": "本周 AI 候选" if weekly_candidates else "今日简报",
            "brief_excerpt_chars": opts["brief_excerpt_chars"],
            "backlog_remaining": 0,
        }
        overview = ("【仅预览候选：未调用 AI，也未标记已综述。】" if weekly_candidates
                    else "仅列书目元数据和可得公开摘要节选；不使用 AI 推断研究结论。")
        sections.append((decorated, papers, {"overview": overview, "papers": []}))
    return sections


def render_daily(chosen: dict[str, list[dict]], subs: list[dict],
                 now: datetime, settings: dict, opts: dict,
                 *, cfg: dict | None = None, use_ai: bool = False,
                 history_preview: bool = False,
                 include_evidence_diagnostics: bool = False) -> tuple[str, str]:
    sections = _make_source_sections(chosen, subs, subs, opts)
    if history_preview:
        for sub, _, _ in sections:
            sub["section_label"] = "历史已通知样本（仅供测试）"
    from .review_digest import enabled as review_enabled, prepare, render_review
    if review_enabled(settings) and cfg is not None:
        if use_ai and opts.get("daily_ai_enabled", False):
            from .daily_ai import summarize_daily
            from .publication import publication_kind
            items, _ = prepare(sections)
            from .ranking import review_focus
            candidates = [x for x in items if publication_kind(x["paper"]) == "journal_article"]
            candidates.sort(key=lambda x: -(review_focus(x["paper"], settings, subs)
                                            + (4 if x["contexts"] else 0)))
            cfg["_review_priority_keys"] = [x["paper"]["key"] for x in candidates]
            candidates = [x["paper"] for x in candidates[:int(opts.get("daily_ai_max_records", 30))]]
            if candidates:
                instructions = "\n".join(str(s.get("custom_instructions") or "") for s in subs)[:2500]
                result = summarize_daily({"name": "本期跨订阅学术综述",
                                          "custom_instructions": instructions}, candidates, cfg,
                                         batch_size=int(opts.get("daily_ai_batch_size", 8)))
                notes = {a["key"]: a for a in result.get("papers", [])}
                for _, papers, analysis in sections:
                    analysis["papers"] = [notes[p["key"]] for p in papers if p["key"] in notes]
                    analysis["_source_material"] = result.get("_source_material") or {}
        return render_review(sections, now, cfg, title_prefix=(
            "历史已通知论文 AI 试读（不发送）" if history_preview else "个人学术简报"),
            use_ai=use_ai, history_preview=history_preview,
            include_evidence_diagnostics=include_evidence_diagnostics)
    if use_ai and cfg is not None and opts.get("daily_ai_enabled", False):
        from .daily_ai import summarize_daily
        from .publication import publication_kind
        remaining = int(opts.get("daily_ai_max_records", 30))
        for index, (sub, papers, analysis) in enumerate(sections):
            # Citation-count events, preprints and repository records are not
            # journal research abstracts. Preserve their factual source rows.
            eligible = [p for p in papers
                        if publication_kind(p) == "journal_article"]
            selected = eligible[:remaining]
            remaining -= len(selected)
            if selected:
                analysis = summarize_daily(
                    sub, selected, cfg,
                    batch_size=int(opts.get("daily_ai_batch_size", 8)))
            sections[index] = (sub, papers, analysis)
    if history_preview:
        for _, _, analysis in sections:
            analysis["overview"] = (
                "【历史记录功能测试】本次没有待通知的新论文。" +
                "以下是已发送过的文章，只用来测试 OA 全文与 AI 解读；" +
                "不会再次发信，也不会更新任何投递状态。\n\n" +
                analysis.get("overview", ""))
    return render_digest(
        sections, now,
        title_prefix=("历史已通知论文 AI 试读（不发送）"
                      if history_preview else "个人学术简报"))


def render_weekly_preview(chosen: dict[str, list[dict]], subs: list[dict],
                          now: datetime, opts: dict) -> tuple[str, str]:
    sections = _make_source_sections(chosen, subs, subs, opts, weekly_candidates=True)
    return render_digest(sections, now, title_prefix="每周深度综述候选预览")


def render_weekly(chosen: dict[str, list[dict]], subs: list[dict],
                  cfg: dict, now: datetime) -> tuple[str, str, list[str]]:
    """Reuse the tested 8-paper AI path without abusing global send receipts."""
    from .__main__ import create_reports

    synthetic = {"version": 1, "last_delivery": {}, "papers": {}}
    for records in chosen.values():
        for record in records:
            copy = deepcopy(record)
            copy.pop("global_delivered_at", None)
            copy["delivered_to"] = {}
            synthetic["papers"][copy["paper"]["key"]] = copy
    count = int(options(cfg["settings"])["weekly_max_detailed_papers"])
    # The runtime owns the process-wide OpenAlex budget and CountingSession.
    # Keep that exact object shared with the caller so weekly AI retrieval is
    # included in the same budget and usage report as scanning/daily retrieval.
    runtime = cfg.get("_oa_runtime")
    source_config = ({key: value for key, value in cfg.items()
                      if key != "_oa_runtime"}
                     if runtime is not None else cfg)
    config = deepcopy(source_config)
    if runtime is not None:
        config["_oa_runtime"] = runtime
    config["settings"]["save_reports"] = False
    config["settings"]["max_detailed_papers"] = count
    config["settings"]["max_records_per_digest"] = count
    configured = [
        {**s, "max_detailed_papers": count, "backlog_remaining": 0,
         "section_label": "本周 AI 重点解读"}
        for s in subs if chosen.get(s["id"])
    ]
    html, md, per_sub = create_reports(
        config, synthetic, configured, now, state_path=None,
        title_prefix="个人学术每周深度综述",
    )
    return html, md, list(dict.fromkeys(
        key for _, keys in per_sub for key in keys))


def complete_daily(state: dict, chosen: dict[str, list[dict]],
                   subs: list[dict], now: datetime) -> None:
    """Call only after SMTP confirmation; preserve weekly eligibility."""
    keys = list(dict.fromkeys(
        r["paper"]["key"] for records in chosen.values() for r in records))
    if keys:
        mark_delivered(state, keys, now, {s["id"] for s in subs})
        for key in keys:
            state["papers"][key]["daily_notified_at"] = now.isoformat()
    state.setdefault("dual_delivery", {})["last_daily_at"] = now.isoformat()


def complete_weekly(state: dict, keys: list[str], now: datetime) -> None:
    """Only selected, successfully reviewed papers get weekly receipts."""
    for key in dict.fromkeys(keys):
        state["papers"][key]["weekly_reviewed_at"] = now.isoformat()
    state.setdefault("dual_delivery", {})["last_weekly_at"] = now.isoformat()


def persist_report(kind: str, now: datetime, html: str, md: str,
                   cfg: dict, directory: Path) -> None:
    if not cfg["settings"].get("save_reports", True):
        return
    directory.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime("%Y-%m-%d_%H%M")
    filename = f"{kind}-{stamp}"
    (directory / f"{filename}.html").write_text(html, encoding="utf-8")
    (directory / f"{filename}.md").write_text(md, encoding="utf-8")
    LOG.info("%s 已保存至 reports/%s.{{html,md}}", kind, filename)


def run_dual(cfg: dict, state: dict, now: datetime, subs: list[dict],
             state_path: Path, report_dir: Path,
             mode: str = "auto") -> None:
    """Drive daily + weekly independently; previews have no state changes."""
    from .mail import deliver

    if mode in {"preview-daily-ai", "preview-editorial"}:
        # AI previews can be repeated during development. Do not spend the
        # paid OpenAlex Content API by default; PMC/Europe PMC and verified
        # publisher OA sources remain available. A small explicit preview
        # allowance can be configured separately when a fulltext test is needed.
        # Preserve the shared runtime session/counters while isolating overrides.
        runtime = cfg.get("_oa_runtime")
        source_config = ({key: value for key, value in cfg.items()
                          if key != "_oa_runtime"}
                         if runtime is not None else cfg)
        cfg = deepcopy(source_config)
        if runtime is not None:
            cfg["_oa_runtime"] = runtime
        fulltext_opts = cfg["settings"].setdefault("fulltext", {})
        preview_cap = max(0, min(60, int(
            fulltext_opts.get("preview_openalex_max_content_files", 0))))
        production_cap = max(0, min(60, int(
            fulltext_opts.get("openalex_max_content_files", 12))))
        fulltext_opts["openalex_max_content_files"] = min(
            production_cap, preview_cap)
        # Only the editorial preview uses these temporary editorial settings.
        if mode == "preview-editorial":
            cfg["settings"].setdefault("dual_delivery", {}).update(
                {"review_style": True, "daily_ai_enabled": True})
            cfg["settings"].setdefault("editorial_priority", {})["enabled"] = True
            cfg["settings"]["save_reports"] = True
    settings = cfg["settings"]
    opts = options(settings)
    science = mode in {"auto", "daily-brief", "rehearse-daily"} and opts.get("daily_ai_enabled") is True
    is_preview = mode in {"rehearse-daily", "preview-daily", "preview-daily-ai", "preview-weekly", "preview-editorial"}
    if not is_preview and ensure_activation(state, now):
        # Activation must survive a skipped scheduled run and must not mark
        # any paper as sent.
        save_state(state, state_path)

    run_daily = mode in {"rehearse-daily", "auto", "daily-brief", "preview-daily", "preview-daily-ai", "preview-editorial"}
    if run_daily and (is_preview or due(
            "daily", state, now, opts, manual=mode == "daily-brief")):
        daily_state = state
        if science:
            from .science_daily import selection_view
            daily_state = selection_view(state)
        if (settings.get("dual_delivery") or {}).get("review_style") is True:
            diagnostics = {}
            selected = select_daily(daily_state, subs, int(opts["daily_max_records"]), settings, diagnostics=diagnostics, source_citations=science)
            cfg["_editorial_diagnostics"] = diagnostics
        else:
            selected = select_daily(daily_state, subs, int(opts["daily_max_records"]), settings, source_citations=science)
        count = sum(len(records) for records in selected.values())
        history_preview = False
        # Count-only alerts must not prevent a real-paper history preview.
        real_count = sum(r["paper"].get("record_type") != "citation_growth"
                         for records in selected.values() for r in records)
        if (count == 0 and mode == "preview-daily-ai") or (real_count == 0 and mode == "preview-editorial"):
            historical = select_recent_notified_for_ai_preview(
                state, subs, cap=min(5, int(opts["daily_ai_max_records"])))
            history_preview = any(historical.values())
            if history_preview:
                selected = historical
            count = sum(len(records) for records in selected.values())
            if history_preview:
                LOG.info("AI 日报预览：无新记录，选取 %d 篇已通知论文演示（只读）",
                         count)
        if count:
            if science:
                from .science_daily import render
                sections = _make_source_sections(selected, subs, subs, opts)
                html, md = render(sections, now, cfg)
                count = cfg["_science_stats"]["selected"]
            else:
                html, md = render_daily(
                    selected, subs, now, settings, opts, cfg=cfg,
                    use_ai=mode != "preview-daily",
                    history_preview=history_preview,
                    include_evidence_diagnostics=mode == "preview-editorial")
            if is_preview:
                persist_report(mode, now, html, md, cfg, report_dir)
                LOG.info("每日简报预览完成：%d 条，不发送邮件，不更改已通知状态", count)
                return
            persist_report("daily", now, html, md, cfg, report_dir)
            subject = "Research Digest｜学术速递"
            deliver(f"{subject}｜{now:%Y-%m-%d}", html, md)
            complete_daily(state, selected, subs, now)
            LOG.info("每日简报 SMTP 已接受：%d 条；AI 快读按配置处理", count)
        else:
            if is_preview:
                LOG.info("每日简报预览：没有待通知的新记录")
                return
            complete_daily(state, selected, subs, now)
            LOG.info("每日简报：无新论文，不发送空邮件")
        refresh_backlog(state, cfg["subscriptions"], now)
        save_state(state, state_path)

    run_weekly = mode in {"auto", "weekly-review", "preview-weekly"}
    scheduled_weekly = mode != "auto" or opts["weekly_enabled"]
    if run_weekly and (is_preview or (scheduled_weekly and due(
            "weekly", state, now, opts, manual=mode == "weekly-review"))):
        selected = select_weekly(state, subs, now, settings, opts)
        count = sum(len(records) for records in selected.values())
        if count:
            if is_preview:
                html, md = render_weekly_preview(selected, subs, now, opts)
                persist_report("preview-weekly", now, html, md, cfg, report_dir)
                LOG.info("每周综述候选预览：%d 篇；不调用 AI、不发送邮件", count)
                return
            html, md, reviewed = render_weekly(selected, subs, cfg, now)
            if reviewed:
                persist_report("weekly", now, html, md, cfg, report_dir)
                deliver(f"每周学术深度综述｜{now:%Y-%m-%d}｜{len(reviewed)} 篇", html, md)
                complete_weekly(state, reviewed, now)
                LOG.info("每周深度综述 SMTP 已接受：%d 篇", len(reviewed))
            else:
                complete_weekly(state, [], now)
                LOG.info("每周综述无符合证据条件的候选，不发空邮件")
        else:
            if is_preview:
                LOG.info("每周综述预览：本周没有已通知且符合条件的候选论文")
                return
            complete_weekly(state, [], now)
            LOG.info("每周综述：本周无候选，不发空邮件")
        save_state(state, state_path)
