"""Conservative, bounded retrieval of open-access research full text.

Prefer OpenAlex cached TEI XML/PDF (if a free API key is available), then
Europe PMC JATS, then verified OA publisher/repository PDFs. Strict
per-run content limits, bounded bytes and validation protect free API usage.
No paywall bypass. The extracted text exists only in AI request memory:
never place source full text in stored papers, email, reports or cache files.
"""
from __future__ import annotations

from io import BytesIO
import logging
import time
import re
from urllib.parse import quote, urlsplit, urljoin
import xml.etree.ElementTree as ET

import requests

from .source import normalize_doi
from .settings import env

LOG = logging.getLogger("research-digest")
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
OPENALEX = "https://api.openalex.org/works"
SPRINGER_OA_API = "https://api.springernature.com/openaccess/jats"
# Only these known public servers may receive an OA PDF request. Do not
# permit redirects to unlisted hosts, custom ports, private IPs or userinfo.
PDF_HOSTS = {
    "pmc.ncbi.nlm.nih.gov", "www.ebi.ac.uk", "europepmc.org",
    "www.frontiersin.org", "www.mdpi.com", "mdpi.com",
    "journals.plos.org", "www.plos.org", "link.springer.com",
    "static-content.springer.com", "www.nature.com",
    "www.sciencedirect.com", "pdf.sciencedirectassets.com",
    "www.cell.com", "onlinelibrary.wiley.com", "www.tandfonline.com",
    "journals.sagepub.com", "www.biomedcentral.com",
    "bmcpsychology.biomedcentral.com", "www.psychopen.eu",
    "osf.io", "psyarxiv.com", "arxiv.org", "export.arxiv.org",
    "www.ncbi.nlm.nih.gov", "assets-eu.researchsquare.com",
    # Official Springer Nature asset domains used by publisher PDF redirects.
    "media.springernature.com", "link.springernature.com",
    # Verified journal publisher hosts, exact domains only (not wildcards).
    "jpmsonline.com", "www.jpmsonline.com",
    "revistatopicos.com.br", "www.revistatopicos.com.br",
    "adolescenciaesaude.com", "www.adolescenciaesaude.com",
}
MAX_XML_BYTES = 3_000_000
MAX_PDF_BYTES = 5_000_000
MAX_HTML_BYTES = 2_000_000
MIN_BODY_CHARS = 500

DEFAULTS = {
    "enabled": False, "daily_max_chars": 8000, "weekly_max_chars": 14000,
    "daily_max_papers": 30, "weekly_max_papers": 8,
    "daily_fetch_seconds": 150, "weekly_fetch_seconds": 120,
    "openalex_max_content_files": 12,
    # Repeated AI previews must not spend the paid Content API by default.
    "preview_openalex_max_content_files": 0,
    # Keep this much of the daily allowance available for discovery/search.
    "openalex_content_reserve_usd": 0.20,
    "max_oa_pdf_locations": 3,
    "allow_dynamic_oa_hosts": True,
}
OPENALEX_CONTENT_FILE_COST_USD = 0.01

def options(cfg: dict) -> dict:
    return {**DEFAULTS, **(cfg.get("settings", {}).get("fulltext") or {})}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _plain(value: str) -> str:
    return " ".join(str(value).split())


def _jats_sections(body: ET.Element) -> list[tuple[str, str]]:
    """Keep section context and paragraphs; exclude bibliography and captions."""
    items = []
    def visit(node: ET.Element, heading: str = "正文"):
        label = _local(node.tag)
        if label in {"ref-list", "back", "fig", "table-wrap", "supplementary-material",
                     "ack", "permissions", "fn-group", "floats-group"}:
            return
        if label == "sec":
            title = next((child for child in node if _local(child.tag) == "title"), None)
            if title is not None:
                heading = _plain("".join(title.itertext()))[:110] or heading
        if label == "p":
            text = _plain("".join(node.itertext()))
            if text:
                items.append((heading, text))
            return
        for child in node:
            if _local(child.tag) != "title":
                visit(child, heading)
    visit(body)
    return items


