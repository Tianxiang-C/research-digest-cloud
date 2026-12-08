from __future__ import annotations

import logging
import math
import re
import time
from collections import Counter
from urllib.parse import urlsplit
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .settings import env
from .metadata import clean_text

LOG = logging.getLogger(__name__)
BASE = "https://api.openalex.org"
CROSSREF = "https://api.crossref.org"


class OpenAlexQuotaExhausted(RuntimeError):
    """OpenAlex daily credit allowance is insufficient; retry after reset."""


class OpenAlexRetryLater(RuntimeError):
    """OpenAlex temporary or per-second throttling needs a future retry."""


class OpenAlexKeyRejected(RuntimeError):
    """The configured OpenAlex key was rejected or not activated."""


class CountingSession(requests.Session):
    """Count shared-session requests and estimate OpenAlex request costs.

    OpenAlex metadata cost comes from each response's meta.cost_usd.
    Successful Content API file responses use the published $0.01/file rate.
    Requests adapter retries, independent clients and other applications may
    not be included; account-level /rate-limit deltas remain authoritative.
    No URLs, query strings, response bodies or credentials are retained.
    """
    def __init__(self):
        super().__init__()
        self.api_counts: Counter[str] = Counter()
        self.api_costs_usd: Counter[str] = Counter()
        self.openalex_content_files = 0

    def _record_response(self, category: str, method: str, response) -> None:
        if category == "OpenAlex" and response.status_code == 200:
            try:
                meta = response.json().get("meta") or {}
                cost = meta.get("cost_usd")
                if (isinstance(cost, (int, float)) and not isinstance(cost, bool)
                        and math.isfinite(float(cost)) and float(cost) >= 0):
                    self.api_costs_usd["OpenAlex metadata"] += float(cost)
            except (ValueError, TypeError, AttributeError):
                pass
        elif (category == "OpenAlex content" and method.upper() == "GET"
              and response.status_code in {200, 206}):
            self.openalex_content_files += 1
            self.api_costs_usd["OpenAlex content"] += 0.01

    def request(self, method, url, *args, **kwargs):
        host = (urlsplit(str(url)).hostname or "").lower()
        category = (
            "OpenAlex" if host == "api.openalex.org" else
            "OpenAlex content" if host == "content.openalex.org" else
            "Crossref" if host == "api.crossref.org" else
            "Europe PMC" if host == "www.ebi.ac.uk" else
            "PubMed/NCBI" if host.endswith(".ncbi.nlm.nih.gov") else
            "Other"
        )
        self.api_counts[category] += 1
        response = super().request(method, url, *args, **kwargs)
        self._record_response(category, method, response)
        if category != "OpenAlex":
            return response
        if response.status_code == 403:
            try:
                details = response.json()
            except ValueError:
                details = {}
            if isinstance(details, dict) and (
                    details.get("reason") == "key_not_activated"
                    or details.get("error") in {"key_not_activated", "invalid_api_key"}):
                raise OpenAlexKeyRejected("OpenAlex API Key 未激活或无效，请检查 GitHub Secret")
        if response.status_code != 429:
            return response
        try:
            details = response.json()
        except ValueError:
            details = {}
        reason = details.get("reason") if isinstance(details, dict) else None
        error = details.get("error") if isinstance(details, dict) else None
        if reason == "daily_budget" or error == "not_enough_credits":
            raise OpenAlexQuotaExhausted(
                "OpenAlex 当日免费预算已用尽；稍后在 UTC 00:00 重置后补检")
        # Retry once only when the server explicitly asks for a SHORT wait.
        # Never sleep for an hour, overnight or a new-account 5-minute pace.
        retry_after = getattr(response, "headers", {}).get("Retry-After")
        if reason in {"requests_per_second", "broad_boolean_query", "wide_or_filter",
                      "semantic_search"} and retry_after is not None:
            try:
                delay = float(retry_after)
            except (ValueError, TypeError):
                delay = -1
            if 0 <= delay <= 3:
                time.sleep(max(0.1, delay))
                self.api_counts[category] += 1
                next_response = super().request(method, url, *args, **kwargs)
                self._record_response(category, method, next_response)
                if next_response.status_code != 429:
                    return next_response
                try:
                    next_details = next_response.json()
                except ValueError:
                    next_details = {}
                if isinstance(next_details, dict) and (
                        next_details.get("reason") == "daily_budget" or
                        next_details.get("error") == "not_enough_credits"):
                    raise OpenAlexQuotaExhausted(
                        "OpenAlex 当日免费预算已用尽；稍后在 UTC 00:00 重置后补检")
        raise OpenAlexRetryLater(
            f"OpenAlex 被限流（{reason if reason in {'requests_per_second', 'first_dollar', 'broad_boolean_query', 'wide_or_filter', 'semantic_search'} else 'unknown'}）；下次计划检索会重试")


