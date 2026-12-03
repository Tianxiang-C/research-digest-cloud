"""Journal discovery from official OpenAlex and Crossref metadata APIs.

Do NOT claim publisher-complete coverage. This module deliberately raises when
a configured page cap would silently discard data, rather than emailing a
misleading "complete journal roundup". It never scrapes publisher websites.
"""
from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from urllib.parse import quote

import requests

from .metadata import clean_text
from .recency import classify_crossref, overlaps_publication
from .pubmed import fetch_pubmed_metadata, apply_pubmed
from .source import BASE, CROSSREF, normalize_doi, parse_work, session
from .settings import env

LOG = logging.getLogger(__name__)


class IncompleteJournalScan(RuntimeError):
    """An official API has more matching records than configured page limits."""


def _settings(settings: dict) -> tuple[int, int]:
    maximum = int(settings.get("journal_max_records_per_source", 500))
    pages = int(settings.get("journal_max_pages_per_source", 10))
    if not (10 <= maximum <= 2000 and 1 <= pages <= 30):
        raise ValueError("期刊扫描必须限制为 10–2000 条/来源、1–30 页/来源")
    return maximum, pages


def _issn(sub: dict) -> list[str]:
    items = []
    for journal in sub.get("journals") or []:
        value = str(journal.get("issn") or "").strip().upper()
        if not re.fullmatch(r"\d{4}-\d{3}[\dX]", value):
            raise ValueError("期刊 ISSN 格式不正确: " + value)
        if value not in items:
            items.append(value)
    return items


def _get(http, url: str, params: dict, *, timeout: int = 30) -> dict:
    response = http.get(url, params=params, timeout=timeout)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict):
        raise ValueError("学术元数据 API 返回结构不正确")
    return body


def query_journal_openalex(sub: dict, settings: dict,
                           today: date, http=None) -> list[dict]:
    """All available article records for each ISSN in a publication-date window.

    Unlike the broad topic search, there is NO shared 40-record limit across
    journals. Each ISSN is paged independently and checked for truncation.
    """
    http = http or session()
    start = today - timedelta(days=int(settings.get("lookback_days", 45)))
    maximum, pages = _settings(settings)
    found: dict[str, dict] = {}
    for issn in _issn(sub):
        count = 0
        for page in range(1, pages + 1):
            params = {
                "filter": ",".join([
                    "type:article",
                    "from_publication_date:" + start.isoformat(),
                    "to_publication_date:" + today.isoformat(),
                    "primary_location.source.issn:" + issn,
                ]),
                "sort": "publication_date:desc",
                "page": page,
                "per_page": min(100, maximum),
            }
            if sub.get("mode") == "both":
                params["search.title_abstract_keywords"] = sub["query"]
            key = env("OPENALEX_API_KEY")
            if key:
                # A per-request param avoids leaking the key to Crossref via
                # shared requests.Session headers. Keys stay in Secrets.
                params["api_key"] = key
            body = _get(http, BASE + "/works", params)
            meta = body.get("meta") or {}
            total = meta.get("count")
            if isinstance(total, int) and total > maximum:
                raise IncompleteJournalScan(
                    f"OpenAlex ISSN {issn}: {total} 条匹配记录超过安全上限 {maximum}；"
                    "请缩短回溯窗口或提高 journal_max_records_per_source。")
            batch = body.get("results") or []
            if not isinstance(batch, list):
                raise ValueError("OpenAlex results 格式不正确")
            for item in batch:
                if not isinstance(item, dict):
                    continue
                paper = parse_work(item)
                if paper.get("is_retracted"):
                    continue
                paper["metadata_sources"] = ["OpenAlex"]
                found[paper["key"]] = paper
            count += len(batch)
            if len(batch) < params["per_page"]:
                break
            if count >= maximum or page == pages:
                # Without meta.count (some proxies strip it), a full final
                # page is potentially truncated; fail conservatively.
                if not isinstance(total, int) or count < total:
                    raise IncompleteJournalScan(
                        f"OpenAlex ISSN {issn}: 分页上限截断结果（已读取 {count} 条）。")
                break
    return sorted(found.values(), key=lambda p: p.get("publication_date") or "", reverse=True)


