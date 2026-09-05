"""
Entegrasyon uç noktaları (webhook, Notion)
Dalga H — H2/H3
"""
import logging
import requests
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel

from ..config import get_settings
from ..db import db_session
from .admin_dashboard import get_admin_user
from .send import get_admin_settings

logger = logging.getLogger(__name__)
router = APIRouter()

NOTION_CREDS_PATH = Path("/opt/credentials/notion.env")
NOTION_VERSION = "2025-09-03"


# ============================================================================
# Notion entegrasyonu
# ============================================================================

def get_notion_api_key() -> Optional[str]:
    """
    /opt/credentials/notion.env dosyasından NOTION_API_KEY'i oku.
    Dosya yoksa veya anahtar bulunamazsa None döner.
    """
    try:
        if not NOTION_CREDS_PATH.exists():
            logger.warning(f"Notion credentials file not found: {NOTION_CREDS_PATH}")
            return None

        content = NOTION_CREDS_PATH.read_text()
        for line in content.splitlines():
            if line.startswith("NOTION_API_KEY="):
                return line.split("=", 1)[1].strip()

        logger.warning("NOTION_API_KEY not found in credentials file")
        return None
    except Exception as e:
        logger.exception(f"Error reading Notion credentials: {e}")
        return None


@router.post('/admin/integrations/notion/export')
async def export_to_notion(kid_sess: Optional[str] = Cookie(None)):
    """
    Admin tarafından tetiklenen tek seferlik Notion aktarımı.
    Abone listesini Notion database'ine yazır.

    Başarı: 200 + {"exported": N}
    Hata: 400 notion_database_id boşsa, 503 credential yoksa, 403 auth
    """
    # Admin auth
    try:
        admin = get_admin_user(kid_sess)
    except HTTPException:
        raise HTTPException(status_code=403, detail="Unauthorized")

    # Notion API key'i kontrol et
    api_key = get_notion_api_key()
    if not api_key:
        logger.warning("Notion export attempted but credentials not configured")
        raise HTTPException(
            status_code=503,
            detail="Notion credential yapılandırılmadı (/opt/credentials/notion.env)"
        )

    # admin_settings'den database ID'sini al
    admin_settings = get_admin_settings()
    database_id = admin_settings.get('notion_database_id', '').strip()

    if not database_id:
        raise HTTPException(
            status_code=400,
            detail="Notion database ID boş. Admin panelinden ayarlayın."
        )

    # Abone listesini oku
    try:
        with db_session() as conn:
            subscribers = conn.execute("""
                SELECT id, email, status, created_at, confirmed_at,
                       COALESCE(first_name, '') as first_name,
                       COALESCE(last_name, '')  as last_name,
                       COALESCE(phone, '')      as phone,
                       COALESCE(address, '')    as address
                FROM subscribers
                ORDER BY id
            """).fetchall()

        exported = 0
        failed = 0

        for sub in subscribers:
            try:
                # Her satırı Notion'a ekle
                # Notion API, page oluşturmakla yapılır
                page_data = {
                    "parent": {"database_id": database_id},
                    "properties": {
                        "Email": {"title": [{"text": {"content": sub['email']}}]},
                        "Status": {"select": {"name": sub['status']}},
                        "Subscriber ID": {"number": sub['id']},
                        "Created At": {"date": {"start": sub['created_at'][:10]}},
                        # §2 (PLAN_SYNC_VE_PROFIL.md): profil alanları
                        "First Name": {"rich_text": [{"text": {"content": sub['first_name']}}]},
                        "Last Name": {"rich_text": [{"text": {"content": sub['last_name']}}]},
                        "Phone": {"phone_number": sub['phone'] or None},
                        "Address": {"rich_text": [{"text": {"content": sub['address']}}]},
                    }
                }

                response = requests.post(
                    "https://api.notion.com/v1/pages",
                    json=page_data,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                        "Notion-Version": NOTION_VERSION,
                    },
                    timeout=5
                )

                if response.status_code in (200, 201):
                    exported += 1
                else:
                    failed += 1
                    logger.warning(f"Notion export failed for subscriber {sub['id']}: {response.status_code}")

            except Exception as e:
                failed += 1
                logger.exception(f"Error exporting subscriber {sub['id']} to Notion: {e}")

        logger.info(f"Notion export completed: {exported} exported, {failed} failed")
        return {"exported": exported, "failed": failed}

    except Exception as e:
        logger.exception(f"Error reading subscribers for Notion export: {e}")
        raise HTTPException(status_code=500, detail="Hata oluştu")


# ============================================================================
# Webhook yardımcı fonksiyon (send.py ve subs.py tarafından çağrılır)
# ============================================================================

