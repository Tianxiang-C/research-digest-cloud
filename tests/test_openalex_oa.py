"""Deterministic v0.9.6 OpenAlex cached TEI/PDF and public OA location tests."""
from __future__ import annotations

from copy import deepcopy

from digest import fulltext, openalex_oa, source, state


DOI = "10.1234/body-image-2026"
WORK = "W7131161241"
BASE = "https://content.openalex.org/works/" + WORK


def article(with_body=True, wrong_doi=False, old_layout=False):
    doi = "10.1234/not-the-same" if wrong_doi else DOI
    paragraphs = (
        "<div><head>Methods</head><p>" +
        "Participants completed standardized surveys at three time points. " * 12 +
        "</p></div><div><head>Results</head><p>" +
        "The results suggested a longitudinal association in this sample. " * 12 +
        "</p></div><div><head>Discussion</head><p>" +
        "Observational findings alone do not establish causation. " * 10 +
        "</p></div>" if with_body else "")
    core = ('<teiHeader><fileDesc><sourceDesc><bibl><idno type="DOI">' + doi +
            '</idno></bibl></sourceDesc></fileDesc></teiHeader>')
    if old_layout:
        return ('<html><body><tei>' + core + '<text>' + paragraphs +
                '</text></tei></body></html>').encode()
    return ('<TEI xmlns="http://www.tei-c.org/ns/1.0">' + core +
            '<text><body>' + paragraphs +
            '</body><back><listBibl><biblStruct>REFERENCE TO IGNORE</biblStruct>'
            '</listBibl></back></text></TEI>').encode()


def paper(**kwargs):
    result = {
        "key": "doi:" + DOI, "doi": DOI,
        "openalex_id": "https://openalex.org/" + WORK,
        "title": "Body image and longitudinal outcomes", "year": 2026,
        "abstract": "The research concerns body image.",
        "source_type": "journal", "openalex_type": "article",
        "is_oa": True, "pmcid": "",
    }
    result.update(kwargs)
    return result


def metadata(**kwargs):
    result = {
        "id": "https://openalex.org/" + WORK,
        "doi": "https://doi.org/" + DOI,
        "open_access": {"is_oa": True},
        "best_oa_location": {"is_oa": True, "pdf_url": ""},
        "ids": {},
        "has_content": {"grobid_xml": True, "pdf": True},
        "content_urls": {
            "grobid_xml": BASE + ".grobid-xml",
            "pdf": BASE + ".pdf",
        },
        "locations": [],
    }
    result.update(kwargs)
    return result


class Response:
    def __init__(self, raw=b"", status=200, body=None):
        self.raw = raw
        self.status_code = status
        self.body = body
        self.headers = {"Content-Length": str(len(raw))}
        self.closed = False

    def json(self):
        return self.body

    def iter_content(self, chunk_size):
        yield self.raw

    def close(self):
        self.closed = True


class Client:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        for pattern, answer in self.responses:
            if pattern in url:
                return answer
        raise AssertionError("Unexpected outbound request: " + url)


def settings(max_downloads=12):
    return {"settings": {"fulltext": {
        "enabled": True, "openalex_max_content_files": max_downloads,
        "daily_max_chars": 8000, "weekly_max_chars": 14000,
        "daily_max_papers": 30, "weekly_max_papers": 8,
        "daily_fetch_seconds": 150, "weekly_fetch_seconds": 120,
        "max_oa_pdf_locations": 3, "allow_dynamic_oa_hosts": True,
    }}}


def test_tei_new_and_legacy_layouts_are_parsed_safely():
    for old in (False, True):
        result = openalex_oa.parse_tei(article(old_layout=old), DOI, 8000)
        assert result and result["complete"]
        assert result["provider"] == "OpenAlex TEI XML"
        assert "Methods" in result["text"] and "Results" in result["text"]
        assert "REFERENCE TO IGNORE" not in result["text"]
    assert openalex_oa.parse_tei(article(wrong_doi=True), DOI, 8000) is None
    assert openalex_oa.parse_tei(article(with_body=False), DOI, 8000) is None
    assert openalex_oa.parse_tei(
        b'<!DOCTYPE TEI [<!ENTITY x "X">]><TEI/>', DOI, 8000) is None
    assert openalex_oa.parse_tei(b"X" * 3_000_001, DOI, 8000) is None
    assert openalex_oa.parse_tei(article(), DOI, 2000)["complete"] is False


def test_safe_bounded_gzip_parse_and_reject_expansion_bomb():
    import gzip
    gzipped = gzip.compress(article())
    assert openalex_oa.parse_tei(gzipped, DOI, 8000)
    malicious = gzip.compress(b"<TEI>" + b"A" * 3_500_000 + b"</TEI>")
    assert openalex_oa.parse_tei(malicious, DOI, 8000) is None
    assert openalex_oa.parse_tei(b"\x1f\x8bgarbled", DOI, 8000) is None


