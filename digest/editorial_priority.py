"""Optional editorial priority, not a scientific quality score.

Verified quartiles are user-provided, with one declared system, year and
category. OpenAlex citation metrics are explicitly proxies, not quartiles.
Unknown metadata is neutral. No external requests without opt-in and a key.
"""
from __future__ import annotations

import logging
import math
import re
from collections import deque

import requests

from .settings import env

LOG = logging.getLogger(__name__)


def enabled(settings: dict) -> bool:
    return (settings.get("editorial_priority") or {}).get("enabled") is True


def short_id(value, kind: str) -> str:
    value = str(value or "").rstrip("/").rsplit("/", 1)[-1].upper()
    return value if re.fullmatch(kind + r"\d+", value) else ""


def _tracked(subs: list[dict]) -> set[str]:
    ids = set()
    for sub in subs:
        if not sub.get("enabled", True):
            continue
        for source in [sub, *(sub.get("sources") or [])]:
            if not source.get("enabled", True):
                continue
            for scholar in source.get("scholars") or []:
                aid = short_id(scholar.get("openalex_id"), "A")
                if aid:
                    ids.add(aid)
    return ids


def _metric(value, cap: float) -> float:
    if isinstance(value, bool):
        return 0.0
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return min(cap, max(0.0, v)) if math.isfinite(v) else 0.0


def collect_metrics(records: list[dict], settings: dict, *, http=None) -> dict:
    """Fetch bounded OpenAlex source/author metrics; fail soft, no raw logs.

    Max six list requests, up to 100 IDs each, no retry. Candidates without
    IDs or outside the budget stay unranked by the corresponding proxy.
    """
    opts = settings.get("editorial_priority") or {}
    api_key = env("OPENALEX_API_KEY")
    if not enabled(settings) or not opts.get("openalex_metrics", True) or not api_key:
        return {}
    papers = [r.get("paper") or {} for r in records]
    ids = {
        "sources": list(dict.fromkeys(x for p in papers
                   if (x := short_id(p.get("openalex_source_id"), "S"))))[:200],
        "authors": list(dict.fromkeys(x for p in papers
                   for a in (p.get("openalex_author_ids") or [])[:20]
                   if (x := short_id(a, "A"))))[:400],
    }
    result = {}
    client = http or requests
    for endpoint, values in ids.items():
        kind = "S" if endpoint == "sources" else "A"
        for i in range(0, len(values), 100):
            batch = values[i:i+100]
            try:
                response = client.get("https://api.openalex.org/" + endpoint,
                    params={"filter": "ids.openalex:" + "|".join(batch),
                            "per_page": len(batch), "select": "id,summary_stats",
                            "api_key": api_key}, timeout=8, allow_redirects=False)
                if response.status_code != 200:
                    LOG.warning("编辑优先级指标暂不可用，保留普通排序")
                    return result
                payload = response.json()
                for row in payload.get("results", []):
                    sid = short_id(row.get("id"), kind)
                    if sid in batch and isinstance(row.get("summary_stats"), dict):
                        result[sid] = row["summary_stats"]
            except (requests.RequestException, ValueError, TypeError, AttributeError):
                LOG.warning("编辑优先级指标读取失败，保留普通排序")
                return result
    return result


def verified_quartile(paper: dict, settings: dict) -> int | None:
    opts = settings.get("editorial_priority") or {}
    quartiles = opts.get("journal_quartiles") or {}
    issns = [paper.get("issn"), *(paper.get("issns") or [])]
    matched = [quartiles.get(str(i or "").upper()) for i in issns]
    verified = [x for x in matched if isinstance(x, dict)
                and type(x.get("quartile")) is int and 1 <= x["quartile"] <= 4
                and isinstance(opts.get("quartile_system"), str)
                and bool(opts["quartile_system"].strip())
                and type(opts.get("quartile_year")) is int
                and x.get("system") == opts["quartile_system"]
                and x.get("year") == opts["quartile_year"]
                and x.get("category") and x.get("source")]
    # Never infer a category/edition; conflicting categories are not pooled.
    return verified[0]["quartile"] if len({v["quartile"] for v in verified}) == 1 else None


def score(paper: dict, settings: dict, tracked: set[str], metrics: dict) -> float:
    opts = settings.get("editorial_priority") or {}
    if paper.get("record_type") == "citation_growth":
        return 0.0
    q = verified_quartile(paper, settings)
    journal = {1: 8, 2: 5, 3: 2, 4: 0}.get(q, 0)
    sid = short_id(paper.get("openalex_source_id"), "S")
    if q is None:
        journal = 4 * _metric((metrics.get(sid) or {}).get("2yr_mean_citedness"), 10) / 10
    authors = {short_id(a, "A") for a in paper.get("openalex_author_ids") or []}
    authors.discard("")
    known = tracked | {short_id(a, "A") for a in opts.get("priority_author_ids") or []}
    known.discard("")
    followed = 5 if authors & known or paper.get("monitored_scholar") else 0
    h = max((_metric((metrics.get(a) or {}).get("h_index"), 80) for a in authors), default=0)
    return journal + followed + 3 * h / 80 + (2 if paper.get("record_type") == "citing_work" else 0)


