"""Bounded exact-DOI metadata recovery for the dual daily brief."""

import hashlib
import json
import time
from urllib.parse import quote

import requests

from . import checkpoint, source
from .brief_editor import doi_key
from .metadata import clean_text
from .publication import eligible_for_details
from .pubmed import fetch_pubmed_metadata

PROVIDERS = ("Crossref", "Europe PMC", "PubMed")


def usable(value):
    if isinstance(value, str):
        text = clean_text(value)
        if 50 <= len(text) <= 16000:
            return text
    return ""


def lookup(http, doi, provider):
    if provider == "Crossref":
        response = http.get(
            source.CROSSREF + "/works/" + quote(doi, safe=""),
            timeout=4,
            allow_redirects=False,
        )
        if response.status_code != 200:
            return "", "absent" if response.status_code in (404, 410) else "service"
        msg = response.json()["message"]
        if doi_key({"doi": msg.get("DOI")}) != doi:
            return "", "identity"
        return usable(msg.get("abstract")), "empty"
    response = http.get(
        source.EUROPE_PMC,
        params={
            "query": 'DOI:"' + doi.replace('"', "") + '"',
            "format": "json",
            "resultType": "core",
            "pageSize": 5,
        },
        timeout=4,
        allow_redirects=False,
    )
    if response.status_code != 200:
        return "", "service"
    rows = response.json()["resultList"]["result"]
    for row in rows:
        if doi_key(row) == doi:
            text = usable(row.get("abstractText"))
            if text:
                return text, "found"
    return "", "no_usable_match"


def recover(papers, settings, stats):
    opts = settings.get("abstract_enrichment") or {}
    if opts.get("enabled") is not True:
        return
    limit = max(0, min(20, int(opts.get("max_lookups_per_report", 6))))
    cache = (settings.get("ai") or {}).get("cache_enabled") is True
    pending = {}
    deadline = time.monotonic() + 45

    def note(code):
        counts = stats.setdefault("abstract_checks", {})
        counts[code] = counts.get(code, 0) + 1

    def apply(k, doi, provider, text):
        papers[k] = dict(papers[k], abstract=text, abstract_source=provider)
        note(provider)
        if cache:
            try:
                checkpoint.write_batch(
                    key(doi), dict(doi=doi, provider=provider, text=text)
                )
            except OSError:
                note("cache_error")

    def key(doi):
        return hashlib.sha256(("abstract-v1:" + doi).encode()).hexdigest()

    for k, p in papers.items():
        doi = doi_key(p)
        if (
            not doi
            or p.get("record_type")
            or (p.get("abstract") or "").strip()
            or not eligible_for_details(p, settings)
        ):
            continue
        if cache:
            hit = checkpoint.read_batch(key(doi), json.loads)
            if (
                isinstance(hit, dict)
                and hit.get("doi") == doi
                and hit.get("provider") in PROVIDERS
                and usable(hit.get("text"))
            ):
                papers[k] = dict(
                    p, abstract=usable(hit["text"]), abstract_source=hit["provider"]
                )
                note("cached")
                continue
        if len(pending) < limit:
            pending[doi] = k
        else:
            note("limit")
    if not pending:
        return
    errors = (
        requests.RequestException,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OSError,
    )

    class BoundedSession(requests.Session):
        def get(self, url, **kwargs):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            kwargs.update(
                timeout=min(remaining, kwargs.get("timeout", 4), 6),
                allow_redirects=False,
            )
            return super().get(url, **kwargs)

    with BoundedSession() as http:
        for provider in PROVIDERS[:2]:
            for doi, k in list(pending.items()):
                if time.monotonic() >= deadline:
                    note("deadline")
                    return
                try:
                    text, why = lookup(http, doi, provider)
                except errors:
                    text, why = "", "error"
                if text:
                    apply(k, doi, provider, text)
                    del pending[doi]
                else:
                    note(provider + "_" + why)
        if pending and time.monotonic() < deadline:
            try:
                rows = fetch_pubmed_metadata(list(pending), http=http)
            except errors:
                rows = {}
            for doi, k in pending.items():
                row = rows.get(doi, {})
                text = usable(row.get("abstract"))
                if text and doi_key(row) == doi and len(row["abstract"]) < 8000:
                    apply(k, doi, "PubMed", text)
                else:
                    note("PubMed_unresolved")
