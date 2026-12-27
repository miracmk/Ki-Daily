#!/usr/bin/env python3
"""Weekly SQLite maintenance for Ki Business Daily.

Prunes only `raw_items` with status='irrelevant' older than 30 days,
checkpoints WAL, and runs VACUUM under `pipeline_lock`.
Never touches `articles` or `run_log`.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from pathlib import Path

import pipeline_lock

DB_PATH = Path(__file__).resolve().parent / "news_archive.db"


def run_maintenance(retention_days: int = 30) -> dict:
    if not DB_PATH.exists():
        return {"ok": False, "error": f"DB not found: {DB_PATH}"}

    before_bytes = DB_PATH.stat().st_size
    cutoff = int(time.time()) - retention_days * 86400

    with pipeline_lock.pipeline_lock(wait_seconds=120) as acquired:
        if not acquired:
            return {"ok": False, "error": "pipeline_lock timeout"}

        conn = sqlite3.connect(str(DB_PATH), timeout=60.0)
        try:
            articles_before = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
            cur = conn.execute(
                "DELETE FROM raw_items WHERE status = 'irrelevant' AND fetched_at < ?",
                (cutoff,),
            )
            deleted_rows = cur.rowcount
            conn.commit()
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.execute("VACUUM")
            articles_after = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        finally:
            conn.close()

    after_bytes = DB_PATH.stat().st_size
    return {
        "ok": True,
        "deleted_irrelevant_rows": deleted_rows,
        "articles_before": articles_before,
        "articles_after": articles_after,
        "before_mb": round(before_bytes / (1024 * 1024), 2),
        "after_mb": round(after_bytes / (1024 * 1024), 2),
        "freed_mb": round((before_bytes - after_bytes) / (1024 * 1024), 2),
    }


if __name__ == "__main__":
    res = run_maintenance()
    print(json.dumps(res, ensure_ascii=False))
    sys.exit(0 if res.get("ok") else 1)
