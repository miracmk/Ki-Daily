"""Ultra-low-quota Antigravity (`agy`) headless CLI client for Ki Daily.

Batches multiple news items into a single `agy -p` call so the ~38k token
system prompt overhead is amortized across 10-20 items instead of paid per item.
Defaults:
  - Classification / matching: `gemini-3.8-flash-low` (minimal quota)
  - Drafting & editorial polish: `gemini-3.8-flash-medium` (low quota, high TR quality)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

AGY_BIN = shutil.which("agy") or "/root/.local/bin/agy"
AGY_WORKDIR = Path("/tmp/agy_kidaily")

MODEL_FAST = os.environ.get("KI_DAILY_AGY_MODEL_FAST", "gemini-3.8-flash-low")
MODEL_QUALITY = os.environ.get("KI_DAILY_AGY_MODEL_QUALITY", "gemini-3.8-flash-medium")


def is_available() -> bool:
    """Return True when `agy` binary exists and current user has credentials."""
    if not Path(AGY_BIN).exists():
        return False
    # agy credentials live under ~/.gemini; root has them, non-root might not
    return (Path.home() / ".gemini").exists()


def _extract_json_any(text: str):
    """Extract first JSON object or array from model text output."""
    text = (text or "").strip()
    # Strip markdown code fences if present
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = text.strip()

    # Try direct parse first
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Find earliest '[' or '{'
    arr_start = text.find("[")
    obj_start = text.find("{")
    if arr_start != -1 and (obj_start == -1 or arr_start < obj_start):
        end = text.rfind("]")
        if end > arr_start:
            return json.loads(text[arr_start : end + 1])
    if obj_start != -1:
        end = text.rfind("}")
        if end > obj_start:
            return json.loads(text[obj_start : end + 1])

    raise ValueError(f"JSON parse edilemedi: {text[:200]}")


def call_agy_json(
    prompt: str,
    model: str = MODEL_FAST,
    timeout_s: int = 120,
    effort: str = "low",
):
    """Invoke `agy -p` headlessly and return parsed JSON (dict or list)."""
    if not is_available():
        raise RuntimeError("agy CLI bu kullanıcı için mevcut/yetkili değil")

    AGY_WORKDIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        AGY_BIN,
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "json",
        "--disable-slash-commands",
        "--print-timeout",
        f"{timeout_s}s",
    ]
    res = subprocess.run(
        cmd,
        cwd=str(AGY_WORKDIR),
        capture_output=True,
        text=True,
        timeout=timeout_s + 15,
    )
    if res.returncode != 0:
        raise RuntimeError(f"agy exit={res.returncode}: {(res.stderr or res.stdout)[:300]}")

    envelope = json.loads(res.stdout)
    if envelope.get("status") != "SUCCESS":
        raise RuntimeError(f"agy status={envelope.get('status')}: {str(envelope)[:300]}")

    return _extract_json_any(envelope.get("response", ""))
