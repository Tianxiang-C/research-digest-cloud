"""Regression checks for the low-cost AI connectivity test mode."""
from __future__ import annotations

from types import SimpleNamespace

import digest.__main__ as command
import digest.llm as llm


def test_probe_does_not_scan_or_mutate_state(tmp_path, monkeypatch, capsys):
    state_path = tmp_path / "state.json"
    calls = []

    def fake_generate(system, prompt, cfg, **kwargs):
        calls.append({"system": system, "prompt": prompt, **kwargs})
        return "OK"

    monkeypatch.setattr(llm, "generate", fake_generate)
    monkeypatch.setattr(command, "load_config", lambda: {
        "settings": {"timezone": "Asia/Shanghai", "ai": {
            "provider": "gemini", "model": "gemini-3.8-flash"}},
        "subscriptions": [],
    })
    monkeypatch.setattr(command, "load_state", lambda path: {"papers": {}})
    monkeypatch.setattr(command, "scan", lambda *a, **kw: (_ for _ in ()).throw(
        AssertionError("probe must not scan")))
    monkeypatch.setattr(command, "create_reports", lambda *a, **kw: (_ for _ in ()).throw(
        AssertionError("probe must not generate reports")))
    monkeypatch.setattr(command, "deliver", lambda *a, **kw: (_ for _ in ()).throw(
        AssertionError("probe must not send email")))

    command.run(SimpleNamespace(
        config=None, state=str(state_path), mode="probe",
        subscription=None, paper=None, question=None, no_ai=False,
    ))

    assert len(calls) == 1
    assert calls[0]["max_tokens"] == 1024
    assert calls[0]["json_mode"] is False
    assert not state_path.exists()
    assert "AI 连通性检测通过" in capsys.readouterr().out
