"""Scholars are independent feeds: ALL papers, with optional transparent tags."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import yaml

from digest import __main__ as runner
from digest.state import add_papers, pending
from digest.settings import load_config
from digest.topic_tags import (
    scholar_topic_labels, annotate_scholar_topics, _phrase_found,
)

NOW = datetime(2026, 11, 22, 9, 17, tzinfo=ZoneInfo("Asia/Shanghai"))


def paper(key, title, abstract=""):
    return {
        "key": "doi:" + key, "doi": key, "title": title,
        "abstract": abstract, "journal": "Test Journal",
        "year": 2026, "publication_date": "2026-11-22",
        "authors": [{"name": "Example Author"}],
    }


def scholar():
    return {
        "id": "watched-scholar", "name": "跟踪 Example",
        "mode": "scholar", "enabled": True,
        # An old hidden query is never allowed to filter a standalone scholar.
        "query": '"body image"', 
        "scholars": [{"name": "Example Author",
                      "openalex_id": "A5023888391"}],
        "track_citations": False,
        "linked_topics": ["body-image", "quantitative-methods"],
        "topic_tags": [
            {"name": "身体意象", "keywords": ["body image", "身体意象"]},
            {"name": "心理测量", "keywords": ["psychometric", "measurement invariance"]},
        ],
        "delivery": {"frequency": "weekly", "weekday": "sunday", "time": "09:15"},
    }


def config():
    return {
        "settings": {"timezone": "Asia/Shanghai", "save_reports": False,
                     "max_detailed_papers": 4, "ai": {"synthesis_enabled": False}},
        "subscriptions": [
            scholar(),
            {"id": "body-image", "name": "身体意象与进食行为",
             "mode": "query", "query": '"body image"', "enabled": True,
             "delivery": {"frequency": "weekly", "weekday": "sunday", "time": "09:15"}},
            {"id": "quantitative-methods", "name": "心理测量方法",
             "mode": "query", "query": "psychometric", "enabled": True,
             "delivery": {"frequency": "weekly", "weekday": "sunday", "time": "09:15"}},
        ],
    }


def test_phrase_boundaries_and_multiple_independent_tags():
    assert _phrase_found("The body image flexibility scale", "Body Image")
    assert _phrase_found("Psychometric evaluation", "psychometric")
    assert _phrase_found("身体意象灵活性", "身体意象")
    assert not _phrase_found("A heart attack", "art")
    c = config()
    r = {"paper": paper("10.1/t", "Body image psychometric study"),
         "subscriptions": ["watched-scholar", "body-image", "quantitative-methods"]}
    assert scholar_topic_labels(r, c["subscriptions"][0], c["subscriptions"]) == [
        "身体意象与进食行为", "心理测量方法", "身体意象", "心理测量"]


def test_all_scholar_papers_remain_in_feed_including_other_research(monkeypatch, tmp_path):
    cfg = config()
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    topic = paper("10.1/topic", "Longitudinal Body Image", "Eating behaviors")
    other = paper("10.1/other", "Motor control in insects", "Insect neural adaptation")
    psych = paper("10.1/psych", "New measurement scale", "Psychometric validation")
    calls = []
    def fake_scholar(selected, *_args):
        calls.append(("scholar", selected["query"]))
        return [topic, other, psych]
    def fake_topic(sub, *_args):
        calls.append(("topic", sub["id"]))
        if sub["id"] == "body-image":
            return [topic]
        return []   # other topic not found through its independent scan
    monkeypatch.setattr(runner, "query_scholars", fake_scholar)
    monkeypatch.setattr(runner, "query_openalex", fake_topic)
    monkeypatch.setattr(runner, "session", lambda: object())
    runner.scan(cfg, state, NOW, tmp_path / "state.json")
    assert ("scholar", "") in calls
    assert len(state["papers"]) == 3
    assert all("watched-scholar" in r["subscriptions"]
               for r in state["papers"].values())
    assert state["papers"][topic["key"]]["scholar_topic_tags"]["watched-scholar"] == [
        "身体意象与进食行为", "身体意象"]
    assert state["papers"][psych["key"]]["scholar_topic_tags"]["watched-scholar"] == [
        "心理测量"]
    assert state["papers"][other["key"]]["scholar_topic_tags"]["watched-scholar"] == []
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    monkeypatch.setattr(runner, "apa7", lambda p: "Researcher (2026). " + p["title"])
    monkeypatch.setattr(runner, "apa7_html", lambda p: "Researcher (2026). " + p["title"])
    seen = []
    def summarize(_, papers, cfg):
        seen.extend(p["key"] for p in papers)
        return {"overview": "Scholar overview", "papers": []}
    monkeypatch.setattr(runner, "summarize", summarize)
    html, md, deliveries = runner.create_reports(cfg, state, [cfg["subscriptions"][0]], NOW)
    assert len(deliveries[0][1]) == 3
    assert "### 1." in md
    assert "研究标签：身体意象与进食行为、身体意象" in md
    assert "研究标签：心理测量" in md
    assert "研究标签：其他研究／未分类" in md
    assert "学者新论文分类：" in md
    assert "Motor control in insects" in md
    assert "scholar" not in str(state["papers"][other["key"]].get("global_delivered_at", ""))
    assert set(seen) == {topic["key"], psych["key"], other["key"]}
    assert "<script>" not in html


def test_tagging_independent_of_subscription_order_and_citation_subject():
    cfg = config()
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    target = paper("10.1/target", "Other field")
    add_papers(state, "watched-scholar", [target], NOW)
    add_papers(state, "body-image", [target], NOW)
    alert = {
        "key": "citing:W1111111111:W2222222222",
        "record_type": "citing_work",
        "title": "Unrelated physics citing paper",
        "citation_target_title": "Body image appreciation",
        "citation_work_id": "W1111111111",
        "doi": "10.1/cite", "authors": [],
    }
    add_papers(state, "watched-scholar", [alert], NOW)
    annotate_scholar_topics(state, cfg["subscriptions"])
    assert state["papers"][target["key"]]["scholar_topic_tags"]["watched-scholar"] == [
        "身体意象与进食行为"]
    assert state["papers"][alert["key"]]["scholar_topic_tags"]["watched-scholar"] == [
        "身体意象"]


def test_invalid_rule_and_self_link_are_rejected(tmp_path):
    cfg = config()
    f = tmp_path / "subs.yaml"
    f.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    assert load_config(f)["subscriptions"][0]["topic_tags"][0]["name"] == "身体意象"
    bad = config()
    bad["subscriptions"][0]["linked_topics"] = ["watched-scholar"]
    f.write_text(yaml.safe_dump(bad, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="关联"):
        load_config(f)
    bad = config()
    bad["subscriptions"][0]["topic_tags"] = [
        {"name": "Empty category", "keywords": []}]
    f.write_text(yaml.safe_dump(bad, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="学者专题标签"):
        load_config(f)