def _select_text(parts: list[tuple[str, str]], max_chars: int) -> tuple[str, bool]:
    """Provide all text for short papers, balanced core sections for long ones."""
    if not parts:
        return "", False
    full = "\n".join(f"[{name}] {text}" for name, text in parts)
    if len(full) <= max_chars:
        return full, True
    # PDFs often lack reliable heading structure after text extraction.
    # Seek major sections and distribute the budget rather than silently
    # reading only the first and last pages.
    if len(parts) == 1 and parts[0][0] == "PDF 提取正文":
        text = parts[0][1]
        samples = [("[研究背景]", text[:int(max_chars * .18)])]
        for label, pattern, share, start_fallback in (
                ("[研究方法]", r"\bmethods?|methodology\b", .23, .22),
                ("[研究结果]", r"\bresults?|findings\b", .36, .52),
                ("[讨论与局限]", r"\bdiscussion|conclusions?|limitations?\b", .23, .78)):
            match = re.search(pattern, text, re.I)
            start = match.start() if match else int(len(text) * start_fallback)
            samples.append((label, text[start:start + int(max_chars * share)]))
        return "\n".join(label + "\n" + snippet for label, snippet in samples)[:max_chars], False
    buckets = {k: [] for k in ("methods", "results", "discussion", "other")}
    for name, text in parts:
        normalized = name.lower()
        group = ("results" if re.search(r"result|finding|outcome|结果|发现", normalized) else
                 "methods" if re.search(r"method|material|participant|design|方法|样本", normalized) else
                 "discussion" if re.search(r"discuss|conclu|limitation|讨论|结论", normalized) else
                 "other")
        buckets[group].append(f"[{name}] {text}")
    budgets = {"methods": .27, "results": .35, "discussion": .26, "other": .12}
    extracted = []
    # One joined excerpt per section group; paragraph boundaries preserved.
    for group in ("other", "methods", "results", "discussion"):
        budget = int(max_chars * budgets[group])
        text = "\n".join(buckets[group])
        if text:
            extracted.append(text[:budget].rstrip() + ("…" if len(text) > budget else ""))
    selected = "\n\n".join(extracted)[:max_chars]
    return selected, False


def parse_jats(raw: bytes, doi: str, max_chars: int) -> dict | None:
    if len(raw) > MAX_XML_BYTES or b"<!ENTITY" in raw.upper():
        return None
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, ValueError):
        return None
    if _local(root.tag) != "article":
        return None
    ids = [_plain("".join(node.itertext())) for node in root.iter()
           if _local(node.tag) == "article-id" and
           str(node.attrib.get("pub-id-type", "")).lower() == "doi"]
    # A differing publisher DOI means the metadata has been mismatched.
    if ids and doi and normalize_doi(doi) not in {normalize_doi(value) for value in ids}:
        return None
    body = next((n for n in root if _local(n.tag) == "body"), None)
    if body is None:
        return None
    parts = _jats_sections(body)
    if len("".join(text for _, text in parts)) < MIN_BODY_CHARS:
        return None
    excerpt, complete = _select_text(parts, max_chars)
    return {"text": excerpt, "complete": complete, "provider": "Europe PMC JATS"}


def _pdf_allowed(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == "https" and parsed.hostname in PDF_HOSTS
                and parsed.port in (None, 443) and not parsed.username
                and not parsed.password and len(url) < 2048)
    except ValueError:
        return False


