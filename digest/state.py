from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .settings import STATE


def load_state(path: Path = STATE) -> dict:
    if not path.exists():
        return {"version": 1, "last_scan_date": None, "last_delivery": {}, "papers": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError("未知的状态文件版本")
    return data


def save_state(state: dict, path: Path = STATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)
    # Tiny read-only snapshot for the authenticated web console.
    # Never include paper titles, abstracts, names or API credentials.
    public_status = {
        "version": 1,
        "last_scan_at": state.get("last_scan_at"),
        "last_scan_date": state.get("last_scan_date"),
        "backlog": state.get("backlog_summary"),
        "scan_api_usage": state.get("scan_api_usage"),
        "openalex_quota": state.get("openalex_quota"),
        "openalex_scan_health": state.get("openalex_scan_health"),
        "dual_delivery_status": {
            key: (state.get("dual_delivery") or {}).get(key)
            for key in ("activated_at", "last_daily_at", "last_weekly_at")
        },
    }
    status_path = path.with_name("status.json")
    snapshot_tmp = status_path.with_suffix(".tmp")
    snapshot_tmp.write_text(
        json.dumps(public_status, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    snapshot_tmp.replace(status_path)


def add_papers(state: dict, sub_id: str, papers: list[dict], timestamp: datetime,
               source_id: str | None = None) -> int:
    new_count = 0
    for p in papers:
        key = p["key"]
        if key not in state["papers"]:
            state["papers"][key] = {
                "paper": p,
                "first_seen": timestamp.isoformat(),
                "subscriptions": [sub_id],
                "delivered_to": {},
            }
            new_count += 1
        else:
            record = state["papers"][key]
            if sub_id not in record["subscriptions"]:
                record["subscriptions"].append(sub_id)
            # Update metadata only if it adds missing abstract or DOI fields.
            if p.get("abstract") and not record["paper"].get("abstract"):
                record["paper"]["abstract"] = p["abstract"]
                record["paper"]["abstract_source"] = p.get("abstract_source") or "OpenAlex"
            # Preserve provenance as the same DOI is discovered through
            # OpenAlex and Crossref on different dates or subscriptions.
            previous = record["paper"]
            origins = list(previous.get("metadata_sources") or [])
            for origin in p.get("metadata_sources") or []:
                if origin not in origins:
                    origins.append(origin)
            if origins:
                previous["metadata_sources"] = origins
            if p.get("first_online_date"):
                previous["first_online_date"] = p["first_online_date"]
                previous["publication_date"] = p["first_online_date"]
                previous["year"] = int(p["first_online_date"][:4])
            # Add verified bibliographic metadata without destroying earlier
            # enriched abstracts or manually corrected citation fields.
            for field in ("openalex_type", "raw_type", "source_type", "crossref_type",
                          "pmcid", "oa_pdf_url",
                          "csl_authors", "authors", "journal", "volume", "issue",
                          "pages", "article_number", "publication_date", "year",
                          "affiliations", "pmid", "pubmed_url", "first_online_date",
                          "openalex_author_ids", "openalex_source_id", "issns", "issn"):
                if p.get(field) and not previous.get(field):
                    previous[field] = p[field]
            # Refresh OpenAlex OA metadata without ever storing full text.
            for field in ("has_content", "content_urls"):
                values = p.get(field)
                if isinstance(values, dict) and values:
                    merged = dict(previous.get(field) or {})
                    for key in ("pdf", "grobid_xml"):
                        value = values.get(key)
                        if field == "has_content":
                            if value is True or key not in merged:
                                merged[key] = value is True
                        elif isinstance(value, str) and value:
                            merged[key] = value
                    previous[field] = merged
            if p.get("oa_pdf_urls"):
                previous["oa_pdf_urls"] = list(dict.fromkeys(
                    list(p.get("oa_pdf_urls") or []) +
                    list(previous.get("oa_pdf_urls") or [])))[:5]
            # A known non-OA record is not assumed to be open access.
            if isinstance(p.get("is_oa"), bool):
                previous["is_oa"] = p["is_oa"] or previous.get("is_oa") is True
        if source_id:
            origin_map = state["papers"][key].setdefault("source_matches", {})
            matches = origin_map.setdefault(sub_id, [])
            if source_id not in matches:
                matches.append(source_id)
    return new_count


def global_delivery_at(record: dict) -> str:
    """Global receipt, including legacy per-subscription delivery history.

    v0.7.x records did not have global_delivered_at. Any older successful
    per-subscription delivery is already a global send, not new work.
    """
    when = record.get("global_delivered_at")
    if when:
        return str(when)
    old = record.get("delivered_to") or {}
    dates = [str(value) for value in old.values() if value] if isinstance(old, dict) else []
    return min(dates) if dates else ""


def pending(state: dict, sub_id: str) -> list[dict]:
    """Never re-queue a work already sent via *any* subscription."""
    items = [r for r in state["papers"].values()
             if sub_id in r.get("subscriptions", []) and not global_delivery_at(r)]
    return sorted(items, key=lambda r: (r["paper"].get("publication_date") or "", r["first_seen"]), reverse=True)


def mark_delivered(state: dict, keys: list[str], timestamp: datetime,
                   enabled_subscription_ids: set[str]) -> None:
    """Call ONLY after SMTP accepts the mail; preview must not call this.

    delivered_to retains which active matching subscriptions were covered by
    the email, while global_delivered_at prevents later duplicate deliveries.
    """
    when = timestamp.isoformat()
    for key in dict.fromkeys(keys):
        record = state["papers"][key]
        if global_delivery_at(record):
            continue
        record["global_delivered_at"] = when
        covered = record.setdefault("delivered_to", {})
        for sub_id in record.get("subscriptions", []):
            if sub_id in enabled_subscription_ids:
                covered[sub_id] = when



def balanced_pending(records: list[dict]) -> list[dict]:
    """Interleave newest and oldest eligible records to prevent starvation.

    Input is already sorted newest first by pending(); this does not delete,
    mark delivered, or alter publication metadata. Returning a new queue
    makes both recent discovery and historical catch-up possible each issue.
    """
    ordered: list[dict] = []
    left, right = 0, len(records) - 1
    while left <= right:
        ordered.append(records[left])
        left += 1
        if left <= right:
            ordered.append(records[right])
            right -= 1
    return ordered


def refresh_backlog(state: dict, subscriptions: list[dict],
                    timestamp: datetime) -> dict:
    """Small, persistent, read-only summary of undelivered works.

    Each DOI is counted only once globally even if several subscriptions
    matched it; the per-subscription counts intentionally may overlap.
    """
    active = [s for s in subscriptions if s.get("enabled", True)]
    by_sub = {s["id"]: 0 for s in active}
    oldest_by_sub: dict[str, datetime | None] = {
        s["id"]: None for s in active}
    keys: set[str] = set()
    oldest: datetime | None = None
    for key, record in state.get("papers", {}).items():
        if global_delivery_at(record):
            continue
        matches = set(record.get("subscriptions") or [])
        if not matches.intersection(by_sub):
            continue
        keys.add(key)
        for sid in matches:
            if sid in by_sub:
                by_sub[sid] += 1
        try:
            observed = datetime.fromisoformat(record["first_seen"])
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=timestamp.tzinfo)
            if oldest is None or observed < oldest:
                oldest = observed
            for sid in matches.intersection(by_sub):
                if oldest_by_sub[sid] is None or observed < oldest_by_sub[sid]:
                    oldest_by_sub[sid] = observed
        except (ValueError, KeyError, TypeError):
            pass
    age = max(0, (timestamp - oldest).days) if oldest else 0
    summary = {
        "updated_at": timestamp.isoformat(),
        "total_unique_pending": len(keys),
        "per_subscription": by_sub,
        "oldest_pending_days_by_subscription": {
            sid: max(0, (timestamp - first).days) if first is not None else 0
            for sid, first in oldest_by_sub.items()
        },
        "overlap_memberships": max(0, sum(by_sub.values()) - len(keys)),
        "oldest_pending_days": age,
        "oldest_first_seen": oldest.isoformat() if oldest else None,
    }
    state["backlog_summary"] = summary
    return summary
