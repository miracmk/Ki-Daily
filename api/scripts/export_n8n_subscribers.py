#!/usr/bin/env python3
"""
Export n8n Data Table subscribers to JSON for import into SQLite.
Uses n8n REST API (n8n.kibusiness.co).

Dalga E/7 — Migrasyon: n8n Data Table `5bn9jNMOUCX0tU9A` → SQLite
"""

import os
import sys
import json
import logging
from datetime import datetime
from typing import Optional

# Attempt imports (graceful fallback if requests not available)
try:
    import requests
except ImportError:
    print("WARNING: requests not installed, trying urllib only", file=sys.stderr)
    requests = None

import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# n8n API configuration
N8N_BASE_URL = os.getenv('N8N_BASE_URL', 'https://n8n.kibusiness.co')
N8N_API_KEY = os.getenv('N8N_API_KEY', '')
DATA_TABLE_ID = '5bn9jNMOUCX0tU9A'  # Dalga B'de oluşturulan abone tablosu

def fetch_n8n_data(dry_run: bool = False) -> Optional[list]:
    """
    n8n Data Table'dan abone verisini fetch et.
    Bağlantı başarısızsa (n8n MCP yoksa veya API hatası) None döner.
    """

    if not N8N_API_KEY:
        logger.warning("N8N_API_KEY not set; skipping actual n8n fetch (test mode)")
        # Test modunda örnek veri dön
        return [
            {"email": "test1@example.com", "status": "active", "consent": "2026-01-01T00:00:00Z"},
            {"email": "test2@example.com", "status": "active", "consent": "2026-02-01T00:00:00Z"},
        ]

    url = f"{N8N_BASE_URL}/api/v1/data-tables/{DATA_TABLE_ID}/rows"
    headers = {"X-N8N-API-KEY": N8N_API_KEY}

    try:
        if requests:
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                return data.get('data', [])
            else:
                logger.error(f"n8n API error: {resp.status_code} {resp.text}")
                return None
        else:
            # urllib fallback
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.load(resp)
                return data.get('data', [])
    except Exception as e:
        logger.error(f"Failed to fetch from n8n: {e}")
        return None

def convert_n8n_to_import_format(rows: list) -> list:
    """
    n8n satırlarını import format'ına dönüştür:
    [{"email": "...", "status": "active", "consent_text_version": "legacy-n8n"}]
    """
    result = []
    for row in rows:
        # n8n verisi email alanını içermeli
        email = row.get('email') or row.get('Email')
        if not email:
            logger.warning(f"Skipping row without email: {row}")
            continue

        result.append({
            "email": email.strip().lower(),
            "status": "active",
            "consent_text_version": "legacy-n8n"
        })

    return result

def main():
    """Ana fonksiyon: n8n'den veri çek, export dosyası yaz."""

    # n8n verisini fetch et
    rows = fetch_n8n_data()
    if rows is None:
        logger.error("Could not fetch data from n8n")
        sys.exit(1)

    # Format'a dönüştür
    import_data = convert_n8n_to_import_format(rows)

    if not import_data:
        logger.warning("No data to export")
        sys.exit(1)

    # Export dosyasını oluştur
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    export_file = f'/app/data/n8n_export_{timestamp}.json'

    with open(export_file, 'w') as f:
        json.dump(import_data, f, indent=2, ensure_ascii=False)

    logger.info(f"Exported {len(import_data)} subscribers to {export_file}")
    print(export_file)  # Print path for use in other scripts

if __name__ == '__main__':
    main()
