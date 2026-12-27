#!/usr/bin/env python3
"""Ki Daily Ajansı — tek komutla ingest → writer → publish.

Kullanım:
  python3 run_agency.py --vardiya Sabah
  python3 run_agency.py --vardiya Aksam

Cron'dan (no_agent script) VEYA elle (Hermes sohbetinden ya da terminalden)
aynı şekilde çalışır — Hermes'in kendi model-routing/agent sistemine hiç
girmez, bu yüzden drift_skip guard'ından etkilenmez.

Her faz kendi try/except'i içindedir; bir fazın kısmen/tamamen başarısız
olması sonraki fazların denenmesini engellemez. Script gerçek bir fatal
hata (örn. DB dosyasına yazma izni yok) dışında her zaman exit 0 ile biter.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

import db
import pipeline_lock

LOG_DIR = Path(__file__).resolve().parent / "logs"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--vardiya", choices=["Sabah", "Aksam"], default="Sabah")
    args = parser.parse_args()
    vardiya = "Akşam" if args.vardiya == "Aksam" else "Sabah"

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    summary = {"vardiya": vardiya, "started_at": int(time.time()), "phases": {}}

    with pipeline_lock.pipeline_lock(wait_seconds=120) as acquired:
        if not acquired:
            print("[run_agency] pipeline_lock zaman aşımı — yine de devam ediliyor", file=sys.stderr)
        # Faz 1: ingest (catch-up taraması)
        try:
            import ingest
            summary["phases"]["ingest"] = {"ok": True, "stats": ingest.run()}
        except Exception as exc:  # noqa: BLE001
            summary["phases"]["ingest"] = {"ok": False, "error": str(exc)}
            print(f"[run_agency] ingest fazı hata verdi (devam ediliyor): {exc}", file=sys.stderr)
            traceback.print_exc(file=sys.stderr)

        # Faz 2: writer
        try:
            import writer
            summary["phases"]["writer"] = {"ok": True, "stats": writer.run(vardiya, limit=24, use_claude_opus=False)}
        except Exception as exc:  # noqa: BLE001
            summary["phases"]["writer"] = {"ok": False, "error": str(exc)}
            print(f"[run_agency] writer fazı hata verdi (devam ediliyor): {exc}", file=sys.stderr)
            traceback.print_exc(file=sys.stderr)

        # Faz 3: publish (site derleme + best-effort mirror/whatsapp/calendar)
        try:
            import publish
            summary["phases"]["publish"] = {"ok": True, "stats": publish.run(vardiya)}
        except Exception as exc:  # noqa: BLE001
            summary["phases"]["publish"] = {"ok": False, "error": str(exc)}
            print(f"[run_agency] publish fazı hata verdi: {exc}", file=sys.stderr)
            traceback.print_exc(file=sys.stderr)

        ing = summary["phases"].get("ingest", {})
        ing_s = ing.get("stats", {}) if ing.get("ok") else {}
        wri = summary["phases"].get("writer", {})
        wri_s = wri.get("stats", {}) if wri.get("ok") else {}
        ingest_stuck = bool(ing_s.get("items_pending", 0) > 0 and ing_s.get("items_relevant", 0) == 0 and ing_s.get("items_irrelevant", 0) == 0)
        writer_failed_all = bool(wri_s.get("attempted", 0) > 0 and wri_s.get("written", 0) == 0)
        run_ok = bool(ing.get("ok") and wri.get("ok") and summary["phases"].get("publish", {}).get("ok") and not ingest_stuck and not writer_failed_all)

        summary["ok"] = run_ok
        summary["finished_at"] = int(time.time())
        log_path = LOG_DIR / f"run_{summary['started_at']}_{vardiya}.json"
        log_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False))

        db.log_run(vardiya, "run_agency", run_ok, json.dumps(summary, ensure_ascii=False)[:2000])
    return 0  # kasıtlı: gerçek fatal hata dışında her zaman 0


if __name__ == "__main__":
    sys.exit(main())
