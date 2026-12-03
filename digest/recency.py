"""Separate publication events from registry/indexing events.

Recent DOI registration is useful for *discovery*, but indexing old works
must never imply they were newly published. Month/year-only metadata cannot
be treated as an exact first-online date.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta


def date_interval(value: str) -> tuple[date, date] | None:
    """Return inclusive bounds for YYYY, YYYY-MM, or YYYY-MM-DD metadata."""
    raw = str(value or "")
    try:
        if len(raw) == 4 and raw.isdigit():
            y = int(raw)
            return date(y, 1, 1), date(y, 12, 31)
        if len(raw) == 7 and raw[4] == "-":
            y, m = map(int, raw.split("-"))
            return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
        if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
            day = date.fromisoformat(raw)
            return day, day
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def overlaps_publication(value: str, start: date, end: date) -> bool:
    bounds = date_interval(value)
    return bool(bounds and bounds[0] <= end and bounds[1] >= start)


def historical_publication(value: str, start: date) -> bool:
    bounds = date_interval(value)
    return bool(bounds and bounds[1] < start)


def future_publication(value: str, today: date) -> bool:
    bounds = date_interval(value)
    return bool(bounds and bounds[0] > today)


def classify_crossref(raw: dict, start: date, today: date,
                      created_start: date | None = None) -> str:
    """One of recent_publication, recent_doi_unverified, historical.

    Prefer Crossref's explicit first-online field to issue-level dates.
    Newly created DOIs with only future/unknown publication dates are
    *unverified*, never automatically counted as new publications.
    """
    from .journal import _crossref_date

    online = _crossref_date(raw.get("published-online"))
    issue = (_crossref_date(raw.get("published")) or
             _crossref_date(raw.get("published-print")) or "")
    published = online or issue
    if historical_publication(online, start) or (
        not online and historical_publication(issue, start)
    ):
        return "historical"
    if len(published) == 10 and overlaps_publication(published, start, today):
        return "recent_publication"
    # Month/year only is not a verified online-publication *day*.
    created = _crossref_date(raw.get("created"))
    if len(created) == 10 and overlaps_publication(created, created_start or start, today):
        if (not published or future_publication(published, today)
                or len(published) < 10):
            return "recent_doi_unverified"
    return "historical"


def classify_europe_pmc(raw: dict, start: date, today: date) -> str:
    """Do not confuse Europe PMC first-index date with first publication."""
    first = str(raw.get("firstPublicationDate") or
                raw.get("electronicPublicationDate") or "")
    if overlaps_publication(first, start, today):
        return "recent_publication"
    return "historical"
