"""Supplemental DOI-exact PubMed bibliographic metadata via official NCBI E-utilities."""
from __future__ import annotations

import logging
import re
import time
from datetime import date
from xml.etree import ElementTree as ET

import requests

from .metadata import clean_text
from .source import normalize_doi, session

LOG = logging.getLogger(__name__)
BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def _date(node) -> str:
    if node is None:
        return ""
    parts = [(node.findtext(tag) or "").strip() for tag in ("Year", "Month", "Day")]
    if not all(part.isdigit() for part in parts):
        return ""
    try:
        return date(*(int(part) for part in parts)).isoformat()
    except ValueError:
        return ""


def _first_online(article) -> str:
    for node in article.findall("./MedlineCitation/Article/ArticleDate"):
        if node.get("DateType", "").lower() == "electronic":
            value = _date(node)
            if value:
                return value
    for status in ("aheadofprint", "epublish"):
        for node in article.findall("./PubmedData/History/PubMedPubDate"):
            if node.get("PubStatus", "").lower() == status:
                value = _date(node)
                if value:
                    return value
    return ""


def _text(node) -> str:
    return clean_text("".join(node.itertext())) if node is not None else ""


def parse_pubmed_xml(xml: bytes | str) -> dict[str, dict]:
    """Only DOI in the PubMed ArticleIdList may identify a matching record."""
    root = ET.fromstring(xml)
    papers = {}
    for article in root.findall(".//PubmedArticle"):
        doi = ""
        for identity in article.findall("./PubmedData/ArticleIdList/ArticleId"):
            if (identity.get("IdType") or "").lower() == "doi":
                doi = normalize_doi(_text(identity))
                break
        if not re.fullmatch(r"10\.\d{4,9}/\S+", doi, re.I):
            continue
        authors, affiliations = [], []
        for author in article.findall("./MedlineCitation/Article/AuthorList/Author"):
            name = " ".join(x for x in (
                _text(author.find("ForeName")), _text(author.find("LastName"))) if x)
            name = name or _text(author.find("CollectiveName"))
            if not name:
                continue
            affs = []
            for affiliation in author.findall("./AffiliationInfo/Affiliation"):
                institution = _text(affiliation)
                if institution and institution not in affs:
                    affs.append(institution)
                if institution and institution not in affiliations:
                    affiliations.append(institution)
            authors.append({"name": name, "orcid": "", "affiliations": affs})
        abstract_parts = []
        for segment in article.findall("./MedlineCitation/Article/Abstract/AbstractText"):
            value = _text(segment)
            if value:
                label = clean_text(segment.get("Label", ""))
                abstract_parts.append((label + ": " if label else "") + value)
        abstract = " ".join(abstract_parts)[:8000]
        pmid = _text(article.find("./MedlineCitation/PMID"))
        papers[doi] = {
            "doi": doi,
            "first_online_date": _first_online(article),
            "authors": authors,
            "affiliations": affiliations,
            "abstract": abstract,
            "abstract_source": "PubMed" if abstract else "",
            "pmid": pmid if pmid.isdigit() else "",
            "pubmed_url": "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/" if pmid.isdigit() else "",
        }
    return papers


def fetch_pubmed_metadata(dois: list[str], http=None, pause=time.sleep) -> dict[str, dict]:
    """ESearch DOI batches + EFetch XML; up to 24 candidates, keyless rate safe."""
    http = http or session()
    wanted = list(dict.fromkeys(normalize_doi(value) for value in dois
                                if re.fullmatch(r"10\.\d{4,9}/\S+", normalize_doi(value), re.I)))[:24]
    found: dict[str, dict] = {}
    for i in range(0, len(wanted), 12):
        batch = wanted[i:i + 12]
        try:
            search = http.get(BASE + "/esearch.fcgi", params={
                "db": "pubmed", "term": " OR ".join('"' + d.replace('"', '') + '"[DOI]' for d in batch),
                "retmode": "json", "retmax": 50, "tool": "PersonalResearchDigest",
            }, timeout=20)
            search.raise_for_status()
            ids = (search.json().get("esearchresult") or {}).get("idlist") or []
            pmids = [str(x) for x in ids if str(x).isdigit()][:50]
            if not pmids:
                continue
            pause(0.36)
            response = http.get(BASE + "/efetch.fcgi", params={
                "db": "pubmed", "id": ",".join(pmids), "retmode": "xml",
                "tool": "PersonalResearchDigest",
            }, timeout=25)
            response.raise_for_status()
            body = response.content if hasattr(response, "content") else response.text
            for doi, paper in parse_pubmed_xml(body).items():
                if doi in batch:
                    found[doi] = paper
        except (requests.RequestException, ValueError, TypeError, AttributeError, ET.ParseError) as error:
            LOG.warning("PubMed DOI 核验失败（%d 条）：%s", len(batch), type(error).__name__)
        finally:
            if i + 12 < len(wanted):
                pause(0.36)
    return found


def apply_pubmed(paper: dict, record: dict, *, verified_date: bool = False) -> dict:
    """Merge DOI-exact PubMed metadata without overwriting CSL author names."""
    if normalize_doi(paper.get("doi")) != normalize_doi(record.get("doi")):
        return paper
    out = dict(paper)
    if verified_date and record.get("first_online_date"):
        out["publication_date"] = record["first_online_date"]
        out["year"] = int(record["first_online_date"][:4])
        out["first_online_date"] = record["first_online_date"]
        out["recency_status"] = "recent_publication"
    if record.get("affiliations"):
        out["affiliations"] = record["affiliations"]
    if record.get("authors") and (not out.get("authors") or record.get("affiliations")):
        out["authors"] = record["authors"]
    if record.get("abstract") and not out.get("abstract"):
        out["abstract"] = record["abstract"]
        out["abstract_source"] = "PubMed"
    for key in ("pmid", "pubmed_url"):
        if record.get(key):
            out[key] = record[key]
    sources = list(out.get("metadata_sources") or [])
    if "PubMed" not in sources:
        sources.append("PubMed")
    out["metadata_sources"] = sources
    return out