def _crossref_date(value: dict) -> str:
    if not isinstance(value, dict):
        return ""
    parts = value.get("date-parts") or []
    if not parts or not isinstance(parts[0], list) or not parts[0]:
        return ""
    values = parts[0]
    try:
        year = int(values[0])
        if len(values) == 1:
            date(year, 1, 1)  # Validate, but don't invent month/day.
            return f"{year:04d}"
        month = int(values[1])
        if len(values) == 2:
            date(year, month, 1)
            return f"{year:04d}-{month:02d}"
        day = int(values[2])
        return date(year, month, day).isoformat()
    except (ValueError, TypeError, OverflowError):
        return ""


def parse_crossref_journal_work(raw: dict, journal_issn: str = "") -> dict | None:
    """Convert DOI metadata into the same paper schema as OpenAlex."""
    if raw.get("type") != "journal-article":
        return None
    doi = normalize_doi(raw.get("DOI"))
    if not doi or "/" not in doi:
        return None
    titles = raw.get("title") or []
    title = clean_text(titles[0] if isinstance(titles, list) and titles else
                       titles if isinstance(titles, str) else "")
    if not title:
        title = "(Untitled)"
    containers = raw.get("container-title") or []
    journal = clean_text(containers[0] if isinstance(containers, list) and containers else
                         containers if isinstance(containers, str) else "")
    authors, csl_authors, affiliations = [], [], []
    for entry in raw.get("author") or []:
        if not isinstance(entry, dict):
            continue
        family, given = str(entry.get("family") or ""), str(entry.get("given") or "")
        literal = str(entry.get("name") or "")
        name = " ".join(x for x in (given, family) if x) or literal
        if name:
            by_author = [clean_text(x.get("name") or "") for x in entry.get("affiliation") or []
                         if isinstance(x, dict) and x.get("name")]
            authors.append({"name": name, "orcid": entry.get("ORCID") or "",
                            "affiliations": by_author})
            for inst in by_author:
                if inst not in affiliations:
                    affiliations.append(inst)
            csl_authors.append({"family": family, "given": given} if family else {"literal": name})
    # Online publication is preferred when provided. Do not invent day-level
    # precision for sources that only deposited a year or month.
    published = (_crossref_date(raw.get("published-online")) or
                 _crossref_date(raw.get("published")) or
                 _crossref_date(raw.get("published-print")) or "")
    abstract = clean_text(raw.get("abstract") or "")
    return {
        "key": "doi:" + doi, "openalex_id": "", "doi": doi,
        "title": title, "year": int(published[:4]) if published else None,
        "publication_date": published,
        "authors": authors, "csl_authors": csl_authors, "affiliations": affiliations,
        "journal": journal,
        "source_type": "journal", "openalex_type": "article",
        "crossref_type": "journal-article", "raw_type": "journal-article",
        "issn": journal_issn or (raw.get("ISSN") or [""])[0],
        "volume": str(raw.get("volume") or ""),
        "issue": str(raw.get("issue") or ""),
        "pages": str(raw.get("page") or ""),
        "article_number": str(raw.get("article-number") or ""),
        "abstract": abstract if len(abstract) >= 50 else "",
        "abstract_source": "Crossref" if len(abstract) >= 50 else "",
        "is_retracted": False,  # Not a confirmation of non-retraction.
        "landing_page": raw.get("URL") or "https://doi.org/" + doi,
        "metadata_sources": ["Crossref"],
    }


