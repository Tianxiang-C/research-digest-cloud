"""Fail-closed scan for the Git working tree intended to become PUBLIC.

This is a last-resort guard, not a substitute for human review or a
professional secret scanner. Review the entire *new* history before the
repository's visibility is changed.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_FILES = {
    "console/wrangler.jsonc",
    "data/state.json",
    "data/status.json",
    "data/failure_alert_state.json",
    "config/subscriptions.private.yaml",
}
FORBIDDEN_PREFIXES = ("data/", "reports/", ".private-data/",
                      "private-data/", "private-workdir/")
SECRET_PATTERNS = {
    "GitHub token": re.compile(
        r"(?:gh[pousr]_[a-zA-Z0-9]{20,}|github_pat_[a-zA-Z0-9_]{20,})"),
    "Google API key": re.compile(r"AIza[a-zA-Z0-9_-]{30,}"),
    "OpenAI key": re.compile(r"sk-(?:proj-)?[a-zA-Z0-9_-]{24,}"),
    "Private key": re.compile(
        r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
}


def inspect(root: Path = ROOT) -> list[str]:
    warnings: list[str] = []
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True,
        check=True, timeout=10,
    )
    paths = sorted(p.decode("utf-8") for p in
                   result.stdout.split(b"\0") if p)
    for rel in paths:
        if rel in FORBIDDEN_FILES or rel.startswith(FORBIDDEN_PREFIXES):
            warnings.append("private path tracked: " + rel)
            continue
        path = root / rel
        if path.is_symlink():
            warnings.append("tracked symlink: " + rel)
            continue
        if not path.is_file():
            continue
        if path.suffix not in {
                ".py", ".mjs", ".js", ".css", ".json", ".jsonc", ".yaml",
                ".yml", ".md", ".txt", ".html", ".example", ""}:
            continue
        content = path.read_text(encoding="utf-8")
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(content):
                warnings.append("hardcoded " + label + ": " + rel)
    cfg = root / "config" / "subscriptions.yaml"
    if not cfg.is_file():
        warnings.append("missing sanitized public subscription configuration")
    else:
        try:
            parsed = yaml.safe_load(cfg.read_text(encoding="utf-8"))
            if not isinstance(parsed, dict) or parsed.get("subscriptions") != []:
                warnings.append("public subscriptions must be exactly empty")
        except (ValueError, yaml.YAMLError):
            warnings.append("unsafe or invalid public subscriptions")
    workflow = root / ".github" / "workflows" / "digest.yml"
    if workflow.is_file():
        raw = workflow.read_text("utf-8")
        if "pull_request_target:" in raw:
            warnings.append("privileged pull_request_target trigger is forbidden")
        if "DIGEST_PRODUCTION_ENABLED" not in raw:
            warnings.append("production scheduler is missing the readiness gate")
        if "contents: write" in raw:
            warnings.append("public production workflow must be read-only")
    return warnings


if __name__ == "__main__":
    flags = inspect()
    if flags:
        for flag in flags:
            print("Public source check failed: " + flag)
        raise SystemExit(1)
    print("Public source safety check passed (paths, empty config, basic secrets).")
