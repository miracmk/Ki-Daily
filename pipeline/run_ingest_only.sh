#!/bin/bash
# Cron entrypoint — gün içi sürekli RSS taraması (yazım/yayın yok).
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$DIR/venv/bin/python3" "$DIR/ingest_only.py"
