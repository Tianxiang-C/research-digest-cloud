"""v0.8.6 regressions: complete discovery, scan cadence, fair queues, journal labels."""
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from digest import __main__ as runner
from digest.schedule import should_scan
from digest.source import IncompleteTopicScan, query_openalex
from digest.state import (
    add_papers, balanced_pending, mark_delivered,
    pending, refresh_backlog, save_state,
)
from digest.topic_tags import annotate_scholar_topics, labels_for_paper

TZ = ZoneInfo("Asia/Shanghai")
NOW = datetime(2026, 11, 23, 9, 17, tzinfo=TZ)


def work(i):
    return {
        "id": "https://openalex.org/W" + str(1234567890 + i),
        "doi": f"https://doi.org/10.1234/paper-{i}",
        "title": "Body image paper " + str(i),
        "type": "article", "publication_year": 2026,
        "publication_date": "2026-11-20",
    }


class Response:
    def __init__(self, body):
        self.body = body
    def raise_for_status(self): pass
    def json(self): return self.body


class OA:
    def __init__(self, count, *, include_meta=True):
        self.count = count
        self.include_meta = include_meta
        self.calls = []
    def get(self, url, params, timeout):
        self.calls.append(dict(params))
        offset = (params["page"] - 1) * params["per_page"]
        items = [work(i) for i in range(offset, min(
            self.count, offset + params["per_page"]))]
        result = {"results": items}
        if self.include_meta:
            result["meta"] = {"count": self.count}
        return Response(result)


def topic():
    return {"id": "body-image", "name": "Body Image", "mode": "query",
            "query": '"body image"', "enabled": True}


def settings(limit, pages=3):
    return {"lookback_days": 45, "max_papers_per_subscription": limit,
            "max_scan_pages": pages}


def test_broad_search_raises_instead_of_discarding_matches():
    http = OA(41)
    with pytest.raises(IncompleteTopicScan, match="41"):
        query_openalex(topic(), settings(40), date(2026, 11, 23), http)
    assert len(http.calls) == 1


def test_keyword_query_paginates_all_results_below_cap():
    http = OA(130)
    papers = query_openalex(topic(), settings(200), date(2026, 11, 23), http)
    assert len(papers) == len(set(x["key"] for x in papers)) == 130
    assert len(http.calls) == 2
    assert http.calls[0]["per_page"] == 100
    assert http.calls[1]["per_page"] == 100


def test_query_unknown_count_and_full_last_page_is_rejected():
    http = OA(55, include_meta=False)
    with pytest.raises(IncompleteTopicScan, match="无法确认全部"):
        query_openalex(topic(), settings(40, pages=1), date(2026, 11, 23), http)


def test_query_page_limit_with_explicit_count_is_rejected():
    http = OA(160)
    with pytest.raises(IncompleteTopicScan, match="无法确认全部"):
        query_openalex(topic(), settings(200, pages=1), date(2026, 11, 23), http)


def test_scan_interval_is_independent_of_delivery_calendar():
    old = {"last_scan_date": NOW.date().isoformat()}
    assert not should_scan(NOW, old, {"scan_interval_hours": 24})
    assert should_scan(NOW, old, {"scan_interval_hours": 6})
    state = {"last_scan_at": NOW.isoformat()}
    assert not should_scan(NOW + timedelta(hours=5, minutes=59),
                           state, {"scan_interval_hours": 6})
    assert should_scan(NOW + timedelta(hours=6),
                       state, {"scan_interval_hours": 6})
    assert not should_scan(NOW + timedelta(hours=10),
                           state, {"scan_interval_hours": 12})
    assert should_scan(NOW + timedelta(days=1),
                       state, {"scan_interval_hours": 24})
    # Legacy scan_once_per_day false still means run every hourly check.
    assert should_scan(NOW + timedelta(hours=1), state,
                       {"scan_once_per_day": False})
    with pytest.raises(ValueError):
        should_scan(NOW, state, {"scan_interval_hours": 2})


def paper(i):
    return {"key": f"doi:10.1/{i}", "doi": f"10.1/{i}",
            "title": f"Article {i}", "publication_date": f"2026-11-{i+1:02}",
            "journal": "Example Journal", "year": 2026,
            "abstract": "A verified abstract."}


