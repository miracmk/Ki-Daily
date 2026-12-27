"""Dalga 3c — TOPIC_FEEDS (ilgi alanı bazlı, coğrafi bölgeden BAĞIMSIZ) ikinci
ingest akışı. `ingest.py`'nin DAKİKADA BİR çalışan `FEEDS` (bölge) döngüsüne
KASITLI OLARAK karıştırılmıyor — ayrı, düşük frekanslı bir cron girişi
(`run_topics.sh`, önerilen: 30 dakikada bir) ile tetiklenmesi gerekiyor.

Aynı `raw_items` tablosunu paylaşır (guid UNIQUE sayesinde ingest.py ile
doğal dedup). Fark: `ilgi_alani` feed anahtarından (TOPIC_FEEDS'in konu adı)
DOĞRUDAN atanır — AI'a sorulmaz, çünkü zaten biliniyor. `bolge` alanı için
yine `classify_with_model()` kullanılır (AI'nin tahmin ettiği bolge kabul
edilir, ilgi_alani alanı ise force-override edilir) — bu yüzden item başına
hâlâ SADECE 1 sınıflandırma çağrısı yapılır, ingest.py ile aynı maliyet
profili.

KADEMELİ AÇILIŞ TAMAMLANDI (2026-09-06): Kaynaklar bu oturumda kapsamlı
şekilde curl ile doğrulandı ve haftalarca test edildi; `run_topics.sh` artık
cron'a bağlı (30 dakikada bir). `TOPIC_LIMIT=None` ile TOPIC_FEEDS'in tamamı
taranıyor. Sorun çıkarsa `run_log` üzerinden izlenip tekrar sınırlanabilir.
"""
from __future__ import annotations

import sys
import time

import db
from env_loader import load_env
from ingest import classify_with_model, fetch_feed, guid_for, safe_err
from sources import TOPIC_FEEDS

TOPIC_LIMIT: int | None = None


def run() -> dict:
    load_env()
    db.init_db()

    stats = {"feeds_ok": 0, "feeds_failed": 0, "items_new": 0, "items_relevant": 0, "items_irrelevant": 0, "items_pending": 0}

    topics = list(TOPIC_FEEDS.items())
    if TOPIC_LIMIT is not None:
        topics = topics[:TOPIC_LIMIT]

    conn = db.connect()
    try:
        for ilgi_alani, feed_list in topics:
            for source_name, feed_url in feed_list:
                entries = fetch_feed(feed_url)
                if not entries:
                    stats["feeds_failed"] += 1
                    continue
                stats["feeds_ok"] += 1

                for entry in entries:
                    try:
                        guid = guid_for(entry, feed_url)
                        # ingest.py ile AYNI bug fix (2026-09-06) — bkz. o dosyadaki
                        # yorum. Sadece zaten sınıflandırılmış item'lar atlanıyor.
                        existing = conn.execute(
                            "SELECT id, status FROM raw_items WHERE guid=?", (guid,)
                        ).fetchone()
                        if existing and existing["status"] != "new":
                            continue

                        title = (entry.get("title") or "").strip()
                        summary = (entry.get("summary") or entry.get("description") or "").strip()
                        link = entry.get("link")
                        published = entry.get("published") or entry.get("updated")
                        if not title:
                            continue

                        if not existing:
                            conn.execute(
                                """INSERT INTO raw_items
                                   (guid, link, source_feed, source_name, bolge, ilgi_alani, title_raw, content_raw, published_at, fetched_at, status)
                                   VALUES (?,?,?,?,?,?,?,?,?,?,'new')""",
                                (guid, link, feed_url, source_name, None, ilgi_alani, title, summary, published, int(time.time())),
                            )
                            conn.commit()
                            stats["items_new"] += 1

                        # bolge_hint "TR" — feed global/konu-bazlı, AI'dan yine de
                        # en uygun bölgeyi tahmin etmesi isteniyor; model başarısız
                        # olursa _normalize_bolge bu hint'e düşer, o yüzden GEÇERLİ
                        # bir kod olmalı ("Genel" 2026-09-06'da bu yüzden bir kaçak
                        # değer olarak DB'ye sızmıştı, düzeltildi).
                        result = classify_with_model(title, summary, "TR", source_name, ask_bolge=True)
                        if result is None:
                            stats["items_pending"] += 1
                            continue

                        new_status = "relevant" if result.relevant else "irrelevant"
                        conn.execute(
                            "UPDATE raw_items SET status=?, bolge=?, ilgi_alani=?, relevance_reason=? WHERE guid=?",
                            (new_status, result.bolge, ilgi_alani, result.reason, guid),
                        )
                        conn.commit()
                        stats["items_relevant" if result.relevant else "items_irrelevant"] += 1

                    except Exception as exc:  # noqa: BLE001 - tek item hatası döngüyü durdurmasın
                        print(f"[ingest_topics] item işleme hatası: {safe_err(exc)}", file=sys.stderr)
                        continue
    finally:
        conn.close()

    return stats


if __name__ == "__main__":
    import json
    stats = run()
    print(json.dumps(stats, ensure_ascii=False))
    db.log_run(None, "ingest_topics", True, json.dumps(stats, ensure_ascii=False)[:2000])
