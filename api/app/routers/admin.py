"""
Admin endpoints — KVKK ve migrasyon (Dalga E/7)
- POST /internal/import-subscribers — n8n verisini SQLite'a import et
- GET /me/export — Abone verisini KVKK md.11 veri taşınabilirliği ile dışarı çıkar
- DELETE /me — Abone ve bağlı tüm verisini sil (ON DELETE CASCADE)
"""

import json
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
import sqlite3

from ..config import get_settings
from ..db import get_db_connection, db_session
from ..tokens import verify_token

logger = logging.getLogger(__name__)
router = APIRouter()

def get_admin_token_header(request: Request) -> str:
    """İç-token (X-Internal-Token) doğrula."""
    token = request.headers.get('X-Internal-Token', '')
    settings = get_settings()
    if token != settings.INTERNAL_TOKEN or not token:
        raise HTTPException(status_code=401, detail='Invalid internal token')
    return token

def get_authenticated_subscriber_id(request: Request) -> int:
    """Oturum cookie'sinden abone ID'sini al."""
    cookie_val = request.cookies.get('kid_sess', '')
    if not cookie_val:
        raise HTTPException(status_code=401, detail='Not authenticated')

    try:
        conn = get_db_connection()
        row = conn.execute(
            'SELECT subscriber_id FROM sessions WHERE id=? AND expires_at > datetime("now")',
            (cookie_val,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=401, detail='Session expired or invalid')
        return row[0]
    except sqlite3.Error as e:
        logger.error(f"DB error in auth: {e}")
        raise HTTPException(status_code=500, detail='Internal error')
    finally:
        conn.close()

# ============================================================================
# POST /internal/import-subscribers — n8n verisini SQLite'a import et
# ============================================================================

@router.post('/internal/import-subscribers')
async def import_subscribers(request: Request):
    """
    n8n Data Table'dan export edilmiş JSON verisini SQLite'a import et.

    Body: JSON array
    [
      {"email": "...", "status": "active", "consent_text_version": "legacy-n8n"},
      ...
    ]

    Query param: ?dry_run=true → gerçekten yazmaz, yanıt raporuna döner
    """

    # Token doğrula
    _ = get_admin_token_header(request)

    # Body JSON'ını oku
    try:
        body = await request.json()
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail='Invalid JSON')

    # dry_run parametresi
    dry_run = request.query_params.get('dry_run', 'false').lower() == 'true'

    if not isinstance(body, list):
        raise HTTPException(status_code=400, detail='Expected JSON array')

    # Veri doğrulama ve sayım
    valid_count = 0
    duplicate_count = 0
    error_details = []

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        for item in body:
            email = item.get('email', '').strip().lower()
            if not email or '@' not in email:
                error_details.append(f"Invalid email: {email}")
                continue

            status = item.get('status', 'active')
            consent_version = item.get('consent_text_version', 'legacy-n8n')

            if not dry_run:
                try:
                    cursor.execute(
                        '''INSERT INTO subscribers(email, status, consent_text_version, confirmed_at)
                           VALUES (?, ?, ?, datetime("now"))''',
                        (email, status, consent_version)
                    )
                    valid_count += 1
                except sqlite3.IntegrityError:
                    # Email zaten mevcut (UNIQUE constraint)
                    duplicate_count += 1
            else:
                # dry_run: sadece say
                existing = cursor.execute(
                    'SELECT id FROM subscribers WHERE email=?',
                    (email,)
                ).fetchone()
                if existing:
                    duplicate_count += 1
                else:
                    valid_count += 1

        if not dry_run:
            conn.commit()

        conn.close()

    except sqlite3.Error as e:
        logger.error(f"Import error: {e}")
        raise HTTPException(status_code=500, detail=f'Database error: {str(e)}')

    return {
        'ok': True,
        'dry_run': dry_run,
        'imported': valid_count,
        'duplicates': duplicate_count,
        'errors': error_details[:10]  # İlk 10 hata
    }

# ============================================================================
# GET /me/export — Abone verisini KVKK md.11 veri taşınabilirliği ile çıkar
# ============================================================================