def test_cache_content_url_is_scoped_to_verified_work_and_host():
    assert openalex_oa.cached_url(BASE + ".grobid-xml", WORK, "grobid_xml") == (
        BASE + ".grobid-xml")
    for url in (BASE + ".pdf?api_key=stolen", BASE + ".pdf#x",
                "https://evil.example/works/" + WORK + ".pdf",
                "https://content.openalex.org/works/W99999.pdf",
                "http://content.openalex.org/works/" + WORK + ".pdf",
                "https://user@content.openalex.org/works/" + WORK + ".pdf"):
        assert not openalex_oa.cached_url(url, WORK, "pdf")
    assert not openalex_oa.cached_url(BASE + ".pdf", "Winvalid", "pdf")


def test_openalex_cached_xml_precedes_pmc_and_publisher(monkeypatch):
    monkeypatch.setattr(fulltext, "env", lambda name: (
        "test-only-key" if name == "OPENALEX_API_KEY" else ""))
    client = Client([
        ("api.openalex.org", Response(body=metadata())),
        ("content.openalex.org", Response(raw=article())),
    ])
    source_paper = paper(pmcid="PMC1234567",
                         oa_pdf_url="https://revistatopicos.com.br/other.pdf")
    original = deepcopy(source_paper)
    budget = {"remaining": 2, "attempted": 0}
    result = fulltext.read_open_fulltext(
        source_paper, settings(), http=client, content_budget=budget)
    assert result["provider"] == "OpenAlex TEI XML"
    assert result["url"] == "https://openalex.org/" + WORK
    assert "api_key" not in result["url"]
    assert result["complete"] is True
    assert budget == {"remaining": 1, "attempted": 1}
    assert len(client.calls) == 2
    assert client.calls[1][1]["params"]["api_key"] == "test-only-key"
    assert source_paper == original


def test_wrong_openalex_work_doi_refuses_archive_download(monkeypatch):
    monkeypatch.setattr(fulltext, "env", lambda name: (
        "test-only-key" if name == "OPENALEX_API_KEY" else ""))
    incorrect = metadata(doi="https://doi.org/10.1234/different")
    client = Client([("api.openalex.org", Response(body=incorrect))])
    result = fulltext._oa_info(paper(is_oa=None), client)
    assert not result["has_content"]
    assert result["is_oa"] is None
    assert len(client.calls) == 1


def test_cached_xml_failure_pdf_fallback_and_budget(monkeypatch):
    monkeypatch.setattr(fulltext, "env", lambda name: (
        "test-only-key" if name == "OPENALEX_API_KEY" else ""))
    monkeypatch.setattr(fulltext, "_extract_pdf", lambda data, cap: {
        "text": "Verified PDF methods and results.", "complete": False,
        "provider": "开放获取 PDF"} if data.startswith(b"%PDF-") else None)
    client = Client([
        ("api.openalex.org", Response(body=metadata())),
        (".grobid-xml", Response(raw=b"<not-tei/>")),
        (".pdf", Response(raw=b"%PDF-1.7 sample")),
    ])
    budget = {"remaining": 2, "attempted": 0}
    result = fulltext.read_open_fulltext(
        paper(), settings(), http=client, content_budget=budget)
    assert result and result["provider"] == "开放获取 PDF"
    assert result["url"] == "https://openalex.org/" + WORK
    assert budget == {"remaining": 0, "attempted": 2}
    assert len(client.calls) == 3


def test_cached_max_downloads_zero_skips_charge_and_uses_pmc(monkeypatch):
    monkeypatch.setattr(fulltext, "env", lambda name: (
        "test-only-key" if name == "OPENALEX_API_KEY" else ""))
    body_xml = ('<article><front><article-meta>'
                '<article-id pub-id-type="doi">' + DOI +
                '</article-id></article-meta></front><body>'
                '<sec><title>Methods</title><p>' +
                'Researchers assessed body image in a longitudinal sample. ' * 14 +
                '</p></sec><sec><title>Results</title><p>' +
                'The main results described associations between constructs. ' * 14 +
                '</p></sec></body></article>').encode()
    client = Client([
        ("api.openalex.org", Response(body=metadata())),
        ("/PMC1234567/fullTextXML", Response(raw=body_xml)),
    ])
    budget = {"remaining": 0, "attempted": 0}
    result = fulltext.read_open_fulltext(
        paper(pmcid="PMC1234567"), settings(0),
        http=client, content_budget=budget)
    assert result["provider"] == "Europe PMC JATS"
    assert budget["attempted"] == 0
    assert not any("content.openalex.org" in url for url, _ in client.calls)


