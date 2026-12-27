#!/bin/bash
# Cron entrypoint — dakikada-1 canlı takip (RSS tara, eşleştir, yaz/güncelle).
# Yayın yapmaz; sadece news_archive.db'yi taze tutar.
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$DIR/venv/bin/python3" "$DIR/live_check.py"