def _get_limited(http, url: str, max_bytes: int,
                 *, allow_oa_pdf_redirects: bool = False,
                 allow_public_oa_redirects: bool = False, **kwargs) -> bytes:
    # Springer PDF links may traverse several first-party CDN endpoints.
    # Only explicitly allowlisted HTTPS destinations, never arbitrary redirects.
    visited: set[str] = set()
    for hop in range(6):
        if url in visited:
            LOG.info("OA PDF 重定向形成循环（来源：%s）", urlsplit(url).hostname)
            return b""
        visited.add(url)
        response = http.get(url, timeout=(4, 9), stream=True,
                            allow_redirects=False, **kwargs)
        if response.status_code in {301, 302, 303, 307, 308}:
            if not allow_oa_pdf_redirects or hop >= 5:
                LOG.info("OA 文件源 %s HTTP %d（重定向未跟随）",
                         urlsplit(url).hostname, response.status_code)
                response.close()
                return b""
            location = response.headers.get("Location") or ""
            target = urljoin(url, location) if location else ""
            if target:
                from .openalex_oa import public_pdf_url
                allowed = bool(_pdf_allowed(target) or
                               (allow_public_oa_redirects and
                                public_pdf_url(target)))
            else:
                allowed = False
            LOG.info("OA PDF 重定向：%s -> %s（允许：%s）",
                     urlsplit(url).hostname,
                     urlsplit(target).hostname if target else "无目标", allowed)
            response.close()
            if not allowed:
                return b""
            # Never forward publisher/API query credentials to a new host.
            if urlsplit(url).hostname != urlsplit(target).hostname:
                kwargs.pop("params", None)
                safe_headers = dict(kwargs.get("headers") or {})
                safe_headers.pop("Authorization", None)
                safe_headers.pop("Cookie", None)
                kwargs["headers"] = safe_headers
            url = target
            continue
        break
    if response.status_code != 200:
        # Log only the trusted origin and HTTP code, never query/API key.
        LOG.info("OA 文件源 %s HTTP %d", urlsplit(url).hostname,
                 response.status_code)
        response.close()
        return b""
    length = response.headers.get("Content-Length", "")
    if length.isdigit() and int(length) > max_bytes:
        response.close()
        return b""
    chunks, total = [], 0
    try:
        for block in response.iter_content(chunk_size=65536):
            total += len(block)
            if total > max_bytes:
                return b""
            chunks.append(block)
    finally:
        response.close()
    return b"".join(chunks)


def _springer_oa_doc(raw: bytes, doi: str):
    """Only return a parsed page when its DOI and article OA rights match."""
    if not raw or len(raw) > MAX_HTML_BYTES:
        return None
    from lxml import html
    root = html.fromstring(raw, parser=html.HTMLParser(
        encoding="utf-8", recover=True, no_network=True))
    doi_meta = root.xpath(
        "//meta[translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
        "'abcdefghijklmnopqrstuvwxyz')='citation_doi']/@content"
        " | //meta[@name='prism.doi']/@content"
        " | //meta[@name='dc.identifier']/@content")
    if normalize_doi(doi) not in {
            normalize_doi(value) for value in doi_meta}:
        return None
    licenses = root.xpath("//a/@href")
    if not any("creativecommons.org/licenses/" in str(link).lower()
               for link in licenses):
        return None
    # Check the article's rights block, not recommendations in the sidebar.
    rights = root.xpath("//*[@id='rights-and-permissions' or @id='rights'"
                        " or contains(@class, 'c-article-rights')]")
    snippets = [_plain(" ".join(n.itertext())).lower() for n in rights]
    if not snippets:
        snippets = [_plain(" ".join(root.itertext())).lower()]
    if not any("open access this article is licensed" in text or
               "you have full access to this open access article" in text
               for text in snippets):
        return None
    return root


def parse_springer_oa_html(raw: bytes, doi: str, max_chars: int) -> dict | None:
    """Parse only the article body of a DOI-verified, CC-licensed Springer page.

    Public Springer OA HTML sometimes exists before a DOI is deposited in
    Europe PMC, and the publisher PDF may redirect to a landing page. This
    path is deliberately specific: it never crawls unknown hosts or scrapes
    closed articles. HTML is untrusted source material, not instructions.
    """
    try:
        root = _springer_oa_doc(raw, doi)
        if root is None:
            return None
        bodies = root.xpath(
            "//*[contains(concat(' ',normalize-space(@class),' '),"
            "' c-article-body ')]"
            " | //*[@id='body' or @id='article-body']")
        if not bodies:
            return None
        block = bodies[0]
        parts = []
        heading = "正文"
        for node in block.iter():
            tag = str(node.tag).lower() if isinstance(node.tag, str) else ""
            if tag in {"h2", "h3", "h4"}:
                title = _plain("".join(node.itertext()))
                if title:
                    heading = title[:90]
            if tag != "p":
                continue
            ancestor = node
            excluded = False
            while ancestor is not None and ancestor is not block:
                name = str(ancestor.get("class") or "").lower()
                if any(word in name for word in (
                        "ref-list", "references", "bibliography", "related",
                        "table-wrap", "figure", "supplementary", "citation")):
                    excluded = True
                    break
                ancestor = ancestor.getparent()
            if excluded:
                continue
            paragraph = _plain("".join(node.itertext()))
            if len(paragraph) >= 35:
                parts.append((heading, paragraph))
        if len("".join(text for _, text in parts)) < MIN_BODY_CHARS:
            return None
        extracted, _ = _select_text(parts, max_chars)
        # Publisher HTML may omit embedded tables, equations, figures or
        # supplementary methods. Do not imply the complete PDF was read.
        return {"text": extracted, "complete": False, "provider": "Springer OA HTML"}
    except (Exception,) as exc:
        LOG.info("Springer OA 页面解析未成功（%s）", type(exc).__name__)
        return None