def test_public_oa_domain_dns_checks_block_private_and_logins(monkeypatch):
    import socket
    monkeypatch.setattr(openalex_oa.socket, "getaddrinfo",
                        lambda host, port, **kwargs: [
                            (socket.AF_INET, socket.SOCK_STREAM, 0, "", ("8.8.8.8", port))])
    assert openalex_oa.public_pdf_url(
        "https://journals.example.edu/file/paper.pdf")
    for url in (
        "https://127.0.0.1/file.pdf",
        "https://localhost/file.pdf", "https://metadata.google.internal/file",
        "https://journals.example.edu:8443/file.pdf",
        "https://name:pass@journals.example.edu/file",
        "http://journals.example.edu/file",
        "https://idp.springer.com/pdf",
        "https://journals.example.edu.evil.local/pdf",
    ):
        assert not openalex_oa.public_pdf_url(url)
    monkeypatch.setattr(openalex_oa.socket, "getaddrinfo",
                        lambda host, port, **kwargs: [
                            (socket.AF_INET, socket.SOCK_STREAM, 0, "", ("10.1.2.3", port))])
    assert not openalex_oa.public_pdf_url(
        "https://journals.example.edu/file.pdf")


def test_dynamic_location_validated_before_fetch_and_redirect(monkeypatch):
    import socket
    monkeypatch.setattr(openalex_oa.socket, "getaddrinfo",
                        lambda host, port, **kwargs: [
                            (socket.AF_INET, socket.SOCK_STREAM, 0, "", ("1.1.1.1", port))])
    location = "https://journals.example.edu/article/open.pdf"
    redirected = "https://cdn.example.edu/papers/open.pdf"
    class RedirectClient:
        def __init__(self):
            self.calls = []
        def get(self, url, **kwargs):
            self.calls.append(url)
            if url == location:
                answer = Response(status=302)
                answer.headers["Location"] = redirected
                return answer
            return Response(raw=b"%PDF-1.7 sample")
    monkeypatch.setattr(fulltext, "_extract_pdf", lambda data, cap: {
        "text": "Results and methods from publisher PDF.", "complete": False,
        "provider": "开放获取 PDF"})
    client = RedirectClient()
    item = paper(openalex_id="", is_oa=True, oa_pdf_url=location, pmcid="")
    monkeypatch.setattr(fulltext, "_find_pmcid", lambda *args: "")
    result = fulltext.read_open_fulltext(item, settings(), http=client)
    assert result["provider"] == "开放获取 PDF"
    assert client.calls == [location, redirected]
    assert result["url"] == location


def test_metadata_fields_remain_bounded_and_can_update_existing_state():
    original = metadata(locations=[{
        "is_oa": True,
        "pdf_url": "https://journals.example.edu/free.pdf",
    }])
    work = {
        **original, "title": "Body image research",
        "publication_year": 2026, "type": "article",
        "primary_location": {"source": {"type": "journal"}},
        "abstract_inverted_index": {"Results": [0]},
    }
    parsed = source.parse_work(work)
    assert parsed["has_content"]["grobid_xml"] is True
    assert parsed["content_urls"]["pdf"] == BASE + ".pdf"
    assert parsed["oa_pdf_urls"] == ["https://journals.example.edu/free.pdf"]
    from datetime import datetime
    from zoneinfo import ZoneInfo
    timestamp = datetime(2026, 11, 24, tzinfo=ZoneInfo("Asia/Shanghai"))
    existing = {"papers": {}, "last_delivery": {}}
    seed = dict(parsed)
    seed.pop("has_content")
    seed.pop("content_urls")
    seed.pop("oa_pdf_urls")
    state.add_papers(existing, "body-image", [seed], timestamp)
    state.add_papers(existing, "body-image", [parsed], timestamp)
    got = existing["papers"][parsed["key"]]["paper"]
    assert got["has_content"]["grobid_xml"] is True
    assert got["oa_pdf_urls"] == ["https://journals.example.edu/free.pdf"]
    assert "_ai_fulltext" not in got


def test_runtime_content_budget_is_shared_between_subscription_sections(monkeypatch):
    seen = []
    def stub(p, cfg, *, kind, http=None, content_budget=None):
        seen.append(content_budget["remaining"])
        if content_budget["remaining"]:
            content_budget["remaining"] -= 1
            content_budget["attempted"] += 1
        return None
    monkeypatch.setattr(fulltext, "read_open_fulltext", stub)
    cfg = settings(max_downloads=1)
    cfg["_oa_runtime"] = {"quota_before": {
        "key_status": "verified", "daily_remaining_usd": 1.0}}
    fulltext.prepare_ai_inputs([paper(key="doi:one")], cfg, kind="daily")
    fulltext.prepare_ai_inputs([paper(key="doi:two")], cfg, kind="daily")
    assert seen == [1, 0]
    assert cfg["_oa_runtime"]["content_budget"] == {
        "remaining": 0, "attempted": 1}


