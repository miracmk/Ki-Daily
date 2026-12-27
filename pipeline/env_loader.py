"""Standalone env loader for Ki Daily pipeline (no external agent dependency).

Reads `/opt/credentials/kidaily-*.env` if present, or falls back to local
`.env` / `pipeline/.env` for self-hosted deployments.
"""
from __future__ import annotations

import os
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_PATHS = (
    Path("/opt/credentials/kidaily-pipeline.env"),
    Path("/opt/credentials/kidaily-api.env"),
    _REPO_ROOT / ".env",
    _REPO_ROOT / "pipeline" / ".env",
)


def load_env(path: Path | None = None) -> None:
    paths = (path,) if path is not None else DEFAULT_ENV_PATHS
    for p in paths:
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