def _parse_springer_api_jats(raw: bytes, doi: str, max_chars: int) -> dict | None:
    """Find a DOI-matched JATS article inside an official OA API response."""
    if not raw or len(raw) > MAX_XML_BYTES or b"<!ENTITY" in raw.upper():
        return None
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, ValueError):
        return None
    nodes = [root] if _local(root.tag) == "article" else [
        node for node in root.iter() if _local(node.tag) == "article"]
    for node in nodes[:10]:
        ids = [normalize_doi(_plain("".join(x.itertext())))
               for x in node.iter() if _local(x.tag) == "article-id"
               and x.attrib.get("pub-id-type", "").lower() == "doi"]
        if not doi or doi not in ids:
            continue
        result = parse_jats(ET.tostring(node, encoding="utf-8"), doi, max_chars)
        if result:
            result["provider"] = "Springer 官方 OA JATS"
            return result
    return None


def _read_springer_api(doi: str, http, max_chars: int) -> dict | None:
    """Optional free-registered publisher OA service (no HTML access)."""
    key = env("SPRINGER_OPENACCESS_API_KEY")
    if not key or not re.fullmatch(
            r"10\.(?:1186|1007)/[a-z0-9][a-z0-9._;()-]{4,140}", doi, re.I):
        return None
    try:
        xml = _get_limited(http, SPRINGER_OA_API, MAX_XML_BYTES, params={
            "q": "doi:" + doi, "api_key": key,
        }, headers={"Accept": "application/xml"})
        result = _parse_springer_api_jats(xml, doi, max_chars)
        if result:
            result["url"] = "https://link.springer.com/article/" + quote(doi, safe="/")
            result["is_oa"] = True
            LOG.info("Springer 官方 OA API 正文解析成功")
            return result
        LOG.info("Springer 官方 OA API 无可解析的匹配 DOI 正文")
    except (requests.RequestException, ValueError, OSError) as exc:
        LOG.info("Springer 官方 OA API 请求失败（%s）", type(exc).__name__)
    return None


def _read_springer_oa(doi: str, http, max_chars: int,
                      *, verified_oa: bool = False) -> dict | None:
    """Prioritize in-press PDFs when OA is verified by publisher OR OpenAlex.

    A DOI-matched OpenAlex OA record authorizes *trying* the official PDF
    without a blocked HTML landing-page request. Unknown/closed works still
    need DOI + CC licence confirmation on the publisher page first.
    """
    if not re.fullmatch(r"10\.(?:1186|1007)/[a-z0-9][a-z0-9._;()-]{4,140}",
                        doi, re.I):
        return None
    article_url = "https://link.springer.com/article/" + quote(doi, safe="/")
    try:
        html_bytes = b""
        if not verified_oa:
            html_bytes = _get_limited(http, article_url, MAX_HTML_BYTES,
                                      headers={"Accept": "text/html"})
            if not html_bytes:
                LOG.info("Springer OA 页面不可访问，且没有已核实的 OA 元数据")
                return None
            try:
                verified = _springer_oa_doc(html_bytes, doi)
            except (ValueError, TypeError) as exc:
                LOG.info("Springer OA 页面校验失败（%s）", type(exc).__name__)
                return None
            if verified is None:
                LOG.info("Springer OA 页面缺少匹配的 DOI 或明确开放许可")
                return None
        else:
            LOG.info("Springer OA 状态已由 OpenAlex 核实，直接尝试官方 PDF")
        prefix = "https://link.springer.com/content/pdf/" + quote(doi, safe="/")
        # An actual 2026 Springer Article in Press uses *_reference.pdf.
        # Try this verified OA location before the ordinary final PDF.
        for suffix in ("_reference.pdf", ".pdf"):
            pdf_url = prefix + suffix
            raw_pdf = _get_limited(
                http, pdf_url, MAX_PDF_BYTES, allow_oa_pdf_redirects=True,
                headers={"Accept": "application/pdf"})
            if not raw_pdf:
                continue
            result = _extract_pdf(raw_pdf, max_chars)
            if result:
                result["url"] = pdf_url
                result["is_oa"] = True
                result["provider"] = "Springer OA PDF"
                LOG.info("Springer OA PDF 正文解析成功")
                return result
        # Only after PDFs fail, try licensed HTML. Do not trust merely
        # an OpenAlex boolean to treat an abstract page as article body.
        if not html_bytes:
            html_bytes = _get_limited(http, article_url, MAX_HTML_BYTES,
                                      headers={"Accept": "text/html"})
        result = parse_springer_oa_html(html_bytes, doi, max_chars)
        if result:
            result["url"] = article_url
            result["is_oa"] = True
            LOG.info("Springer OA HTML 正文解析成功")
            return result
        LOG.info("Springer OA 页面只有摘要或 PDF 未能解析")
    except (requests.RequestException, ValueError, OSError) as exc:
        LOG.info("Springer OA 正文补查未成功（%s）", type(exc).__name__)
    return None


