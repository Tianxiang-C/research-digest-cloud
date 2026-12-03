from __future__ import annotations

from functools import lru_cache
import html
from html.parser import HTMLParser

from .metadata import clean_text



@lru_cache(maxsize=1)
def style():
    from citeproc import CitationStylesStyle
    from citeproc_styles import get_style_filepath
    return CitationStylesStyle(get_style_filepath("apa"), validate=False)


def _name_as_csl(author: dict) -> dict:
    # Crossref supplies structured names. OpenAlex only provides display names,
    # which may not be safely split; retain as literal rather than invent surnames.
    if author.get("family"):
        return {"family": author["family"], "given": author.get("given", "")}
    # Crossref sometimes sends organization names as literal creators.
    return {"literal": author.get("literal") or author.get("name") or "Unknown author"}


def _format_apa(paper: dict, output: str) -> str:
    """Render CSL-based APA style; quality depends on metadata."""
    from citeproc import Citation, CitationItem, CitationStylesBibliography, formatter
    from citeproc.source.json import CiteProcJSON
    doi = paper.get("doi") or ""
    year = paper.get("year")
    ref: dict = {
        "id": "ref", "type": "article-journal", "title": clean_text(paper.get("title")) or "Untitled",
        "author": [_name_as_csl(a) for a in (paper.get("csl_authors") or paper.get("authors") or [])],
    }
    if year:
        ref["issued"] = {"date-parts": [[int(year)]]}
    if paper.get("journal"):
        ref["container-title"] = clean_text(paper["journal"])
    if paper.get("volume"):
        ref["volume"] = str(paper["volume"])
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