def test_openalex_parse_work_ignores_untrusted_cached_content_url():
    raw = metadata(content_urls={
        "pdf": "https://malicious.example/works/" + WORK + ".pdf",
        "grobid_xml": BASE + ".grobid-xml?api_key=leaked",
    })
    raw.update({
        "title": "Body image research", "publication_year": 2026,
        "type": "article", "primary_location": {
            "source": {"type": "journal"}}})
    parsed = source.parse_work(raw)
    assert parsed["has_content"]["pdf"] is True
    assert parsed["content_urls"] == {}


def test_saved_content_flags_never_downgrade_when_reindexing():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime(2026, 11, 24, tzinfo=ZoneInfo("Asia/Shanghai"))
    existing = {"papers": {}, "last_delivery": {}}
    first = paper(has_content={"pdf": True, "grobid_xml": True})
    later = paper(has_content={"pdf": False, "grobid_xml": False})
    state.add_papers(existing, "body-image", [first], now)
    state.add_papers(existing, "body-image", [later], now)
    stored = existing["papers"][first["key"]]["paper"]
    assert stored["has_content"] == {"pdf": True, "grobid_xml": True}


def test_dynamic_private_oa_location_never_requested(monkeypatch):
    candidate = paper(openalex_id="", pmcid="",
                      oa_pdf_url="https://127.0.0.1/private.pdf")
    monkeypatch.setattr(fulltext, "_find_pmcid", lambda *args: "")
    class FailClient:
        def get(self, *args, **kwargs):
            raise AssertionError("Private host must not be contacted")
    result = fulltext.read_open_fulltext(
        candidate, settings(), http=FailClient())
    assert result is None


def test_no_openalex_key_does_not_charge_content_api(monkeypatch):
    monkeypatch.setattr(fulltext, "env", lambda key: "")
    candidate = paper(pmcid="PMC1234567")
    body_xml = ('<article><front><article-meta>'
                '<article-id pub-id-type="doi">' + DOI +
                '</article-id></article-meta></front><body>'
                '<sec><title>Results</title><p>' +
                'The results described associations in longitudinal data. ' * 20 +
                '</p></sec></body></article>').encode()
    client = Client([
        ("api.openalex.org", Response(body=metadata())),
        ("/PMC1234567/fullTextXML", Response(raw=body_xml)),
    ])
    result = fulltext.read_open_fulltext(
        candidate, settings(), http=client)
    assert result and result["provider"] == "Europe PMC JATS"
    assert not any("content.openalex.org" in url
                   for url, _ in client.calls)

def test_openalex_content_budget_reserves_daily_credits():
    opts = fulltext.options(settings(max_downloads=12))
    runtime = {"quota_before": {
        "key_status": "verified", "daily_remaining_usd": 0.24}}
    budget = fulltext._initial_content_budget(opts, runtime)
    assert budget == {"remaining": 4, "attempted": 0}
    assert runtime["content_budget_skip_reason"] == "quota_budget_reduced"

    exhausted = {"quota_before": {
        "key_status": "verified", "daily_remaining_usd": 0.19}}
    assert fulltext._initial_content_budget(opts, exhausted) == {
        "remaining": 0, "attempted": 0}
    assert exhausted["content_budget_skip_reason"] == "reserve_protected"

    unavailable = {"quota_before": {
        "key_status": "unavailable", "daily_remaining_usd": None}}
    assert fulltext._initial_content_budget(opts, unavailable) == {
        "remaining": 0, "attempted": 0}
    assert unavailable["content_budget_skip_reason"] == "quota_unverified"


def test_prepare_ai_inputs_uses_shared_counting_session(monkeypatch):
    from digest import source

    client = object()
    captured = {}
    monkeypatch.setattr(source, "session", lambda: client)

    def stub(p, cfg, *, kind, http=None, content_budget=None):
        captured["http"] = http
        captured["remaining"] = content_budget["remaining"]
        return None

    monkeypatch.setattr(fulltext, "read_open_fulltext", stub)
    cfg = settings(max_downloads=12)
    cfg["_oa_runtime"] = {"quota_before": {
        "key_status": "verified", "daily_remaining_usd": 0.24}}
    fulltext.prepare_ai_inputs([paper(key="doi:shared-session")], cfg, kind="daily")
    assert captured == {"http": client, "remaining": 4}
    assert cfg["_oa_runtime"]["http"] is client