def query_journal_crossref(sub: dict, settings: dict, today: date, http=None) -> list[dict]:
    """Three complementary date windows, bounded cursor paging per ISSN.

    Publication: recently published articles. Created: newly registered DOI.
    Indexed: records recently reindexed, including publication-date revisions.
    This reduces but cannot eliminate delayed metadata from publishers.
    """
    if sub.get("mode") != "journal":
        return []  # Crossref's text query is not semantically identical to OpenAlex.
    http = http or session()
    maximum, max_pages = _settings(settings)
    publication_from = (today - timedelta(days=int(settings.get("lookback_days", 45)))).isoformat()
    created_from = (today - timedelta(days=int(settings.get("crossref_created_lookback_days", 14)))).isoformat()
    indexed_from = (today - timedelta(days=int(settings.get("crossref_index_lookback_days", 7)))).isoformat()
    found: dict[str, dict] = {}
    unverified: dict[str, dict] = {}
    excluded_historical = 0
    unverified_dois = 0
    for issn in _issn(sub):
        windows = [
            ("pub", f"from-pub-date:{publication_from},until-pub-date:{today.isoformat()}"),
            ("created", f"from-created-date:{created_from},until-created-date:{today.isoformat()}"),
            ("indexed", f"from-index-date:{indexed_from},until-index-date:{today.isoformat()}"),
        ]
        for name, window in windows:
            cursor = "*"
            seen_cursors = set()
            count = 0
            for page in range(1, max_pages + 1):
                if cursor in seen_cursors:
                    raise IncompleteJournalScan(f"Crossref ISSN {issn}: 游标重复，拒绝把不完整目录作为全部结果。")
                seen_cursors.add(cursor)
                params = {
                    "filter": window, "rows": min(100, maximum),
                    "cursor": cursor,
                    "select": "DOI,type,title,container-title,author,ISSN,published,published-online,published-print,created,abstract,volume,issue,page,article-number,URL",
                }
                if env("OPENALEX_EMAIL"):
                    params["mailto"] = env("OPENALEX_EMAIL")
                body = _get(http, CROSSREF + "/journals/" + quote(issn) + "/works", params)
                message = body.get("message") or {}
                items = message.get("items") or []
                if not isinstance(items, list):
                    raise ValueError("Crossref items 格式错误")
                total = message.get("total-results")
                if isinstance(total, int) and total > maximum:
                    raise IncompleteJournalScan(
                        f"Crossref ISSN {issn} ({name}): {total} 条记录超过安全上限 {maximum}。")
                for raw in items:
                    if not isinstance(raw, dict):
                        continue
                    p = parse_crossref_journal_work(raw, journal_issn=issn)
                    if not p:
                        continue
                    status = classify_crossref(
                        raw, date.fromisoformat(publication_from), today,
                        date.fromisoformat(created_from))
                    if status == "recent_publication":
                        p["recency_status"] = status
                        found[p["key"]] = p
                    elif status == "recent_doi_unverified":
                        # Look up ahead-of-print evidence without counting a future issue date.
                        unverified_dois += 1
                        p["doi_created_date"] = _crossref_date(raw.get("created"))
                        unverified[p["key"]] = p
                    else:
                        excluded_historical += 1
                count += len(items)
                if not items or len(items) < params["rows"] or (
                    isinstance(total, int) and count >= total):
                    break
                next_cursor = message.get("next-cursor")
                if not next_cursor or count >= maximum or page == max_pages:
                    raise IncompleteJournalScan(
                        f"Crossref ISSN {issn} ({name}): 分页上限截断结果（{count} 条）。")
                cursor = next_cursor
    # Verify DOI registrations with uncertain issue dates, never old reindexing.
    # Keep NCBI requests bounded; other publications already have date evidence.
    candidates = sorted(unverified.values(), key=lambda p: p.get("doi_created_date") or "",
                        reverse=True)
    if len(candidates) > 24:
        LOG.warning("PubMed 最多补核 24 条：本次 %d 条候选，%d 条未核验",
                    len(candidates), len(candidates) - 24)
    verified_metadata = fetch_pubmed_metadata([p["doi"] for p in candidates[:24]], http=http)
    recovered = 0
    for paper in candidates[:24]:
        record = verified_metadata.get(paper["doi"])
        if not record:
            continue
        first = record.get("first_online_date") or ""
        confirmed = len(first) == 10 and overlaps_publication(
            first, date.fromisoformat(publication_from), today)
        if paper["key"] in unverified and not confirmed:
            continue  # An indexed record is not a newly published paper.
        enriched = apply_pubmed(paper, record, verified_date=confirmed)
        found[paper["key"]] = enriched
        if paper["key"] in unverified:
            recovered += 1
    if excluded_historical or unverified_dois:
        LOG.info("Crossref：过滤 %d 条历史索引记录；%d 条待核验 DOI；PubMed 核实 %d 条",
                 excluded_historical, len(unverified), recovered)
    return sorted(found.values(), key=lambda p: p.get("publication_date") or "", reverse=True)


