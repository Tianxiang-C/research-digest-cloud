"""One research topic can discover papers from several independently configured sources.

Sources form a UNION. Each journal/author may optionally have its own
OpenAlex title/abstract/keyword search (intersection within that source).
The topic's delivery schedule, AI preferences and subscriptions remain
unchanged, so legacy state and delivery receipts continue to work.
"""
from __future__ import annotations

from datetime import datetime

from .journal import query_journal
from .scholar import query_scholars
from .source import query_openalex

SOURCE_TYPES = {"query", "journal", "scholar"}


def source_label(source: dict) -> str:
    if source.get("name"):
        return str(source["name"]).strip()
    kind = source["type"]
    return {"query": "关键词", "journal": "期刊", "scholar": "学者"}[kind]


def search_topic_sources(sub: dict, settings: dict, state: dict,
                         now: datetime, http=None) -> list[tuple[dict, list[dict]]]:
    """Call every enabled source; do not collapse them before provenance is saved.

    A source error aborts the complete scan before state is written. Scholar
    citation snapshots are namespaced by stable topic ID AND source ID.
    """
    result = []
    for source in sub.get("sources") or []:
        if source.get("enabled", True) is False:
            continue
        kind = source["type"]
        query = str(source.get("query") or "").strip()
        details = {
            "name": source_label(source),
            "query": query,
            "journals": source.get("journals") or [],
            "scholars": source.get("scholars") or [],
            "track_citations": source.get("track_citations", True),
            "track_citing_papers": source.get("track_citing_papers", False),
        }
        if kind == "query":
            papers = query_openalex({**details, "mode": "query"},
                                    settings, now.date(), http)
        elif kind == "journal":
            # Full journal discovery retains Crossref/Europe PMC when no
            # source-level query is supplied. With a query, OpenAlex handles
            # the Boolean AND intersection, as in legacy mode="both".
            papers = query_journal({**details, "mode": "both" if query else "journal"},
                                   settings, now.date(), http)
        elif kind == "scholar":
            # Citation events are NEVER filtered by the subject query.
            # Only new authored research papers are optionally filtered.
            papers = query_scholars(
                {**details, "id": sub["id"] + "::" + source["id"],
                 "delivery_subscription_id": sub["id"]},
                settings, state, now, http)
        else:
            raise ValueError(f"未知检索来源：{kind}")
        result.append((source, papers))
    return result
