"""Normalize bibliographic metadata from Crossref/OpenAlex into safe plain text.

Crossref titles may contain editorial markup, e.g. <scp>BMI</scp>,
<sup>2</sup>, and &gt;. Strip markup before passing it to citeproc, markdown
or HTML (HTML output is separately escaped by the renderer).
"""
from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser

_SUPERSCRIPT = str.maketrans("0123456789+-=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ")
_SUBSCRIPT = str.maketrans("0123456789+-=()", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎")


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.script_level = 0
        self.sup_level = 0
        self.sub_level = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.script_level += 1
        elif tag == "sup":
            self.sup_level += 1
        elif tag == "sub":
            self.sub_level += 1
        elif tag in {"br", "p", "div", "jats:p", "jats:sec", "jats:title", "jats:break", "jats:abstract"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.script_level = max(0, self.script_level - 1)
        elif tag == "sup":
            self.sup_level = max(0, self.sup_level - 1)
        elif tag == "sub":
            self.sub_level = max(0, self.sub_level - 1)
        elif tag in {"p", "div", "jats:p", "jats:sec", "jats:title", "jats:abstract"}:
            self.parts.append(" ")

    def handle_data(self, data):
        if self.script_level:
            return
        if self.sup_level:
            data = data.translate(_SUPERSCRIPT)
        elif self.sub_level:
            data = data.translate(_SUBSCRIPT)
        self.parts.append(data)


def clean_text(value: object) -> str:
    """Discard publication-platform markup, preserving superscript digits."""
    if value is None:
        return ""
    p = _PlainText()
    p.feed(str(value))
    p.close()
    raw = unicodedata.normalize("NFC", "".join(p.parts))
    raw = raw.replace("\u200b", "").replace("\ufeff", "")
    raw = re.sub(r"\s+", " ", raw).strip()
    # Crossref title strings may contain whitespace before a superscript
    # (<sup>2</sup>), yielding "kg/m ²" in plain-text references.
    return re.sub(r"(?<=[A-Za-z])\s+(?=[⁰¹²³⁴⁵⁶⁷⁸⁹])", "", raw)


def clean_paper(paper: dict) -> dict:
    """Return a copy; never alter canonical stored source data on read."""
    out = dict(paper)
    for field in ("title", "journal"):
        if field in out:
            out[field] = clean_text(out[field])
    return out
