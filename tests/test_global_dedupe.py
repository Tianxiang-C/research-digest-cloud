"""Cross-subscription global deduplication and delivery safety regressions."""
from argparse import Namespace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import yaml

from digest import __main__ as runner
from digest.state import add_papers, global_delivery_at, load_state, mark_delivered, pending

TZ = ZoneInfo("Asia/Shanghai")
P_SHARED = {
    "key": "doi:10.1234/shared", "doi": "10.1234/shared",
    "title": "One paper found by both subscriptions", "year": 2026,
    "publication_date": "2026-11-19", "journal": "Body Image",
    "abstract": "This is a real abstract for deduplication testing.",
    "authors": [{"name": "Test Researcher"}],
}
P_TOPIC = {**P_SHARED, "key": "doi:10.1234/topic", "doi": "10.1234/topic",
           "title": "Unique topic paper"}
P_JOURNAL = {**P_SHARED, "key": "doi:10.1234/journal", "doi": "10.1234/journal",
             "title": "Unique journal paper"}


def setup(tmp_path, monkeypatch, *, journal_day="sunday"):
    now = {"current": datetime(2026, 11, 22, 9, 17, tzinfo=TZ)}
    subs = [
        {"id": "topic", "name": "关键词主题", "enabled": True,
         "mode": "query", "query": '"body image"',
         "journals": [], "delivery": {"frequency": "weekly",
         "weekday": "sunday", "time": "09:15"}},
        {"id": "journal", "name": "期刊订阅", "enabled": True,
         "mode": "journal", "query": "", "journals": [{"issn": "1740-1445"}],
         "delivery": {"frequency": "weekly", "weekday": journal_day, "time": "09:15"}},
    ]
    cfg = {"settings": {"timezone": "Asia/Shanghai", "lookback_days": 45,
                        "max_detailed_papers": 8, "save_reports": True,
                        "scan_once_per_day": True,
                        "abstract_enrichment": {"enabled": False},
                        "ai": {"synthesis_enabled": False}}, "subscriptions": subs}
    config_path = tmp_path / "config.yaml"
    state_path = tmp_path / "state.json"
    config_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(runner, "local_now", lambda _cfg: now["current"])
    monkeypatch.setattr(runner, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(runner, "query_openalex", lambda *args: [dict(P_SHARED), dict(P_TOPIC)])
    monkeypatch.setattr(runner, "query_journal", lambda *args: [dict(P_SHARED), dict(P_JOURNAL)])
    monkeypatch.setattr(runner, "enrich_crossref", lambda paper: paper)
    monkeypatch.setattr(runner, "apa7", lambda paper: "Author (2026). " + paper["title"])
    monkeypatch.setattr(runner, "apa7_html", lambda paper: "Author (2026). " + paper["title"])
    summaries = []
    def summarize(sub, papers, cfg):
        summaries.extend(p["key"] for p in papers)
        return {"overview": "摘要证据支持的本期概要。",
                "papers": [{"key": p["key"], "summary": "摘要层级解读。",
                            "method": "方法说明。", "findings": "主要结果。",
                            "limitations": "摘要未报告。"} for p in papers]}
    monkeypatch.setattr(runner, "summarize", summarize)
    args = Namespace(mode="auto", subscription=None, paper=None,
                     question=None, config=str(config_path), state=str(state_path),
                     no_ai=False)
    return cfg, args, now, summaries, state_path


def test_same_email_shows_one_paper_and_all_matching_tags(tmp_path, monkeypatch):
    cfg, args, clock, summaries, state_path = setup(tmp_path, monkeypatch)
    delivered = []
    monkeypatch.setattr(runner, "deliver", lambda *values: delivered.append(values))
    runner.run(args)
    assert len(delivered) == 1
    subject, html, markdown = delivered[0]
    assert "3 篇文献" in subject
    assert html.count(P_SHARED["title"] + "</h3>") == 1
    assert sum(P_SHARED["title"] in line for line in markdown.splitlines()
               if line.startswith("### ")) == 1
    assert "命中订阅：" in html and "关键词主题" in html and "期刊订阅" in html
    assert sorted(summaries) == sorted([P_SHARED["key"], P_TOPIC["key"], P_JOURNAL["key"]])
    state = load_state(state_path)
    shared = state["papers"][P_SHARED["key"]]
    assert set(shared["subscriptions"]) == {"topic", "journal"}
    assert shared["global_delivered_at"] == clock["current"].isoformat()
    assert set(shared["delivered_to"]) == {"topic", "journal"}
    assert pending(state, "topic") == [] and pending(state, "journal") == []


def test_different_delivery_days_never_repeat_a_shared_article(tmp_path, monkeypatch):
    cfg, args, clock, summaries, state_path = setup(tmp_path, monkeypatch,
                                                      journal_day="monday")
    sent = []
    monkeypatch.setattr(runner, "deliver", lambda *values: sent.append(values))
    runner.run(args)
    assert len(sent) == 1
    assert "2 篇文献" in sent[0][0]
    assert sent[0][1].count(P_SHARED["title"] + "</h3>") == 1
    assert "期刊订阅" in sent[0][1]  # Other subscription already matched during scan.
    clock["current"] = clock["current"] + timedelta(days=1)
    runner.run(args)
    assert len(sent) == 2
    assert "1 篇文献" in sent[1][0]
    assert P_JOURNAL["title"] in sent[1][1]
    assert P_SHARED["title"] not in sent[1][1]
    assert summaries.count(P_SHARED["key"]) == 1
    state = load_state(state_path)
    assert set(state["papers"][P_SHARED["key"]]["subscriptions"]) == {"topic", "journal"}
    assert state["papers"][P_SHARED["key"]]["global_delivered_at"]


def test_global_detail_budget_and_backlog_carry_forward(tmp_path, monkeypatch):
    cfg, args, clock, summaries, state_path = setup(tmp_path, monkeypatch)
    cfg["settings"]["max_detailed_papers"] = 2
    cfg["settings"]["max_records_per_digest"] = 2
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    for paper in [P_SHARED, P_TOPIC]:
        add_papers(state, "topic", [dict(paper)], clock["current"])
    for paper in [P_SHARED, P_JOURNAL]:
        add_papers(state, "journal", [dict(paper)], clock["current"])
    html, markdown, deliveries = runner.create_reports(
        cfg, state, cfg["subscriptions"], clock["current"], no_ai=True)
    assert sum(len(keys) for _, keys in deliveries) == 2
    assert "本订阅另有" in markdown
    assert len(state["papers"]) == 3
    assert all(not r.get("global_delivered_at") for r in state["papers"].values())
    cfg["settings"]["max_records_per_digest"] = 10
    runner.create_reports(cfg, state, cfg["subscriptions"], clock["current"])
    assert len(summaries) == 2


def test_later_subscription_match_preserves_provenance_but_no_resend():
    now = datetime(2026, 11, 22, 9, 17, tzinfo=TZ)
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    assert add_papers(state, "topic", [dict(P_SHARED)], now) == 1
    mark_delivered(state, [P_SHARED["key"]], now, {"topic"})
    assert add_papers(state, "journal", [dict(P_SHARED)], now + timedelta(days=5)) == 0
    record = state["papers"][P_SHARED["key"]]
    assert record["subscriptions"] == ["topic", "journal"]
    assert global_delivery_at(record) == now.isoformat()
    assert pending(state, "journal") == []


def test_legacy_history_prevents_replaying_old_work():
    now = datetime(2026, 11, 22, 9, 17, tzinfo=TZ)
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    add_papers(state, "topic", [dict(P_SHARED)], now)
    state["papers"][P_SHARED["key"]]["delivered_to"]["topic"] = now.isoformat()
    add_papers(state, "journal", [dict(P_SHARED)], now)
    assert pending(state, "journal") == []
    assert "global_delivered_at" not in state["papers"][P_SHARED["key"]]
    assert global_delivery_at(state["papers"][P_SHARED["key"]]) == now.isoformat()


def test_preview_does_not_mark_as_sent(tmp_path, monkeypatch):
    cfg, args, clock, summaries, state_path = setup(tmp_path, monkeypatch)
    state = {"version": 1, "papers": {}, "last_delivery": {}}
    for p in [P_SHARED, P_TOPIC]:
        add_papers(state, "topic", [dict(p)], clock["current"])
    for p in [P_SHARED, P_JOURNAL]:
        add_papers(state, "journal", [dict(p)], clock["current"])
    html, markdown, scheduled = runner.create_reports(
        cfg, state, cfg["subscriptions"], clock["current"], no_ai=True,
        state_path=None)
    assert html.count(P_SHARED["title"] + "</h3>") == 1
    assert "命中订阅：" in html
    assert len({key for _, keys in scheduled for key in keys}) == 3
    assert all(not global_delivery_at(record) for record in state["papers"].values())
    assert all(not record["delivered_to"] for record in state["papers"].values())


def test_smtp_failure_leaves_global_and_per_subscription_flags_unset(tmp_path, monkeypatch):
    cfg, args, clock, summaries, state_path = setup(tmp_path, monkeypatch)
    def outage(*args):
        raise RuntimeError("simulated SMTP failure")
    monkeypatch.setattr(runner, "deliver", outage)
    with pytest.raises(RuntimeError, match="SMTP failure"):
        runner.run(args)
    state = load_state(state_path)
    assert all(not global_delivery_at(record) for record in state["papers"].values())
    assert all(not record["delivered_to"] for record in state["papers"].values())
    assert not state["last_delivery"]


def test_email_labels_escape_untrusted_subscription_names(monkeypatch):
    from digest import render
    monkeypatch.setattr(render, "apa7", lambda _: "Fake citation")
    monkeypatch.setattr(render, "apa7_html", lambda _: "Fake citation")
    sub = {"name": "Regular topic"}
    paper = {**P_SHARED, "matched_subscriptions": ["Regular topic", "<script>alert(1)</script>"]}
    html, md = render.render_digest(
        [(sub, [paper], {"overview": "Overview", "papers": []})],
        datetime(2026, 11, 22, 9, 17, tzinfo=TZ))
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "<script>" in md  # Markdown output is raw text, not HTML.