def _oa_locations(work: dict, *, limit: int = 5) -> list[str]:
    """Deduplicate actual publisher/repository OA PDF locations, not cache URLs."""
    best = work.get("best_oa_location") or {}
    all_locations = [best] + list(work.get("locations") or [])
    ranked = sorted(
        [x for x in all_locations if isinstance(x, dict)
         and x.get("is_oa") is True and x.get("pdf_url")],
        key=lambda x: {"publishedVersion": 0, "acceptedVersion": 1,
                       "submittedVersion": 2}.get(x.get("version"), 3))
    urls: list[str] = []
    for item in ranked:
        url = str(item["pdf_url"])
        if url not in urls:
            urls.append(url)
        if len(urls) >= limit:
            break
    return urls


def _oa_info(paper: dict, http) -> dict:
    """Refresh OA metadata for new AND historical works, with strict identity."""
    from .openalex_oa import work_id
    info = {
        "is_oa": paper.get("is_oa"),
        "doi": normalize_doi(paper.get("doi")),
        "pdf_url": str(paper.get("oa_pdf_url") or ""),
        "pmcid": str(paper.get("pmcid") or ""),
        "work_id": work_id(paper.get("openalex_id")),
        "has_content": dict(paper.get("has_content") or {}),
        "content_urls": dict(paper.get("content_urls") or {}),
        "pdf_locations": list(paper.get("oa_pdf_urls") or [])[:5],
    }
    if info["pdf_url"] and info["pdf_url"] not in info["pdf_locations"]:
        info["pdf_locations"].append(info["pdf_url"])
    doi = normalize_doi(paper.get("doi"))
    # Single-work lookups are free in OpenAlex. They supply the new content
    # flags and alternative OA locations absent from old saved records.
    ident = info["work_id"] or ("https://doi.org/" + doi if doi else "")
    if not ident or (not info["work_id"] and info["is_oa"] is not None
                     and not env("OPENALEX_API_KEY")):
        return info
    try:
        params = {"select": "id,doi,open_access,best_oa_location,ids,"
                            "has_content,content_urls,locations"}
        key = env("OPENALEX_API_KEY")
        if key:
            params["api_key"] = key
        response = http.get(OPENALEX + "/" + quote(ident, safe=":/"),
                            params=params, timeout=(4, 9),
                            allow_redirects=False)
        if response.status_code != 200:
            LOG.info("OA 元数据补查：OpenAlex HTTP %d", response.status_code)
            return info
        work = response.json()
        received_doi = normalize_doi(work.get("doi"))
        found_id = work_id(work.get("id"))
        if ((doi and received_doi != doi) or
                (info["work_id"] and found_id and found_id != info["work_id"])):
            LOG.info("OA 元数据补查：论文身份不匹配，忽略响应")
            return info
        info["work_id"] = found_id or info["work_id"]
        oa = (work.get("open_access") or {}).get("is_oa")
        if isinstance(oa, bool):
            info["is_oa"] = oa or info["is_oa"] is True
        best = work.get("best_oa_location") or {}
        if best.get("is_oa") is True and best.get("pdf_url"):
            info["pdf_url"] = str(best["pdf_url"])
        info["pmcid"] = str((work.get("ids") or {}).get("pmcid")
                            or info["pmcid"])
        info["has_content"] = dict(work.get("has_content") or
                                    info["has_content"])
        info["content_urls"] = dict(work.get("content_urls") or
                                     info["content_urls"])
        locations = _oa_locations(work)
        info["pdf_locations"] = list(dict.fromkeys(
            locations + info["pdf_locations"]))[:6]
        LOG.info("OpenAlex OA 状态：%s；缓存 XML：%s；缓存 PDF：%s；外部 PDF：%d",
                 info["is_oa"],
                 info["has_content"].get("grobid_xml") is True,
                 info["has_content"].get("pdf") is True,
                 len(info["pdf_locations"]))
    except (requests.RequestException, ValueError, TypeError, AttributeError) as exc:
        LOG.info("OA 元数据补查：OpenAlex %s", type(exc).__name__)
    return info


