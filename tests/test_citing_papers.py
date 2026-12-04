"""Verified citing-paper discovery: DOI, relationship, dates, baseline and dedupe."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from digest import __main__ as runner
from digest.scholar import query_scholars
from digest.state import add_papers, mark_delivered, pending

NOW = datetime(2026, 11, 22, 9, 17, tzinfo=ZoneInfo("Asia/Shanghai"))
AUTHOR = "A5023888391"
TARGET = "W1234567890"


def cited_work():
    return {"id": "https://openalex.org/" + TARGET,
            "title": "Earlier body-image research", "publication_year": 2019,
            "publication_date": "2019-01-01", "type": "article",
            "cited_by_count": 2,
            "doi": "https://doi.org/10.1234/target"}


def citing(work_id, *, date="2021-04-05", link=True):
    return {"id": "https://openalex.org/" + work_id,
            "title": "An independent research paper " + work_id,
            "publication_date": date, "publication_year": int(date[:4]),
            "type": "article", "doi": "https://doi.org/10.1234/" + work_id.lower(),
            "primary_location": {"source": {"display_name": "Example Journal",
                                            "type": "journal"}},
            "referenced_works": (
                ["https://openalex.org/" + TARGET] if link else []),
            "authorships": [{"author": {"display_name": "Sample Author"}}]}


class Response:
    def __init__(self, body):
        self.body = body
    def raise_for_status(self): pass
    def json(self): return self.body


class HTTP:
    def __init__(self, refs, count_override=None):
        self.refs = refs
        self.count_override = count_override
        self.calls = []
    def get(self, url, params, timeout):
        self.calls.append(dict(params))
        if params.get("filter", "").startswith("cites:"):
            return Response({"meta": {"count": self.count_override
                                    if self.count_override is not None else len(self.refs)},
                             "results": self.refs})
        if "from_publication_date:" in params["filter"]:
            return Response({"meta": {"count": 0}, "results": []})
        return Response({"meta": {"count": 1}, "results": [cited_work()]})


def config():
    return {"id": "scholar", "name": "Scholar citations",
            "scholars": [{"name": "Professor Test", "openalex_id": AUTHOR}],
            "track_citations": False, "track_citing_papers": True}


def settings():
    return {"lookback_days": 45, "scholar_max_cited_works": 50,
            "scholar_max_citing_targets": 1,
            "scholar_max_citing_per_work": 100}


def test_exact_citing_work_links_are_baselined_then_reported_once():
    state = {"version": 1, "last_delivery": {}, "papers": {}}
    known = citing("W3000000001")
    fresh = citing("W3000000002", date="2020-01-02")
    sub = config()
    first = query_scholars(sub, settings(), state, NOW, http=HTTP([known]))
    assert first == []
    assert state["scholar_citing_seen"]["scholar"][AUTHOR][TARGET] == ["W3000000001"]
    second = query_scholars(sub, settings(), state, NOW + timedelta(days=1),
                            http=HTTP([known, fresh]))
    assert len(second) == 1
    event = second[0]
    assert event["record_type"] == "citing_work"
    assert event["key"] == "citing:W1234567890:W3000000002"
    assert event["citation_target_title"] == "Earlier body-image research"
    assert event["citing_paper_publication_date"] == "2020-01-02"
    assert event["citation_detected_on"] == "2026-11-23"
    assert event["doi"] == "10.1234/w3000000002"
    add_papers(state, "scholar", second, NOW + timedelta(days=1))
    assert len(pending(state, "scholar")) == 1
    mark_delivered(state, [event["key"]], NOW + timedelta(days=1), {"scholar"})
    assert pending(state, "scholar") == []
    assert query_scholars(sub, settings(), state, NOW + timedelta(days=2),
                          http=HTTP([known])) == []
    assert query_scholars(sub, settings(), state, NOW + timedelta(days=3),
                          http=HTTP([known, fresh])) == []


def test_never_invent_relation_from_incomplete_query():
    state = {"version": 1, "last_delivery": {}, "papers": {}}
    sub = config()
    known = citing("W3000000001")
    query_scholars(sub, settings(), state, NOW, http=HTTP([known]))
    other = citing("W3000000003", link=False)
    assert query_scholars(sub, settings(), state, NOW + timedelta(days=1),
                          http=HTTP([known, other])) == []


def test_over_limit_does_not_set_false_partial_baseline():
    state = {"version": 1, "last_delivery": {}, "papers": {}}
    sub = config()
    result = query_scholars(sub, settings(), state, NOW,
                            http=HTTP([citing("W3000000001")], count_override=125))
    assert result == []
    assert TARGET not in state["scholar_citing_seen"]["scholar"][AUTHOR]


def test_citing_card_displays_publication_date_and_never_ai_summarizes(monkeypatch):
    source = citing("W3000000002")
    event = {
        **source, "key": "citing:W1234567890:W3000000002",
        "record_type": "citing_work", "citation_target_title": "Older research",
        "citation_scholar": "Professor Test", "citation_work_id": TARGET,
        "citing_work_id": "W3000000002", "citation_detected_on": "2026-11-22",
        "citing_paper_publication_date": "2021-04-05",
        "publication_date": "2026-11-22",
        "doi": "10.1234/w3000000002", "journal": "Example Journal",
        "year": 2021, "title": "Article that cites older research",
        "authors": [{"name": "Sample Author"}],
    }
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    add_papers(state, "scholar", [event], NOW)
    sub = {"id": "scholar", "name": "Scholar", "enabled": True}
    cfg = {"settings": {"save_reports": False, "require_abstract_for_details": True,
                        "exclude_non_articles_from_details": True},
           "subscriptions": [sub]}
    monkeypatch.setattr(runner, "summarize", lambda *args: (_ for _ in ()).throw(
        AssertionError("Citation relationship is not a new study to summarize")))
    monkeypatch.setattr(runner, "enrich_crossref", lambda *args: (_ for _ in ()).throw(
        AssertionError("A citing relationship event must not be reclassified")))
    monkeypatch.setattr(runner, "apa7", lambda paper: "Example (2021). A cited paper.")
    monkeypatch.setattr(runner, "apa7_html", lambda paper: "Example (2021). A cited paper.")
    html, md, sent = runner.create_reports(cfg, state, [sub], NOW)
    assert "首次发现的施引论文" in html
    assert "Earlier" not in html
    assert "Older research" in md
    assert "施引论文发表日期：2021-04-05" in md
    assert "首次发现引用关系：2026-11-22" in md
    assert "新增施引论文" not in md  # do not confuse detection with publication
    assert sent[0][1] == [event["key"]]


def test_recent_window_tracks_highly_cited_work_and_silently_baselines():
    from digest.scholar import _recent_citing_updates
    state = {"papers": {}, "scholar_tracking": {"scholar": {AUTHOR: {TARGET: 5000}}}}
    opts = {"scholar_citing_strategy":"recent_window"}
    known = citing("W3000000001",date="2026-11-20")
    fresh = citing("W3000000002",date="2026-11-21")
    first = HTTP([known])
    assert _recent_citing_updates(first, AUTHOR, "Test", opts, state, "scholar", NOW)==[]
    assert "from_publication_date:2026-08-24" in first.calls[0]["filter"]
    second = _recent_citing_updates(HTTP([known,fresh]),AUTHOR,"Test",opts,state,"scholar",NOW+timedelta(days=1))
    assert len(second)==1 and second[0]["citing_paper_publication_date"]=="2026-11-21"
    assert second[0]["citation_detected_on"]=="2026-11-23"
    assert second[0]["record_type"]=="citing_work"
    assert _recent_citing_updates(HTTP([known,fresh]),AUTHOR,"Test",opts,state,"scholar",NOW+timedelta(days=2))==[]


def test_recent_window_incomplete_or_unverified_response_does_not_advance():
    from digest.scholar import _recent_citing_updates
    state = {"papers": {}, "scholar_tracking": {"scholar": {AUTHOR: {TARGET: 5000}}}}
    opts = {}
    known = citing("W3000000001",date="2026-11-20")
    invalid = citing("W3000000002",date="2026-11-21",link=False)
    _recent_citing_updates(HTTP([known]),AUTHOR,"Test",opts,state,"scholar",NOW)
    for http in (HTTP([known],count_override=101),HTTP([known,invalid]),HTTP([known,known])):
        assert _recent_citing_updates(http,AUTHOR,"Test",opts,state,"scholar",NOW)==[]
        assert state["scholar_recent_citing_seen"]["scholar"][AUTHOR][TARGET]==["W3000000001"]


def test_recent_window_strategy_is_explicit_and_old_receipts_are_not_replayed():
    class HighHTTP(HTTP):
        def get(self,url,params,timeout):
            if params["filter"].startswith("cites:"):
                return super().get(url,params,timeout)
            self.calls.append(dict(params))
            if "from_publication_date:" in params["filter"]:
                return Response({"meta":{"count":0},"results":[]})
            raw=cited_work()
            raw["cited_by_count"]=5000
            return Response({"meta":{"count":1},"results":[raw]})
    known=citing("W3000000001",date="2026-11-20")
    fresh=citing("W3000000002",date="2026-11-21")
    state={"papers":{}}
    opts={**settings(),"scholar_citing_strategy":"recent_window"}
    assert query_scholars(config(),opts,state,NOW,http=HighHTTP([known]))==[]
    state["papers"]["citing:"+TARGET+":W3000000002"]={"paper":{"key":"existing"}}
    assert query_scholars(config(),opts,state,NOW+timedelta(days=1),http=HighHTTP([known,fresh]))==[]
    assert "scholar_citing_seen" not in state


def test_real_citing_preview_uses_verified_samples_without_state_mutation(monkeypatch,tmp_path):
    from copy import deepcopy
    from digest import citing_preview
    state={"papers":{"existing":{"paper":{"key":"existing"}}}}
    old=deepcopy(state)
    sub=config()
    cfg={"settings":{},"subscriptions":[sub]}
    raw=cited_work()
    raw["authorships"]=[{"author":{"id":"https://openalex.org/"+AUTHOR}}]
    class PreviewHTTP(HTTP):
        def get(self,url,params,timeout):
            if params["filter"].startswith("cites:"):
                return super().get(url,params,timeout)
            return Response({"meta":{"count":1},"results":[raw]})
    seen=[]
    def fake_render(chosen,subs,now,settings,opts,**kwargs):
        seen.extend(r["paper"] for r in chosen["citation-preview"])
        assert kwargs["cfg"]["_citation_preview"]["selected"]==1
        return "<p>test</p>","test"
    monkeypatch.setattr(citing_preview,"render_daily",fake_render)
    stats=citing_preview.run_preview(cfg,state,NOW,tmp_path,http=PreviewHTTP([citing("W3000000001",date="2026-11-20")]))
    assert state==old and cfg["settings"]=={}
    assert stats=={"scholars":1,"targets_checked":1,"targets_complete":1,"relations":1,"selected":1}
    assert seen[0]["citation_work_id"]==TARGET
    assert len(list(tmp_path.glob("preview-citing-*.md")))==1
