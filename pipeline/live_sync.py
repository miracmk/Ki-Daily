#!/usr/bin/env python3
"""30-minute real-time live news sync for Ki Business Daily.

- Runs ingest.run() + writer.run(limit=12) chronologically (no topic weighting).
- Exports the latest 50 articles (written + published) to `dist/api/live.json`
  so both the website and Flutter mobile app display real-time breaking headlines
  between Morning (08:30) and Evening (22:30) email digests.
- Does NOT trigger Morning/Evening newsletter emails (those stay in run_sabah/run_aksam).
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import db
import ingest
import pipeline_lock
import quality_gate
import writer

APP_ROOT = Path(__file__).resolve().parent.parent
LIVE_JSON_PATH = APP_ROOT / "dist" / "api" / "live.json"
SITE_BASE = "https://daily.kibusiness.co"

BOLGE_LABELS = {
    "TR": "Türkiye", "USA": "Amerika", "UK": "İngiltere", "EU": "Avrupa Birliği",
    "DE": "Almanya", "FR": "Fransa", "MNE": "Karadağ", "RS": "Sırbistan",
    "RU": "Rusya", "ASIA": "Asya", "UAE_MENA": "BAE / MENA", "LATAM": "Güney Amerika",
}


def _slugify(text: str, maxlen: int = 40) -> str:
    t = (text or "").lower()
    for a, b in (("ı", "i"), ("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ö", "o"), ("ç", "c")):
        t = t.replace(a, b)
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:maxlen].strip("-") or "haber"


def export_live_json(limit: int = 50) -> int:
    conn = db.connect()
    try:
        rows = conn.execute(
            """
            SELECT id, headline, ozet, detay, image_url, source_name, source_url,
                   bolge, ilgi_alani, vardiya, status, created_at
            FROM articles
            WHERE status IN ('written', 'published')
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    finally:
        conn.close()

    items = []
    now_ts = time.time()
    for r in rows:
        bolge = r["bolge"] or "TR"
        ts = r["created_at"] or int(now_ts)
        iso = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().isoformat()
        items.append({
            "id": r["id"],
            "headline": r["headline"],
            "ozet": r["ozet"],
            "detay": r["detay"],
            "image_url": r["image_url"],
            "source_name": r["source_name"],
            "source_url": r["source_url"],
            "bolge": bolge,
            "section": BOLGE_LABELS.get(bolge, bolge),
            "ilgi_alani": r["ilgi_alani"],
            "vardiya": r["vardiya"],
            "published_at": iso,
            "relative_time": quality_gate.format_relative_tr(ts, now=now_ts),
            "slug": _slugify(r["headline"]),
            "url": f"{SITE_BASE}/",
        })

    LIVE_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": datetime.now(timezone.utc).astimezone().isoformat(),
        "count": len(items),
        "articles": items,
    }
    LIVE_JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(items)


def main() -> int:
    with pipeline_lock.pipeline_lock(wait_seconds=15) as acquired:
        if not acquired:
            print(json.dumps({"skipped": True, "reason": "pipeline_lock_busy"}))
            return 0
        db.init_db()
        ingest_stats = ingest.run()
        writer_stats = writer.run(vardiya=None, limit=12)
        live_count = export_live_json(limit=50)
        summary = {
            "ingest": ingest_stats,
            "writer": writer_stats,
            "live_count": live_count,
        }
        print(json.dumps(summary, ensure_ascii=False))
        db.log_run(None, "live_sync_30m", True, json.dumps(summary, ensure_ascii=False)[:2000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
