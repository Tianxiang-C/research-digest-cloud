from datetime import datetime
import json

import pytest

from digest import editorial_priority as priority
from digest import review_digest as review


def record(key, issn="", author="", date="2026-01-01"):
    return {"paper": {"key": key, "issn": issn, "openalex_author_ids": [author],
                      "publication_date": date}, "first_seen": date}


def test_verified_quartile_priority_and_oldest_slot():
    settings = {"editorial_priority": {"enabled": True,
        "quartile_system": "JCR", "quartile_year": 2025,
        "journal_quartiles": {"1234-5678": {"quartile": 1, "system": "JCR",
            "year": 2025, "category": "Psychology", "source": "verified local dataset"}}}}
    oldest = record("old", date="2020-01-01")
    preferred = record("q1", "1234-5678", date="2026-01-01")
    unknown = record("unknown", date="2025-01-01")
    assert priority.reorder([unknown, oldest, preferred], settings, [], {})[:2] == [preferred, oldest]
    assert priority.score(unknown["paper"], settings, set(), {}) == 0


def test_openalex_metrics_and_tracked_author_are_distinct_from_quartiles():
    settings = {"editorial_priority": {"enabled": True}}
    p = {"openalex_author_ids": ["A123"], "openalex_source_id": "S123"}
    assert priority.score(p, settings, {"A123"}, {}) == 5
    assert priority.score(p, settings, set(), {"S123":{"2yr_mean_citedness": 5},
                                               "A123":{"h_index": 40}}) == 3.5


def test_merge_citing_work_with_same_doi_and_preserve_context():
    a = {"key":"a", "doi":"10.1234/test", "title":"Topic", "year":2025,
         "authors":[{"family":"Example"}], "journal":"Example Journal"}
    b = dict(a, key="citing:a:b", record_type="citing_work",
             citation_scholar="Scholar", citation_target_title="Prior work")
    items, events = review.prepare([({}, [a,b], {"papers":[]})])
    assert len(items) == 1 and not events
    assert items[0]["contexts"] == [("Scholar", "Prior work")]
    assert b["record_type"] == "citing_work"


def test_review_rejects_invented_or_omitted_ids():
    items = [{"ref":"R1","note":{"summary":"研究关注身体意象","evidence_level":"摘要级"}},
             {"ref":"R2","note":{"summary":"研究关注进食行为","evidence_level":"摘要级"}}]
    valid = {"sentences":[{"text":"现有研究关注身体意象和进食行为","refs":["R1","R2"]}]}
    assert review.validate(json.dumps(valid), items) == valid
    for refs in [["R1"],["R1","R3"]]:
        with pytest.raises(ValueError):
            review.validate(json.dumps({"sentences":[{"text":"现有研究关注身体意象和进食行为","refs":refs}]}),items)


def test_reference_only_fallback_is_honest_and_one_bibliography():
    p = {"key":"a","title":"Topic","year":2025,"authors":[{"family":"Example"}],
         "apa7":"Example. (2025). Topic.","apa7_html":"Example. (2025). Topic."}
    h,m = review.render_review([({},[p],{"papers":[]})], datetime(2026,1,1),{},
                               title_prefix="日报",use_ai=False)
    assert "综合未生成" in m and "Example，2025" in m
    assert "未据此推断研究结果" in m and m.count("Example. (2025). Topic.") == 1
    assert "参考文献（APA 7）" in h


def test_citing_paper_actual_date_and_source_are_preserved():
    p = {"key":"citing:a:b","record_type":"citing_work","source_type":"citing_work",
         "citing_source_type":"journal","publication_date":"2026-12-01",
         "citing_paper_publication_date":"2024-02-01","journal":"Example Journal"}
    normalized = review.as_article(p)
    assert normalized["publication_date"] == "2024-02-01"
    assert normalized["source_type"] == "journal"
    assert p["publication_date"] == "2026-12-01"


