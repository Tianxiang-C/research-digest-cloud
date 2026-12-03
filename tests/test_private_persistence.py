"""Regression tests for privacy-preserving persistence."""
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import public_digest_runtime
# Import via the script directory, as the Actions command does.
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import persist_private_state as persistence
sys.path.pop(0)


def test_private_git_failure_never_forwards_output(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/state.json").write_text("{}")
    with patch.object(persistence, "validate_private_root", return_value=tmp_path), \
            patch.object(persistence.subprocess, "run", return_value=subprocess.CompletedProcess([], 2)) as run:
        with pytest.raises(RuntimeError, match="Private git command failed"):
            persistence.persist(tmp_path, "digest")
    assert run.call_args.kwargs["stdout"] == subprocess.DEVNULL
    assert run.call_args.kwargs["stderr"] == subprocess.DEVNULL


def test_private_persistence_rejects_pre_staged_changes(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/state.json").write_text("{}")
    with patch.object(persistence, "validate_private_root", return_value=tmp_path), \
            patch.object(persistence.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)) as run:
        with pytest.raises(RuntimeError, match="Unexpected staged changes"):
            persistence.persist(tmp_path, "digest")
    assert run.call_count == 1
