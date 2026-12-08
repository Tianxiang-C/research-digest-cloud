from __future__ import annotations

from functools import lru_cache
import html
from html.parser import HTMLParser
import re

from .metadata import clean_text



@lru_cache(maxsize=1)
def style():
    from citeproc import CitationStylesStyle
    from citeproc_styles import get_style_filepath
    return CitationStylesStyle(get_style_filepath("apa"), validate=False)


def _name_as_csl(author: dict) -> dict:
    # Crossref supplies structured names. OpenAlex only provides display names,
    # which may not be safely split; retain as literal rather than invent surnames.
    if author.get("family") and author.get("given"):
        return {"family": author["family"], "given": author.get("given", "")}
    if author.get("family"):
        # A family-only multiword name may be a corporate author; preserve it
        # literally rather than rendering a malformed trailing comma.
        return {"literal": author["family"]}
    # Crossref sometimes sends organization names as literal creators.
    return {"literal": author.get("literal") or author.get("name") or "Unknown author"}


def _format_apa(paper: dict, output: str) -> str:
    """Render CSL-based APA style; quality depends on metadata."""
    from citeproc import Citation, CitationItem, CitationStylesBibliography, formatter
    from citeproc.source.json import CiteProcJSON
    doi = paper.get("doi") or ""
    year = paper.get("year")
    editorial_mode = paper.get("_editorial_mode") is True
    raw_type = " ".join(str(paper.get(k) or "") for k in
                        ("openalex_type", "raw_type", "crossref_type")).casefold()
    is_thesis = editorial_mode and ("dissertation" in raw_type or "thesis" in raw_type)
    ref: dict = {
        "id": "ref", "type": "thesis" if is_thesis else "article-journal",
        "title": clean_text(paper.get("title")) or "Untitled",
        "author": [_name_as_csl(a) for a in (paper.get("csl_authors") or paper.get("authors") or [])],
    }
    if is_thesis:
        ref["genre"] = "Thesis"
        source_name = clean_text(paper.get("journal") or "")
        institution = clean_text(paper.get("institution") or source_name.split(" - ", 1)[0])
        if institution:
            ref["publisher"] = institution
    if year:
        ref["issued"] = {"date-parts": [[int(year)]]}
    if paper.get("journal") and not is_thesis:
        ref["container-title"] = clean_text(paper["journal"])
    if paper.get("volume"):
        volume = str(paper["volume"]).strip()
        if editorial_mode:
            volume = re.sub(r"^(?:vol(?:ume)?\.?\s*)", "", volume, flags=re.I)
        ref["volume"] = volume
    if paper.get("issue"):
        ref["issue"] = str(paper["issue"])
    pages = str(paper.get("pages") or "").strip()
    last = str(paper.get("last_page") or "").strip()
    if pages and last and "-" not in pages and "–" not in pages and last != pages:
        pages = f"{pages}-{last}"
    # Publishers sometimes encode a single article ID as both first and
    # last page. Do not print the duplicate range "8902–8902".
    if pages:
        import re
        m = re.fullmatch(r"(.+?)[-–]\1", pages)
        if m:
            pages = m.group(1)
    article_number = str(paper.get("article_number") or "").strip()
    if article_number and (not pages or pages == article_number):
        ref["number"] = article_number
    elif pages:
        ref["page"] = pages
    if doi:
        ref["DOI"] = doi
    elif paper.get("landing_page"):
        ref["URL"] = paper["landing_page"]
    # A missing author is not fabricated. CSL will lead with the title.
    if not ref["author"]:
        del ref["author"]
    source = CiteProcJSON([ref])
    bibliography = CitationStylesBibliography(style(), source, formatter.html if output == "html" else formatter.plain)
    bibliography.register(Citation([CitationItem("ref")]))
    text = "".join(bibliography.bibliography()[0]).strip()
    return " ".join(text.split())


def apa7(paper: dict) -> str:
    """Plain-text APA reference for copying (plain text has no typographic italics)."""
    return _format_apa(paper, "plain")


class _SafeCitationHTML(HTMLParser):
    """Allow typographic markup while escaping all metadata and dropping unsafe tags."""
    TAGS = {"i", "em", "b", "strong", "sup", "sub"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.TAGS:
            self.parts.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag in self.TAGS:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        self.parts.append(html.escape(data))


def apa7_html(paper: dict) -> str:
    """Safe, limited HTML with APA journal/volume italics preserved."""
    raw = _format_apa(paper, "html")
    parser = _SafeCitationHTML()
    parser.feed(raw)
    parser.close()
    return "".join(parser.parts)


def enrich_review_authors(items: list[dict], *, http=None, max_lookups: int = 25,
                          seconds: float = 40) -> dict:
    """Exact DOI, author-only Crossref lookup. No name guessing or state writes.

    Bounded by both count and elapsed time; output stays in the private report.
    """
    import time
    from urllib.parse import quote
    import requests
    from .source import normalize_doi

    def structured(p):
        authors = p.get("csl_authors") or []
        return bool(authors) and all(isinstance(a, dict) and
                                    (a.get("family") or a.get("literal")) for a in authors)

    deadline = time.monotonic() + max(0, min(60, seconds))
    budget = max(0, min(30, max_lookups))
    client = http or requests
    cache = {}
    for item in items:
        p = item["paper"]
        if structured(p):
            continue
        doi = normalize_doi(p.get("doi") or "")
        if not doi:
            continue
        if doi not in cache:
            left = deadline - time.monotonic()
            if budget <= 0 or left <= 0:
                continue
            budget -= 1
            cache[doi] = None
            try:
                response = client.get("https://api.crossref.org/works/" + quote(doi, safe=""),
                                      timeout=min(5, left), allow_redirects=False)
                if response.status_code != 200:
                    continue
                msg = response.json().get("message", {})
                if normalize_doi(msg.get("DOI") or "") != doi:
                    continue
                authors = msg.get("author") or []
                if not isinstance(authors, list) or not authors:
                    continue
                names = []
                for a in authors:
                    family = clean_text(a.get("family"))
                    literal = clean_text(a.get("name"))
                    if family:
                        names.append({"family": family, "given": clean_text(a.get("given"))})
                    elif literal:
                        names.append({"literal": literal})
                    else:
                        names = []
                        break
                if names:
                    cache[doi] = names
            except (requests.RequestException, ValueError, TypeError, AttributeError):
                continue
        if cache.get(doi):
            item["paper"] = {**p, "csl_authors": cache[doi]}
            item["paper"].pop("apa7", None)
            item["paper"].pop("apa7_html", None)
    return {"structured": sum(structured(x["paper"]) for x in items), "total": len(items)}
