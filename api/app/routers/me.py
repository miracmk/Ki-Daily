"""
Kullanıcı hesabı ve tercihler (Dalga C - Alt-bölüm 1)
"""
import logging
import json
from typing import Optional, List
from datetime import datetime
from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel, Field

from ..config import get_settings
from ..db import db_session

logger = logging.getLogger(__name__)
router = APIRouter()

# F4: Topic type whitelist (only 'bolge' and 'ilgi_alani')
ALLOWED_TOPIC_TYPES = {'bolge', 'ilgi_alani'}
ALLOWED_INTEREST_LEVELS = {'want', 'dont_want'}

# §2 (PLAN_SYNC_VE_PROFIL.md): Profil güncelleme
MAX_NAME_LEN = 80
MAX_PHONE_LEN = 32
MAX_ADDRESS_LEN = 500


class MeProfileRequest(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    last_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    phone: Optional[str] = Field(None, max_length=MAX_PHONE_LEN)
    address: Optional[str] = Field(None, max_length=MAX_ADDRESS_LEN)


class PreferenceItem(BaseModel):
    topic_type: str = "bolge"
    topic_key: str
    interest_level: str  # want, dont_want


class MePreferencesRequest(BaseModel):
    personalize: bool = True
    digest_mode: Optional[str] = None  # F3: 'full' or 'ozet'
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
            # Subscriber bilgileri (§2: profil alanları)
            subscriber = conn.execute(
                """SELECT id, email, status, created_at, personalize, digest_mode,
                          first_name, last_name, phone, address
                     FROM subscribers WHERE id = ?""",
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
                # §2: profil alanları — mevcut abonelerde NULL olabilir, '' olarak döner
                "first_name": subscriber['first_name'] or '',
                "last_name": subscriber['last_name'] or '',
                "phone": subscriber['phone'] or '',
                "address": subscriber['address'] or '',
                "personalize": bool(subscriber['personalize'] if subscriber['personalize'] else False),
                "digest_mode": subscriber['digest_mode'] or 'full',  # F3: default to 'full'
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


@router.put("/me/profile")
async def update_profile(
    req: MeProfileRequest,
    kid_sess: Optional[str] = Cookie(None)
):
    """
    Profil alanlarını güncelle (§2 — isim, soyisim, telefon, adres).
    Oturum gerekli. E-posta BU ENDPOINT'TEN DEĞİŞTİRİLEMEZ
    (e-posta değişimi yeni bir double opt-in akışı gerektirir — kapsam dışı).
    """
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    first_name = req.first_name.strip()
    last_name = req.last_name.strip()
    if not first_name or not last_name:
        raise HTTPException(status_code=400, detail="İsim ve soyisim zorunludur")

    phone = (req.phone or '').strip() or None
    address = (req.address or '').strip() or None

    try:
        with db_session() as conn:
            result = conn.execute(
                """UPDATE subscribers
                      SET first_name = ?,
                          last_name = ?,
                          phone = ?,
                          address = ?,
                          updated_at = datetime('now')
                    WHERE id = ?""",
                (first_name, last_name, phone, address, subscriber_id)
            )

            if result.rowcount == 0:
                raise HTTPException(status_code=404, detail="Abone bulunamadı")

        logger.info(f"Profile updated for subscriber {subscriber_id}")
        return {"ok": True}

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error updating profile: {e}")
        raise HTTPException(status_code=500, detail="Profil güncelleme hatası")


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

    # F3: Validate digest_mode
    if req.digest_mode and req.digest_mode not in {'full', 'ozet'}:
        raise HTTPException(status_code=400, detail="Invalid digest_mode")

    # F4: Validate preference fields
    if req.preferences:
        for pref in req.preferences:
            if pref.topic_type not in ALLOWED_TOPIC_TYPES:
                raise HTTPException(status_code=400, detail=f"Invalid topic_type: {pref.topic_type}")
            if pref.interest_level not in ALLOWED_INTEREST_LEVELS:
                raise HTTPException(status_code=400, detail=f"Invalid interest_level: {pref.interest_level}")

    try:
        with db_session() as conn:
            # Build update fields
            updates = {
                'personalize': 1 if req.personalize else 0,
                'updated_at': "datetime('now')"
            }

            # F3: Add digest_mode if provided
            if req.digest_mode:
                updates['digest_mode'] = req.digest_mode

            # Create UPDATE statement
            update_cols = [f"{k} = {v}" if v == "datetime('now')" else f"{k} = ?" for k, v in updates.items()]
            update_vals = [v for k, v in updates.items() if v != "datetime('now')"]

            update_stmt = f"UPDATE subscribers SET {', '.join(update_cols)} WHERE id = ?"
            conn.execute(update_stmt, update_vals + [subscriber_id])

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

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error updating preferences: {e}")
        raise HTTPException(status_code=500, detail="Tercih güncelleme hatası")


@router.get("/me/reading-stats")
async def get_reading_stats(kid_sess: Optional[str] = Cookie(None)):
    """
    Kendi okuma alışkanlıkların — hangi bölgelerden en çok haber okudun.
    Aynı ağırlıklandırma review.py'deki aylık öneri algoritmasıyla tutarlı:
    email_click=3, web_view=2, email_open=0.
    Oturum gerekli.
    """
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            rows = conn.execute("""
                SELECT topic_key,
                       SUM(CASE WHEN event_type = 'email_click' THEN 3
                                WHEN event_type = 'web_view' THEN 2
                                ELSE 0 END) as score,
                       COUNT(*) as event_count
                  FROM reading_events
                 WHERE subscriber_id = ? AND topic_key IS NOT NULL
                 GROUP BY topic_key
                HAVING score > 0
                 ORDER BY score DESC
                 LIMIT 5
            """, (subscriber_id,)).fetchall()

        return {
            "top_topics": [
                {"topic_key": r["topic_key"], "score": r["score"], "event_count": r["event_count"]}
                for r in rows
            ]
        }
    except Exception as e:
        logger.exception(f"Error fetching reading stats: {e}")
        return {"top_topics": []}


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

            # Referral verisi — agregatif (Dalga G)
            referral_links = conn.execute("""
                SELECT rl.id,
                       rl.platform,
                       rl.label,
                       rl.created_at,
                       COUNT(rc.id) AS click_count,
                       COUNT(rc.converted_subscriber_id) AS conversion_count
                  FROM referral_links rl
                  LEFT JOIN referral_clicks rc ON rc.referral_link_id = rl.id
                 WHERE rl.referrer_subscriber_id = ?
                 GROUP BY rl.id
                 ORDER BY rl.created_at
            """, (subscriber_id,)).fetchall()

            return {
                "subscriber": dict(subscriber) if subscriber else None,
                "preferences": [dict(p) for p in preferences],
                "reading_events": [dict(e) for e in reading_events],
                "send_log": [dict(l) for l in send_log],
                "reviews": [dict(r) for r in reviews],
                "referral_links": [dict(r) for r in referral_links],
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
