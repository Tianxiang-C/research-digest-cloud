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
    for filename in ("digest.yml", "failure-alert.yml", "citing-preview.yml"):
        workflow = (ROOT / ".github" / "workflows" / filename).read_text("utf-8")
        assert "cache: pip" not in workflow
        assert "pip install --no-cache-dir" in workflow
        assert workflow.index("pip install --no-cache-dir") < workflow.index("path: private-data")
        assert all(re.fullmatch(r"[0-9a-f]{40}", ref) for ref in re.findall(r"uses: [^@\s]+@([^\s]+)", workflow))
        assert "persist_private_state.py" in workflow


def test_commit_preview_trigger_is_main_only_path_only_and_cannot_send():
    import yaml
    workflow = (ROOT / ".github/workflows/digest.yml").read_text("utf-8")
    parsed = yaml.safe_load(workflow)
    triggers = parsed[True]  # PyYAML YAML 1.1 treats unquoted 'on' as True.
    assert triggers["push"] == {
        "branches": ["main"],
        "paths": [".github/editorial-preview-request.txt"],
    }
    job = parsed["jobs"]["digest"]
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert "github.event_name == 'schedule' && vars.DIGEST_PRODUCTION_ENABLED == 'true'" in job["if"]
    guard = job["steps"][0]
    execute = next(s for s in job["steps"] if s.get("id") == "execute")
    for step in (guard, execute):
        assert "github.event_name == 'push' && 'preview-editorial'" in step["env"]["RUN_MODE"]
        assert "github.event_name != 'push'" in step["env"]["PRODUCTION_ENABLED"]
    assert '[ "$TRIGGER_EVENT" = push ] && [ "$RUN_MODE" != preview-editorial ]' in guard["run"]
    for k in ("SMTP_HOST","SMTP_PORT","SMTP_USER","SMTP_PASSWORD","EMAIL_FROM","EMAIL_TO"):
        assert execute["env"][k] == "${{ github.event_name != 'push' && secrets." + k + " || '' }}"
    assert "github.event_name == 'push' && 'preview' || 'digest'" in job["steps"][-1]["run"]
    assert "github.event.workflow_run.event == 'schedule'" in (ROOT / ".github/workflows/failure-alert.yml").read_text("utf-8")


def test_preview_persistence_allowlist_excludes_receipts(monkeypatch):
    import sys
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from persist_private_state import PATHS
    assert PATHS["preview"] == ("data/ai_cache", "reports")
    assert "data/state.json" in PATHS["digest"]


def test_citing_preview_has_no_smtp_or_production_permission():
    from scripts.public_digest_runtime import NON_SENDING_MODES
    workflow = (ROOT / ".github/workflows/citing-preview.yml").read_text("utf-8")
    assert "preview-citing" in NON_SENDING_MODES
    assert "branches: [main]" in workflow
    assert "paths: ['.github/citing-preview-request.txt']" in workflow
    assert "group: research-digest-public-production" in workflow
    assert "SMTP_" not in workflow and "EMAIL_TO" not in workflow
    assert "--production-enabled" not in workflow
    assert "persist_private_state.py --mode preview" in workflow
    assert "pull_request" not in workflow and "workflow_dispatch" not in workflow


def test_console_build_config_preserves_existing_runtime_bindings():
    import json
    cfg = json.loads((ROOT / "console/wrangler.build.jsonc").read_text("utf-8"))
    assert cfg == {
        "name": "research-digest-console", "main": "src/worker.mjs",
        "compatibility_date": "2026-11-21", "keep_vars": True,
        "assets": {"directory": "./public", "binding": "ASSETS", "run_worker_first": True},
    }


def test_production_readiness_diagnostic_does_not_access_secrets():
    import yaml
    wf = yaml.safe_load((ROOT / ".github/workflows/verify.yml").read_text("utf-8"))
    step = wf["jobs"]["verify"]["steps"][0]
    assert step["if"] == "${{ github.event_name == 'push' && github.ref == 'refs/heads/main' }}"
    assert step["env"] == {"PRODUCTION_READY": "${{ vars.DIGEST_PRODUCTION_ENABLED == 'true' }}"}
    assert "secrets." not in str(step)
    assert "Production readiness flag: enabled" in step["run"]
    assert "Production readiness flag: not enabled" in step["run"]


def test_morning_delivery_check_preserves_original_four_check_times():
    import yaml
    wf = yaml.safe_load((ROOT / ".github/workflows/digest.yml").read_text("utf-8"))
    assert wf[True]["schedule"] == [{"cron": "0 0 * * 1,3,5"}] + [
        {"cron": f"37 {hour} * * *"} for hour in (1, 2, 6, 14)
    ]



def test_editorial_preview_marker_is_ignored_by_general_ci():
    import yaml
    workflow = (ROOT / ".github/workflows/verify.yml").read_text("utf-8")
    parsed = yaml.safe_load(workflow)
    triggers = parsed[True]  # PyYAML YAML 1.1 treats unquoted 'on' as True.
    marker = ".github/editorial-preview-request.txt"
    assert marker in triggers["push"]["paths-ignore"]
    assert marker in triggers["pull_request"]["paths-ignore"]
