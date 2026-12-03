"""Global legacy calendars preserve original per-feed schedules."""
from argparse import Namespace
from copy import deepcopy
from datetime import datetime
from zoneinfo import ZoneInfo

from digest import __main__ as runner

NOW = datetime(2026, 11, 22, 11, 17, tzinfo=ZoneInfo("Asia/Shanghai"))


def _base():
    subs = [
        {"id": "a", "name": "Topic", "enabled": True,
         "delivery": {"frequency": "monthly", "month_day": 5, "time": "12:00"}},
        {"id": "b", "name": "Journal", "enabled": True,
         "delivery": {"frequency": "weekly", "weekday": "sunday", "time": "09:15"}},
    ]
    settings = {"delivery_strategy": "legacy",
                "scan_interval_hours": 24,
                "email_delivery": {"mode": "per_subscription", "time": "09:15"},
                "legacy_schedule_mode": "global",
                "legacy_global_delivery": {
                    "frequency": "weekly", "weekday": "sunday",
                    "weekdays": ["sunday"], "time": "11:00",
                }}
    return {"subscriptions": subs, "settings": settings}


def _run(monkeypatch, cfg):
    state = {"papers": {}, "last_delivery": {}, "version": 1}
    observed = []
    monkeypatch.setattr(runner, "load_config", lambda: cfg)
    monkeypatch.setattr(runner, "load_state", lambda *_: state)
    monkeypatch.setattr(runner, "local_now", lambda *_: NOW)
    monkeypatch.setattr(runner, "should_scan", lambda *_: False)
    monkeypatch.setattr(runner, "create_reports",
                        lambda cfg, state, due, now, **kwargs:
                        (observed.extend(s["id"] for s in due) or "", "", []))
    monkeypatch.setattr(runner, "refresh_backlog", lambda *_: {})
    monkeypatch.setattr(runner, "save_state", lambda *_: None)
    runner.run(Namespace(mode="auto",config=None,state=None,subscription=None,
                         paper=None,question=None,no_ai=False))
    return observed, state


def test_global_calendar_applies_to_all_feeds_without_rewriting_them(monkeypatch):
    cfg = _base()
    original = deepcopy(cfg["subscriptions"])
    called, state = _run(monkeypatch, cfg)
    assert called == ["a", "b"]
    assert cfg["subscriptions"] == original
    assert set(state["last_delivery"]) == {"a", "b"}


def test_individual_calendar_restored_without_data_migration(monkeypatch):
    cfg = _base()
    cfg["settings"]["legacy_schedule_mode"] = "per_subscription"
    original = deepcopy(cfg["subscriptions"])
    called, state = _run(monkeypatch, cfg)
    assert called == ["b"]
    assert cfg["subscriptions"] == original
    assert set(state["last_delivery"]) == {"b"}


def test_global_calendar_with_daily_bundling_never_sends_early(monkeypatch):
    cfg = _base()
    cfg["settings"]["email_delivery"] = {
        "mode": "daily_bundle", "time": "09:15",
    }
    cfg["settings"]["legacy_global_delivery"]["time"] = "18:00"
    called, state = _run(monkeypatch, cfg)
    assert called == []
    assert not state["last_delivery"]
