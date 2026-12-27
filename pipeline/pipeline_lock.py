#!/usr/bin/env python3
"""Exclusive non-blocking/timed file lock for Ki Daily pipeline scripts (prevents SQLite contention)."""
from __future__ import annotations

import contextlib
import fcntl
import time
from pathlib import Path
from typing import Iterator

LOCK_PATH = Path("/tmp/kidaily_pipeline.lock")


@contextlib.contextmanager
def pipeline_lock(wait_seconds: int = 30) -> Iterator[bool]:
    """Acquire an exclusive flock on LOCK_PATH; yields True if acquired, False on timeout."""
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    fp = open(LOCK_PATH, "w", encoding="utf-8")
    acquired = False
    deadline = time.monotonic() + max(0, wait_seconds)
    try:
        while True:
            try:
                fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.5)
        yield acquired
    finally:
        if acquired:
            try:
                fcntl.flock(fp.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fp.close()
