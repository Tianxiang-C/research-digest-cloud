"""Persist only the approved files in the separate private checkout.

Git errors can contain filenames or private data. Never expose subprocess
output to the public runner log; report only a generic failure.
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from public_digest_runtime import validate_private_root

PATHS = {
    "digest": ("data/state.json", "data/status.json", "data/ai_cache", "reports"),
    "preview": ("data/ai_cache", "reports"),
    "alert": ("data/failure_alert_state.json",),
}


def persist(root: Path, mode: str) -> None:
    root = validate_private_root(root)

    def git(*args: str, allowed: tuple[int, ...] = (0,)) -> int:
        result = subprocess.run(
            ["git", *args], cwd=root, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, check=False, timeout=120,
        )
        if result.returncode not in allowed:
            raise RuntimeError("Private git command failed")
        return result.returncode

    paths = [p for p in PATHS[mode] if (root / p).exists()]
    if not paths:
        return
    # Fail closed if anything was already staged by another process.
    if git("diff", "--cached", "--quiet", allowed=(0, 1)) != 0:
        raise RuntimeError("Unexpected staged changes")
    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    git("add", "--", *paths)
    if git("diff", "--cached", "--quiet", allowed=(0, 1)) == 0:
        return
    message = {"digest": "chore: save private literature digest state",
               "preview": "chore: save private editorial preview",
               "alert": "chore: update private alert cooldown"}[mode]
    git("-c", "commit.gpgsign=false", "commit", "--quiet", "-m", message)
    git("pull", "--rebase", "--quiet")
    git("push", "--quiet")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=sorted(PATHS), required=True)
    parser.add_argument("--private-data", type=Path, required=True)
    args = parser.parse_args()
    try:
        persist(args.private_data, args.mode)
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired):
        print("Private data persistence failed; details withheld.")
        raise SystemExit(1) from None
    print("Private data persistence checked.")


if __name__ == "__main__":
    main()