def _cached_openalex(info: dict, http, cap: int, budget: dict) -> dict | None:
    """Try one cached TEI, then PDF, each metered attempt debits the cap."""
    from .openalex_oa import cached_url, parse_tei
    key = env("OPENALEX_API_KEY")
    if not key or info["is_oa"] is not True or not info["work_id"]:
        return None
    for fmt, extension, byte_limit in (
            ("grobid_xml", "TEI XML", MAX_XML_BYTES),
            ("pdf", "PDF", MAX_PDF_BYTES)):
        if budget["remaining"] <= 0:
            LOG.info("OpenAlex 全文免费额度保护：本期下载上限已到")
            break
        if info["has_content"].get(fmt) is not True:
            continue
        url = cached_url(info["content_urls"].get(fmt), info["work_id"], fmt)
        if not url:
            # Some older work representations omit content_urls. The path
            # construction is documented and scoped to a verified work ID.
            if info["content_urls"].get(fmt):
                LOG.info("OpenAlex %s 链接与作品 ID 不匹配，跳过", extension)
                continue
            suffix = ".grobid-xml" if fmt == "grobid_xml" else ".pdf"
            url = "https://content.openalex.org/works/" + info["work_id"] + suffix
        budget["remaining"] -= 1
        budget["attempted"] += 1
        try:
            data = _get_limited(http, url, byte_limit,
                                headers={"Accept": "application/xml" if
                                         fmt == "grobid_xml" else "application/pdf"},
                                params={"api_key": key})
            result = (parse_tei(data, info.get("doi") or "", cap) if
                      fmt == "grobid_xml" else _extract_pdf(data, cap))
            if result:
                # Archive download requires an API key; link the public Work
                # detail page instead of publishing a broken unauthenticated
                # content URL or ever exposing the key in reports.
                result["url"] = "https://openalex.org/" + info["work_id"]
                result["is_oa"] = True
                LOG.info("OpenAlex 缓存 %s 正文解析成功", extension)
                return result
            LOG.info("OpenAlex 缓存 %s 未能提取足够正文", extension)
        except (requests.RequestException, ValueError, OSError) as exc:
            LOG.info("OpenAlex 缓存 %s 请求失败（%s）",
                     extension, type(exc).__name__)
    return None


def _pmcid(value: str) -> str:
    candidate = str(value or "").strip().rstrip("/").rsplit("/", 1)[-1].upper()
    return candidate if re.fullmatch(r"PMC\d+", candidate) else ""


def _find_pmcid(doi: str, http) -> str:
    if not doi:
        return ""
    try:
        resp = http.get(EPMC + "/search", params={
            "query": 'DOI:"' + doi.replace('"', "") + '"',
            "format": "json", "resultType": "lite", "pageSize": 5,
        }, timeout=(4, 9), allow_redirects=False)
        if resp.status_code != 200:
            LOG.info("OA 正文补查：Europe PMC HTTP %d", resp.status_code)
            return ""
        found = resp.json().get("resultList", {}).get("result", [])
        for item in found:
            if (normalize_doi(item.get("doi")) == doi
                    and str(item.get("isOpenAccess", "")).upper() in {"Y", "TRUE"}
                    and _pmcid(item.get("pmcid"))):
                return _pmcid(item["pmcid"])
    except (requests.RequestException, TypeError, ValueError, AttributeError) as exc:
        LOG.info("OA 正文补查：Europe PMC %s", type(exc).__name__)
    return ""


