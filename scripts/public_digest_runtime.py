#!/usr/bin/env python3
"""Run trusted public source against a separate PRIVATE data checkout.

No source/article data is printed to public GitHub Actions logs. The original
digest process remains unchanged in its SMTP, receipt and AI logic.

The data_root must be a different Git working tree from this public source.
Never enable for untrusted PR code or publicly uploaded artifacts.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[1]

ALLOWED_MODES = {
    "auto", "daily-brief", "scan", "preview-daily", "preview-daily-ai",
    "preview-weekly", "preview-editorial", "preview-citing", "preview-layout", "mail-test", "probe",
}
NON_SENDING_MODES = {
    "scan", "preview-daily", "preview-daily-ai",
    "preview-weekly", "preview-editorial", "preview-citing", "preview-layout", "probe",
}


def validate_private_root(root: Path) -> Path:
    source = SOURCE_ROOT.resolve()
    private = root.expanduser().resolve()
    if private == source or source in private.parents or private in source.parents:
        raise ValueError("Private data must be a distinct Git checkout")
    if not (private / ".git").exists():
        raise ValueError("Private data checkout is missing")
    if not (private / "config" / "subscriptions.yaml").is_file():
        raise ValueError("Private subscription configuration is missing")
    if not (private / "data" / "state.json").is_file():
        raise ValueError("Private delivery receipt state is missing")
    return private


def run(mode: str, root: Path, *, enabled: bool = False) -> int:
    if mode not in ALLOWED_MODES:
        raise ValueError("Unrecognized digest mode")
    if mode not in NON_SENDING_MODES and not enabled:
        raise ValueError("Sending requires explicit production enablement")
    private = validate_private_root(root)
    env = dict(os.environ)
    env["DIGEST_DATA_ROOT"] = str(private)

    # The original program logs DOI, topic names and paper metadata: never
    # stream its stderr/stdout into a PUBLIC GitHub Actions log.
    runner_temp = Path(os.getenv("RUNNER_TEMP") or tempfile.gettempdir())
    with tempfile.TemporaryDirectory(prefix="digest-secure-", dir=runner_temp) as tmp:
        log_path = Path(tmp) / "internal-run.log"
        with log_path.open("w", encoding="utf-8") as log:
            result = subprocess.run(
                [sys.executable, "-m", "digest", "--mode", mode],
                cwd=SOURCE_ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                check=False, timeout=900,
            )
        # Do not log raw private text, exceptions, API payloads or paper IDs.
        if result.returncode:
            print("Research Digest returned a nonzero status. "
                  "Private output is not published to Actions logs.")
        else:
            print("Research Digest execution completed (private output suppressed).")
        return result.returncode


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=sorted(ALLOWED_MODES), required=True)
    parser.add_argument("--private-data", type=Path, required=True)
    parser.add_argument("--production-enabled", action="store_true")
    args = parser.parse_args()
    try:
        exit_code = run(args.mode, args.private_data,
                        enabled=args.production_enabled)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        print("Research Digest could not complete safely: "
              + type(exc).__name__, file=sys.stderr)
        raise SystemExit(1) from None
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