def session() -> requests.Session:
    s = CountingSession()
    retry = Retry(total=3, backoff_factor=0.8,
                  status_forcelist=[429, 500, 502, 503, 504],
                  allowed_methods=["GET"], respect_retry_after_header=True)
    s.mount("https://", HTTPAdapter(max_retries=retry))
    # OpenAlex 429 carries a reason: daily_budget MUST NOT be retried in
    # an hours-long Retry-After sleep. Leave 429 intact for CountingSession.
    oa_retry = Retry(total=2, backoff_factor=0.8,
                     status_forcelist=[500, 502, 503, 504],
                     allowed_methods=["GET"], respect_retry_after_header=False)
    s.mount("https://api.openalex.org/", HTTPAdapter(max_retries=oa_retry))
    # The Content API shares the daily budget; never sleep/retry a 429 until
    # midnight UTC when its paid allowance has been exhausted.
    s.mount("https://content.openalex.org/", HTTPAdapter(max_retries=oa_retry))
    mail = env("OPENALEX_EMAIL")
    s.headers["User-Agent"] = (
        f"PersonalResearchDigest/0.1 (mailto:{mail})"
        if mail else "PersonalResearchDigest/0.1")
    return s


def abstract_from_index(idx: dict | None) -> str:
    if not idx:
        return ""
    slots: dict[int, str] = {}
    for word, positions in idx.items():
        for pos in positions:
            slots[int(pos)] = word
    return " ".join(slots[i] for i in sorted(slots))


def normalize_doi(doi: str | None) -> str:
    if not doi:
        return ""
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.I).lower()


def key_for(raw: dict) -> str:
    doi = normalize_doi(raw.get("doi"))
    if doi:
        return f"doi:{doi}"
    return "openalex:" + raw.get("id", "").rsplit("/", 1)[-1]


def _openalex_content_url(url: str, identifier: str, fmt: str) -> str:
    # Keep only canonical, work-scoped metadata links without any credentials.
    from .openalex_oa import cached_url
    return cached_url(url, identifier, fmt)


def parse_work(raw: dict) -> dict:
    authors, affiliations = [], []
    author_ids = []
    for a in raw.get("authorships") or []:
        who = a.get("author") or {}
        if who.get("id"):
            author_ids.append(who["id"])
        name = who.get("display_name") or a.get("raw_author_name") or ""
        if name:
            by_author = [clean_text(x) for x in (a.get("raw_affiliation_strings") or [])
                         if str(x).strip()]
            if not by_author:
                by_author = [clean_text(x.get("display_name") or "") for x in
                             (a.get("institutions") or []) if isinstance(x, dict)]
            authors.append({"name": name, "orcid": who.get("orcid", ""),
                            "affiliations": by_author})
            for inst in by_author:
                if inst and inst not in affiliations:
                    affiliations.append(inst)
    primary = raw.get("primary_location") or {}
    src = primary.get("source") or {}
    biblio = raw.get("biblio") or {}
    abstract = abstract_from_index(raw.get("abstract_inverted_index"))
    return {
        "key": key_for(raw),
        "openalex_id": raw.get("id", ""),
        "doi": normalize_doi(raw.get("doi")),
        "is_oa": (raw.get("open_access") or {}).get("is_oa"),
        "oa_pdf_url": (
            str((raw.get("best_oa_location") or {}).get("pdf_url") or "")
            if (raw.get("best_oa_location") or {}).get("is_oa") is True else ""),
        "pmcid": str((raw.get("ids") or {}).get("pmcid") or ""),
        # Small bounded metadata only; downloaded full text is never stored.
        "has_content": {k: bool((raw.get("has_content") or {}).get(k))
                        for k in ("pdf", "grobid_xml")},
        "content_urls": {
            k: valid for k, v in (raw.get("content_urls") or {}).items()
            if k in {"pdf", "grobid_xml"} and isinstance(v, str)
            if (valid := _openalex_content_url(v, raw.get("id"), k))
        },
        "oa_pdf_urls": list(dict.fromkeys(
            str(x.get("pdf_url")) for x in (raw.get("locations") or [])[:25]
            if isinstance(x, dict) and x.get("is_oa") is True
            and x.get("pdf_url")))[:5],
        "title": clean_text(raw.get("title") or raw.get("display_name") or "(Untitled)"),
        "year": raw.get("publication_year"),
        "publication_date": raw.get("publication_date") or "",
        "authors": authors, "affiliations": affiliations,
        "openalex_author_ids": list(dict.fromkeys(author_ids)),
        "openalex_source_id": src.get("id") or "",
        "issns": src.get("issn") or [],
        "journal": clean_text(src.get("display_name") or ""),
        "openalex_type": raw.get("type") or "",
        "raw_type": raw.get("raw_type") or "",
        "source_type": src.get("type") or "",
        "issn": src.get("issn_l") or "",
        "volume": biblio.get("volume") or "",
        "issue": biblio.get("issue") or "",
        "pages": biblio.get("first_page") or "",
        "last_page": biblio.get("last_page") or "",
        "article_number": biblio.get("article_number") or "",
        "abstract": abstract,
        "abstract_source": "OpenAlex" if abstract else "",
        "is_retracted": bool(raw.get("is_retracted", False)),
        "landing_page": primary.get("landing_page_url") or raw.get("doi") or raw.get("id"),
    }



