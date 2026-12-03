"""Regression tests for DOI-exact PubMed metadata and Body Image 2026 online dates."""
from datetime import date
from types import SimpleNamespace
from xml.sax.saxutils import escape

from digest.pubmed import apply_pubmed, fetch_pubmed_metadata, parse_pubmed_xml
from digest.journal import query_journal_crossref


DOIS = [
    ("10.1016/j.bodyim.2026.102224", "43057148", "2026-11-19", "Yuko Yamamiya"),
    ("10.1016/j.bodyim.2026.102220", "43044386", "2026-11-17", "Zhiqi Yi"),
    ("10.1016/j.bodyim.2026.102221", "43038738", "2026-11-16", "Jasmine Fardouly"),
]


def article(doi, pmid, first, name):
    y, m, d = first.split("-")
    given, family = name.rsplit(" ", 1)
    return f"""<PubmedArticle>
      <MedlineCitation><PMID>{pmid}</PMID><Article>
      <ArticleTitle>Recent paper</ArticleTitle>
      <Abstract><AbstractText>Verified original abstract for {escape(name)}.</AbstractText></Abstract>
      <AuthorList><Author><LastName>{escape(family)}</LastName>
      <ForeName>{escape(given)}</ForeName><AffiliationInfo>
      <Affiliation>University of Research, Example Campus</Affiliation>
      </AffiliationInfo></Author></AuthorList>
      <ArticleDate DateType="Electronic"><Year>{y}</Year><Month>{m}</Month><Day>{d}</Day></ArticleDate>
      </Article></MedlineCitation>
      <PubmedData><History><PubMedPubDate PubStatus="pubmed">
      <Year>2026</Year><Month>12</Month><Day>2</Day></PubMedPubDate></History>
      <ArticleIdList><ArticleId IdType="doi">{escape(doi)}</ArticleId></ArticleIdList>
      </PubmedData></PubmedArticle>"""


def fixture_xml():
    old = article("10.1016/j.bodyim.2023.04.007", "30000000", "2023-09-01", "Old Author")
    return ("<PubmedArticleSet>" +
            "".join(article(*args) for args in DOIS) + old +
            "</PubmedArticleSet>").encode("utf-8")


def test_pubmed_xml_extracts_actual_three_body_image_online_dates_and_metadata():
    records = parse_pubmed_xml(fixture_xml())
    for doi, pmid, first, author in DOIS:
        item = records[doi]
        assert item["pmid"] == pmid
        assert item["first_online_date"] == first
        assert item["authors"][0]["name"] == author
        assert item["affiliations"] == ["University of Research, Example Campus"]
        assert "Verified original abstract" in item["abstract"]
        assert item["pubmed_url"].endswith(pmid + "/")
    assert records["10.1016/j.bodyim.2023.04.007"]["first_online_date"] == "2023-09-01"


def test_pubmed_never_uses_index_date_when_no_electronic_date():
    xml = b"""<PubmedArticleSet><PubmedArticle>
      <MedlineCitation><PMID>10</PMID><Article><AuthorList /></Article></MedlineCitation>
      <PubmedData><History><PubMedPubDate PubStatus="pubmed">
      <Year>2026</Year><Month>11</Month><Day>19</Day></PubMedPubDate></History>
      <ArticleIdList><ArticleId IdType="doi">10.1234/old</ArticleId></ArticleIdList>
      </PubmedData></PubmedArticle></PubmedArticleSet>"""
    assert parse_pubmed_xml(xml)["10.1234/old"]["first_online_date"] == ""


def test_fetch_batch_matches_exact_requested_dois_and_paces_requests():
    calls, delays = [], []
    class HTTP:
        def get(self, url, *, params, timeout):
            calls.append((url, params))
            if url.endswith("/esearch.fcgi"):
                return SimpleNamespace(raise_for_status=lambda: None,
                    json=lambda: {"esearchresult": {"idlist": [p for _, p, _, _ in DOIS] + ["30000000"]}})
            if url.endswith("/efetch.fcgi"):
                return SimpleNamespace(raise_for_status=lambda: None, content=fixture_xml())
            raise AssertionError(url)
    requested = [DOIS[0][0], DOIS[2][0]]
    records = fetch_pubmed_metadata(requested, http=HTTP(), pause=delays.append)
    assert set(records) == set(requested)
    assert len(calls) == 2
    assert delays == [0.36]
    assert all("[DOI]" in calls[0][1]["term"] for _ in [0])
    wrong = apply_pubmed({"doi": "10.1234/not"}, records[DOIS[0][0]], verified_date=True)
    assert wrong == {"doi": "10.1234/not"}


def test_crossref_future_issue_rescued_only_for_pubmed_verified_doi(monkeypatch):
    from digest import journal
    def crossref_item(doi, name, published, created=None):
        raw = {"DOI": doi, "type": "journal-article",
               "title": [name], "container-title": ["Body Image"],
               "published": {"date-parts": [[*published]]}}
        if created:
            raw["created"] = {"date-parts": [[*created]]}
        return raw

    recent = [crossref_item(doi, name, (2026, 12), (2026, 11, 19))
              for doi, _, _, name in DOIS]
    indexed_old = crossref_item("10.1016/j.bodyim.2023.04.007", "Old", (2023, 9, 1))
    def respond(url, params):
        match = params["filter"]
        items = recent if "from-created-date:" in match else (
            [indexed_old] if "from-index-date:" in match else [])
        return {"message": {"items": items, "total-results": len(items)}}

    class Crossref:
        def get(self, url, *, params, timeout):
            assert "/journals/1740-1445/works" in url
            return SimpleNamespace(raise_for_status=lambda: None,
                                   json=lambda: respond(url, params))

    calls = []
    def pubmed_stub(dois, http=None):
        calls.append(dois)
        records = parse_pubmed_xml(fixture_xml())
        return {doi: records[doi] for doi in dois if doi in records}
    monkeypatch.setattr(journal, "fetch_pubmed_metadata", pubmed_stub)
    settings = {"lookback_days": 45, "journal_max_pages_per_source": 10,
                "journal_max_records_per_source": 500,
                "crossref_created_lookback_days": 14}
    sub = {"mode": "journal", "journals": [{"issn": "1740-1445"}]}
    works = query_journal_crossref(sub, settings, date(2026, 11, 21), http=Crossref())
    assert {p["doi"] for p in works} == {d for d, *_ in DOIS}
    assert len(calls) == 1
    assert all(p["publication_date"] in {"2026-11-19", "2026-11-17", "2026-11-16"}
               for p in works)
    assert all(p["abstract"] and p["affiliations"] and p["metadata_sources"] == ["Crossref", "PubMed"]
               for p in works)
