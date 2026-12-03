"""Secret-safe OpenAlex budget accounting, validation and fail-closed behavior."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import requests

from digest import __main__ as runner
from digest.openalex_quota import check_openalex_quota, summary_line
from digest.source import (
    CountingSession, OpenAlexQuotaExhausted, OpenAlexRetryLater,
    OpenAlexKeyRejected, session,
)
from digest.state import add_papers, load_state

NOW = datetime(2026, 11, 21, 21, 30, tzinfo=ZoneInfo("Asia/Shanghai"))
KEY = "sensitive-key-value-never-print"


class DummyResponse:
    def __init__(self, code, body=None):
        self.status_code = code
        self.body = body if body is not None else {}
    def json(self):
        return self.body


class DummyHTTP:
    def __init__(self, response):
        self.response = response
        self.calls = []
    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


def example_quota(*, used=.15, remaining=.85):
    return {"api_key": KEY, "rate_limit": {
        "daily_budget_usd": 1.0, "daily_used_usd": used,
        "daily_remaining_usd": remaining,
        "resets_at": "2026-11-22T00:00:00.000Z",
    }}


def test_missing_key_never_makes_request():
    http = DummyHTTP(DummyResponse(200, example_quota()))
    value = check_openalex_quota(http=http, api_key="")
    assert value["key_status"] == "missing"
    assert not value["key_configured"]
    assert http.calls == []
    assert "MISSING" in summary_line(value)


def test_valid_key_reports_only_numeric_safe_fields():
    http = DummyHTTP(DummyResponse(200, example_quota()))
    result = check_openalex_quota(http=http, api_key=KEY)
    assert result["key_status"] == "verified"
    assert result["daily_remaining_usd"] == .85
    assert result["usage_percent"] == 15
    assert result["warning_level"] == "normal"
    assert http.calls[0][1]["params"]["api_key"] == KEY
    serialized = json.dumps(result, ensure_ascii=False) + summary_line(result)
    assert KEY not in serialized
    assert "CONFIGURED_AND_VERIFIED" in serialized


@pytest.mark.parametrize("usage,level", [(0.69, "normal"), (0.70, "warning"),
                                         (0.9, "critical")])
def test_percentage_warning_thresholds(usage, level):
    status = check_openalex_quota(
        DummyHTTP(DummyResponse(200, example_quota(
            used=usage, remaining=round(1-usage, 3)))), api_key=KEY)
    assert status["warning_level"] == level


@pytest.mark.parametrize("code,want", [(403, "invalid"), (429, "limited"),
                                      (503, "unavailable")])
def test_failed_key_checks_never_output_server_body(code, want):
    http = DummyHTTP(DummyResponse(code, {
        "api_key": KEY, "reason": "key_not_activated",
        "message": "https://api.openalex.org/rate-limit?api_key=" + KEY,
    }))
    result = check_openalex_quota(http, api_key=KEY)
    assert result["key_status"] == want
    assert KEY not in json.dumps(result) + summary_line(result)


def test_bad_rate_limit_payload_does_not_claim_verification():
    v = check_openalex_quota(DummyHTTP(DummyResponse(200, {
        "api_key": KEY, "rate_limit": {"daily_budget_usd": 1}
    })), api_key=KEY)
    assert v["key_status"] == "unavailable"
    assert v["daily_remaining_usd"] is None


@pytest.mark.parametrize("code,body,kind", [
    (429, {"reason": "daily_budget"}, OpenAlexQuotaExhausted),
    (429, {"error": "not_enough_credits"}, OpenAlexQuotaExhausted),
    (429, {"reason": "requests_per_second"}, OpenAlexRetryLater),
    (429, {"reason": "first_dollar"}, OpenAlexRetryLater),
    (403, {"error": "key_not_activated"}, OpenAlexKeyRejected),
])
def test_openalex_throttle_classifies_without_waiting(monkeypatch, code, body, kind):
    def fake_request(self, method, url, *args, **kwargs):
        return DummyResponse(code, body)
    monkeypatch.setattr(requests.Session, "request", fake_request)
    client = CountingSession()
    with pytest.raises(kind):
        client.request("GET", "https://api.openalex.org/works", params={"api_key": KEY})
    assert client.api_counts["OpenAlex"] == 1


def test_openalex_http_adapter_does_not_retry_429():
    client = session()
    retry = client.adapters["https://api.openalex.org/"].max_retries
    assert 429 not in retry.status_forcelist
    assert retry.total == 2


def test_quota_failure_restores_state_and_does_not_mark_scan_complete(monkeypatch, tmp_path):
    old = {"key": "doi:10.1/old", "title": "Prior paper",
           "doi": "10.1/old", "publication_date": "2026-11-17"}
    state = {"version": 1, "papers": {}, "last_delivery": {},
             "last_scan_date": "2026-11-20"}
    add_papers(state, "test", [old], NOW)
    before = list(state["papers"])
    config = {"settings": {}, "subscriptions": [
        {"id": "test", "name": "Test", "enabled": True,
         "mode": "query", "query": "body image"}]}
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    monkeypatch.setattr(runner, "session", lambda: object())
    def fail(*args):
        state["papers"]["temporary"] = {"paper": {"key": "temporary"}}
        raise OpenAlexQuotaExhausted("Daily free budget exhausted")
    monkeypatch.setattr(runner, "query_openalex", fail)
    path = tmp_path / "state.json"
    with pytest.raises(OpenAlexQuotaExhausted):
        runner.scan(config, state, NOW, path)
    persisted = load_state(path)
    assert list(persisted["papers"]) == before
    assert persisted["last_scan_date"] == "2026-11-20"
    assert not persisted.get("last_scan_at")
    assert persisted["openalex_scan_health"]["status"] == "deferred"
    assert persisted["openalex_scan_health"]["reason"] == "OpenAlexQuotaExhausted"
    snapshot = (tmp_path / "status.json").read_text()
    assert "deferred" in snapshot
    assert KEY not in snapshot



def test_short_per_second_throttle_retries_exactly_once(monkeypatch):
    responses = [
        DummyResponse(429, {"reason": "requests_per_second"}),
        DummyResponse(200, {"results": []}),
    ]
    responses[0].headers = {"Retry-After": "0.5"}
    calls, waits = [], []
    def fake_request(self, method, url, *args, **kwargs):
        calls.append(url)
        return responses.pop(0)
    monkeypatch.setattr(requests.Session, "request", fake_request)
    monkeypatch.setattr("digest.source.time.sleep", lambda wait: waits.append(wait))
    client = CountingSession()
    response = client.request("GET", "https://api.openalex.org/works",
                              params={"api_key": KEY})
    assert response.status_code == 200
    assert len(calls) == 2 and waits == [0.5]
    assert client.api_counts["OpenAlex"] == 2


def test_long_throttle_wait_is_not_followed(monkeypatch):
    response = DummyResponse(429, {"reason": "first_dollar"})
    response.headers = {"Retry-After": "3600"}
    calls = []
    monkeypatch.setattr(requests.Session, "request",
                        lambda self, *args, **kwargs: calls.append(1) or response)
    monkeypatch.setattr("digest.source.time.sleep",
                        lambda *_: pytest.fail("do not sleep until next quota reset"))
    client = CountingSession()
    with pytest.raises(OpenAlexRetryLater):
        client.request("GET", "https://api.openalex.org/works")
    assert len(calls) == 1
