"""Read-only real citation relationship trial; never a discovery or delivery scan."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from pathlib import Path

from .scholar import _request, _recent_citing_updates, normalize_author_id, WORK_ID
from .source import session
from .review_digest import as_article, identity
from .publication import publication_kind
from .dual_delivery import options, render_daily, persist_report


def run_preview(cfg: dict, state: dict, now: datetime, report_dir: Path, *, http=None):
    """Use at most two explicitly enabled scholars and three targets each.

    Select real current relationships, not simulated new alerts. A temporary
    registry is used only for this trial; no delivery or tracking state writes.
    """
    cfg = deepcopy(cfg)
    settings = cfg["settings"]
    settings.setdefault("dual_delivery", {}).update(
        {"review_style": True, "daily_ai_enabled": True, "daily_ai_max_records": 6})
    settings["save_reports"] = True
    settings["scholar_citing_lookback_days"] = 90
    settings["scholar_recent_citing_targets"] = 3
    settings["scholar_max_citing_per_work"] = 100
    people = {}
    for sub in cfg.get("subscriptions", []):
        if not sub.get("enabled", True):
            continue
        sources = sub.get("sources") or [] if sub.get("mode") == "multi" else [sub]
        for source in sources:
            if not source.get("enabled", True) or not source.get("track_citing_papers", False):
                continue
            for person in source.get("scholars") or []:
                aid = normalize_author_id(person.get("openalex_id"))
                people.setdefault(aid, str(person.get("name") or aid))
    stats = {"scholars": 0, "targets_checked": 0, "targets_complete": 0,
             "relations": 0, "selected": 0}
    cfg["_citation_preview"] = stats
    http = http or session()
    temporary = {}
    candidates = []
    for aid, name in list(people.items())[:2]:
        stats["scholars"] += 1
        source_id = "trial-" + aid
        data = _request(http, {"filter": f"author.id:{aid},type:article",
                              "sort": "cited_by_count:desc", "per_page": 3, "page": 1})
        counts, titles = {}, {}
        for raw in data["results"]:
            if not isinstance(raw, dict):
                continue
            wid = str(raw.get("id") or "").rsplit("/",1)[-1].upper()
            authors = {str(a.get("author", {}).get("id") or "").rsplit("/",1)[-1].upper()
                       for a in raw.get("authorships") or [] if isinstance(a, dict)}
            if not WORK_ID.fullmatch(wid) or aid not in authors or raw.get("is_retracted"):
                continue
            counts[wid] = max(0, int(raw.get("cited_by_count") or 0))
            titles[wid] = str(raw.get("title") or raw.get("display_name") or wid)
        temporary.setdefault("scholar_tracking", {})[source_id] = {aid: counts}
        temporary.setdefault("scholar_work_titles", {})[source_id] = {aid: titles}
        candidates.extend(_recent_citing_updates(http, aid, name, settings, temporary,
                                                 source_id, now, sample_only=True, diagnostics=stats))
    stats["relations"] = len(candidates)
    candidates = [p for p in candidates if publication_kind(as_article(p)) == "journal_article"]
    candidates.sort(key=lambda p: (bool(p.get("abstract")), p.get("citing_paper_publication_date") or ""), reverse=True)
    chosen = set()
    records = []
    for p in candidates:
        key = identity(p)
        if key not in chosen and len(chosen) >= 6:
            continue
        chosen.add(key)
        records.append({"paper": p, "subscriptions": ["citation-preview"]})
    stats["selected"] = len(chosen)
    sub = {"id": "citation-preview", "name": "真实施引论文试读", "enabled": True}
    html, md = render_daily({"citation-preview": records}, [sub], now, settings,
                            options(settings), cfg=cfg, use_ai=True)
    persist_report("preview-citing", now, html, md, cfg, report_dir)
    return stats