def merge_journal_records(openalex: list[dict], crossref: list[dict]) -> list[dict]:
    """Crossref-only works are retained; OpenAlex enriched abstracts preferred."""
    found = {p["key"]: dict(p) for p in crossref}
    for paper in openalex:
        key = paper["key"]
        if key in found:
            cr = found[key]
            merged = dict(paper)
            merged["metadata_sources"] = list(dict.fromkeys(
                ["OpenAlex", "Crossref", *(cr.get("metadata_sources") or [])]))
            for field in ("abstract", "abstract_source", "csl_authors",
                          "crossref_type", "volume", "issue", "pages", "article_number",
                          "affiliations", "pmid", "pubmed_url", "first_online_date"):
                if not merged.get(field) and cr.get(field):
                    merged[field] = cr[field]
            if cr.get("first_online_date"):
                # OpenAlex may expose the later issue month; keep the DOI-exact
                # PubMed first online date, never silently replace it.
                merged["publication_date"] = cr["first_online_date"]
                merged["year"] = int(cr["first_online_date"][:4])
                merged["recency_status"] = "recent_publication"
            found[key] = merged
        else:
            found[key] = paper
    return sorted(found.values(), key=lambda p: (p.get("publication_date") or "", p["key"]), reverse=True)


def query_journal(sub: dict, settings: dict, today: date, http=None) -> list[dict]:
    """Journal-only: three official APIs with DOI dedupe and bounded paging.

    For "both", only OpenAlex handles its exact boolean search semantics;
    Crossref/Europe PMC do not support that identical expression.
    """
    http = http or session()
    oa = query_journal_openalex(sub, settings, today, http)
    if sub.get("mode") != "journal":
        return oa
    cr = query_journal_crossref(sub, settings, today, http)

    # Local import avoids a cycle; Europe PMC uses journal's safety helpers.
    from .europe_journal import query_journal_europe_pmc
    eu = query_journal_europe_pmc(sub, settings, today, http)
    papers = merge_journal_records(oa, cr)
    found = {p["key"]: p for p in papers}
    for incoming in eu:
        key = incoming["key"]
        if key not in found:
            found[key] = incoming
            continue
        current = found[key]
        sources = list(current.get("metadata_sources") or [])
        if "Europe PMC" not in sources:
            sources.append("Europe PMC")
        current["metadata_sources"] = sources
        # Keep existing publisher/DOI source metadata, fill missing abstract
        # and first online publication details from Europe PMC.
        for field in ("abstract", "abstract_source", "publication_date",
                      "authors", "journal", "year", "affiliations"):
            if not current.get(field) and incoming.get(field):
                current[field] = incoming[field]
    result = sorted(found.values(), key=lambda p: (p.get("publication_date") or "",
                                                    p["key"]), reverse=True)
    LOG.info("%s: OpenAlex %d、Crossref %d、Europe PMC %d，合并去重 %d 条",
             sub.get("name", sub.get("id")), len(oa), len(cr), len(eu), len(result))
    return result
