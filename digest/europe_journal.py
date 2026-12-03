"""Incremental journal metadata discovery from the official Europe PMC REST API.

Only entries with a DOI and a matching journal ISSN are considered. Search
includes first publication and first indexing dates to catch late arrivals;
the query is bounded and refuses silently truncated responses. No scraping.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

import requests

from .metadata import clean_text
from .recency import classify_europe_pmc
from .source import CROSSREF, EUROPE_PMC, normalize_doi, session
from .journal import IncompleteJournalScan, _issn, _settings

LOG = logging.getLogger(__name__)


def _journal_aliases(issn: str, http) -> list[str]:
    """Look up both print/electronic ISSNs, without guessing names or numbers."""
    try:
        response = http.get(f"{CROSSREF}/journals/{issn}", timeout=20)
        response.raise_for_status()
        metadata = response.json().get("message") or {}
        options = metadata.get("ISSN") or []
        aliases = [issn]
        for raw in options:
            candidate = str(raw).upper()
            if len(candidate) == 9 and candidate not in aliases:
                aliases.append(candidate)
        return aliases[:3]
    except (requests.RequestException, ValueError, AttributeError) as error:
        LOG.warning("无法核对 ISSN %s 的电子/纸质版本: %s", issn, type(error).__name__)
        return [issn]


def parse_europe_pmc_journal_work(raw: dict, source_issn: str) -> dict | None:
    doi = normalize_doi(raw.get("doi"))
    if not doi or "/" not in doi or raw.get("source") not in {"MED", "PMC"}:
        return None
    title = clean_text(raw.get("title") or "")
    if not title:
        return None
    date_value = str(raw.get("firstPublicationDate") or raw.get("electronicPublicationDate") or "")
    authors, affiliations = [], []
    creator_list = (raw.get("authorList") or {}).get("author") or []
    for creator in creator_list:
        if not isinstance(creator, dict):
            continue
        name = creator.get("fullName") or " ".join(
            p for p in [creator.get("firstName") or "", creator.get("lastName") or ""] if p)
        if name:
            affs = [clean_text(item.get("affiliation") or "") for item in
                    (creator.get("authorAffiliationDetailsList") or {}).get("authorAffiliation") or []
                    if isinstance(item, dict)]
            authors.append({"name": name, "orcid": "", "affiliations": [x for x in affs if x]})
            for inst in affs:
                if inst and inst not in affiliations:
                    affiliations.append(inst)
    common = clean_text(raw.get("affiliation") or "")
    if common and common not in affiliations:
        affiliations.append(common)
    abstract = clean_text(raw.get("abstractText") or "")
    year = int(date_value[:4]) if len(date_value) >= 4 and date_value[:4].isdigit() else None
    return {
        "key": "doi:" + doi,
        "openalex_id": "",
        "doi": doi,
        # Europe PMC's false/absent flag only means no OA full text *here*;
        # an OA publisher or repository version may still exist in OpenAlex.
        "is_oa": (True if str(raw.get("isOpenAccess") or "").upper()
                  in {"Y", "TRUE"} else None),
        "pmcid": str(raw.get("pmcid") or ""),
        "title": title,
        "year": year,
        "publication_date": date_value[:10],
        "authors": authors, "affiliations": affiliations,
        "journal": clean_text(raw.get("journalTitle") or ""),
        "openalex_type": "article",
        "source_type": "journal",
        "raw_type": "",
        "issn": source_issn,
        "volume": "",
        "issue": "",
        "pages": "",
        "article_number": "",
        "abstract": abstract if len(abstract) >= 50 else "",
        "abstract_source": "Europe PMC" if len(abstract) >= 50 else "",
        "landing_page": "https://doi.org/" + doi,
        "metadata_sources": ["Europe PMC"],
    }


def query_journal_europe_pmc(sub: dict, settings: dict, today: date,
                             http=None) -> list[dict]:
    """Query FIRST_PDATE or FIRST_IDATE; cursor through every reported hit.

    Europe PMC indexes primarily medicine/life sciences; it cannot cover
    every psychology journal. In those cases zero is a normal valid result.
    """
    if sub.get("mode") != "journal":
        return []
    http = http or session()
    maximum, max_pages = _settings(settings)
    start = (today - timedelta(days=int(settings.get("lookback_days", 45)))).isoformat()
    indexed = (today - timedelta(days=int(settings.get("europe_pmc_index_lookback_days", 14)))).isoformat()
    found = {}
    for issn in _issn(sub):
        aliases = _journal_aliases(issn, http)
        issn_query = "(" + " OR ".join("ISSN:" + name for name in aliases) + ")"
        date_query = ("(FIRST_PDATE:[" + start + " TO " + today.isoformat() +
                      "] OR FIRST_IDATE:[" + indexed + " TO " + today.isoformat() + "])")
        query = issn_query + " AND " + date_query + " AND (SRC:MED OR SRC:PMC)"
        cursor = "*"
        visited = set()
        seen = 0
        for page in range(1, max_pages + 1):
            if cursor in visited:
                raise IncompleteJournalScan(f"Europe PMC {issn}: 分页游标重复")
            visited.add(cursor)
            response = http.get(EUROPE_PMC, params={
                "query": query,
                "resultType": "core",
                "format": "json",
                "pageSize": min(100, maximum),
                "cursorMark": cursor,
            }, timeout=30)
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                raise ValueError("Europe PMC 响应格式不正确")
            total = body.get("hitCount")
            if isinstance(total, int) and total > maximum:
                raise IncompleteJournalScan(
                    f"Europe PMC {issn}: {total} 篇超过扫描上限 {maximum}")
            items = (body.get("resultList") or {}).get("result") or []
            if not isinstance(items, list):
                raise ValueError("Europe PMC 结果格式不正确")
            for item in items:
                if not isinstance(item, dict):
                    continue
                # FIRST_IDATE is an indexing event, not publication.
                # Older publications reindexed today are not new papers.
                if classify_europe_pmc(item, date.fromisoformat(start), today) != "recent_publication":
                    continue
                paper = parse_europe_pmc_journal_work(item, issn)
                if paper:
                    paper["recency_status"] = "recent_publication"
                    found[paper["key"]] = paper
            seen += len(items)
            if len(items) < min(100, maximum) or (isinstance(total, int) and seen >= total):
                break
            next_cursor = body.get("nextCursorMark")
            if (not next_cursor or next_cursor == cursor
                    or seen >= maximum or page == max_pages):
                raise IncompleteJournalScan(
                    f"Europe PMC {issn}: 扫描分页上限导致可能截断（已读取 {seen} 篇）")
            cursor = next_cursor
    return sorted(found.values(), key=lambda p: p.get("publication_date", ""), reverse=True)