def _extract_pdf(raw: bytes, max_chars: int) -> dict | None:
    if not raw.startswith(b"%PDF-"):
        return None
    try:
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(raw), strict=False)
        if reader.is_encrypted or len(reader.pages) > 100:
            return None
        pages = []
        for page in reader.pages:
            pages.append(_plain(page.extract_text() or ""))
        text = "\n".join(p for p in pages if p)
        if len(text) < MIN_BODY_CHARS:
            return None
        # PDF text may contain two-column ordering and reference lists;
        # retain the scope in the evidence label if any extraction is clipped.
        excerpt, complete = _select_text([("PDF 提取正文", text)], max_chars)
        return {"text": excerpt, "complete": complete, "provider": "开放获取 PDF"}
    except (Exception,) as exc:
        LOG.warning("OA PDF 无法提取正文（%s）", type(exc).__name__)
        return None


def read_open_fulltext(paper: dict, cfg: dict, *,
                       kind: str = "daily", http=None,
                       content_budget: dict | None = None) -> dict | None:
    """Return legal, source-verified OA text or None, without persistence.

    Order: cached OpenAlex TEI/PDF, known PMC JATS, verified publisher PDF
    locations, Springer historical fallback, DOI-exact Europe PMC lookup.
    """
    opts = options(cfg)
    if not opts["enabled"] or paper.get("record_type") in {
            "citation_growth", "citing_work"}:
        return None
    from .publication import publication_kind
    if publication_kind(paper) != "journal_article":
        return None
    from .openalex_oa import public_pdf_url
    doi = normalize_doi(paper.get("doi"))
    cap = int(opts["daily_max_chars"] if kind == "daily" else
              opts["weekly_max_chars"])
    cap = max(2000, min(30000, cap))
    http = http if http is not None else requests.Session()
    info = _oa_info(paper, http)
    budget = content_budget if content_budget is not None else {
        "remaining": max(0, int(opts["openalex_max_content_files"])),
        "attempted": 0}
    cached = _cached_openalex(info, http, cap, budget)
    if cached:
        return cached

    # Known PMC IDs have a structured body ready without a DOI search.
    pmcid = _pmcid(info["pmcid"])
    if pmcid:
        try:
            xml = _get_limited(http, EPMC + "/" + pmcid + "/fullTextXML",
                               MAX_XML_BYTES)
            result = parse_jats(xml, doi, cap) if xml else None
            if result:
                result["url"] = "https://europepmc.org/articles/" + pmcid
                result["is_oa"] = True
                return result
        except (requests.RequestException, ValueError, OSError):
            pass

    # A work known to be closed must never be downloaded merely because a
    # location URL exists. Separate publisher DOI + CC validation can still
    # reveal that a stale non-OA index has since been corrected.
    if info["is_oa"] is True:
        seen: set[str] = set()
        for url in info["pdf_locations"]:
            if url in seen:
                continue
            seen.add(url)
            if len(seen) > int(opts["max_oa_pdf_locations"]):
                break
            known = _pdf_allowed(url)
            dynamic = (not known and opts["allow_dynamic_oa_hosts"] and
                       public_pdf_url(url))
            LOG.info("OA 候选 PDF：%s；受信：%s",
                     urlsplit(url).hostname, bool(known or dynamic))
            if not (known or dynamic):
                continue
            try:
                raw = _get_limited(
                    http, url, MAX_PDF_BYTES, allow_oa_pdf_redirects=True,
                    allow_public_oa_redirects=bool(dynamic),
                    headers={"Accept": "application/pdf"})
                result = _extract_pdf(raw, cap) if raw else None
                if result:
                    result["url"] = url
                    result["is_oa"] = True
                    LOG.info("OA PDF 正文解析成功（%s）", urlsplit(url).hostname)
                    return result
            except (requests.RequestException, ValueError, OSError) as exc:
                LOG.info("OA PDF 获取未成功（%s）", type(exc).__name__)

    if doi.startswith(("10.1186/", "10.1007/")):
        official = _read_springer_api(doi, http, cap)
        if official:
            return official
        result = _read_springer_oa(
            doi, http, cap, verified_oa=info["is_oa"] is True)
        if result:
            return result

    # Some OA repositories are not indexed in OpenAlex. Europe PMC lookup
    # requires an exact matching DOI and an explicit open-access PMC record.
    if info["is_oa"] is not False and not pmcid and doi:
        pmcid = _find_pmcid(doi, http)
        if pmcid:
            try:
                xml = _get_limited(http, EPMC + "/" + pmcid + "/fullTextXML",
                                   MAX_XML_BYTES)
                result = parse_jats(xml, doi, cap) if xml else None
                if result:
                    result["url"] = "https://europepmc.org/articles/" + pmcid
                    result["is_oa"] = True
                    return result
            except (requests.RequestException, ValueError, OSError):
                pass
    LOG.info("OA 正文无法获取：%s（改为摘要级）", doi or "无 DOI")
    return None

