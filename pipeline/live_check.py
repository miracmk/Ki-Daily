#!/usr/bin/env python3
"""Dakikada-1 canlı takip.

Akış: RSS tara → yeni/ilgili haberleri bul → her biri için son 48 saatteki
açık makalelerle eşleştir → eşleşme varsa mevcut makaleyi güncelle,
yoksa Sonnet+Opus ile yeni makale yaz ve arşive ekle.

Yayın (Ki_Daily/generator/build.py tetikleme, WhatsApp/Calendar/Notion)
BURADA YAPILMAZ — bu iş Sabah/Akşam Ajansı'na (run_agency.py) ait.
Bu script sadece arşivi ("news_archive.db") sürekli taze ve güncel tutar.

Her faz kendi try/except'inde; bir fazın başarısız olması diğerini
engellemez, script her zaman exit 0 ile biter.
"""
from __future__ import annotations

import json
import sys
import time
import traceback

import db

# Bir dakikalık pencerede sınırsız item işlemeye çalışmak cron fire'ının
# üst üste binmesine yol açabilir (bir sonraki dakika hâlâ öncekini
# işliyor olabilir) — bu yüzden tek koşuda işlenecek yeni-makale sayısını
# sınırlıyoruz. Kalan item'lar 'relevant' durumunda bekler, sonraki
# dakika(lar)da işlenir.
LIVE_WRITE_LIMIT = 3  # Pro hesabının oturum kotasını dakikada 1 tetiklemeyle
# paylaşırken hızlıca tüketmemek için düşürüldü (bkz. konuşma: 2026-09-03
# session-limit olayı) — kalıcı çözüm ayrı bir ANTHROPIC_API_KEY faturalandırmasıdır.


COOLDOWN_SECONDS = 1800  # 30 dk — sık tetiklemelerde kotayı koru


def run() -> dict:
    # Cooldown: son 30 dakikada başarılı live_check varsa atla
    try:
        conn = db.connect()
        row = conn.execute(
            "SELECT MAX(run_at) AS last_at FROM run_log WHERE phase='live_check' AND ok=1"
        ).fetchone()
        conn.close()
        if row and row["last_at"] and (time.time() - row["last_at"]) < COOLDOWN_SECONDS:
            return {"skipped": True, "reason": "cooldown_30m"}
    except Exception:
        pass

    result = {"ingest": None, "writer": None}

    try:
        import ingest
        result["ingest"] = ingest.run()
    except Exception as exc:  # noqa: BLE001
        print(f"[live_check] ingest fazı hata verdi (devam ediliyor): {exc}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)

    try:
        import writer
        result["writer"] = writer.run(vardiya=None, limit=8)
    except Exception as exc:  # noqa: BLE001
        print(f"[live_check] writer fazı hata verdi: {exc}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)

    return result


if __name__ == "__main__":
    stats = run()
    print(json.dumps(stats, ensure_ascii=False))
    if not stats.get("skipped"):
        db.log_run(None, "live_check", True, json.dumps(stats, ensure_ascii=False)[:2000])
    sys.exit(0)