def send_webhook(event: str, data: dict) -> bool:
    """
    admin_settings.webhook_url'ye POST at.
    Başarı: True, Hata: False (hiçbir zaman exception fırlatmaz — K6)

    Kullanım örneği:
        send_webhook("subscriber.activated", {"subscriber_id": 42, "status": "active"})
    """
    try:
        admin_settings = get_admin_settings()
        webhook_url = admin_settings.get('webhook_url', '').strip()

        if not webhook_url:
            # Webhook disabled
            return True

        # ISO 8601 timestamp
        from datetime import datetime, timezone
        at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        payload = {
            "event": event,
            "at": at,
            "data": data
        }

        response = requests.post(
            webhook_url,
            json=payload,
            timeout=5
        )

        if response.status_code >= 200 and response.status_code < 300:
            logger.info(f"Webhook sent: {event}")
            return True
        else:
            logger.warning(f"Webhook failed: {event} → {response.status_code}")
            return False

    except Exception as e:
        # Webhook başarısızlığı hiçbir zaman API'yi çökertmez
        logger.warning(f"Webhook error ({event}): {e}")
        return False


# ============================================================================
# Google Sheets entegrasyonu
# ============================================================================

@router.post('/admin/integrations/gsheets/export')
async def export_to_gsheets(kid_sess: Optional[str] = Cookie(None)):
    """
    Abone listesini Google Sheets'e yazır.
    Dalga H — H6 (İSKELET — credential henüz yok)

    - Credential dosyası yoksa: 503
    - Credential varsa: gerçek Google Sheets API çağrısı
    """
    # Admin auth
    try:
        admin = get_admin_user(kid_sess)
    except HTTPException:
        raise HTTPException(status_code=403, detail="Unauthorized")

    # Credential dosyasını kontrol et
    CRED_PATH = Path("/opt/credentials/kidaily-gsheets.json")
    if not CRED_PATH.exists():
        logger.warning("Google Sheets credentials not found, returning 503")
        raise HTTPException(
            status_code=503,
            detail="Google Sheets credential yapılandırılmadı (/opt/credentials/kidaily-gsheets.json)"
        )

    try:
        from google.auth.transport.requests import Request
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
    except ImportError:
        logger.warning("google-api-python-client not installed, returning 503")
        raise HTTPException(
            status_code=503,
            detail="Google Sheets export not available"
        )

    try:
        # admin_settings'den spreadsheet ID'sini al
        admin_settings = get_admin_settings()
        spreadsheet_id = admin_settings.get('gsheets_spreadsheet_id', '').strip()

        if not spreadsheet_id:
            raise HTTPException(
                status_code=400,
                detail="Google Sheets spreadsheet ID boş. Admin panelinden ayarlayın."
            )

        # Credential'ı yükle
        creds = Credentials.from_service_account_file(
            str(CRED_PATH),
            scopes=["https://www.googleapis.com/auth/spreadsheets"]
        )

        # Google Sheets API'ye bağlan
        service = build("sheets", "v4", credentials=creds)

        # Abone listesini oku (§2: paylaşılan SHEET_HEADER/sheet_row_for ile — hem bu
        # manuel tam export hem gsheets_sync.py'deki gerçek zamanlı senkron AYNI formatı üretir)
        from ..exports import get_subscribers_for_export, SHEET_HEADER, sheet_row_for
        subscribers = get_subscribers_for_export()

        header = list(SHEET_HEADER)

        def row_for(sub):
            return sheet_row_for(sub)

        # Mevcut "Newsletter Subs" tablosunun sekme yapısıyla uyumlu:
        # üyeler (active/pending) -> Subscribed, çıkanlar -> Unsubscribed.
        # Her kişi için sağlanan TÜM alanlar (status, personalize, digest_mode,
        # tarihler dahil) yazılır — sadece e-posta değil.
        subscribed_rows = [header] + [
            row_for(s) for s in subscribers if s.get('status') in ('active', 'pending')
        ]
        unsubscribed_rows = [header] + [
            row_for(s) for s in subscribers if s.get('status') in ('unsubscribed', 'bounced')
        ]

        total_updated = 0
        for sheet_name, rows in (('Subscribed', subscribed_rows), ('Unsubscribed', unsubscribed_rows)):
            # Sekme yoksa oluştur (mevcut "Newsletter Subs" tablosunda zaten var,
            # ama farklı bir spreadsheet'te de çalışsın diye savunmacı).
            try:
                service.spreadsheets().batchUpdate(
                    spreadsheetId=spreadsheet_id,
                    body={"requests": [{"addSheet": {"properties": {"title": sheet_name}}}]}
                ).execute()
            except Exception:
                pass  # Sekme zaten varsa Google API 400 döner, yoksay

            # Önce eski içeriği temizle, sonra güncel veriyi yaz (stale satır kalmasın)
            service.spreadsheets().values().clear(
                spreadsheetId=spreadsheet_id, range=f"'{sheet_name}'!A:Z"
            ).execute()
            response = service.spreadsheets().values().update(
                spreadsheetId=spreadsheet_id,
                range=f"'{sheet_name}'!A1",
                valueInputOption='RAW',
                body={'values': rows}
            ).execute()
            total_updated += response.get('updatedCells', 0)

        logger.info(f"Admin {admin['email']} exported {len(subscribers)} subscribers to Google Sheets")
        return {
            "exported": len(subscribers),
            "subscribed": len(subscribed_rows) - 1,
            "unsubscribed": len(unsubscribed_rows) - 1,
            "updated_cells": total_updated,
        }

    except Exception as e:
        logger.exception(f"Error exporting to Google Sheets: {e}")
        raise HTTPException(status_code=500, detail="Dışa aktarma başarısız")
