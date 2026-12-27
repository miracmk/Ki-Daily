#!/bin/bash
# Cron entrypoint — 30 dakikada bir TOPIC_FEEDS (ilgi alanı bazlı, bölgeden
# bağımsız) taraması. FEEDS'in dakikada-1 döngüsüne kasıtlı olarak
# karıştırılmıyor (ingest_topics.py başındaki açıklamaya bakın).
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$DIR/venv/bin/python3" "$DIR/ingest_topics.py"
