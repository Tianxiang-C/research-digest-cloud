"""Multi-source topics: union, provenance, optional per-source filtering, and legacy state."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import yaml
import pytest

from digest import __main__ as runner
from digest import multi
from digest.settings import load_config
from digest.state import add_papers, pending, mark_delivered

NOW = datetime(2026, 11, 22, 9, 17, tzinfo=ZoneInfo("Asia/Shanghai"))


def sources():
    return [
        {"id": "keywords", "name": "身体意象检索", "type": "query", "enabled": True,
         "query": '"body image"', "journals": [], "scholars": []},
        {"id": "journals", "name": "Body Image 全刊", "type": "journal", "enabled": True,
         "query": "", "journals": [{"name": "Body Image", "issn": "1740-1445"}],
         "scholars": []},
        {"id": "authors", "name": "重点学者", "type": "scholar", "enabled": True,
         "query": '"body image"', "journals": [],
         "scholars": [{"name": "Researcher", "openalex_id": "A5023888391"}],
         "track_citations": True, "track_citing_papers": False},
    ]


def topic():
    return {"id": "body-image", "name": "身体意象与饮食", "mode": "multi",
            "enabled": True, "sources": sources(),
            "delivery": {"frequency": "weekly", "weekday": "sunday", "time": "09:15"}}


def paper(doi):
    return {"key": "doi:" + doi, "doi": doi, "title": "Example " + doi,
            "journal": "Body Image", "year": 2026, "publication_date": "2026-11-20",
            "abstract": "An abstract of a research article.",
            "authors": [{"name": "Researcher A"}]}


def test_multi_topic_scans_sources_and_makes_a_union_with_one_ai_card(tmp_path, monkeypatch):
    sub = topic()
    cfg = {"settings": {"timezone": "Asia/Shanghai", "save_reports": False,
                        "max_detailed_papers": 3, "ai": {"synthesis_enabled": False}},
           "subscriptions": [sub]}
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    seen = []
    def query(source, settings, date, http):
        assert source["mode"] == "query"
        seen.append(("query", source["query"]))
        return [paper("10.1234/shared"), paper("10.1234/topic")]
    def journal(source, settings, date, http):
        assert source["mode"] == "journal" and not source["query"]
        seen.append(("journal", source["journals"][0]["issn"]))
        return [paper("10.1234/shared"), paper("10.1234/journal")]
    def scholar(source, settings, state, time, http):
        assert source["id"] == "body-image::authors"
        assert source["query"] == '"body image"'
        seen.append(("scholar", source["query"]))
        return [paper("10.1234/shared"), paper("10.1234/scholar")]
    monkeypatch.setattr(multi, "query_openalex", query)
    monkeypatch.setattr(multi, "query_journal", journal)
    monkeypatch.setattr(multi, "query_scholars", scholar)
    monkeypatch.setattr(runner, "session", lambda: object())
    assert runner.scan(cfg, state, NOW, tmp_path / "state.json") == 4
    assert [x[0] for x in seen] == ["query", "journal", "scholar"]
    assert len(state["papers"]) == 4
    record = state["papers"]["doi:10.1234/shared"]
    assert record["subscriptions"] == ["body-image"]
    assert record["source_matches"]["body-image"] == [
        "keywords", "journals", "authors"]
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    monkeypatch.setattr(runner, "apa7", lambda p: "A. (2026). " + p["title"])
    monkeypatch.setattr(runner, "apa7_html", lambda p: "A. (2026). " + p["title"])
    summarized = []
    def summarize(sub, papers, cfg):
        summarized.extend(p["key"] for p in papers)
        return {"overview": "本期结果", "papers": []}
    monkeypatch.setattr(runner, "summarize", summarize)
    html, md, planned = runner.create_reports(cfg, state, [sub], NOW)
    assert len(planned) == 1 and len(planned[0][1]) == 4
    assert md.count("命中来源：身体意象检索、Body Image 全刊、重点学者") == 1
    assert sum("Example 10.1234/shared" in line for line in md.splitlines()
               if line.startswith("### ")) == 1
    assert len(summarized) <= 3
    assert "来源" in html
    # Preview is never a successful email receipt.
    assert all(not r.get("global_delivered_at") for r in state["papers"].values())
    mark_delivered(state, planned[0][1], NOW, {"body-image"})
    assert pending(state, "body-image") == []


def test_journal_source_keyword_option_uses_intersection_without_affecting_other_sources(monkeypatch):
    sub = topic()
    sub["sources"] = [
        {"id": "journal-filter", "type": "journal", "enabled": True,
         "name": "主题限定期刊", "query": '"body appreciation"',
         "journals": [{"name": "Body Image", "issn": "1740-1445"}]},
        {"id": "journal-all", "type": "journal", "enabled": True,
         "name": "完整期刊", "query": "",
         "journals": [{"name": "Body Image", "issn": "1740-1445"}]},
    ]
    called = []
    def journal(source, *_):
        called.append((source["mode"], source["query"]))
        return [paper("10.1234/shared")]
    monkeypatch.setattr(multi, "query_journal", journal)
    pairs = multi.search_topic_sources(sub, {"lookback_days": 45},
                                       {"papers": {}}, NOW, object())
    assert called == [("both", '"body appreciation"'), ("journal", "")]
    assert len(pairs) == 2


def test_inactive_source_not_queried_and_legacy_id_state_preserved(tmp_path, monkeypatch):
    sub = topic()
    sub["sources"][2]["enabled"] = False
    existing = {"version": 1, "papers": {}, "last_delivery": {}}
    add_papers(existing, "body-image", [paper("10.1234/old")], NOW)
    mark_delivered(existing, ["doi:10.1234/old"], NOW, {"body-image"})
    monkeypatch.setattr(multi, "query_openalex",
                        lambda *_: [paper("10.1234/old"), paper("10.1234/new")])
    monkeypatch.setattr(multi, "query_journal",
                        lambda *_: [paper("10.1234/new")])
    monkeypatch.setattr(multi, "query_scholars",
                        lambda *_: (_ for _ in ()).throw(AssertionError("disabled scholar queried")))
    monkeypatch.setattr(runner, "session", lambda: object())
    runner.scan({"settings": {}, "subscriptions": [sub]},
                existing, NOW + timedelta(days=1), tmp_path / "state.json")
    assert "doi:10.1234/old" in existing["papers"]
    assert pending(existing, "body-image") == [existing["papers"]["doi:10.1234/new"]]
    assert existing["papers"]["doi:10.1234/new"]["source_matches"]["body-image"] == [
        "keywords", "journals"]


def test_multi_validation_and_legacy_config_can_coexist(tmp_path):
    good = {"settings": {}, "subscriptions": [
        topic(),
        {"id": "legacy", "name": "旧版关键词", "enabled": True,
         "mode": "query", "query": '"eating disorder"',
         "delivery": {"frequency": "daily", "time": "09:15"}}
    ]}
    file = tmp_path / "config.yaml"
    file.write_text(yaml.safe_dump(good, allow_unicode=True), encoding="utf-8")
    assert load_config(file)["subscriptions"][0]["sources"][0]["id"] == "keywords"
    broken = yaml.safe_load(file.read_text(encoding="utf-8"))
    broken["subscriptions"][0]["sources"][1]["journals"] = []
    file.write_text(yaml.safe_dump(broken, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="期刊来源"):
        load_config(file)


def test_scan_source_error_does_not_write_partial_state(tmp_path, monkeypatch):
    sub = topic()
    cfg = {"settings": {}, "subscriptions": [sub]}
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    monkeypatch.setattr(runner, "session", lambda: object())
    monkeypatch.setattr(multi, "query_openalex", lambda *_: [paper("10.1234/a")])
    def failure(*_):
        raise RuntimeError("source API unavailable")
    monkeypatch.setattr(multi, "query_journal", failure)
    path = tmp_path / "state.json"
    with pytest.raises(RuntimeError, match="source API"):
        runner.scan(cfg, state, NOW, path)
    assert not path.exists()  # Never persist a partial multi-source scan.



def test_multi_source_citation_growth_replaces_unsent_prior_alert(monkeypatch):
    """Scholar snapshots use source IDs, but pending delivery belongs to topic ID."""
    from digest import scholar as scholar_module
    sub = topic()
    sub["sources"] = [sub["sources"][2]]
    state = {"version": 1, "papers": {}, "last_delivery": {},
             "scholar_tracking": {
                 "body-image::authors": {"A5023888391": {"W1234567890": 10}}
             }}
    old = {
        "key": "citation:W1234567890:10",
        "record_type": "citation_growth",
        "citation_work_id": "W1234567890",
        "citation_from_count": 8, "citation_to_count": 10,
        "title": "Existing citation growth", "publication_date": "2026-11-20",
        "doi": "", "authors": [],
    }
    add_papers(state, "body-image", [old], NOW, source_id="authors")
    monkeypatch.setattr(scholar_module, "_recent_works", lambda *_: [])
    raw = {"id": "https://openalex.org/W1234567890",
           "title": "Research by monitored author",
           "cited_by_count": 12, "publication_date": "2025-01-02",
           "publication_year": 2025, "type": "article"}
    monkeypatch.setattr(scholar_module, "_request",
                        lambda *args: {"meta": {"count": 1}, "results": [raw]})
    pairs = multi.search_topic_sources(sub, {"lookback_days": 45}, state,
                                       NOW + timedelta(days=1), object())
    events = pairs[0][1]
    assert len(events) == 1
    assert events[0]["citation_from_count"] == 8
    assert events[0]["citation_to_count"] == 12
    assert "citation:W1234567890:10" not in state["papers"]
    add_papers(state, "body-image", events, NOW + timedelta(days=1),
               source_id="authors")
    assert len(pending(state, "body-image")) == 1
    assert pending(state, "body-image")[0]["paper"]["citation_delta"] == 4
