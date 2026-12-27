#!/bin/bash
# Bekçi (watchdog) — Hermes'in kendi cron daemon'ı (jobs.json, mail.kibusiness.co
# üzerinde çalışıyor, bu makinede DEĞİL) bir Sabah/Akşam Ajansı koşusunu
# atlarsa/kaçırırsa diye BAĞIMSIZ bir yedek. 2026-09-06'da jobs.json'daki
# next_run_at alanının bir gün ileri kaydığı (last_run_at güncellenmemiş
# görünen) bir tutarsızlık fark edildi — gerçek koşu run_log'a göre o gün
# BAŞARILI olmuştu, yani muhtemelen sadece jobs.json'un görüntüleme
# alanlarında bir gecikme/hata vardı, gerçek tetikleme etkilenmemişti. Ama
# emin olmak için, "gerçekten oldu mu" sorusunu HER ZAMAN bu pipeline'ın
# KENDİ run_log tablosuna (tek güvenilir kaynak) sorup, o gün için ilgili
# vardiya hiç BAŞARILI çalışmamışsa kendisi tetikliyor. Hermes'in cron'u
# zaten çalıştırdıysa bu script hiçbir şey yapmadan sessizce çıkar — çifte
# yayın riski yok (run_agency.py --vardiya zaten günde-bir idempotent).
#
# Kullanım: watchdog_agency.sh Sabah|Aksam
# Root crontab'a EKLENDİ (2026-09-06): normal saatten ~15dk sonra çalışır.
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VARDIYA_ARG="${1:?Kullanım: watchdog_agency.sh Sabah|Aksam}"

# DB'de Akşam "ş" ile tutuluyor, script argümanı ASCII "Aksam" olabilir.
case "$VARDIYA_ARG" in
    Sabah) VARDIYA_DB="Sabah"; RUN_SCRIPT="run_sabah.sh" ;;
    Aksam|Akşam) VARDIYA_DB="Akşam"; RUN_SCRIPT="run_aksam.sh" ;;
    *) echo "[watchdog] bilinmeyen vardiya: $VARDIYA_ARG" >&2; exit 1 ;;
esac

ALREADY_OK=$("$DIR/venv/bin/python3" -c "
import sqlite3, datetime
conn = sqlite3.connect('$DIR/news_archive.db')
today = datetime.date.today().isoformat()
row = conn.execute(
    \"SELECT COUNT(*) FROM run_log WHERE phase='run_agency' AND vardiya=? AND ok=1 AND date(run_at,'unixepoch','localtime')=?\",
    ('$VARDIYA_DB', today),
).fetchone()
print(row[0])
")

if [ "${ALREADY_OK:-0}" -gt 0 ]; then
    echo "[watchdog] $VARDIYA_DB bugün zaten başarıyla çalışmış (Hermes cron), müdahale gerekmiyor."
    exit 0
fi

echo "[watchdog] $VARDIYA_DB bugün run_log'da BAŞARILI görünmüyor — bizzat tetikleniyor."
exec "$DIR/$RUN_SCRIPT"