class IncompleteTopicScan(RuntimeError):
    """OpenAlex results exceed the safe retrieval cap; never silently truncate."""


def query_openalex(sub: dict, settings: dict, today: date | None = None, http=None) -> list[dict]:
    """Page all matches within a bounded budget or abort with a clear error."""
    today = today or date.today()
    http = http or session()
    start = today - timedelta(days=int(settings.get("lookback_days", 45)))
    filters = [f"from_publication_date:{start.isoformat()}",
               f"to_publication_date:{today.isoformat()}", "type:article"]
    queries: list[dict] = []
    mode = sub["mode"]
    base: dict[str, str] = {}
    if mode in {"query", "both"}:
        base["search.title_abstract_keywords"] = sub["query"]
    if mode == "query":
        queries.append(base)
    else:
        for j in sub.get("journals", []):
            issn = j.get("issn", "").strip()
            if not re.fullmatch(r"\d{4}-[\dXx]{4}", issn):
                raise ValueError(f"期刊 ISSN 不合法: {issn}")
            queries.append({**base, "_journal_filter": f"primary_location.source.issn:{issn}"})
    found: dict[str, dict] = {}
    page_cap = max(1, int(settings.get("max_scan_pages", 3)))
    limit = max(1, int(settings.get("max_papers_per_subscription", 40)))
    api_key = env("OPENALEX_API_KEY")
    for query in queries:
        received = 0
        for page in range(1, page_cap + 1):
            remaining = limit - received
            if remaining < 1:
                raise IncompleteTopicScan(
                    f"关键词检索至少 {received} 条，已达到安全上限 {limit}；"
                    "请提高 max_papers_per_subscription 或缩短 lookback_days。")
            size = min(100, remaining)
            filt = filters + ([query["_journal_filter"]]
                              if "_journal_filter" in query else [])
            params: dict[str, Any] = {
                "filter": ",".join(filt), "sort": "publication_date:desc",
                "per_page": size, "page": page,
                **{k: v for k, v in query.items() if k != "_journal_filter"},
            }
            if api_key:
                params["api_key"] = api_key
            resp = http.get(f"{BASE}/works", params=params, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
                raise ValueError("OpenAlex 关键词检索返回格式异常，拒绝不完整结果")
            batch = payload["results"]
            total = (payload.get("meta") or {}).get("count")
            if isinstance(total, int) and total > limit:
                raise IncompleteTopicScan(
                    f"OpenAlex 关键词检索命中 {total} 条，超过安全上限 {limit}；"
                    "请缩窄范围、缩短回溯或提高 max_papers_per_subscription。")
            received += len(batch)
            for raw in batch:
                if not isinstance(raw, dict):
                    continue
                paper = parse_work(raw)
                if not paper["is_retracted"]:
                    found[paper["key"]] = paper
            if isinstance(total, int) and received >= total:
                break
            if len(batch) < size:
                if isinstance(total, int) and received < total:
                    raise IncompleteTopicScan(
                        "OpenAlex 返回短页，但声称仍有更多条目，不能确认结果完整")
                break
            if page == page_cap or received >= limit:
                raise IncompleteTopicScan(
                    f"检索已读取 {received} 条但末页填满，无法确认全部结果；"
                    "请提高 max_scan_pages 或缩小检索范围。")
        if len(found) > limit:
            raise IncompleteTopicScan("多 ISSN 交集结果合计超过安全上限，拒绝静默截断")
    return sorted(found.values(),
                  key=lambda p: p.get("publication_date", ""), reverse=True)



def enrich_crossref(paper: dict, http=None) -> dict:
    """Crossref metadata is authoritative where available, but should never invent missing values."""
    doi = paper.get("doi", "")
    if not doi:
        return paper
    http = http or session()
    try:
        response = http.get(f"{CROSSREF}/works/{quote(doi, safe='')}", timeout=20)
        if response.status_code in (404, 410):
            return paper
        response.raise_for_status()
        msg = response.json().get("message", {})
        if not isinstance(msg, dict):
            return paper
        # The DOI endpoint should resolve the requested paper. Fail closed
        # if a malformed proxy or stale service returns a different DOI.
        if msg.get("DOI") and normalize_doi(msg["DOI"]) != normalize_doi(doi):
            LOG.warning("Crossref DOI 不匹配，忽略补全: %s", doi)
            return paper
    except (requests.RequestException, ValueError) as exc:
        LOG.warning("Crossref 暂不可用 %s: %s", doi, exc)
        return paper
    paper = paper.copy()
    if msg.get("type"):
        paper["crossref_type"] = str(msg["type"])
    if not paper.get("abstract") and msg.get("abstract"):
        abstract = clean_text(msg["abstract"])
        if len(abstract) >= 50:
            paper["abstract"] = abstract
            paper["abstract_source"] = "Crossref"
            LOG.info("Crossref 补全摘要: %s", doi)
    refs = msg.get("author") or []
    if refs:
        paper["csl_authors"] = [
            {"family": a.get("family", ""), "given": a.get("given", "")}
            if a.get("family") else {"literal": a.get("name", "")}
            for a in refs
        ]
        affiliations = list(paper.get("affiliations") or [])
        fallback_authors = []
        for author in refs:
            name = clean_text(" ".join(x for x in
                (author.get("given", ""), author.get("family", "")) if x)
                or author.get("name", ""))
            affs = []
            for entry in author.get("affiliation") or []:
                value = clean_text(entry.get("name") if isinstance(entry, dict) else entry)
                if value and value not in affs:
                    affs.append(value)
                if value and value not in affiliations:
                    affiliations.append(value)
            if name:
                fallback_authors.append({"name": name, "affiliations": affs})
        if not paper.get("authors") and fallback_authors:
            paper["authors"] = fallback_authors
        if affiliations:
            paper["affiliations"] = affiliations
    for our, key in [("title", "title"), ("journal", "container-title"), ("volume", "volume"),
                     ("issue", "issue"), ("pages", "page"), ("article_number", "article-number")]:
        val = msg.get(key)
        if isinstance(val, list):
            val = val[0] if val else ""
        if val:
            paper[our] = clean_text(val) if our in {"title", "journal"} else str(val)
    return paper



EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def enrich_europe_pmc(paper: dict, http=None) -> dict:
    """Fill a missing abstract only if Europe PMC reports the *exact* DOI.

    Uses the public bibliographic metadata endpoint, never downloads papers.
    No title-based fuzzy match or AI-generated abstract is accepted.
    """
    doi = normalize_doi(paper.get("doi"))
    if not doi or (paper.get("abstract") and paper.get("affiliations")):
        return paper
    http = http or session()
    try:
        response = http.get(EUROPE_PMC, params={
            "query": 'DOI:"' + doi.replace('"', '') + '"',
            "format": "json", "resultType": "core", "pageSize": 5,
        }, timeout=15)
        response.raise_for_status()
        result_list = response.json().get("resultList", {}).get("result", [])
    except (requests.RequestException, ValueError, TypeError, AttributeError) as exc:
        LOG.warning("Europe PMC 暂不可用 %s: %s", doi, type(exc).__name__)
        return paper
    if not isinstance(result_list, list):
        return paper
    for item in result_list:
        if not isinstance(item, dict) or normalize_doi(item.get("doi")) != doi:
            continue
        enriched = dict(paper)
        changed = False
        abstract = clean_text(item.get("abstractText") or "")
        if not enriched.get("abstract") and len(abstract) >= 50:
            enriched["abstract"] = abstract
            enriched["abstract_source"] = "Europe PMC"
            LOG.info("Europe PMC 精确 DOI 补全摘要: %s", doi)
            changed = True
        if not enriched.get("affiliations"):
            affiliations = []
            top = clean_text(item.get("affiliation") or "")
            if top:
                affiliations.append(top)
            authors = ((item.get("authorList") or {}).get("author") or [])
            for author in authors:
                value = clean_text(author.get("affiliation") or "")
                if value and value not in affiliations:
                    affiliations.append(value)
                nested = (author.get("authorAffiliationDetailsList") or {}).get("authorAffiliation") or []
                for entry in nested:
                    value = clean_text(entry.get("affiliation") or "")
                    if value and value not in affiliations:
                        affiliations.append(value)
            if affiliations:
                enriched["affiliations"] = affiliations
                changed = True
        return enriched if changed else paper
    return paper
