from __future__ import annotations

import smtplib
from email.message import EmailMessage

from .settings import env


def deliver(subject: str, html: str, plain: str) -> None:
    values = {key: env(key) for key in ["SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_FROM", "EMAIL_TO"]}
    missing = [k for k, val in values.items() if not val]
    if missing:
        raise RuntimeError("尚未配置邮件 Secrets: " + ", ".join(missing))
    port = int(env("SMTP_PORT") or "465")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = values["EMAIL_FROM"]
    msg["To"] = values["EMAIL_TO"]
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    if port == 465:
        with smtplib.SMTP_SSL(values["SMTP_HOST"], port, timeout=30) as smtp:
            smtp.login(values["SMTP_USER"], values["SMTP_PASSWORD"])
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(values["SMTP_HOST"], port, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(values["SMTP_USER"], values["SMTP_PASSWORD"])
            smtp.send_message(msg)



def send_test() -> None:
    """A single harmless SMTP smoke email; never reads/changes paper state.

    SMTP success only confirms that the receiving SMTP server accepted the
    message. Inbox delivery can be checked by the recipient separately.
    """
    from datetime import datetime, timezone

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    subject = f"【邮件测试】个人学术文摘 · {stamp}"
    plain = (
        "个人学术文摘 SMTP 测试\n\n"
        "这是一封测试邮件，用于验证 GitHub Actions 能通过你配置的邮箱发送邮件。\n"
        "没有调用任何 AI 模型，没有生成或发送学术周报，"
        "也没有将论文标记为已推送。\n\n"
        f"发送时间：{stamp}\n"
        "如果你收到了这封邮件，说明这次邮件投递成功。"
    )
    html = (
        "<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
        "<body style='font:16px/1.7 sans-serif;max-width:620px;margin:24px auto'>"
        "<h2>个人学术文摘 · SMTP 连接测试</h2>"
        "<p>这是一封测试邮件。GitHub Actions 正在验证 QQ 邮箱 SMTP 连接。</p>"
        "<p>没有调用 AI，没有发送正式周报，也没有标记任何论文已推送。</p>"
        f"<p style='color:#64748b'>发送时间：{stamp}</p></body></html>"
    )
    deliver(subject, html, plain)