def test_daily_review_uses_real_citing_papers_and_one_global_summary(monkeypatch):
    from digest import dual_delivery as dual
    from digest import daily_ai
    a = {"key":"a","title":"Topic A","year":2025,"authors":[{"family":"Example"}],
         "journal":"Example Journal","abstract":"Sample abstract"}
    b = dict(a, key="citing:a:b", title="Topic B", record_type="citing_work",
             source_type="citing_work", citing_source_type="journal",
             citation_scholar="Scholar", citation_target_title="Prior work")
    subs = [{"id":"one","name":"First"}, {"id":"two","name":"Second"}]
    chosen = {"one":[{"paper":a,"subscriptions":["one"]}],
              "two":[{"paper":b,"subscriptions":["two"]}]}
    cfg = {"settings":{"dual_delivery":{"review_style":True,"daily_ai_enabled":True}}}
    monkeypatch.setattr(dual,"apa7",lambda p:"APA "+p["title"])
    monkeypatch.setattr(dual,"apa7_html",lambda p:"APA "+p["title"])
    monkeypatch.setattr(dual,"labels_for_paper",lambda *_:None)
    calls=[]
    def notes(sub, papers, cfg, **kwargs):
        calls.append(papers)
        return {"papers":[{"key":p["key"],"summary":"研究关注身体意象",
                           "evidence_level":"摘要级"} for p in papers]}
    monkeypatch.setattr(daily_ai,"summarize_daily",notes)
    def synth(system,prompt,cfg,**kwargs):
        return kwargs["validate"](json.dumps({"sentences":[{"text":"这些研究共同关注身体意象",
                                                             "refs":["R1","R2"]}]}))
    monkeypatch.setattr(review,"generate",synth)
    h,m=dual.render_daily(chosen,subs,datetime(2026,1,1),cfg["settings"],
                          dual.options(cfg["settings"]),cfg=cfg,use_ai=True)
    assert len(calls)==1 and len(calls[0])==2
    assert all(p.get("record_type")!="citing_work" for p in calls[0])
    assert "这些研究共同关注身体意象" in m
    assert "Prior work" in m and "发表时间可能更早" in m
    assert m.count("## 参考文献（APA 7）")==1
    assert "APA Topic A" in m and "APA Topic B" in m
    assert "###" not in m


def test_missing_quartile_system_is_not_verified():
    settings={"editorial_priority":{"enabled":True,"journal_quartiles":{
        "1234-5678":{"quartile":1,"source":"Unknown","category":"Unknown"}}}}
    assert priority.score({"issn":"1234-5678"},settings,set(),{})==0


def test_editorial_preview_overrides_only_in_memory_and_never_sends(monkeypatch, tmp_path):
    from copy import deepcopy
    from digest import dual_delivery as dual
    from scripts import public_digest_runtime as runtime
    cfg = {"settings": {"dual_delivery": {"review_style": False}, "save_reports": False},
           "subscriptions": [{"id": "a", "name": "A"}]}
    state = {"papers": {}}
    original = deepcopy(cfg)
    original_state = deepcopy(state)
    chosen = {"a": [record("sample")]}
    monkeypatch.setattr(dual, "select_daily", lambda s, subs, cap, settings: (
        chosen if settings["editorial_priority"]["enabled"] else pytest.fail("priority disabled")))
    def render(*args, **kwargs):
        settings = args[3]
        assert settings["dual_delivery"]["review_style"]
        assert settings["dual_delivery"]["daily_ai_enabled"]
        assert kwargs["use_ai"]
        return "<p>preview</p>", "preview"
    monkeypatch.setattr(dual, "render_daily", render)
    monkeypatch.setattr("digest.mail.deliver", lambda *a, **k: pytest.fail("SMTP called"))
    monkeypatch.setattr(dual, "save_state", lambda *a, **k: pytest.fail("state saved"))
    dual.run_dual(cfg, state, datetime(2026,1,1), cfg["subscriptions"],
                  tmp_path/"state.json", tmp_path/"reports", "preview-editorial")
    assert cfg == original and state == original_state
    assert len(list((tmp_path/"reports").glob("preview-editorial-*.md"))) == 1
    assert "preview-editorial" in runtime.NON_SENDING_MODES
    assert "preview-editorial" in runtime.ALLOWED_MODES
