"""Email alerts when GitHub's automatic digest workflow fails repeatedly.

Runs in a *separate* workflow_run workflow, so a broken digest Python process
cannot suppress the alert. No AI calls, no paper state changes. Throttling is
stored in a small, private, commit-backed JSON file to survive Actions runners.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from .settings import DATA_ROOT

ALERT_STATE = DATA_ROOT / "data" / "failure_alert_state.json"
WORKFLOW_PATH = "digest.yml"
THRESHOLD = 2
COOLDOWN = timedelta(hours=24)
_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


@dataclass(frozen=True)
class AlertDecision:
    should_alert: bool
    consecutive_failures: int
    reason: str


def load_alert_state(path: Path = ALERT_STATE) -> dict:
    if not path.exists():
        return {}
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("故障告警状态文件不是 JSON 对象")
    return obj


def fetch_digest_runs(repository: str, token: str) -> list[dict]:
    """Get finished scheduled runs only. Never log authentication headers."""
    if not _REPOSITORY.fullmatch(repository):
        raise ValueError("无效 GitHub 仓库路径")
    if not token:
        raise RuntimeError("缺少 GITHUB_TOKEN，无法确认连续失败次数")
    params = urlencode({"event": "schedule", "status": "completed", "per_page": 30})
    url = (f"https://api.github.com/repos/{repository}/actions/"
           f"workflows/{WORKFLOW_PATH}/runs?{params}")
    req = Request(url, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "research-digest-failure-alert/1.0",
    })
    with urlopen(req, timeout=15) as response:
        payload = json.load(response)
    runs = payload.get("workflow_runs")
    if not isinstance(runs, list):
        raise RuntimeError("GitHub API 未返回工作流运行列表")
    return [
        run for run in runs
        if isinstance(run, dict) and run.get("event") == "schedule"
        and run.get("status") == "completed"
        and run.get("conclusion") is not None
    ]


def evaluate_alert(
    runs: list[dict],
    triggered_run_id: int,
    state: dict,
    now: datetime,
    *,
    threshold: int = THRESHOLD,
    cooldown: timedelta = COOLDOWN,
) -> AlertDecision:
    """Only the latest *scheduled* run can trigger one throttled incident alert."""
    if not 2 <= threshold <= 10:
        raise ValueError("连续失败阈值必须在 2–10 之间")
    if now.tzinfo is None:
        raise ValueError("当前时间需要时区")
    ordered = sorted(
        (r for r in runs
         if isinstance(r.get("id"), int) and r.get("event") == "schedule"
         and r.get("status") == "completed"),
        key=lambda r: r["id"], reverse=True,
    )
    if not ordered:
        return AlertDecision(False, 0, "尚无已完成的定时任务")
    if ordered[0]["id"] != triggered_run_id:
        return AlertDecision(False, 0, "有更新的定时任务完成，忽略过期告警")
    failures = 0
    for run in ordered:
        if run.get("conclusion") != "failure":
            break
        failures += 1
    if failures < threshold:
        return AlertDecision(False, failures, "未达到连续失败告警阈值")
    if state.get("last_alerted_run_id") == triggered_run_id:
        return AlertDecision(False, failures, "本次运行已发送过告警")
    last = state.get("last_sent_at")
    if isinstance(last, str):
        try:
            sent = datetime.fromisoformat(last.replace("Z", "+00:00"))
            if sent.tzinfo and now - sent < cooldown:
                return AlertDecision(False, failures, "24 小时内已发送告警，防止重复提醒")
        except ValueError:
            # A damaged state must not suppress all future failure reports.
            pass
    return AlertDecision(True, failures, "连续定时失败，发送告警")


def format_alert(repository: str, run_id: int, failures: int,
                 now: datetime) -> tuple[str, str, str]:
    if not _REPOSITORY.fullmatch(repository) or run_id < 1:
        raise ValueError("无效 GitHub 运行地址")
    beijing = now.astimezone(ZoneInfo("Asia/Shanghai"))
    time_text = beijing.strftime("%Y-%m-%d %H:%M（北京时间）")
    url = f"https://github.com/{repository}/actions/runs/{run_id}"
    subject = f"【故障提醒】Research Digest 自动任务连续失败 {failures} 次"
    text = (
        "Research Digest 检测到定时任务连续运行失败。\n\n"
        f"连续失败：{failures} 次\n"
        f"提醒时间：{time_text}\n"
        f"最新失败记录：{url}\n\n"
        "这可能使当天文献扫描、每日简报或每周综述无法按计划完成。\n"
        "点击运行记录，查看失败步骤中的第一条报错；修复后，后续定时任务会再次尝试。\n"
        "本提醒由独立 GitHub Actions 工作流发送，不代表有邮件已经成功投递。\n"
        "已启用 24 小时告警冷却，避免重复故障不断发送相同提醒。"
    )
    from html import escape
    html = (
        "<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
        "<body style='font:16px/1.7 sans-serif;max-width:650px;margin:24px auto'>"
        "<h2>Research Digest 自动任务故障提醒</h2>"
        f"<p>定时任务已连续失败 <strong>{failures} 次</strong>，"
        "当天的简报或综述可能未生成。</p>"
        f"<p>检测时间：{escape(time_text)}</p>"
        f"<p><a href='{escape(url, quote=True)}'>查看 GitHub Actions 失败记录</a></p>"
        "<p>本提醒不修改文献投递状态；相同故障最多每 24 小时提醒一次。</p>"
        "</body></html>"
    )
    return subject, html, text


def deliver_alert(subject: str, html: str, plain: str) -> None:
    """Standalone SMTP client using only the Python standard library.

    Do not import the digest's normal mail module: it loads YAML settings
    dependencies that may be broken or unavailable when the digest has failed.
    """
    import smtplib
    from email.message import EmailMessage

    names = ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_FROM", "EMAIL_TO")
    values = {name: os.getenv(name, "").strip() for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise RuntimeError("故障告警邮件 Secrets 缺失：" + ", ".join(missing))
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = values["EMAIL_FROM"]
    msg["To"] = values["EMAIL_TO"]
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    try:
        port = int(os.getenv("SMTP_PORT", "465"))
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
    except (OSError, ValueError, smtplib.SMTPException):
        # Authentication exceptions may include credentials or host detail.
        # Never allow their raw string into an Actions error notification.
        raise RuntimeError("故障告警 SMTP 投递失败；请检查邮箱连接及 Secrets") from None


def send_test_notice() -> None:
    """Explicit manual test: do not write cooldown state or touch paper data."""
    subject = "【测试】Research Digest 故障告警通道"
    plain = (
        "这是一封手动触发的故障告警测试邮件。\n"
        "自动失败检测、API 调用、论文状态及冷却记录均未修改。"
    )
    html = (
        "<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
        "<body><h2>Research Digest 故障告警邮件测试成功</h2>"
        "<p>这只是测试邮件，没有实际发生新的故障。</p></body></html>"
    )
    deliver_alert(subject, html, plain)


def run_alert(*, repository: str, token: str, run_id: int,
              state_path: Path = ALERT_STATE,
              now: datetime | None = None,
              deliverer=None) -> AlertDecision:
    now = now or datetime.now(timezone.utc)
    history = fetch_digest_runs(repository, token)
    state = load_alert_state(state_path)
    decision = evaluate_alert(history, run_id, state, now)
    print(f"自动任务连续失败 {decision.consecutive_failures} 次；{decision.reason}")
    if not decision.should_alert:
        return decision
    subject, html, plain = format_alert(
        repository, run_id, decision.consecutive_failures, now)
    if deliverer is None:
        deliverer = deliver_alert
    # Do not persist cooldown before SMTP accepts the mail.
    deliverer(subject, html, plain)
    state["last_sent_at"] = now.isoformat()
    state["last_alerted_run_id"] = run_id
    state["last_failure_count"] = decision.consecutive_failures
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")
    print("故障告警已提交到 SMTP 服务器（不含 API Key、邮件密码或论文内容）")
    return decision


def main() -> int:
    parser = argparse.ArgumentParser(description="Research Digest failure-email watchdog")
    parser.add_argument("--mode", choices=["auto", "diagnose", "test-email"],
                        default="auto")
    args = parser.parse_args()
    if args.mode == "test-email":
        send_test_notice()
        print("测试邮件已提交到 SMTP 服务器；未修改冷却记录")
        return 0
    repository = os.getenv("GITHUB_REPOSITORY", "")
    token = os.getenv("GITHUB_TOKEN", "")
    if args.mode == "diagnose":
        history = fetch_digest_runs(repository, token)
        if not history:
            print("诊断：没有找到已完成的定时任务")
            return 0
        run_id = max(r["id"] for r in history if isinstance(r.get("id"), int))
        decision = evaluate_alert(
            history, run_id, load_alert_state(),
            datetime.now(timezone.utc))
        print(f"诊断：连续失败 {decision.consecutive_failures} 次；"
              f"若最新定时任务刚失败：{decision.reason}")
        print("诊断不发邮件、不修改冷却记录")
        return 0
    run_id = int(os.getenv("TRIGGERED_RUN_ID", "0"))
    if run_id < 1:
        raise RuntimeError("缺少被监控的工作流运行 ID")
    run_alert(repository=repository, token=token, run_id=run_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
