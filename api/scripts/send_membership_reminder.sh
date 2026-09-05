#!/bin/bash
# Dalga F2 — Üyelik Hatırlatması Wrapper
# Docker container'dan çalıştırma (host cron'undan)

cd /opt/ki-ecosystem/apps/Ki_Daily || exit 1

# Container'da script'i çalıştır
docker exec kidaily-api python /app/scripts/send_membership_reminder.py
exit_code=$?

exit $exit_code
