#!/bin/bash
# Ki Daily — Aylık tercih önerisi işi (Dalga C)
# Cron tarafından çalıştırılır: 0 9 1 * * /path/to/run_monthly_review.sh

set -e

API_CONTAINER="kidaily-api"
INTERNAL_TOKEN=$(cat /opt/credentials/kidaily-api.env | grep KIDAILY_INTERNAL_TOKEN | cut -d= -f2)
SITE_BASE="https://daily.kibusiness.co"

if [ -z "$INTERNAL_TOKEN" ]; then
    echo "KIDAILY_INTERNAL_TOKEN bulunamadı"
    exit 1
fi

echo "Aylık tercih önerisi işi başlanıyor..."
curl -s -X POST \
    "${SITE_BASE}/app-api/internal/run-monthly-review" \
    -H "X-Internal-Token: $INTERNAL_TOKEN"

echo "Tamamlandı"
