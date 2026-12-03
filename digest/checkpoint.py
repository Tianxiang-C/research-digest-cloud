"""Validated, crash-resistant checkpoints for completed AI digest batches.

Only PUBLIC article titles/abstracts and generated summaries are cached.
Credentials never enter the fingerprint or the files. The private repository's
GitHub Actions workflow persists these files even if a later batch fails.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Callable, Any

from .llm import _targets
from .settings import DATA_ROOT

LOG = logging.getLogger(__name__)
CACHE_DIR = DATA_ROOT / "data" / "ai_cache"
CACHE_VERSION = 1


def fingerprint(instructions: str, prompt: str, cfg: dict,
                sub: dict, *, max_tokens: int) -> str:
    """Content-address each full batch request, including model preference."""
    payload = {
        "cache_version": CACHE_VERSION,
        "request_format": "academic_digest_json_v1",
        "instructions": instructions,
        "prompt": prompt,
        "max_tokens": max_tokens,
        "target_models": _targets(cfg, sub),  # IDs only; never API keys
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def read_batch(key: str, validate: Callable[[str], Any]) -> dict | None:
    path = CACHE_DIR / f"{key}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("fingerprint") != key:
            raise ValueError("fingerprint mismatch")
        # Recheck against the current schema AND exact paper IDs.
        result = validate(json.dumps(data["result"], ensure_ascii=False))
        LOG.info("AI checkpoint 命中: %s（跳过重复调用）", key[:12])
        return result
    except (ValueError, TypeError, KeyError, UnicodeError, OSError) as exc:
        LOG.warning("AI checkpoint 无效，将重新生成: %s (%s)",
                    key[:12], type(exc).__name__)
        return None


def write_batch(key: str, result: dict) -> None:
    """Atomically save only an already-validated, complete batch."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    target = CACHE_DIR / f"{key}.json"
    staged = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         prefix=".checkpoint-",
                                         suffix=".tmp", dir=CACHE_DIR,
                                         delete=False) as handle:
            staged = Path(handle.name)
            json.dump({"fingerprint": key, "result": result},
                      handle, ensure_ascii=False, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(staged, target)
        LOG.info("AI checkpoint 已保存: %s", key[:12])
    finally:
        if staged is not None and staged.exists():
            staged.unlink()
