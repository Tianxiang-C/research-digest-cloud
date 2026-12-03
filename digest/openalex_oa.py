"""OpenAlex cross-publisher OA content helpers.

The Content API is distinct from publishers' locations[].pdf_url: these
helpers only accept canonical, work-ID-scoped OpenAlex content URLs.
Untrusted publisher URLs are validated separately before any request.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import xml.etree.ElementTree as ET
import zlib
from urllib.parse import urlsplit

MAX_TEI_BYTES = 3_000_000
MIN_TEI_BODY_CHARS = 500
BLOCKED_HOST_LABELS = {"localhost", "local", "internal", "intranet", "onion", "test", "invalid"}
BLOCKED_AUTH_HOSTS = {"idp", "login", "signin", "auth", "sso", "account", "accounts"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def work_id(value: str) -> str:
    candidate = str(value or "").strip().rstrip("/").rsplit("/", 1)[-1]
    return candidate if re.fullmatch(r"W[0-9]{1,18}", candidate) else ""


def cached_url(value: str, work: str, fmt: str) -> str:
    """Validate the URL provided by metadata without trusting arbitrary hosts."""
    wid = work_id(work)
    ext = {"pdf": "pdf", "grobid_xml": "grobid-xml"}.get(fmt)
    if not wid or not ext:
        return ""
    canonical = f"https://content.openalex.org/works/{wid}.{ext}"
    try:
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or parsed.hostname != "content.openalex.org"
                or parsed.port not in (None, 443) or parsed.username
                or parsed.password or parsed.query or parsed.fragment
                or parsed.path != f"/works/{wid}.{ext}"):
            return ""
    except (ValueError, TypeError):
        return ""
    return canonical


def public_pdf_url(url: str, *, dns_check: bool = True) -> bool:
    """Allow HTTPS public publisher OA locations; fail closed on private DNS.

    Rechecks each redirect. This preflight is not DNS pinning: callers should
    not use it for privileged intra-network services or unrestricted crawling.
    """
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        if (parsed.scheme != "https" or not host or parsed.port not in (None, 443)
                or parsed.username or parsed.password or parsed.fragment
                or len(url) > 2048 or host.endswith(".")
                or ".." in host or "_" in host):
            return False
        parts = host.split(".")
        if (len(parts) < 2 or any(label in BLOCKED_HOST_LABELS for label in parts)
                or any(label in BLOCKED_AUTH_HOSTS for label in parts[:1])
                or not all(re.fullmatch(r"[a-z0-9-]{1,63}", label) and
                           not label.startswith("-") and not label.endswith("-")
                           for label in parts)):
            return False
        try:
            ipaddress.ip_address(host)
            return False
        except ValueError:
            pass
        if not dns_check:
            return True
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        return bool(addresses) and all(
            ipaddress.ip_address(item[4][0]).is_global for item in addresses)
    except (ValueError, TypeError, OSError, UnicodeError):
        return False


def _bounded_gzip(data: bytes) -> bytes:
    if not data.startswith(b"\x1f\x8b"):
        return data if len(data) <= MAX_TEI_BYTES else b""
    try:
        unzip = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
        decoded = unzip.decompress(data, MAX_TEI_BYTES + 1)
        if len(decoded) > MAX_TEI_BYTES or not unzip.eof:
            return b""
        return decoded
    except (zlib.error, ValueError):
        return b""


def parse_tei(raw: bytes, doi: str, max_chars: int) -> dict | None:
    """Extract sectioned body text from current and old GROBID TEI layouts.

    Fail closed on metadata DOI mismatch, excessive XML and entity expansion.
    Header-only, bibliographic or abstract-only XML is not accepted.
    """
    if not raw or len(raw) > MAX_TEI_BYTES:
        return None
    raw = _bounded_gzip(raw)
    if not raw or b"<!ENTITY" in raw.upper():
        return None
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, ValueError):
        return None
    tei = root if _local(root.tag) == "tei" else next(
        (x for x in root.iter() if _local(x.tag) == "tei"), None)
    if tei is None:
        return None
    from .source import normalize_doi
    expected = normalize_doi(doi)
    headers = [x for x in tei if _local(x.tag) == "teiheader"]
    known_dois = {
        normalize_doi("".join(x.itertext()).strip())
        for header in headers for x in header.iter()
        if _local(x.tag) == "idno" and
        x.attrib.get("type", "").lower() == "doi"
    }
    known_dois.discard("")
    if expected and known_dois and expected not in known_dois:
        return None
    text = next((x for x in tei if _local(x.tag) == "text"), None)
    if text is None:
        return None
    body = next((x for x in text if _local(x.tag) == "body"), None) or text
    parts: list[tuple[str, str]] = []

    def visit(node: ET.Element, current: str) -> None:
        tag = _local(node.tag)
        if tag in {"listbibl", "biblstruct", "back", "figure", "table",
                   "note", "formula", "ref-list", "bibliography"}:
            return
        if tag == "div" and node.attrib.get("type", "").lower() in {
                "references", "bibliography", "acknowledgements"}:
            return
        if tag in {"head", "title"}:
            return
        if tag in {"p", "ab"}:
            value = " ".join("".join(node.itertext()).split())
            if value:
                parts.append((current, value))
            return
        if tag == "div":
            heading = next((x for x in node if _local(x.tag) == "head"), None)
            if heading is not None:
                value = " ".join("".join(heading.itertext()).split())
                current = value[:110] or current
        for child in node:
            visit(child, current)
    visit(body, "正文")
    if len("".join(x for _, x in parts)) < MIN_TEI_BODY_CHARS:
        return None
    from .fulltext import _select_text
    selected, complete = _select_text(parts, max_chars)
    return {"text": selected, "complete": complete, "provider": "OpenAlex TEI XML"}
