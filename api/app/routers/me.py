"""
Kullanıcı hesabı ve tercihler (Dalga C - Alt-bölüm 1)
"""
import logging
import json
from typing import Optional, List
from datetime import datetime
from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel

from ..config import get_settings
from ..db import db_session

logger = logging.getLogger(__name__)
router = APIRouter()


class PreferenceItem(BaseModel):
    topic_type: str = "bolge"
    topic_key: str
    interest_level: str  # want, dont_want


class MePreferencesRequest(BaseModel):
    personalize: bool = True
    preferences: Optional[List[PreferenceItem]] = None


def get_session_subscriber_id(kid_sess: Optional[str]) -> Optional[int]:
    """
    Cookie'den session ID'yi al ve subscriber_id'yi bul.
    Expired session'ı kontrol et.
    """
    if not kid_sess:
        return None

    try:
        with db_session() as conn:
            session = conn.execute(
                "SELECT subscriber_id FROM sessions WHERE id = ? AND expires_at > datetime('now')",
                (kid_sess,)
            ).fetchone()

            if session:
                return session['subscriber_id']
    except Exception as e:
        logger.warning(f"Error checking session: {e}")

    return None


@router.get("/me")
async def get_me(kid_sess: Optional[str] = Cookie(None)):
    """
    Mevcut kullanıcı bilgilerini al.
    Oturum gerekli.
    """
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            # Subscriber bilgileri
            subscriber = conn.execute(
                "SELECT id, email, status, created_at, personalize FROM subscribers WHERE id = ?",
                (subscriber_id,)
            ).fetchone()

            if not subscriber:
                raise HTTPException(status_code=404, detail="Abone bulunamadı")

            # Tercihler
            preferences = conn.execute(
                "SELECT topic_type, topic_key, interest_level, source FROM subscriber_preferences WHERE subscriber_id = ? ORDER BY topic_key",
                (subscriber_id,)
            ).fetchall()

            return {
                "id": subscriber['id'],
                "email": subscriber['email'],
                "status": subscriber['status'],
                "personalize": bool(subscriber.get('personalize', False)),
                "created_at": subscriber['created_at'],
                "preferences": [
                    {
                        "topic_type": p['topic_type'],
                        "topic_key": p['topic_key'],
                        "interest_level": p['interest_level'],
                        "source": p['source']
                    }
                    for p in preferences
                ]
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error fetching user data: {e}")
        raise HTTPException(status_code=500, detail="Hata")


@router.put("/me/preferences")
async def update_preferences(
    req: MePreferencesRequest,
    kid_sess: Optional[str] = Cookie(None)
):
    """
    Kullanıcı tercihlerini güncelle.
    Oturum gerekli.

    explicit kaynağıyla tercihler silinmez, sadece inferred (otomatik) tercihler güncellenir.
    """
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            # Personalize flag'i güncelle
            conn.execute(
                "UPDATE subscribers SET personalize = ?, updated_at = datetime('now') WHERE id = ?",
                (1 if req.personalize else 0, subscriber_id)
            )

            # Tercihleri sil ve yeniden oluştur (explicit tercihler korunur)
            if req.preferences:
                # Mevcut explicit tercihleri koru
                existing_explicit = conn.execute(
                    "SELECT topic_key, interest_level FROM subscriber_preferences WHERE subscriber_id = ? AND source = 'explicit'",
                    (subscriber_id,)
                ).fetchall()

                explicit_dict = {p['topic_key']: p['interest_level'] for p in existing_explicit}

                # Tüm tercihleri sil
                conn.execute(
                    "DELETE FROM subscriber_preferences WHERE subscriber_id = ?",
                    (subscriber_id,)
                )

                # Yeni tercihler ekle
                for pref in req.preferences:
                    # Explicit tercihi kontrol et
                    source = 'explicit'
                    if pref.topic_key in explicit_dict:
                        # Explicit tercih varsa üzerine yazma, existing'i koru
                        conn.execute(
                            "INSERT INTO subscriber_preferences (subscriber_id, topic_type, topic_key, interest_level, source) VALUES (?, ?, ?, ?, ?)",
                            (subscriber_id, pref.topic_type, pref.topic_key, explicit_dict[pref.topic_key], source)
                        )
                    else:
                        # Yeni explicit tercih
                        conn.execute(
                            "INSERT INTO subscriber_preferences (subscriber_id, topic_type, topic_key, interest_level, source) VALUES (?, ?, ?, ?, ?)",
                            (subscriber_id, pref.topic_type, pref.topic_key, pref.interest_level, source)
                        )

            logger.info(f"Preferences updated for subscriber {subscriber_id}")

        return {"ok": True}

    except Exception as e:
        logger.exception(f"Error updating preferences: {e}")
        raise HTTPException(status_code=500, detail="Tercih güncelleme hatası")


@router.get("/me/export")
async def export_user_data(kid_sess: Optional[str] = Cookie(None)):
    """
    KVKK veri taşınabilirliği hakkı — tüm kişisel veriyi JSON olarak indir.
    """
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            # Subscriber
            subscriber = conn.execute(
                "SELECT * FROM subscribers WHERE id = ?",
                (subscriber_id,)
            ).fetchone()

            # Tercihler
            preferences = conn.execute(
                "SELECT * FROM subscriber_preferences WHERE subscriber_id = ? ORDER BY topic_key",
                (subscriber_id,)
            ).fetchall()

            # Okuma olayları
            reading_events = conn.execute(
                "SELECT * FROM reading_events WHERE subscriber_id = ? ORDER BY occurred_at DESC LIMIT 1000",
                (subscriber_id,)
            ).fetchall()

            # Gönderim geçmişi
            send_log = conn.execute(
                "SELECT sl.* FROM send_log sl WHERE sl.subscriber_id = ? ORDER BY sl.created_at DESC LIMIT 1000",
                (subscriber_id,)
            ).fetchall()

            # Öneri geçmişi
            reviews = conn.execute(
                "SELECT * FROM digest_optin_reviews WHERE subscriber_id = ? ORDER BY created_at DESC",
                (subscriber_id,)
            ).fetchall()

            return {
                "subscriber": dict(subscriber) if subscriber else None,
                "preferences": [dict(p) for p in preferences],
                "reading_events": [dict(e) for e in reading_events],
                "send_log": [dict(l) for l in send_log],
                "reviews": [dict(r) for r in reviews],
                "export_at": datetime.utcnow().isoformat()
            }

    except Exception as e:
        logger.exception(f"Error exporting user data: {e}")
        raise HTTPException(status_code=500, detail="Dışa aktarma hatası")


@router.delete("/me")
async def delete_account(kid_sess: Optional[str] = Cookie(None)):
    """
    KVKK silme hakkı — hesabı ve tüm verileri sil.
    ON DELETE CASCADE sayesinde tercihler, okuma olayları vb. otomatik silinir.
    """
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            # Subscriber'ı sil (CASCADE: preferences, reading_events, send_log, reviews vb. silinecek)
            result = conn.execute(
                "DELETE FROM subscribers WHERE id = ?",
                (subscriber_id,)
            )

            if result.rowcount == 0:
                raise HTTPException(status_code=404, detail="Abone bulunamadı")

            logger.info(f"Account deleted for subscriber {subscriber_id}")

        return {"ok": True}

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error deleting account: {e}")
        raise HTTPException(status_code=500, detail="Hesap silme hatası")