def test_backlog_fairness_interleaves_new_and_old(tmp_path, monkeypatch):
    sub = {"id": "topic", "name": "Topic", "mode": "query", "enabled": True}
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    for i in range(10):
        add_papers(state, "topic", [paper(i)], NOW - timedelta(days=i))
    queued = balanced_pending(pending(state, "topic"))
    assert [r["paper"]["key"] for r in queued[:4]] == [
        "doi:10.1/9", "doi:10.1/0", "doi:10.1/8", "doi:10.1/1"]
    cfg = {"settings": {"max_records_per_digest": 4,
                        "max_detailed_papers": 2, "save_reports": False,
                        "ai": {"synthesis_enabled": False}},
           "subscriptions": [sub]}
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    monkeypatch.setattr(runner, "apa7", lambda p: "APA: " + p["title"])
    monkeypatch.setattr(runner, "apa7_html", lambda p: "APA: " + p["title"])
    _, md, selected = runner.create_reports(cfg, state, [sub], NOW, no_ai=True)
    assert set(selected[0][1]) == {
        "doi:10.1/9", "doi:10.1/0", "doi:10.1/8", "doi:10.1/1"}
    assert "本订阅另有 6 条" in md
    assert not any(x.get("global_delivered_at") for x in state["papers"].values())


def test_backlog_summary_deduplicates_across_feeds_and_status_has_no_paper_data(tmp_path):
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    add_papers(state, "a", [paper(0)], NOW - timedelta(days=18))
    add_papers(state, "b", [paper(0), paper(1)], NOW)
    summary = refresh_backlog(state, [
        {"id": "a", "enabled": True}, {"id": "b", "enabled": True}
    ], NOW)
    assert summary["total_unique_pending"] == 2
    assert summary["per_subscription"] == {"a": 1, "b": 2}
    assert summary["oldest_pending_days"] == 18
    state["last_scan_at"] = NOW.isoformat()
    path = tmp_path / "state.json"
    save_state(state, path)
    snapshot = json.loads((tmp_path / "status.json").read_text())
    assert snapshot["backlog"]["total_unique_pending"] == 2
    assert snapshot["last_scan_at"] == NOW.isoformat()
    raw = (tmp_path / "status.json").read_text()
    assert "Article 0" not in raw and "10.1/0" not in raw
    mark_delivered(state, [paper(0)["key"]], NOW, {"a", "b"})
    summary = refresh_backlog(state, [
        {"id": "a", "enabled": True}, {"id": "b", "enabled": True}
    ], NOW)
    assert summary["total_unique_pending"] == 1
    assert summary["per_subscription"] == {"a": 0, "b": 1}


def test_independent_journal_discovers_all_and_tags_without_filter(monkeypatch, tmp_path):
    independent = {
        "id": "body-image-journal", "name": "Body Image journal",
        "mode": "journal", "enabled": True, "query": "",
        "journals": [{"name": "Body Image", "issn": "1740-1445"}],
        "linked_topics": ["body-image-topic"],
        "topic_tags": [{"name": "心理测量", "keywords": ["psychometric"]}],
    }
    research = {
        "id": "body-image-topic", "name": "身体意象专题",
        "mode": "query", "query": '"body image"', "enabled": True,
    }
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    shared = {**paper(1), "title": "Body image study"}
    unrelated = {**paper(2), "title": "Classical music perception"}
    method = {**paper(3), "title": "Psychometric validation"}
    assert len([shared, unrelated, method]) == 3
    def full_journal(sub, *unused):
        assert sub["mode"] == "journal"
        return [shared, unrelated, method]
    monkeypatch.setattr(runner, "query_journal", full_journal)
    monkeypatch.setattr(runner, "query_openalex", lambda *args: [shared])
    monkeypatch.setattr(runner, "session", lambda: object())
    cfg = {"settings": {"save_reports": False}, "subscriptions": [independent, research]}
    runner.scan(cfg, state, NOW, tmp_path / "state.json")
    assert len(state["papers"]) == 3
    assert all("body-image-journal" in r["subscriptions"]
               for r in state["papers"].values())
    assert state["papers"][shared["key"]]["journal_topic_tags"]["body-image-journal"] == [
        "身体意象专题"]
    assert state["papers"][unrelated["key"]]["journal_topic_tags"]["body-image-journal"] == []
    assert state["papers"][method["key"]]["journal_topic_tags"]["body-image-journal"] == [
        "心理测量"]
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    monkeypatch.setattr(runner, "apa7", lambda p: p["title"])
    monkeypatch.setattr(runner, "apa7_html", lambda p: p["title"])
    _, md, deliveries = runner.create_reports(
        cfg, state, [independent], NOW, no_ai=True)
    assert len(deliveries[0][1]) == 3
    assert "期刊新论文分类：" in md
    assert "研究标签：身体意象专题" in md
    assert "研究标签：心理测量" in md
    assert "研究标签：其他研究／未分类" in md
    assert "Classical music perception" in md