@router.get('/me/export')
async def export_subscriber_data(request: Request):
    """
    Oturumdaki abone için KVKK md.11 veri taşınabilirliği endpoint'i.
    Tüm kişisel veriyi JSON olarak döner (download uygun).
    """

    subscriber_id = get_authenticated_subscriber_id(request)

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Abone bilgileri
        sub = cursor.execute(
            'SELECT id, email, status, consent_text_version, personalize, created_at, updated_at '
            'FROM subscribers WHERE id=?',
            (subscriber_id,)
        ).fetchone()

        if not sub:
            conn.close()
            raise HTTPException(status_code=404, detail='Subscriber not found')

        # Tercihler
        prefs = cursor.execute(
            'SELECT topic_type, topic_key, interest_level, source, created_at '
            'FROM subscriber_preferences WHERE subscriber_id=?',
            (subscriber_id,)
        ).fetchall()

        # Okuma olayları
        events = cursor.execute(
            'SELECT edition_issue, article_slug, event_type, channel, occurred_at '
            'FROM reading_events WHERE subscriber_id=?',
            (subscriber_id,)
        ).fetchall()

        # Oturumlar
        sessions = cursor.execute(
            'SELECT id, expires_at, created_at '
            'FROM sessions WHERE subscriber_id=?',
            (subscriber_id,)
        ).fetchall()

        conn.close()

        # KVKK veri paketi oluştur
        export_data = {
            'subscriber': {
                'id': sub[0],
                'email': sub[1],
                'status': sub[2],
                'consent_text_version': sub[3],
                'personalize': bool(sub[4]),
                'created_at': sub[5],
                'updated_at': sub[6]
            },
            'preferences': [
                {
                    'topic_type': p[0],
                    'topic_key': p[1],
                    'interest_level': p[2],
                    'source': p[3],
                    'created_at': p[4]
                }
                for p in prefs
            ],
            'reading_events': [
                {
                    'edition_issue': e[0],
                    'article_slug': e[1],
                    'event_type': e[2],
                    'channel': e[3],
                    'occurred_at': e[4]
                }
                for e in events
            ],
            'sessions': [
                {
                    'id': s[0],
                    'expires_at': s[1],
                    'created_at': s[2]
                }
                for s in sessions
            ],
            'export_timestamp': __import__('datetime').datetime.utcnow().isoformat() + 'Z',
            'export_purpose': 'KVKK MD.11 - Kişisel Verilerin Taşınabilirliği Hakkı'
        }

        # JSON olarak döner (client tarayıcı indiriyor)
        return JSONResponse(
            content=export_data,
            headers={
                'Content-Disposition': f'attachment; filename="kidaily_export_{subscriber_id}.json"'
            }
        )

    except sqlite3.Error as e:
        logger.error(f"Export error: {e}")
        raise HTTPException(status_code=500, detail='Internal error')

# ============================================================================
# DELETE /me — Abone ve bağlı tüm verisini sil (ON DELETE CASCADE)
# ============================================================================

@router.delete('/me')
async def delete_subscriber_account(request: Request):
    """
    Oturumdaki aboneyi ve bağlı TÜM verisini sil (ON DELETE CASCADE).
    KVKK md.17 — Silinme Hakkı (Unutulma Hakkı).

    Soft-delete YAPMAZ, gerçek silinme.
    """

    subscriber_id = get_authenticated_subscriber_id(request)

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Abone var mı?
        existing = cursor.execute(
            'SELECT email FROM subscribers WHERE id=?',
            (subscriber_id,)
        ).fetchone()

        if not existing:
            conn.close()
            raise HTTPException(status_code=404, detail='Subscriber not found')

        email = existing[0]

        # Sil — ON DELETE CASCADE tüm bağlantılı verileri siler
        cursor.execute('DELETE FROM subscribers WHERE id=?', (subscriber_id,))
        conn.commit()

        logger.info(f"Subscriber deleted: {email} (id={subscriber_id})")
        conn.close()

        return {'ok': True, 'message': f'Account deleted: {email}'}

    except sqlite3.Error as e:
        logger.error(f"Delete error: {e}")
        raise HTTPException(status_code=500, detail='Internal error')
