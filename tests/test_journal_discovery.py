"""Mocked tests: official journal APIs, pagination, late registrations, and fail-closed behavior."""
from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from digest import __main__ as runner
from digest.journal import (
    IncompleteJournalScan, parse_crossref_journal_work,
    merge_journal_records, query_journal, query_journal_openalex,
    query_journal_crossref,
)
from digest.state import load_state


TODAY = date(2026, 11, 21)
SUB = {
    "id": "body-image-journal", "name": "Body Image 全期刊",
    "mode": "journal",
    "query": "",
    "journals": [{"name": "Body Image", "issn": "1740-1445"}],
}
SETTINGS = {
    "lookback_days": 45,
    "journal_max_pages_per_source": 10,
    "journal_max_records_per_source": 500,
    "crossref_created_lookback_days": 14,
}


def oa(doi: str, title: str, publication_date: str = "2026-11-20"):
    return {
        "id": "https://openalex.org/W" + doi.rsplit("/", 1)[-1],
        "doi": "https://doi.org/" + doi,
        "title": title, "type": "article", "publication_date": publication_date,
        "primary_location": {"source": {"type": "journal",
                                       "display_name": "Body Image",
                                       "issn_l": "1740-1445"}},
    }


def cr(doi: str, title: str, published=(2026, 11, 20)):
    return {
        "DOI": doi, "type": "journal-article", "title": [title],
        "container-title": ["Body Image"], "published-online": {"date-parts": [list(published)]},
        "author": [{"given": "Ada", "family": "Lee"}],
        "URL": "https://doi.org/" + doi,
    }


class FakeHTTP:
    def __init__(self, respond):
        self.calls = []
        self.headers = {}
        self.respond = respond

    def get(self, url, *, params, timeout):
        self.calls.append((url, params))
        payload = self.respond(url, params)
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: payload,
        )


def test_crossref_recent_publication_excludes_late_registered_old_doi():
    def respond(url, params):
        assert url.endswith("/journals/1740-1445/works")
        if "from-pub-date:" in params["filter"]:
            return {"message": {"items": [cr("10.1111/fresh", "Fresh article")],
                                "total-results": 1}}
        if "from-created-date:" in params["filter"]:
            return {"message": {"items": [
                cr("10.1111/fresh", "Fresh article"),
                cr("10.1111/late", "Late deposited article", (2026, 7, 15)),
            ], "total-results": 2}}
        if "from-index-date:" in params["filter"]:
            return {"message": {"items": [], "total-results": 0}}
        raise AssertionError("unknown window")

    http = FakeHTTP(respond)
    works = query_journal_crossref(SUB, SETTINGS, TODAY, http)
    assert {p["key"] for p in works} == {"doi:10.1111/fresh"}
    assert len(http.calls) == 3
    assert all(c[1]["cursor"] == "*" for c in http.calls)
    assert works[0]["metadata_sources"] == ["Crossref"]


def test_crossref_uses_cursor_for_multi_page_results_and_keeps_every_doi():
    def respond(url, params):
        if ("from-created-date:" in params["filter"] or
                "from-index-date:" in params["filter"]):
            return {"message": {"items": [], "total-results": 0}}
        cursor = params["cursor"]
        if cursor == "*":
            return {"message": {"items": [cr(f"10.1234/p{i}", f"Paper {i}")
                    for i in range(100)],
                    "total-results": 101, "next-cursor": "cursor2"}}
        assert cursor == "cursor2"
        return {"message": {"items": [cr("10.1234/p100", "Paper 100")],
                            "total-results": 101}}
    http = FakeHTTP(respond)
    works = query_journal_crossref(SUB, SETTINGS, TODAY, http)
    assert len(works) == 101
    assert len(http.calls) == 4


def test_crossref_truncation_fails_instead_of_losing_journal_papers():
    http = FakeHTTP(lambda url, p: {"message": {"items": [], "total-results": 501}})
    with pytest.raises(IncompleteJournalScan, match="超过安全上限"):
        query_journal_crossref(SUB, SETTINGS, TODAY, http)


def test_openalex_journal_pagination_not_shared_between_issns():
    sub = {**SUB, "journals": [
        {"issn": "1740-1445"}, {"issn": "0140-6736"},
    ]}
    def respond(url, p):
        issn = p["filter"].split("primary_location.source.issn:")[1]
        return {"meta": {"count": 1}, "results": [oa(
            "10.1234/" + issn, "Article of " + issn)]}
    http = FakeHTTP(respond)
    out = query_journal_openalex(sub, SETTINGS, TODAY, http)
    assert len(out) == 2
    assert len(http.calls) == 2
    assert all("from_publication_date:2026-10-07" in c[1]["filter"]
               for c in http.calls)


def test_openalex_truncation_fails_with_bounded_pages():
    http = FakeHTTP(lambda url, params: {"meta": {"count": 501}, "results": []})
    with pytest.raises(IncompleteJournalScan, match="超过安全上限"):
        query_journal_openalex(SUB, SETTINGS, TODAY, http)


def test_crossref_metadata_and_preference_for_openalex_abstract():
    one = parse_crossref_journal_work(cr("10.1234/a", "Crossref title"), "1740-1445")
    assert one["csl_authors"] == [{"family": "Lee", "given": "Ada"}]
    assert one["publication_date"] == "2026-11-20"
    assert one["crossref_type"] == "journal-article"
    assert parse_crossref_journal_work({**cr("10.1234/not", "Editorial"),
        "type": "posted-content"}) is None
    two = {
        **one, "title": "OpenAlex title", "abstract": "Real indexed abstract.",
        "abstract_source": "OpenAlex", "metadata_sources": ["OpenAlex"],
    }
    both = merge_journal_records([two], [one])
    assert len(both) == 1
    assert both[0]["title"] == "OpenAlex title"
    assert both[0]["abstract"] == "Real indexed abstract."
    assert both[0]["metadata_sources"] == ["OpenAlex", "Crossref"]
    assert both[0]["csl_authors"] == one["csl_authors"]


