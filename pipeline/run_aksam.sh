#!/bin/bash
# Cron entrypoint — Akşam Ajansı.
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$DIR/venv/bin/python3" "$DIR/run_agency.py" --vardiya Aksam
