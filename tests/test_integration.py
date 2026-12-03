from argparse import Namespace
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from digest import __main__ as runner
from digest.state import load_state


def _args(tmp_path):
    return Namespace(mode="auto", subscription=None, paper=None, question=None,
                     config=str(tmp_path / "subscription.yaml"), state=str(tmp_path / "state.json"),
                     no_ai=False)


def _setup(tmp_path, monkeypatch):
    cfg = {"settings": {"timezone": "Asia/Shanghai", "lookback_days": 45,
                        "max_detailed_papers": 8, "save_reports": True, "scan_once_per_day": True},
           "subscriptions": [{"id": "a", "name": "测试主题", "enabled": True, "mode": "query",
                              "query": '"body image"', "delivery": {"frequency": "weekly",
                              "weekday": "sunday", "time": "09:15"}}]}
    (tmp_path / "subscription.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    now = datetime(2026, 11, 22, 9, 17, tzinfo=ZoneInfo("Asia/Shanghai"))
    monkeypatch.setattr(runner, "local_now", lambda cfg: now)
    monkeypatch.setattr(runner, "REPORTS", tmp_path / "reports")
    paper = {"key": "doi:10.1111/abcd", "title": "An example research paper", "doi": "10.1111/abcd",
             "year": 2026, "journal": "Example Journal", "publication_date": "2026-11-20",
             "abstract": "The sample included 100 participants. The results showed a positive association.",
             "authors": [{"name": "Researcher A"}]}
    fetches = []
    def fake_search(*args):
        fetches.append(True)
        return [paper]
    monkeypatch.setattr(runner, "query_openalex", fake_search)
    monkeypatch.setattr(runner, "enrich_crossref", lambda p: p)
    monkeypatch.setattr(runner, "apa7", lambda p: "Researcher, A. (2026). Example.")
    monkeypatch.setattr(runner, "apa7_html", lambda p: "Researcher, A. (2026). <i>Example.</i>")
    monkeypatch.setattr(runner, "summarize", lambda sub, papers, cfg: {
        "overview": "两段中文研究概览。", "papers": [{"key": paper["key"], "summary": "摘要层级总结。",
        "method": "100 个样本。", "findings": "正相关。", "limitations": "摘要未报告。"}]})
    return fetches


def test_full_cycle_no_duplicates(tmp_path, monkeypatch):
    fetched = _setup(tmp_path, monkeypatch)
    sent = []
    monkeypatch.setattr(runner, "deliver", lambda subject, h, m: sent.append((subject, h, m)))
    runner.run(_args(tmp_path))
    assert len(sent) == 1
    assert "中文研究概览" in sent[0][1]
    assert "<i>Example.</i>" in sent[0][1]
    assert len(fetched) == 1
    state = load_state(tmp_path / "state.json")
    assert "a" in state["papers"]["doi:10.1111/abcd"]["delivered_to"]
    assert state["papers"]["doi:10.1111/abcd"]["global_delivered_at"]
    assert list((tmp_path / "reports").glob("*.html"))
    runner.run(_args(tmp_path))
    assert len(sent) == 1  # no duplicate
    assert len(fetched) == 1  # only one scan per day


def test_smtp_failure_does_not_mark_delivered(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    def fail(*a, **kw):
        raise RuntimeError("SMTP outage")
    monkeypatch.setattr(runner, "deliver", fail)
    import pytest
    with pytest.raises(RuntimeError, match="SMTP outage"):
        runner.run(_args(tmp_path))
    state = load_state(tmp_path / "state.json")
    assert "a" not in state["papers"]["doi:10.1111/abcd"]["delivered_to"]
    assert not state["papers"]["doi:10.1111/abcd"].get("global_delivered_at")
    assert "a" not in state["last_delivery"]
