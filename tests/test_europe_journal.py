"""Journal discovery regression: early-online papers and late Europe PMC indexing."""
from datetime import date

import pytest
from digest.europe_journal import (
    parse_europe_pmc_journal_work, query_journal_europe_pmc,
)
from digest.journal import IncompleteJournalScan, query_journal

TODAY = date(2026, 11, 21)
SUB = {
    "id": "body-image-journal", "name": "Body Image", "mode": "journal",
    "query": "", "journals": [{"name": "Body Image", "issn": "1740-1445"}],
}
SETTINGS = {
    "lookback_days": 45, "journal_max_pages_per_source": 10,
    "journal_max_records_per_source": 500, "europe_pmc_index_lookback_days": 14,
}


def epmc(doi, date_string):
    return {
        "source": "MED", "doi": doi,
        "title": "Body image online ahead of print study",
        "journalTitle": "Body Image", "firstPublicationDate": date_string,
        "authorList": {"author": [{"fullName": "Ada Researcher"}]},
        "abstractText": "This study followed participants over multiple years. "
                        "Participants reported body image outcomes and eating behaviors.",
    }


class Http:
    def __init__(self, data, total=None):
        self.data = data
        self.total = total
        self.calls = []

    def get(self, url, *, params=None, timeout):
        self.calls.append((url, params))
        if "/journals/" in url and "/works" not in url:
            body = {"message": {"ISSN": ["1740-1445", "1873-6807"]}}
        else:
            body = {"hitCount": self.total if self.total is not None else len(self.data),
                    "resultList": {"result": self.data}}
        class Resp:
            def raise_for_status(self): pass
            def json(self): return body
        return Resp()


def test_first_published_and_newly_indexed_query_includes_electronic_issn():
    http = Http([epmc("10.1016/j.bodyim.2026.102221", "2026-11-16"),
                 epmc("10.1016/j.bodyim.2026.102224", "2026-11-19")])
    records = query_journal_europe_pmc(SUB, SETTINGS, TODAY, http)
    assert {p["doi"] for p in records} == {
        "10.1016/j.bodyim.2026.102221",
        "10.1016/j.bodyim.2026.102224",
    }
    query = http.calls[1][1]["query"]
    assert "ISSN:1740-1445" in query
    assert "ISSN:1873-6807" in query
    assert "FIRST_PDATE:[2026-10-07 TO 2026-11-21]" in query
    assert "FIRST_IDATE:[2026-11-07 TO 2026-11-21]" in query
    assert records[0]["abstract_source"] == "Europe PMC"
    assert records[0]["metadata_sources"] == ["Europe PMC"]


def test_journal_record_requires_doi_and_medical_source():
    assert parse_europe_pmc_journal_work(epmc("10.1234/example", "2026-11-16"),
                                         "1740-1445")["source_type"] == "journal"
    assert parse_europe_pmc_journal_work(
        {**epmc("10.1234/a", "2026-11-16"), "source": "PPR"},
        "1740-1445") is None
    assert parse_europe_pmc_journal_work(
        {**epmc("", "2026-11-16"), "doi": ""}, "1740-1445") is None


def test_europe_pmc_overflow_refuses_partial_directory():
    http = Http([], total=501)
    with pytest.raises(IncompleteJournalScan, match="超过扫描上限"):
        query_journal_europe_pmc(SUB, SETTINGS, TODAY, http)


def test_three_sources_merge_doi_and_preserve_authoritative_abstract(monkeypatch):
    from digest import journal
    openalex = {
        "key": "doi:10.1016/j.bodyim.2026.102221",
        "doi": "10.1016/j.bodyim.2026.102221",
        "title": "Original indexed title",
        "journal": "Body Image", "publication_date": "2026-11-16",
        "abstract": "", "abstract_source": "",
        "metadata_sources": ["OpenAlex"],
    }
    europe = parse_europe_pmc_journal_work(
        epmc("10.1016/j.bodyim.2026.102221", "2026-11-16"), "1740-1445")
    monkeypatch.setattr(journal, "query_journal_openalex", lambda *args: [openalex])
    monkeypatch.setattr(journal, "query_journal_crossref", lambda *args: [])
    import digest.europe_journal as ep
    monkeypatch.setattr(ep, "query_journal_europe_pmc", lambda *args: [europe])
    out = query_journal(SUB, SETTINGS, TODAY, object())
    assert len(out) == 1
    assert out[0]["title"] == "Original indexed title"
    assert out[0]["abstract_source"] == "Europe PMC"
    assert out[0]["metadata_sources"] == ["OpenAlex", "Europe PMC"]


def test_crossref_only_and_europe_pmc_only_both_preserved(monkeypatch):
    from digest import journal
    eu = parse_europe_pmc_journal_work(
        epmc("10.1016/j.bodyim.2026.102224", "2026-11-19"), "1740-1445")
    monkeypatch.setattr(journal, "query_journal_openalex", lambda *args: [])
    monkeypatch.setattr(journal, "query_journal_crossref", lambda *args: [{
        "key": "doi:10.1234/crossref-only", "doi": "10.1234/crossref-only",
        "title": "Crossref only", "journal": "Body Image",
        "metadata_sources": ["Crossref"],
    }])
    import digest.europe_journal as ep
    monkeypatch.setattr(ep, "query_journal_europe_pmc", lambda *args: [eu])
    out = query_journal(SUB, SETTINGS, TODAY, object())
    assert len(out) == 2
    assert {p["doi"] for p in out} == {"10.1016/j.bodyim.2026.102224",
                                       "10.1234/crossref-only"}


def test_europe_pmc_recent_index_of_old_publication_is_not_new():
    old = {**epmc("10.1016/j.bodyim.2023.04.007", "2023-09-20"),
           "firstIndexDate": "2026-11-20"}
    recent = epmc("10.1016/j.bodyim.2026.102224", "2026-11-19")
    http = Http([old, recent])
    result = query_journal_europe_pmc(SUB, SETTINGS, TODAY, http)
    assert [p["doi"] for p in result] == ["10.1016/j.bodyim.2026.102224"]
