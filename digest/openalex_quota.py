"""Safe OpenAlex free-budget diagnostics.

Only derived numbers and key presence/validity leave this module. Never
persist, log or print the API key or the raw rate-limit response, which may
echo the credential. The free /rate-limit endpoint itself spends no credits.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
from pathlib import Path

import requests

from .settings import env

LOG = logging.getLogger(__name__)
RATE_LIMIT_URL = "https://api.openalex.org/rate-limit"
_STATUS = {"missing", "verified", "invalid", "limited", "unavailable"}


def _amount(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return round(number, 6) if math.isfinite(number) and number >= 0 else None


def check_openalex_quota(http=None, api_key: str | None = None) -> dict:
    """Read current budget with an injected HTTP client for deterministic tests.

    Return an explicitly bounded, secret-free dictionary even when the
    remote service fails. Does not silently assume a missing key is valid.
    """
    key = env("OPENALEX_API_KEY") if api_key is None else api_key.strip()
    result = {
        "key_configured": bool(key), "key_status": "missing" if not key else "unavailable",
        "daily_budget_usd": None, "daily_used_usd": None,
        "daily_remaining_usd": None, "resets_at": None,
        "usage_percent": None, "warning_level": "unknown",
    }
    if not key:
        return result
    client = http or requests
    try:
        response = client.get(RATE_LIMIT_URL, params={"api_key": key}, timeout=10)
        code = response.status_code
        if code == 403:
            result["key_status"] = "invalid"
            result["warning_level"] = "key_invalid"
            return result
        if code == 429:
            result["key_status"] = "limited"
            result["warning_level"] = "rate_limited"
            return result
        if code != 200:
            return result
        payload = response.json()
        details = payload.get("rate_limit") if isinstance(payload, dict) else None
        if not isinstance(details, dict):
            return result
        budget = _amount(details.get("daily_budget_usd"))
        used = _amount(details.get("daily_used_usd"))
        remaining = _amount(details.get("daily_remaining_usd"))
        reset = details.get("resets_at")
        # Missing critical values is not a successful quota verification.
        if budget is None or used is None or remaining is None or budget <= 0:
            return result
        result.update({
            "key_status": "verified", "daily_budget_usd": budget,
            "daily_used_usd": used, "daily_remaining_usd": remaining,
            "resets_at": reset[:48] if isinstance(reset, str) else None,
            "usage_percent": round(min(100.0, max(0.0, used / budget * 100)), 2),
            "warning_level": ("critical" if used / budget >= 0.9 else
                              "warning" if used / budget >= 0.7 else "normal"),
        })
        return result
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        # Exception messages sometimes include the request URL/query string.
        # Never log or print them: /rate-limit uses api_key=SECRET in the URL.
        return result


def persist_openalex_usage(cfg: dict, report_dir: Path, now, mode: str) -> dict:
    """Persist aggregate-only API diagnostics in the PRIVATE reports directory.

    The account-level before/after values include every process using this key
    during the run window; shared-session request costs are estimates for this
    process only. No paper data, URLs, query strings or credentials are saved.
    """
    runtime = cfg.get("_oa_runtime") or {}
    before = runtime.get("quota_before")
    if not isinstance(before, dict):
        before = check_openalex_quota()
    after = check_openalex_quota()
    http = runtime.get("http")
    counts = dict(getattr(http, "api_counts", {}) or {})
    costs = dict(getattr(http, "api_costs_usd", {}) or {})

    def safe_quota(value: dict) -> dict:
        return {
            key: value.get(key) for key in (
                "key_status", "daily_budget_usd", "daily_used_usd",
                "daily_remaining_usd", "resets_at", "usage_percent",
                "warning_level")
        }

    before_safe, after_safe = safe_quota(before), safe_quota(after)
    delta = None
    if (before_safe.get("resets_at") == after_safe.get("resets_at")
            and isinstance(before_safe.get("daily_used_usd"), (int, float))
            and isinstance(after_safe.get("daily_used_usd"), (int, float))):
        change = float(after_safe["daily_used_usd"]) - float(before_safe["daily_used_usd"])
        if change >= 0:
            delta = round(change, 6)

    openalex_cost = sum(
        float(value) for key, value in costs.items()
        if str(key).startswith("OpenAlex")
        and isinstance(value, (int, float)) and not isinstance(value, bool)
    )
    content_files = max(0, int(getattr(http, "openalex_content_files", 0) or 0))
    report = {
        "at": now.isoformat() if hasattr(now, "isoformat") else str(now),
        "mode": str(mode),
        "request_counts": {str(k): int(v) for k, v in counts.items()},
        "estimated_request_costs_usd": {
            str(k): round(float(v), 6) for k, v in costs.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        },
        "openalex_content_files": content_files,
        "estimated_openalex_content_cost_usd": round(
            float(costs.get("OpenAlex content", 0.0) or 0.0), 6),
        "estimated_tracked_openalex_cost_usd": round(openalex_cost, 6),
        "account_daily_usage": {
            "before": before_safe,
            "after": after_safe,
            "delta_usd": delta,
        },
        "note": (
            "Private aggregate diagnostics only. OpenAlex metadata costs use "
            "response meta.cost_usd; successful Content API files are estimated "
            "at $0.01 each. Account delta may include other processes using "
            "the same key; independent clients may not appear in request_counts."
        ),
    }
    directory = Path(report_dir)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "openalex-usage-latest.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return report


def summary_line(status: dict) -> str:
    label = status["key_status"]
    if label == "missing":
        return "OPENALEX_API_KEY: MISSING (未配置)"
    if label == "verified":
        remain = status["daily_remaining_usd"]
        budget = status["daily_budget_usd"]
        return (f"OPENALEX_API_KEY: CONFIGURED_AND_VERIFIED"
                f" (daily_remaining_usd={remain:.4f}; daily_budget_usd={budget:.4f})")
    if label == "invalid":
        return "OPENALEX_API_KEY: CONFIGURED_BUT_REJECTED (可能未激活或无效)"
    if label == "limited":
        return "OPENALEX_API_KEY: CONFIGURED_BUT_RATE_LIMITED"
    return "OPENALEX_API_KEY: CONFIGURED_BUT_UNVERIFIED (API 暂不可用)"


def main() -> int:
    parser = argparse.ArgumentParser(description="Check OpenAlex key without disclosing secrets")
    parser.add_argument("--diagnose", action="store_true")
    parser.parse_args()
    print(summary_line(check_openalex_quota()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
