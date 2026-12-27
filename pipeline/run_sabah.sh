#!/bin/bash
# Cron entrypoint — Sabah Ajansı. Kendi venv'ini kullanır (feedparser/anthropic
# Hermes'in ana venv'inde yok), Hermes'in agent/model sistemine hiç girmez.
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$DIR/venv/bin/python3" "$DIR/run_agency.py" --vardiya Sabah
