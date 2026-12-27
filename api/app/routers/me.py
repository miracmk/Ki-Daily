"""
Kullanıcı hesabı ve tercihler (Dalga C - Alt-bölüm 1)
"""
import logging
import json
import re
from typing import Optional, List
from datetime import datetime
from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel, Field

from ..config import get_settings
from ..db import db_session
from ..roles import ROLES, normalize_role, role_label, is_pro

logger = logging.getLogger(__name__)
router = APIRouter()

# F4: Topic type whitelist (only 'bolge' and 'ilgi_alani')
ALLOWED_TOPIC_TYPES = {'bolge', 'ilgi_alani'}
ALLOWED_INTEREST_LEVELS = {'want', 'dont_want'}

# Demografik veri (2026-09-05, owner talebi) — CHECK yok (SQLite ALTER kısıtı), doğrulama burada.
ALLOWED_GENDERS = {'kadin', 'erkek', 'belirtmek_istemiyorum', 'diger'}
GENDER_LABELS_TR = {'kadin': 'Kadın', 'erkek': 'Erkek', 'belirtmek_istemiyorum': 'Belirtmek istemiyorum', 'diger': 'Diğer'}
BIRTH_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')

# §2 (PLAN_SYNC_VE_PROFIL.md): Profil güncelleme
MAX_NAME_LEN = 80
MAX_PHONE_LEN = 32
MAX_ADDRESS_LEN = 500


