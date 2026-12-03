"""Public-source / private-data runtime safety regression tests."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import public_digest_runtime as bridge


def private_checkout(tmp_path):
    root = tmp_path / "private-data"
    (root / ".git").mkdir(parents=True)
    (root / "config").mkdir()
    (root / "data").mkdir()
    (root / "config" / "subscriptions.yaml").write_text(
        "settings:\n  timezone: Asia/Shanghai\nsubscriptions: []\n",
        encoding="utf-8",
    )
    (root / "data" / "state.json").write_text("{}\n", encoding="utf-8")
    return root


def test_runtime_data_paths_are_external_and_never_public(tmp_path):
    root = private_checkout(tmp_path)
    env = dict(os.environ)
    env["DIGEST_DATA_ROOT"] = str(root)
    expr = (
        "import json; from digest import settings, checkpoint, failure_alert;"
        "print(json.dumps([str(settings.CONFIG),str(settings.STATE),"
        "str(settings.REPORTS),str(checkpoint.CACHE_DIR),"
        "str(failure_alert.ALERT_STATE)]))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", expr],
        cwd=bridge.SOURCE_ROOT, env=env, text=True, capture_output=True,
        check=True, timeout=30,
    )
    paths = json.loads(proc.stdout)
    assert all(path.startswith(str(root)) for path in paths)
    assert paths[0].endswith("config/subscriptions.yaml")
    assert paths[1].endswith("data/state.json")
    assert paths[3].endswith("data/ai_cache")


def test_runner_never_accepts_public_source_or_nested_state(tmp_path):
    with pytest.raises(ValueError, match="distinct Git checkout"):
        bridge.validate_private_root(bridge.SOURCE_ROOT)
    with pytest.raises(ValueError, match="distinct Git checkout"):
        bridge.validate_private_root(bridge.SOURCE_ROOT / "data")
    with pytest.raises(ValueError, match="missing"):
        bridge.validate_private_root(tmp_path / "missing")


def test_real_mail_requires_explicit_enabled_flag(tmp_path):
    private = private_checkout(tmp_path)
    with pytest.raises(ValueError, match="production enablement"):
        bridge.run("auto", private, enabled=False)
    with pytest.raises(ValueError, match="production enablement"):
        bridge.run("mail-test", private, enabled=False)


def test_preview_does_not_publish_private_output(tmp_path, monkeypatch, capsys):
    private = private_checkout(tmp_path)

    def fake_run(cmd, *, cwd, env, stdout, stderr, check, timeout):
        assert cmd[-2:] == ["--mode", "preview-daily"]
        assert env["DIGEST_DATA_ROOT"] == str(private.resolve())
        assert stderr == subprocess.STDOUT
        stdout.write("PERSONAL SUBSCRIPTION: highly-private-papers\n")
        stdout.write("EMAIL: confidential-example@example.test\n")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(bridge.subprocess, "run", fake_run)
    assert bridge.run("preview-daily", private) == 0
    out = capsys.readouterr()
    assert "highly-private-papers" not in out.out + out.err
    assert "confidential-example@example.test" not in out.out + out.err
    assert "completed" in out.out


def test_source_repo_contains_only_empty_example_subscriptions():
    import yaml
    cfg = yaml.safe_load(
        (bridge.SOURCE_ROOT / "config/subscriptions.yaml").read_text("utf-8"))
    assert cfg["subscriptions"] == []
    assert cfg["settings"]["delivery_strategy"] == "dual"
    assert not (bridge.SOURCE_ROOT / "data" / "state.json").exists()
    assert not (bridge.SOURCE_ROOT / "reports").exists()
