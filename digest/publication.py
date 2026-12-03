"""Distinguish journal papers from preprints and deposited research material.

OpenAlex "type:article" is not a guarantee of peer review. Prefer the upstream
type and the host/source; use conservative DOI/source heuristics to classify
historical state records missing those fields.
"""
from __future__ import annotations

from .metadata import clean_text

OSF_DOI = "10.17605/osf.io/"
RESEARCHGATE_DOI = "10.13140/rg."
REPOSITORY_NAMES = ("open science framework", "researchgate", "research gate",
                    "figshare", "zenodo", "mendeley data")
PREPRINT_NAMES = ("arxiv", "biorxiv", "medrxiv", "psyarxiv", "research square", "ssrn")


def publication_kind(paper: dict) -> str:
    """One of journal_article, preprint, research_record, other."""
    if paper.get("record_type") in {"citation_growth", "citing_work"}:
        return paper["record_type"]
    doi = str(paper.get("doi") or "").lower()
    source = clean_text(paper.get("journal") or "").casefold()
    source_type = str(paper.get("source_type") or "").lower()
    kind = str(paper.get("openalex_type") or paper.get("work_type") or "").lower()
    raw_type = str(paper.get("raw_type") or paper.get("crossref_type") or "").lower()
    crossref_type = str(paper.get("crossref_type") or "").lower()

    if doi.startswith((OSF_DOI, RESEARCHGATE_DOI)) or any(n in source for n in REPOSITORY_NAMES):
        return "research_record"
    if kind in {"dataset", "study-registration", "paratext"}:
        return "research_record"
    if any(n in raw_type for n in ("dataset", "study-registration")):
        return "research_record"
    if (kind == "preprint" or raw_type == "posted-content"
            or doi.startswith("10.48550/arxiv.")
            or any(n in source for n in PREPRINT_NAMES)):
        return "preprint"
    if crossref_type == "journal-article":
        return "journal_article"
    if crossref_type and crossref_type != "journal-article":
        return "other"
    if kind in {"editorial", "letter", "book", "book-chapter", "other"}:
        return "other"
    if source_type == "repository":
        return "research_record"
    if source_type == "journal":
        return "journal_article"
    # Older cached state has neither raw_type nor source_type. Accept an
    # identifiable journal as provisional, never OSF/ResearchGate.
    if source and kind in {"", "article"} and not crossref_type:
        return "journal_article"
    return "other"


LABELS = {
    "journal_article": "期刊论文",
    "preprint": "预印本（同行评审状态未核实）",
    "research_record": "研究资料或仓库记录（非正式论文）",
    "other": "其他学术记录（类型待核实）",
    "citation_growth": "学者作品被引次数变化（非施引论文）",
    "citing_work": "新增发现的施引论文（不代表本周发表）",
}


def publication_label(paper: dict) -> str:
    return LABELS[publication_kind(paper)]


def eligible_for_details(paper: dict, settings: dict) -> bool:
    if paper.get("record_type") == "citing_work" and (settings.get("dual_delivery") or {}).get("review_style") is True:
        from .review_digest import as_article
        paper = as_article(paper)
    kind = publication_kind(paper)
    if kind == "journal_article":
        return True
    if kind == "preprint":
        return bool(settings.get("allow_preprints_for_details", False))
    return False