class MeProfileRequest(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    last_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    phone: Optional[str] = Field(None, max_length=MAX_PHONE_LEN)
    address: Optional[str] = Field(None, max_length=MAX_ADDRESS_LEN)
    address_district: Optional[str] = Field(None, max_length=80)   # ilçe
    address_city: Optional[str] = Field(None, max_length=80)       # il
    address_country: Optional[str] = Field(None, max_length=80)    # ülke
    birth_date: Optional[str] = Field(None, max_length=10)         # YYYY-MM-DD
    gender: Optional[str] = None


class SavedArticleRequest(BaseModel):
    article_slug: str = Field(..., min_length=1, max_length=200)
    edition_issue: Optional[int] = None
    headline: Optional[str] = Field(None, max_length=300)
    bolge: Optional[str] = Field(None, max_length=80)


class PreferenceItem(BaseModel):
    topic_type: str = "bolge"
    topic_key: str
    interest_level: str  # want, dont_want


class SavedFilterPreset(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    regions: List[str] = Field(default_factory=list, max_length=20)
    topics: List[str] = Field(default_factory=list, max_length=30)
    keywords: List[str] = Field(default_factory=list, max_length=20)
    exclude_keywords: List[str] = Field(default_factory=list, max_length=20)


class SavedFiltersUpdateRequest(BaseModel):
    filters: List[SavedFilterPreset] = Field(default_factory=list, max_length=10)


class MePreferencesRequest(BaseModel):
    personalize: bool = True
    digest_mode: Optional[str] = None  # F3: 'full' or 'ozet'
    preferences: Optional[List[PreferenceItem]] = None
    topic_alerts_enabled: Optional[bool] = None  # D6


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


def _resolve_view_as(real_role_raw, view_as: str) -> dict:
    """D5 (madde 9) — gerçek rol admin ise ve geçerli bir view_as verilmişse simülasyon döner."""
    real_role = normalize_role(real_role_raw)
    if real_role == 'admin' and view_as in ROLES and view_as != real_role:
        return {
            "role": view_as, "role_label": role_label(view_as),
            "simulated": True, "real_role": real_role,
        }
    return {"role": real_role, "role_label": role_label(real_role), "simulated": False}


@router.get("/me")
async def get_me(view_as: str = "", kid_sess: Optional[str] = Cookie(None)):
    """
    Mevcut kullanıcı bilgilerini al.
    Oturum gerekli.

    D5 (madde 9) — ?view_as=<role>: SADECE gerçek rolü admin olan oturumlarda
    işleme alınır, gerçek rolü GÜÇSÜZLEŞTİRMEZ (veriler hâlâ admin'in kendi
    verisidir) — sadece hesap.html'in rol bazlı UI'ını simüle etmesini sağlar.
    """
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            # Subscriber bilgileri (§2: profil alanları)
            subscriber = conn.execute(
                """SELECT id, email, status, created_at, personalize, digest_mode,
                          first_name, last_name, phone, address,
                          address_district, address_city, address_country,
                          birth_date, gender,
                          role, role_promo_seen_at, topic_alerts_enabled,
                          pro_since, pro_expires_at, saved_filters_json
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

            resolved = _resolve_view_as(subscriber['role'], view_as)
            user_is_pro = is_pro(resolved['role'])
            try:
                saved_filters = json.loads(subscriber['saved_filters_json'] or '[]')
                if not isinstance(saved_filters, list):
                    saved_filters = []
            except Exception:
                saved_filters = []

            return {
                "id": subscriber['id'],
                "email": subscriber['email'],
                "status": subscriber['status'],
                # §2: profil alanları — mevcut abonelerde NULL olabilir, '' olarak döner
                "first_name": subscriber['first_name'] or '',
                "last_name": subscriber['last_name'] or '',
                "phone": subscriber['phone'] or '',
                "address": subscriber['address'] or '',
                "address_district": subscriber['address_district'] or '',
                "address_city": subscriber['address_city'] or '',
                "address_country": subscriber['address_country'] or '',
                "birth_date": subscriber['birth_date'] or '',
                "gender": subscriber['gender'] or '',
                "gender_label": GENDER_LABELS_TR.get(subscriber['gender'], ''),
                "personalize": bool(subscriber['personalize'] if subscriber['personalize'] else False),
                "digest_mode": subscriber['digest_mode'] or 'full',  # F3: default to 'full'
                "topic_alerts_enabled": bool(subscriber['topic_alerts_enabled']),
                **resolved,
                "is_pro": user_is_pro,
                "pro_since": subscriber['pro_since'],
                "pro_expires_at": subscriber['pro_expires_at'],
                "plan": {
                    "code": "pro_monthly_100tl" if user_is_pro else "free",
                    "label": "Pro Destekçi" if user_is_pro else "Ücretsiz",
                    "price_try": 100,
                    "currency": "TRY",
                    "period": "monthly",
                },
                "saved_filters": saved_filters,
                "role_promo_seen_at": subscriber['role_promo_seen_at'],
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
    district = (req.address_district or '').strip() or None
    city = (req.address_city or '').strip() or None
    country = (req.address_country or '').strip() or None

    gender = (req.gender or '').strip() or None
    if gender and gender not in ALLOWED_GENDERS:
        raise HTTPException(status_code=400, detail="Geçersiz cinsiyet değeri")

    birth_date = (req.birth_date or '').strip() or None
    if birth_date and not BIRTH_DATE_RE.match(birth_date):
        raise HTTPException(status_code=400, detail="Doğum tarihi YYYY-AA-GG formatında olmalı")

    try:
        with db_session() as conn:
            result = conn.execute(
                """UPDATE subscribers
                      SET first_name = ?,
                          last_name = ?,
                          phone = ?,
                          address = ?,
                          address_district = ?,
                          address_city = ?,
                          address_country = ?,
                          birth_date = ?,
                          gender = ?,
                          updated_at = datetime('now')
                    WHERE id = ?""",
                (first_name, last_name, phone, address, district, city, country,
                 birth_date, gender, subscriber_id)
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
            # D3 — Self-servis rol yükseltme/indirme: personalize açılırsa 'newsletter'→'kbd',
            # kapatılırsa YALNIZCA 'kbd'→'newsletter' (editor/admin ASLA buradan değişmez).
            current = conn.execute(
                "SELECT role FROM subscribers WHERE id = ?", (subscriber_id,)
            ).fetchone()
            current_role = normalize_role(current['role']) if current else 'newsletter'
            if req.topic_alerts_enabled is True and not is_pro(current_role):
                raise HTTPException(
                    status_code=403,
                    detail="Konu bazlı anlık e-posta uyarıları Pro Destekçi (100 ₺/ay) planına özeldir. Bu cüzi katkı AI ve altyapı giderlerini finanse eder."
                )
            new_role = current_role
            if req.personalize and current_role == 'newsletter':
                new_role = 'kbd'
            elif not req.personalize and current_role == 'kbd':
                new_role = 'newsletter'

            # Build update fields
            updates = {
                'personalize': 1 if req.personalize else 0,
                'updated_at': "datetime('now')"
            }
            if new_role != current_role:
                updates['role'] = new_role

            # F3: Add digest_mode if provided
            if req.digest_mode:
                updates['digest_mode'] = req.digest_mode

            # D6: konu bazlı uyarı opt-in
            if req.topic_alerts_enabled is not None:
                updates['topic_alerts_enabled'] = 1 if req.topic_alerts_enabled else 0

            # Create UPDATE statement
            update_cols = [f"{k} = {v}" if v == "datetime('now')" else f"{k} = ?" for k, v in updates.items()]
            update_vals = [v for k, v in updates.items() if v != "datetime('now')"]

            update_stmt = f"UPDATE subscribers SET {', '.join(update_cols)} WHERE id = ?"
            conn.execute(update_stmt, update_vals + [subscriber_id])

            if new_role != current_role:
                conn.execute(
                    """INSERT INTO role_changes (subscriber_id, old_role, new_role, changed_by, source)
                       VALUES (?, ?, ?, ?, 'self_service')""",
                    (subscriber_id, current_role, new_role, subscriber_id)
                )
                logger.info(f"Self-service role change for subscriber {subscriber_id}: {current_role} -> {new_role}")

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


@router.get("/me/filters")
async def get_saved_filters(kid_sess: Optional[str] = Cookie(None)):
    """Kayıtlı çoklu filtre profillerini döner (Pro Destekçi 100 TL/ay özelliği)."""
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")
    with db_session() as conn:
        row = conn.execute(
            "SELECT role, saved_filters_json FROM subscribers WHERE id = ?",
            (subscriber_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Abone bulunamadı")
    try:
        items = json.loads(row['saved_filters_json'] or '[]')
        if not isinstance(items, list):
            items = []
    except Exception:
        items = []
    return {"is_pro": is_pro(row['role']), "filters": items}


@router.put("/me/filters")
async def update_saved_filters(req: SavedFiltersUpdateRequest, kid_sess: Optional[str] = Cookie(None)):
    """Çoklu filtre profillerini kaydeder — Pro Destekçi (100 TL/ay) gerektirir."""
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")
    with db_session() as conn:
        row = conn.execute("SELECT role FROM subscribers WHERE id = ?", (subscriber_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Abone bulunamadı")
        if not is_pro(row['role']):
            raise HTTPException(
                status_code=403,
                detail="Kayıtlı çoklu filtre profilleri Pro Destekçi (100 ₺/ay) planına özeldir. Bu cüzi katkı AI ve altyapı giderlerini finanse eder."
            )
        cleaned = []
        for f in req.filters[:10]:
            cleaned.append({
                "name": f.name.strip()[:60],
                "regions": [r.strip() for r in f.regions if r.strip()][:20],
                "topics": [t.strip() for t in f.topics if t.strip()][:30],
                "keywords": [k.strip() for k in f.keywords if k.strip()][:20],
                "exclude_keywords": [k.strip() for k in f.exclude_keywords if k.strip()][:20],
            })
        conn.execute(
            "UPDATE subscribers SET saved_filters_json = ?, updated_at = datetime('now') WHERE id = ?",
            (json.dumps(cleaned, ensure_ascii=False), subscriber_id)
        )
    return {"ok": True, "filters": cleaned}


@router.post("/me/role-promo-seen")
async def mark_role_promo_seen(kid_sess: Optional[str] = Cookie(None)):
    """D3 — Rol terfi kartı bir kez gösterildikten sonra kapatıldığını işaretler."""
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            conn.execute(
                "UPDATE subscribers SET role_promo_seen_at = datetime('now') WHERE id = ? AND role_promo_seen_at IS NULL",
                (subscriber_id,)
            )
        return {"ok": True}
    except Exception as e:
        logger.exception(f"Error marking role promo seen: {e}")
        raise HTTPException(status_code=500, detail="Hata")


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


@router.get("/me/saved")
async def list_saved_articles(kid_sess: Optional[str] = Cookie(None)):
    """D4 — Kaydedilen ('sonra oku') makale listesi."""
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            rows = conn.execute(
                """SELECT article_slug, edition_issue, headline, bolge, created_at
                     FROM saved_articles WHERE subscriber_id = ?
                    ORDER BY created_at DESC""",
                (subscriber_id,)
            ).fetchall()
        return {
            "items": [
                {
                    "article_slug": r["article_slug"],
                    "edition_issue": r["edition_issue"],
                    "headline": r["headline"],
                    "bolge": r["bolge"],
                    "url": f"https://daily.kibusiness.co/articles/{r['article_slug']}.html",
                    "created_at": r["created_at"],
                }
                for r in rows
            ]
        }
    except Exception as e:
        logger.exception(f"Error listing saved articles: {e}")
        return {"items": []}


@router.post("/me/saved")
async def save_article(req: SavedArticleRequest, kid_sess: Optional[str] = Cookie(None)):
    """D4 — Makaleyi 'sonra oku' listesine ekle (idempotent — UPSERT)."""
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            conn.execute(
                """INSERT INTO saved_articles (subscriber_id, article_slug, edition_issue, headline, bolge)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (subscriber_id, article_slug) DO NOTHING""",
                (subscriber_id, req.article_slug, req.edition_issue, req.headline, req.bolge)
            )
        return {"ok": True, "saved": True}
    except Exception as e:
        logger.exception(f"Error saving article: {e}")
        raise HTTPException(status_code=500, detail="Kaydetme hatası")


@router.delete("/me/saved/{article_slug}")
async def unsave_article(article_slug: str, kid_sess: Optional[str] = Cookie(None)):
    """D4 — Makaleyi 'sonra oku' listesinden çıkar."""
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            conn.execute(
                "DELETE FROM saved_articles WHERE subscriber_id = ? AND article_slug = ?",
                (subscriber_id, article_slug)
            )
        return {"ok": True, "saved": False}
    except Exception as e:
        logger.exception(f"Error unsaving article: {e}")
        raise HTTPException(status_code=500, detail="Silme hatası")


@router.get("/me/continue-reading")
async def continue_reading(kid_sess: Optional[str] = Cookie(None)):
    """
    D4 — 'Kaldığın yerden devam et': son okunan (web_view) makaleyi döner.
    Bir makalede scroll_depth >= 90 kaydedilmişse 'bitirilmiş' sayılır ve atlanır
    (en fazla son 5 aday taranır). Yeni tablo gerekmez — mevcut reading_events/
    engagement_events üzerinden hesaplanır.
    """
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    try:
        with db_session() as conn:
            candidates = conn.execute(
                """SELECT article_slug, edition_issue, MAX(occurred_at) AS last_seen
                     FROM reading_events
                    WHERE subscriber_id = ? AND event_type = 'web_view' AND article_slug IS NOT NULL
                    GROUP BY article_slug
                    ORDER BY last_seen DESC LIMIT 5""",
                (subscriber_id,)
            ).fetchall()

            for c in candidates:
                depth_row = conn.execute(
                    """SELECT MAX(value_num) AS max_depth FROM engagement_events
                        WHERE subscriber_id = ? AND article_slug = ? AND metric = 'scroll_depth'""",
                    (subscriber_id, c["article_slug"])
                ).fetchone()
                max_depth = (depth_row["max_depth"] if depth_row else None) or 0
                if max_depth < 90:
                    return {
                        "item": {
                            "article_slug": c["article_slug"],
                            "edition_issue": c["edition_issue"],
                            "url": f"https://daily.kibusiness.co/articles/{c['article_slug']}.html",
                            "last_seen": c["last_seen"],
                        }
                    }
        return {"item": None}
    except Exception as e:
        logger.exception(f"Error computing continue-reading: {e}")
        return {"item": None}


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
