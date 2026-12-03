"""New scholar papers and citation count growth, including safe baseline behavior."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from digest.scholar import normalize_author_id, query_scholars
from digest.state import add_papers, mark_delivered, pending

NOW = datetime(2026, 11, 22, 9, 17, tzinfo=ZoneInfo("Asia/Shanghai"))
AUTHOR = "A5023888391"
WORK = "W1234567890"


class Response:
    def __init__(self, body):
        self.body = body
    def raise_for_status(self): pass
    def json(self): return self.body


class HTTP:
    def __init__(self, citing=8):
        self.calls = []
        self.citing = citing
    def get(self, url, params, timeout):
        self.calls.append(params)
        base = {"id": "https://openalex.org/" + WORK,
                "title": "Longitudinal body image and eating",
                "doi": "https://doi.org/10.1234/scholar",
                "type": "article",
                "publication_year": 2026,
                "publication_date": "2026-11-20",
                "cited_by_count": self.citing,
                "authorships": [{"author": {"display_name": "Professor Test"}}]}
        if "from_publication_date:" in params["filter"]:
            return Response({"meta": {"count": 1}, "results": [base]})
        return Response({"meta": {"count": 1}, "results": [base]})


def test_valid_author_identity():
    assert normalize_author_id("https://openalex.org/a5023888391/") == AUTHOR
    import pytest
    with pytest.raises(ValueError):
        normalize_author_id("Professor Test")


def test_initial_scan_baselines_citations_without_fake_new_alert():
    http = HTTP(8)
    state = {"version": 1, "last_delivery": {}, "papers": {}}
    sub = {"id": "scholar", "scholars": [{"name": "Professor Test",
                                         "openalex_id": AUTHOR}], "track_citations": True}
    result = query_scholars(sub, {"lookback_days": 45}, state, NOW, http=http)
    assert len(result) == 1
    assert result[0]["key"] == "doi:10.1234/scholar"
    assert state["scholar_tracking"]["scholar"][AUTHOR][WORK] == 8
    assert any("from_publication_date:" in call["filter"] for call in http.calls)


def test_later_citation_increase_and_pending_coalescing():
    state = {"version": 1, "last_delivery": {}, "papers": {}}
    sub = {"id": "scholar", "scholars": [{"name": "Professor Test",
                                         "openalex_id": AUTHOR}], "track_citations": True}
    query_scholars(sub, {"lookback_days": 45}, state, NOW, http=HTTP(8))
    second = NOW + timedelta(days=1)
    result = query_scholars(sub, {"lookback_days": 45}, state, second, http=HTTP(10))
    alert = next(x for x in result if x["record_type"] == "citation_growth")
    assert alert["citation_delta"] == 2
    assert alert["citation_to_count"] == 10
    add_papers(state, "scholar", [alert], second)
    assert len([r for r in pending(state, "scholar")
                if r["paper"].get("record_type") == "citation_growth"]) == 1
    third = NOW + timedelta(days=2)
    result = query_scholars(sub, {"lookback_days": 45}, state, third, http=HTTP(12))
    newest = next(x for x in result if x["record_type"] == "citation_growth")
    assert newest["citation_delta"] == 4
    assert newest["citation_from_count"] == 8
    assert not state["papers"]  # old unsent event retired
    add_papers(state, "scholar", [newest], third)
    mark_delivered(state, [newest["key"]], third, {"scholar"})
    assert pending(state, "scholar") == []
    fourth = NOW + timedelta(days=3)
    result = query_scholars(sub, {"lookback_days": 45}, state, fourth, http=HTTP(13))
    followup = next(x for x in result if x["record_type"] == "citation_growth")
    assert followup["citation_delta"] == 1
    assert followup["citation_from_count"] == 12


def test_no_citation_events_if_disabled():
    sub = {"id": "scholar", "scholars": [{"name": "X", "openalex_id": AUTHOR}],
           "track_citations": False}
    state = {"papers": {}}
    result = query_scholars(sub, {"lookback_days": 45}, state, NOW, http=HTTP())
    assert len(result) == 1
    assert "scholar_tracking" not in state


def test_scholar_digest_citation_card_is_not_fabricated_as_new_paper(tmp_path, monkeypatch):
    from digest import __main__ as runner
    from digest.state import global_delivery_at

    scholar = {"id": "scholar", "name": "被引学者动态", "enabled": True,
               "mode": "scholar", "scholars": [{"name": "Professor Test",
               "openalex_id": AUTHOR}], "track_citations": True,
               "delivery": {"frequency": "weekly", "weekday": "sunday", "time": "09:15"}}
    settings = {"max_detailed_papers": 3, "save_reports": False,
                "require_abstract_for_details": True,
                "exclude_non_articles_from_details": True,
                "affiliation_enrichment": {"enabled": False},
                "ai": {"synthesis_enabled": False}}
    config = {"settings": settings, "subscriptions": [scholar]}
    paper = {"key": "doi:10.1234/scholar", "doi": "10.1234/scholar",
             "title": "New scholar paper", "journal": "Body Image",
             "year": 2026, "publication_date": "2026-11-20",
             "abstract": "A new article discussing longitudinal body image associations.",
             "authors": [{"name": "Professor Test"}]}
    citation = {"key": "citation:W1234567890:10", "title": "Older study",
                "record_type": "citation_growth", "source_type": "citation_growth",
                "citation_target_title": "Older study",
                "citation_work_id": WORK, "citation_scholar": "Professor Test",
                "citation_from_count": 8, "citation_to_count": 10,
                "citation_delta": 2, "publication_date": "2026-11-22", "year": 2026,
                "journal": "Example Journal", "doi": "10.1234/older", "abstract": ""}
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    add_papers(state, "scholar", [paper, citation], NOW)
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    monkeypatch.setattr(runner, "apa7", lambda p: "Fake APA for new scholar paper")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "Fake APA for new scholar paper")
    seen = []
    def fake_summarize(sub, papers, cfg):
        seen.extend(p["key"] for p in papers)
        return {"overview": "近期监测学者的新论文。",
                "papers": [{"key": p["key"], "summary": "概述",
                "method": "方法", "findings": "发现", "limitations": "局限"} for p in papers]}
    monkeypatch.setattr(runner, "summarize", fake_summarize)
    html, md, deliveries = runner.create_reports(config, state, [scholar], NOW)
    assert seen == [paper["key"]]
    assert "被引动态" in html and "OpenAlex 被引计数：8 → 10（+2）" in md
    assert "不代表已核实具体新增施引论文" in md
    assert "Fake APA for new scholar paper" in md
    assert md.count("Fake APA for new scholar paper") == 1
    assert len(deliveries) == 1 and len(deliveries[0][1]) == 2
    assert all(not global_delivery_at(r) for r in state["papers"].values())
    mark_delivered(state, deliveries[0][1], NOW, {"scholar"})
    assert pending(state, "scholar") == []


def test_scholar_scan_routes_to_author_monitor_not_generic_topic(monkeypatch, tmp_path):
    from digest import __main__ as runner
    now = NOW
    sub = {"id": "scholar", "name": "被引学者动态", "enabled": True, "mode": "scholar",
           "scholars": [{"name": "Professor Test", "openalex_id": AUTHOR}],
           "track_citations": True}
    config = {"settings": {"timezone": "Asia/Shanghai"},
              "subscriptions": [sub]}
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    p = {"key": "doi:10.1234/one", "title": "An author's new study",
         "doi": "10.1234/one", "publication_date": "2026-11-21"}
    monkeypatch.setattr(runner, "session", lambda: object())
    calls = []
    def author_query(selected, settings, mutable_state, when, http):
        calls.append(selected["id"])
        return [p]
    monkeypatch.setattr(runner, "query_scholars", author_query)
    monkeypatch.setattr(runner, "query_openalex", lambda *a: (_ for _ in ()).throw(
        AssertionError("scholar must not use topic text search")))
    result = runner.scan(config, state, now, tmp_path / "state.json")
    assert result == 1 and calls == ["scholar"]
    assert state["papers"][p["key"]]["subscriptions"] == ["scholar"]
