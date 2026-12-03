"""Automatic failure alert: two scheduled strikes, 24h cooldown and SMTP safety."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from digest import failure_alert as watcher


NOW = datetime(2026, 11, 23, 4, 0, tzinfo=timezone.utc)
REPO = "example-owner/private-data"


def history(*conclusions):
    return [
        {"id": 5100 - idx, "event": "schedule", "status": "completed",
         "conclusion": conclusion, "head_branch": "main"}
        for idx, conclusion in enumerate(conclusions)
    ]


def test_only_latest_two_scheduled_failures_trigger():
    good = watcher.evaluate_alert(history("failure", "failure", "success"),
                                  5100, {}, NOW)
    assert good.should_alert and good.consecutive_failures == 2
    first = watcher.evaluate_alert(history("failure", "success", "failure"),
                                   5100, {}, NOW)
    assert not first.should_alert and first.consecutive_failures == 1
    stale = watcher.evaluate_alert(history("success", "failure", "failure"),
                                   5099, {}, NOW)
    assert not stale.should_alert
    skipped = watcher.evaluate_alert(history("failure", "cancelled", "failure"),
                                     5100, {}, NOW)
    assert not skipped.should_alert
    assert not watcher.evaluate_alert(history("failure"), 5100, {}, NOW).should_alert


def test_cooldown_prevents_repeated_failure_email_but_renews_next_day():
    state = {"last_sent_at": (NOW - timedelta(hours=2)).isoformat(),
             "last_alerted_run_id": 5000}
    value = watcher.evaluate_alert(history("failure", "failure", "failure"),
                                   5100, state, NOW)
    assert not value.should_alert and value.consecutive_failures == 3
    after = watcher.evaluate_alert(history("failure", "failure", "failure"),
                                   5100, state, NOW + timedelta(hours=25))
    assert after.should_alert
    direct = watcher.evaluate_alert(history("failure", "failure"),
                                    5100, {"last_alerted_run_id": 5100}, NOW)
    assert not direct.should_alert


def test_never_send_on_manual_runs_or_outdated_run_ids():
    runs = history("failure", "failure")
    runs.append({"id": 4900, "event": "workflow_dispatch", "status": "completed",
                 "conclusion": "failure"})
    result = watcher.evaluate_alert(runs, 5100, {}, NOW)
    assert result.should_alert and result.consecutive_failures == 2
    stale = watcher.evaluate_alert(runs, 5099, {}, NOW)
    assert not stale.should_alert


def test_alert_email_contains_log_link_and_no_secrets_or_paper_data():
    subject, html, plain = watcher.format_alert(REPO, 5100, 3, NOW)
    assert "连续失败 3 次" in subject
    assert "https://github.com/example-owner/private-data/actions/runs/5100" in plain
    assert "北京时间" in plain
    assert "24 小时" in html
    assert "SMTP_PASSWORD" not in html
    assert "GITHUB_TOKEN" not in plain


def test_successful_smtp_is_only_point_at_which_cooldown_is_persisted(
        monkeypatch, tmp_path):
    monkeypatch.setattr(watcher, "fetch_digest_runs",
                        lambda repository, token: history("failure", "failure"))
    notices = []
    state_file = tmp_path / "failure_alert_state.json"
    def deliver(subject, html, plain):
        notices.append((subject, plain))
    decision = watcher.run_alert(
        repository=REPO, token="token-not-for-output", run_id=5100,
        state_path=state_file, now=NOW, deliverer=deliver)
    assert decision.should_alert and len(notices) == 1
    state = json.loads(state_file.read_text())
    assert state["last_sent_at"] == NOW.isoformat()
    assert state["last_alerted_run_id"] == 5100
    assert "token-not-for-output" not in state_file.read_text()
    # An alert job rerun must not send the same notification again.
    another = watcher.run_alert(
        repository=REPO, token="token-not-for-output", run_id=5100,
        state_path=state_file, now=NOW + timedelta(minutes=10), deliverer=deliver)
    assert not another.should_alert and len(notices) == 1


def test_smtp_failure_does_not_store_cooldown_or_suppress_retry(
        monkeypatch, tmp_path):
    monkeypatch.setattr(watcher, "fetch_digest_runs",
                        lambda *_: history("failure", "failure"))
    state_file = tmp_path / "failure_alert_state.json"
    def failed(*_):
        raise OSError("smtp unavailable")
    with pytest.raises(OSError, match="smtp unavailable"):
        watcher.run_alert(repository=REPO, token="xxx", run_id=5100,
                          state_path=state_file, now=NOW, deliverer=failed)
    assert not state_file.exists()
    attempted = []
    result = watcher.run_alert(
        repository=REPO, token="xxx", run_id=5100, state_path=state_file,
        now=NOW + timedelta(minutes=5),
        deliverer=lambda *args: attempted.append(args))
    assert result.should_alert and len(attempted) == 1


def test_diagnose_and_explicit_test_email_never_touch_state(monkeypatch,
                                                            tmp_path):
    # Tests send_test_notice's contract without ever connecting to SMTP.
    received = []
    monkeypatch.setattr(watcher, "deliver_alert",
                        lambda *args: received.append(args))
    watcher.send_test_notice()
    assert len(received) == 1
    assert "测试" in received[0][0]
    assert not (tmp_path / "failure_alert_state.json").exists()


def test_api_response_only_counts_scheduled_completions(monkeypatch):
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self, *_):
            return json.dumps({"workflow_runs": [
                *history("failure", "failure"),
                {"id": 1, "event": "workflow_dispatch", "status": "completed",
                 "conclusion": "failure"},
                {"id": 2, "event": "schedule", "status": "in_progress",
                 "conclusion": None},
            ]}).encode("utf8")
    captured = []
    monkeypatch.setattr(watcher, "urlopen",
                        lambda request, timeout: captured.append(request) or Response())
    runs = watcher.fetch_digest_runs(REPO, "example-secret-token")
    assert len(runs) == 2
    assert "event=schedule" in captured[0].full_url
    assert "example-secret-token" not in captured[0].full_url
    assert captured[0].get_header("Authorization") == "Bearer example-secret-token"


def test_bad_inputs_fail_without_sending():
    with pytest.raises(ValueError):
        watcher.evaluate_alert(history("failure", "failure"),
                               5100, {}, NOW.replace(tzinfo=None))
    with pytest.raises(ValueError):
        watcher.format_alert("untrusted\r\nHeader", 5100, 2, NOW)
    with pytest.raises(ValueError):
        watcher.evaluate_alert(history("failure", "failure"),
                               5100, {}, NOW, threshold=1)



def test_failure_alert_smtp_is_self_contained_without_project_packages(
        monkeypatch):
    delivered = []
    class SMTP:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("smtp.example.org", 465, 30)
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def login(self, user, password):
            assert user == "sender" and password == "private-password"
        def send_message(self, msg):
            delivered.append(msg)
    import smtplib
    for key, val in {
        "SMTP_HOST": "smtp.example.org", "SMTP_PORT": "465",
        "SMTP_USER": "sender", "SMTP_PASSWORD": "private-password",
        "EMAIL_FROM": "sender@example.org", "EMAIL_TO": "receiver@example.org",
    }.items():
        monkeypatch.setenv(key, val)
    monkeypatch.setattr(smtplib, "SMTP_SSL", SMTP)
    watcher.deliver_alert("故障", "<b>test</b>", "plain test")
    assert len(delivered) == 1
    assert delivered[0]["To"] == "receiver@example.org"
    assert "plain test" in str(delivered[0])
    assert "private-password" not in str(delivered[0])


def test_missing_smtp_secrets_fail_without_leaking_credentials(monkeypatch):
    for key in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD",
                "EMAIL_FROM", "EMAIL_TO"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(RuntimeError, match="Secrets 缺失"):
        watcher.deliver_alert("test", "<b>test</b>", "test")
