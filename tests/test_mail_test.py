"""Non-destructive QQ SMTP smoke-test regression checks."""
from __future__ import annotations

from argparse import Namespace
from email.message import EmailMessage

import pytest

from digest import __main__ as cli
from digest import mail


def test_mail_test_sends_single_labeled_message_without_ai_or_state(monkeypatch):
    sent = []
    monkeypatch.setattr(cli, "load_config", lambda *args: {"subscriptions": []})
    monkeypatch.setattr(cli, "load_state", lambda *args: (_ for _ in ()).throw(
        AssertionError("mail-test must not read or mutate state")))
    monkeypatch.setattr(cli, "scan", lambda *args: (_ for _ in ()).throw(
        AssertionError("mail-test must not scan papers")))
    monkeypatch.setattr(cli, "summarize", lambda *args: (_ for _ in ()).throw(
        AssertionError("mail-test must not invoke AI")))
    monkeypatch.setattr(mail, "deliver", lambda subject, html, plain:
                        sent.append((subject, html, plain)))
    cli.run(Namespace(mode="mail-test", config=None, state=None))
    assert len(sent) == 1
    subject, html, plain = sent[0]
    assert "测试" in subject and "学术文摘" in subject
    assert "没有调用 AI" in html
    assert "没有将论文标记为已推送" in plain


@pytest.mark.parametrize("port", ["465", "587"])
def test_deliver_authenticates_and_sends_with_starttls_when_needed(monkeypatch, port):
    calls = []
    class SMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port, timeout))
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return None
        def ehlo(self):
            calls.append(("ehlo",))
        def starttls(self):
            calls.append(("starttls",))
        def login(self, username, password):
            calls.append(("login", username, password))
        def send_message(self, message):
            assert isinstance(message, EmailMessage)
            calls.append(("send", message["To"], message["From"]))
    values = {
        "SMTP_HOST": "smtp.qq.com",
        "SMTP_PORT": port,
        "SMTP_USER": "example@qq.com",
        "SMTP_PASSWORD": "unshared-test-placeholder",
        "EMAIL_FROM": "example@qq.com",
        "EMAIL_TO": "recipient@example.com",
    }
    monkeypatch.setattr(mail, "env", lambda k: values.get(k, ""))
    monkeypatch.setattr(mail.smtplib, "SMTP", SMTP)
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", SMTP)
    mail.deliver("测试", "<p>测试</p>", "测试")
    assert ("connect", "smtp.qq.com", int(port), 30) in calls
    assert ("login", "example@qq.com", "unshared-test-placeholder") in calls
    assert ("send", "recipient@example.com", "example@qq.com") in calls
    assert (("starttls",) in calls) == (port == "587")


def test_missing_secret_fails_before_network(monkeypatch):
    monkeypatch.setattr(mail, "env", lambda key: "" if key == "SMTP_PASSWORD" else "placeholder")
    with pytest.raises(RuntimeError, match="SMTP_PASSWORD"):
        mail.deliver("测试", "<p>hello</p>", "hello")
