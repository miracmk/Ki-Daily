"""
Gönderim bildirim sistemi (Dalga B)
Edition yayınlandığında API'ye haber verir
"""
import logging
import os
import requests
from typing import Dict, Optional

logger = logging.getLogger(__name__)

CREDENTIALS_PATH = "/opt/credentials/kidaily-api.env"


def _load_env_fallback(key: str, default: str = "") -> str:
    """
    Ortam değişkeni zaten set edilmişse onu kullan; değilse
    /opt/credentials/kidaily-api.env dosyasından oku.

    KRİTİK: Bu script host cron'u tarafından düz bir process olarak
    çalıştırılıyor (docker container İÇİNDE DEĞİL) — docker-compose'un
    env_file mekanizması sadece kidaily-api container'ına bu değerleri
    veriyor, host'un cron ortamına HİÇ yüklenmiyor. Bu yüzden os.environ
    her zaman boş dönüyordu ve bildirim sessizce atlanıyordu (bulundu:
    2026-09-05, "günlük gönderim zinciri cron'da hiç tetiklenmiyor" hatası).
    """
    value = os.environ.get(key, "")
    if value:
        return value
    try:
        with open(CREDENTIALS_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    if k == key:
                        return v
    except Exception:
        pass
    return default


def notify_edition_published(edition: Dict) -> bool:
    """
    Edition yayınlandığında API'ye POST /internal/edition-published çağrısı yap.

    Args:
        edition: Edition dict (issue, date, date_display, ...)

    Returns:
        bool: Başarı durumu (True = gönderim başarılı, False = hata)

    Note:
        - Hata yutulur, asla build'i çökertmez
        - stderr'e hata kaydedilir
    """
    if not edition:
        logger.error("notify_edition_published: edition is None")
        return False

    try:
        issue = edition.get("issue")
        date_str = edition.get("date")
        date_display = edition.get("date_display", date_str)

        if not issue or not date_str:
            logger.error(f"notify_edition_published: missing issue or date in edition: {edition}")
            return False

        # KIDAILY_INTERNAL_TOKEN — önce env, yoksa credential dosyasından (host cron fallback)
        internal_token = _load_env_fallback("KIDAILY_INTERNAL_TOKEN")
        if not internal_token:
            logger.warning("notify_edition_published: KIDAILY_INTERNAL_TOKEN not set (env veya dosyada), skipping notification")
            return False

        site_base = _load_env_fallback("KIDAILY_SITE_BASE", "https://daily.kibusiness.co")
        api_url = f"{site_base}/app-api/internal/edition-published"

        payload = {
            "issue": issue,
            "date": date_str,
            "date_display": date_display,
            "url": f"{site_base}/sayi/{issue}.html"
        }

        headers = {
            "X-Internal-Token": internal_token,
            "Content-Type": "application/json"
        }

        # Timeout 10 seconds
        response = requests.post(api_url, json=payload, headers=headers, timeout=10)

        if response.status_code == 200:
            logger.info(f"Edition {issue} notification sent successfully to API")
            return True
        elif response.status_code == 409:  # Conflict = already queued
            logger.info(f"Edition {issue} already queued in API")
            return True
        else:
            logger.error(f"API returned status {response.status_code}: {response.text}")
            return False

    except requests.exceptions.RequestException as e:
        # Network error - log and continue
        logger.exception(f"Failed to notify API: {e}")
        return False
    except Exception as e:
        # Catch-all for any other error
        logger.exception(f"Unexpected error in notify_edition_published: {e}")
        return False


def notify_topic_alert(edition: Dict) -> bool:
    """
    D6 (madde 13, hafifletilmiş) — build sonrası API'ye POST /internal/topic-alert
    çağrısı yapar; API bu listeyi kullanıp ilgili aboneye e-posta kuyruğa alır.
    Hata yutulur, asla build'i çökertmez.
    """
    if not edition:
        return False
    try:
        articles = []
        for section in edition.get("sections", []):
            for art in section.get("articles", []):
                articles.append({
                    "slug": art["slug"],
                    "headline": art["headline"],
                    "bolge": art.get("bolge"),
                    "url": f"https://daily.kibusiness.co/articles/{art['slug']}.html",
                })
        if not articles:
            return False

        internal_token = _load_env_fallback("KIDAILY_INTERNAL_TOKEN")
        if not internal_token:
            return False

        site_base = _load_env_fallback("KIDAILY_SITE_BASE", "https://daily.kibusiness.co")
        response = requests.post(
            f"{site_base}/app-api/internal/topic-alert",
            json={"edition_issue": edition["issue"], "articles": articles},
            headers={"X-Internal-Token": internal_token, "Content-Type": "application/json"},
            timeout=10,
        )
        return response.status_code == 200
    except Exception as e:
        logger.warning(f"notify_topic_alert failed: {e}")
        return False


if __name__ == "__main__":
    # Test
    logging.basicConfig(level=logging.INFO)
    test_edition = {
        "issue": 8,
        "date": "2026-09-03",
        "date_display": "3 Eylül 2026"
    }
    result = notify_edition_published(test_edition)
    print(f"Result: {result}")