def test_invalid_crossref_response_never_makes_fake_paper():
    assert parse_crossref_journal_work({"type": "journal-article", "DOI": ""}) is None
    assert parse_crossref_journal_work({"type": "posted-content",
        "DOI": "10.1234/a"}) is None


def test_failed_journal_source_does_not_persist_partial_scan(tmp_path, monkeypatch):
    sub = {**SUB, "enabled": True}
    config = {"settings": SETTINGS, "subscriptions": [sub]}
    date_now = datetime(2026, 11, 21, 11, tzinfo=ZoneInfo("Asia/Shanghai"))
    monkeypatch.setattr(runner, "session", lambda: object())
    def fail(_sub, _settings, _today, _http):
        raise IncompleteJournalScan("Crossref failed")
    monkeypatch.setattr(runner, "query_journal", fail)
    with pytest.raises(IncompleteJournalScan, match="Crossref failed"):
        runner.scan(config, {"version": 1, "last_delivery": {}, "papers": {}},
                    date_now, tmp_path / "state.json")
    assert not (tmp_path / "state.json").exists()


def test_complete_journal_upserts_into_state_without_extra_api_calls(tmp_path, monkeypatch):
    sub = {**SUB, "enabled": True}
    config = {"settings": SETTINGS, "subscriptions": [sub]}
    date_now = datetime(2026, 11, 21, 11, tzinfo=ZoneInfo("Asia/Shanghai"))
    monkeypatch.setattr(runner, "session", lambda: object())
    monkeypatch.setattr(runner, "query_journal", lambda *a:
                        [parse_crossref_journal_work(cr("10.1234/new", "New"), "1740-1445")])
    state = {"version": 1, "last_delivery": {}, "papers": {}}
    assert runner.scan(config, state, date_now, tmp_path / "state.json") == 1
    saved = load_state(tmp_path / "state.json")
    assert "doi:10.1234/new" in saved["papers"]
    assert saved["papers"]["doi:10.1234/new"]["paper"]["metadata_sources"] == ["Crossref"]


def test_crossref_partial_dates_do_not_fake_month_or_day():
    year_only = cr("10.1234/year", "Year", (2026,))
    month_only = cr("10.1234/month", "Month", (2026, 11))
    assert parse_crossref_journal_work(year_only)["publication_date"] == "2026"
    assert parse_crossref_journal_work(month_only)["publication_date"] == "2026-11"


def test_multiple_source_discovery_updates_existing_state_metadata():
    from digest.state import add_papers
    now = datetime(2026, 11, 21, tzinfo=ZoneInfo("Asia/Shanghai"))
    state = {"version": 1, "last_delivery": {}, "papers": {}}
    crossref = parse_crossref_journal_work(cr("10.1234/same", "Example"), "1740-1445")
    openalex = {
        "key": "doi:10.1234/same", "doi": "10.1234/same", "title": "Example",
        "abstract": "Verified indexed abstract", "abstract_source": "OpenAlex",
        "metadata_sources": ["OpenAlex"], "openalex_id": "https://openalex.org/W44",
    }
    assert add_papers(state, "journal", [crossref], now) == 1
    assert add_papers(state, "theme", [openalex], now) == 0
    record = state["papers"]["doi:10.1234/same"]
    assert record["paper"]["abstract"] == "Verified indexed abstract"
    assert record["paper"]["metadata_sources"] == ["Crossref", "OpenAlex"]
    assert set(record["subscriptions"]) == {"journal", "theme"}


def test_crossref_indexed_old_papers_never_enter_new_journal_digest():
    """Actual regression: 2021/2023 Body Image works re-indexed this week."""
    def respond(url, params):
        if "from-index-date:" in params["filter"]:
            return {"message": {"items": [
                cr("10.1016/j.bodyim.2023.04.007", "Old meta-analysis", (2023, 9, 1)),
                cr("10.1016/j.bodyim.2020.10.004", "Old weight talk study", (2021, 3, 1)),
            ], "total-results": 2}}
        return {"message": {"items": [], "total-results": 0}}
    papers = query_journal_crossref(SUB, SETTINGS, TODAY, FakeHTTP(respond))
    assert papers == []


def test_crossref_created_future_issue_and_partial_date_not_mislabeled_new():
    from digest.recency import classify_crossref
    created = {"date-parts": [[2026, 11, 20]]}
    future = {**cr("10.1016/j.bodyim.2026.102221", "Future issue", (2026, 12)),
              "created": created}
    partial = {**cr("10.1234/month", "Month only", (2026, 11)),
               "created": created}
    exact = {**cr("10.1234/online", "Online this week", (2026, 11, 19)),
             "created": created}
    old = {**cr("10.1234/old", "Old article", (2023, 9, 1)),
           "created": created}
    assert classify_crossref(future, date(2026, 11, 14), TODAY) == "recent_doi_unverified"
    assert classify_crossref(partial, date(2026, 11, 14), TODAY) == "recent_doi_unverified"
    assert classify_crossref(exact, date(2026, 11, 14), TODAY) == "recent_publication"
    assert classify_crossref(old, date(2026, 11, 14), TODAY) == "historical"
