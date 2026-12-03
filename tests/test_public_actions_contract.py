"""Protect production/source separation and no-credentials-for-PR policies."""
from pathlib import Path

from scripts.check_public_source import inspect

ROOT = Path(__file__).resolve().parents[1]


def test_public_source_has_no_private_data_or_subscriptions():
    assert inspect(ROOT) == []


def test_production_only_on_trusted_events_and_explicit_gate():
    workflow = (ROOT / ".github/workflows/digest.yml").read_text("utf-8")
    assert "workflow_dispatch:" in workflow
    assert "schedule:" in workflow
    assert "DIGEST_PRODUCTION_ENABLED" in workflow
    assert "pull_request:" not in workflow
    assert "pull_request_target:" not in workflow
    assert "contents: read" in workflow
    assert "contents: write" not in workflow
    assert "path: public-src" in workflow
    assert "path: private-data" in workflow
    assert "DIGEST_PRIVATE_REPO_TOKEN" in workflow
    assert "persist-credentials: false" in workflow
    assert "scripts/public_digest_runtime.py" in workflow
    assert "working-directory: private-data" in workflow


def test_public_watchdog_cannot_run_for_untrusted_pr():
    workflow = (ROOT / ".github/workflows/failure-alert.yml").read_text("utf-8")
    assert "workflow_run:" in workflow
    assert "DIGEST_PRODUCTION_ENABLED" in workflow
    assert "github.event.workflow_run.event == 'schedule'" in workflow
    assert "github.event.workflow_run.head_branch ==" in workflow
    assert "pull_request_target:" not in workflow
    assert "working-directory: private-data" in workflow
    assert "persist_private_state.py --mode alert" in workflow


def test_privileged_jobs_use_pinned_actions_and_no_dependency_cache():
    import re
    for filename in ("digest.yml", "failure-alert.yml"):
        workflow = (ROOT / ".github" / "workflows" / filename).read_text("utf-8")
        assert "cache: pip" not in workflow
        assert "pip install --no-cache-dir" in workflow
        assert workflow.index("pip install --no-cache-dir") < workflow.index("path: private-data")
        assert all(re.fullmatch(r"[0-9a-f]{40}", ref) for ref in re.findall(r"uses: [^@\s]+@([^\s]+)", workflow))
        assert "persist_private_state.py" in workflow
