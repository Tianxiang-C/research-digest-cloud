"""Daily bundled email behavior: preserve per-subscription weekdays and send safety."""
from argparse import Namespace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import yaml

from digest import __main__ as runner
from digest.state import load_state

TZ = ZoneInfo("Asia/Shanghai")


def setup(tmp_path, monkeypatch):
    clock = {"now": datetime(2026, 11, 23, 9, 17, tzinfo=TZ)}
    config = {
        "settings": {"timezone": "Asia/Shanghai", "save_reports": False,
                     "scan_once_per_day": True,
                     "email_delivery": {"mode": "daily_bundle", "time": "09:15"},
                     "ai": {"synthesis_enabled": False}},
        "subscriptions": [
            {"id": "a", "name": "Daily", "enabled": True, "mode": "query",
             "query": '"body image"',
             "delivery": {"frequency": "daily", "time": "14:00"}},
            {"id": "b", "name": "Monday", "enabled": True, "mode": "journal",
             "journals": [{"issn": "1740-1445"}],
             "delivery": {"frequency": "weekly", "weekday": "monday", "time": "18:00"}},
            {"id": "c", "name": "Thursday", "enabled": True, "mode": "query",
             "query": '"eating disorder"',
             "delivery": {"frequency": "weekly", "weekday": "thursday", "time": "07:00"}},
        ],
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    state_path = tmp_path / "state.json"
    monkeypatch.setattr(runner, "local_now", lambda _: clock["now"])
    def fake_query(sub, *_):
        return [{
            "key": "doi:10.1234/" + sub["id"] + clock["now"].date().isoformat(),
            "doi": "10.1234/" + sub["id"] + clock["now"].date().isoformat(),
            "title": "Study " + sub["id"],
            "journal": "Example", "publication_date": clock["now"].date().isoformat(),
            "year": 2026, "abstract": "This is a paper about body image.",
            "authors": [{"name": "Example Author"}],
        }]
    monkeypatch.setattr(runner, "query_openalex", fake_query)
    monkeypatch.setattr(runner, "query_journal", fake_query)
    monkeypatch.setattr(runner, "enrich_crossref", lambda paper: paper)
    monkeypatch.setattr(runner, "apa7", lambda p: "APA")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "APA")
    monkeypatch.setattr(runner, "summarize", lambda sub, papers, cfg: {
        "overview": "Example", "papers": []})
    args = Namespace(mode="auto", subscription=None, paper=None, question=None,
                     config=str(config_path), state=str(state_path), no_ai=False)
    return args, clock, state_path


def test_bundle_merges_different_times_on_same_due_day(tmp_path, monkeypatch):
    args, clock, state_path = setup(tmp_path, monkeypatch)
    sent = []
    monkeypatch.setattr(runner, "deliver", lambda *values: sent.append(values))
    clock["now"] = clock["now"].replace(hour=8)
    runner.run(args)
    assert not sent
    clock["now"] = clock["now"].replace(hour=9)
    runner.run(args)
    assert len(sent) == 1
    assert "2 篇文献" in sent[0][0]
    assert "Study a" in sent[0][2] and "Study b" in sent[0][2]
    assert "Study c" not in sent[0][2]
    state = load_state(state_path)
    assert state["last_bundle_delivery_date"] == "2026-11-23"
    assert state["last_delivery"]["a"].startswith("2026-11-23T23:59:59")
    assert state["last_delivery"]["b"].startswith("2026-11-23T23:59:59")
    clock["now"] = clock["now"].replace(hour=20)
    runner.run(args)
    assert len(sent) == 1
    clock["now"] += timedelta(days=1)
    runner.run(args)
    assert len(sent) == 2
    assert "1 篇文献" in sent[1][0]
    assert "Study b" not in sent[1][2]


def test_bundle_smtp_failure_does_not_mark_anything(tmp_path, monkeypatch):
    args, clock, state_path = setup(tmp_path, monkeypatch)
    def fail(*args):
        raise RuntimeError("SMTP down")
    monkeypatch.setattr(runner, "deliver", fail)
    with pytest.raises(RuntimeError, match="SMTP down"):
        runner.run(args)
    state = load_state(state_path)
    assert not state.get("last_bundle_delivery_date")
    assert not state["last_delivery"]
    assert all(not x.get("global_delivered_at") for x in state["papers"].values())