def reorder(records: list[dict], settings: dict, subs: list[dict],
            metrics: dict, *, preserve_backlog: bool = True, sub: dict | None = None) -> list[dict]:
    """Prioritize within each subscription; reserve oldest slots for fairness."""
    if not enabled(settings):
        return records
    tracked = _tracked(subs)
    from .ranking import assess
    review = (settings.get("dual_delivery") or {}).get("review_style") is True
    def combined(r):
        relevance = 0
        if sub is not None and ((sub.get("ranking") or {}).get("enabled",
                (settings.get("ranking") or {}).get("enabled", False)) or review):
            points = assess(r["paper"], sub, settings)[0]
            relevance = max(-6, min(20, points * 0.8)) if review else max(0, min(3, points / 10))
        return score(r["paper"], settings, tracked, metrics) + relevance
    ranked = deque(sorted(records, key=lambda r: -combined(r)))
    if not preserve_backlog:
        return list(ranked)
    oldest = deque(sorted(records, key=lambda r: str(r.get("first_seen") or
                                                   r["paper"].get("publication_date") or "")))
    result, seen = [], set()
    while ranked or oldest:
        # Three ranked slots for each oldest slot in review mode.
        for queue in ((ranked, ranked, ranked, oldest) if review else (ranked, oldest)):
            while queue and queue[0]["paper"]["key"] in seen:
                queue.popleft()
            if queue:
                item = queue.popleft()
                seen.add(item["paper"]["key"])
                result.append(item)
    return result


def hydrate_records(records: list[dict], settings: dict, *, http=None) -> list[dict]:
    """Backfill old work metadata in memory, at most two OpenAlex batches."""
    api_key = env("OPENALEX_API_KEY")
    opts = settings.get("editorial_priority") or {}
    if not enabled(settings) or not opts.get("openalex_metrics", True) or not api_key:
        return records
    missing = list(dict.fromkeys(wid for r in records
        if r["paper"].get("record_type") != "citation_growth"
        and (not r["paper"].get("openalex_source_id") or not r["paper"].get("openalex_author_ids"))
        if (wid := short_id(r["paper"].get("openalex_id") or r["paper"].get("citing_work_id"), "W"))))[:200]
    rows = {}
    client = http or requests
    for i in range(0, len(missing), 100):
        batch = missing[i:i+100]
        try:
            response = client.get("https://api.openalex.org/works",
                params={"filter":"ids.openalex:" + "|".join(batch), "per_page":len(batch),
                        "select":"id,primary_location,authorships", "api_key":api_key},
                timeout=8, allow_redirects=False)
            if response.status_code != 200:
                break
            for row in response.json().get("results", []):
                wid = short_id(row.get("id"), "W")
                if wid in batch:
                    rows[wid] = row
        except (requests.RequestException, ValueError, TypeError, AttributeError):
            break
    result = []
    for r in records:
        p = r["paper"]
        wid = short_id(p.get("openalex_id") or p.get("citing_work_id"), "W")
        row = rows.get(wid)
        if row:
            src = (row.get("primary_location") or {}).get("source") or {}
            authors = [a.get("author", {}).get("id") for a in row.get("authorships") or []
                       if isinstance(a, dict) and isinstance(a.get("author"), dict)]
            p = {**p, "openalex_source_id": p.get("openalex_source_id") or src.get("id") or "",
                 "openalex_author_ids": p.get("openalex_author_ids") or [a for a in authors if a],
                 "issns": p.get("issns") or src.get("issn") or [],
                 "issn": p.get("issn") or src.get("issn_l") or ""}
            r = {**r, "paper": p}
        result.append(r)
    return result


def coverage(records: list[dict], settings: dict, metrics: dict) -> dict:
    papers = [r["paper"] for r in records if r["paper"].get("record_type") != "citation_growth"]
    return {
        "papers": len(papers),
        "journal": sum("2yr_mean_citedness" in metrics.get(short_id(p.get("openalex_source_id"), "S"), {})
                       for p in papers),
        "author": sum(any("h_index" in metrics.get(short_id(a, "A"), {})
                          for a in p.get("openalex_author_ids") or []) for p in papers),
        "quartile": sum(verified_quartile(p, settings) is not None for p in papers),
    }


def rank_queues(queues: dict, settings: dict, subs: list[dict], *,
                preserve_backlog: bool, diagnostics: dict | None = None) -> dict:
    if not enabled(settings):
        return queues
    pool = {r["paper"]["key"]: r for queue in queues.values() for r in queue}
    hydrated = hydrate_records(list(pool.values()), settings)
    lookup = {r["paper"]["key"]: r for r in hydrated}
    metrics = collect_metrics(hydrated, settings)
    if diagnostics is not None:
        diagnostics.update(coverage(hydrated, settings, metrics))
    profiles = {s["id"]: s for s in subs}
    return {sid: reorder([lookup[r["paper"]["key"]] for r in queue], settings,
                         subs, metrics, preserve_backlog=preserve_backlog, sub=profiles.get(sid))
            for sid, queue in queues.items()}