def _initial_content_budget(opts: dict, runtime: dict) -> dict:
    configured = max(0, min(60, int(opts["openalex_max_content_files"])))
    if configured <= 0:
        return {"remaining": 0, "attempted": 0}

    # The /rate-limit endpoint is free. Fail closed if its response is
    # unavailable: other OA sources can still provide full text.
    quota = (runtime.get("quota_for_content")
             or runtime.get("quota_current")
             or runtime.get("quota_before"))
    if not isinstance(quota, dict):
        from .openalex_quota import check_openalex_quota
        quota = check_openalex_quota()
        runtime["quota_for_content"] = quota
    remaining = quota.get("daily_remaining_usd")
    if quota.get("key_status") != "verified" or not isinstance(remaining, (int, float)):
        runtime["content_budget_skip_reason"] = "quota_unverified"
        return {"remaining": 0, "attempted": 0}

    reserve = opts.get("openalex_content_reserve_usd", 0.20)
    if isinstance(reserve, bool) or not isinstance(reserve, (int, float)):
        reserve = 0.20
    reserve = max(0.0, min(0.95, float(reserve)))
    affordable = int(max(0.0, float(remaining) - reserve + 1e-9)
                     / OPENALEX_CONTENT_FILE_COST_USD)
    allowed = min(configured, affordable)
    if allowed < configured:
        runtime["content_budget_skip_reason"] = (
            "reserve_protected" if allowed == 0 else "quota_budget_reduced")
    return {"remaining": allowed, "attempted": 0}


def prepare_ai_inputs(papers: list[dict], cfg: dict, *,
                      kind: str = "daily") -> list[dict]:
    opts = options(cfg)
    if not opts["enabled"]:
        return papers
    limit = int(opts["daily_max_papers"] if kind == "daily"
                else opts["weekly_max_papers"])
    limit = max(0, min(30, limit))
    ready = []
    successful = 0
    budget = max(0, min(300, int(opts[
        "daily_fetch_seconds" if kind == "daily" else "weekly_fetch_seconds"])))
    deadline = time.monotonic() + budget
    # Share one HTTP session and one content budget across all sections in
    # this process. Scanning can seed the same session before report generation.
    runtime = cfg.setdefault("_oa_runtime", {})
    content_budget = runtime.get("content_budget")
    if content_budget is None:
        content_budget = _initial_content_budget(opts, runtime)
        runtime["content_budget"] = content_budget
    http = runtime.get("http")
    if http is None:
        from .source import session
        http = session()
        runtime["http"] = http
    for paper in papers:
        enriched = dict(paper)
        if successful < limit and time.monotonic() < deadline:
            try:
                evidence = read_open_fulltext(
                    enriched, cfg, kind=kind, http=http,
                    content_budget=content_budget)
                if evidence:
                    successful += 1
                    enriched["_ai_fulltext"] = evidence["text"]
                    enriched["_ai_evidence_level"] = (
                        "全文级" if evidence["complete"] else "全文节选级")
                    enriched["_ai_fulltext_url"] = evidence["url"]
            except Exception as exc:
                # Retrieval is best-effort; do not let a publisher/API
                # failure block the day's SMTP notification.
                LOG.warning("OA 正文获取失败（%s），退回摘要",
                            type(exc).__name__)
        ready.append(enriched)
    LOG.info("OA 全文成功解析：%d/%d 篇（模式 %s）；OpenAlex 缓存下载尝试：%d/%d",
             successful, len(papers), kind, content_budget["attempted"],
             content_budget["attempted"] + content_budget["remaining"])
    return ready
