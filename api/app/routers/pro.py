"""Pro Destekçi (100 TL/ay) plan bilgisi, talep kaydı ve admin aktivasyonu."""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Cookie, Header, HTTPException
from pydantic import BaseModel, Field

from ..config import get_settings
from ..db import db_session
from ..roles import normalize_role
from .me import get_session_subscriber_id

logger = logging.getLogger(__name__)
router = APIRouter()

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ProRequestBody(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    note: Optional[str] = Field(None, max_length=500)


class AdminProToggleBody(BaseModel):
    enable: bool = True
    days: int = Field(30, ge=1, le=3650)


@router.get("/pro/plan")
async def get_pro_plan():
    """Açık kaynaklı haber derleyicinin şeffaf Ücretsiz vs. Pro (100 TL/ay) planı."""
    return {
        "project": "Ki Business Daily",
        "license": "MIT",
        "is_open_source": True,
        "non_profit": True,
        "governance_url": "https://github.com/miracmk/Ki-Daily/blob/main/GOVERNANCE.md",
        "nature": "Kâr amacı gütmeyen, özelleştirilebilir açık kaynak haber derleme ve filtreleme motoru (orijinal habercilik yapmaz, doğrudan kaynağa yönlendirir).",
        "free_plan": {
            "code": "free",
            "label": "Ücretsiz",
            "price_try": 0,
            "features": [
                "12 coğrafi bölge & 25 ilgi alanı haber akışı",
                "30 dakikalık canlı akış (/api/live.json)",
                "Sabah (08:30) ve Akşam (22:30) e-posta bülteni",
                "Tekil bölge veya tekil konu filtreleme",
                "Arşiv, RSS, llms.txt ve PWA/mobil okuma",
            ],
        },
        "pro_plan": {
            "code": "pro_monthly_100tl",
            "label": "Pro Destekçi",
            "price_try": 100,
            "currency": "TRY",
            "period": "monthly",
            "purpose": "Kâr amacı gütmeyen açık kaynak model: Aylık 100 ₺ katkı yalnızca AI/sunucu/e-posta altyapı giderlerini ve aktif geliştirme/bakım emeği için ölçülü maaşı finanse eder; kâr dağıtımı yapılmaz.",
            "features": [
                "Çoklu bölge + çoklu konu kombinasyon filtresi",
                "Özel anahtar kelime dahil et / hariç tut filtresi",
                "Sunucuda kayıtlı filtre profilleri",
                "Konu bazlı anlık e-posta uyarıları ve okuma analitiği",
                "Açık kaynak destekçi rozeti",
            ],
        },
    }


@router.post("/pro/request")
async def request_pro_plan(req: ProRequestBody, kid_sess: Optional[str] = Cookie(None)):
    """Pro Destekçi (100 TL/ay) aktivasyon talebi kaydeder."""
    email = req.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Geçerli bir e-posta adresi girin.")

    note = (req.note or "").strip() or None
    subscriber_id = get_session_subscriber_id(kid_sess)

    with db_session() as conn:
        if not subscriber_id:
            row = conn.execute(
                "SELECT id FROM subscribers WHERE lower(email) = lower(?)", (email,)
            ).fetchone()
            if row:
                subscriber_id = row["id"]

        conn.execute(
            """INSERT INTO pro_requests (email, subscriber_id, plan_code, amount_try, note, status)
               VALUES (?, ?, 'pro_monthly_100tl', 100, ?, 'pending')""",
            (email, subscriber_id, note),
        )

    logger.info(f"Pro request recorded for email={email} subscriber_id={subscriber_id}")
    return {
        "ok": True,
        "message": "Pro Destekçi (100 ₺/ay) talebiniz alındı. Aktivasyon ve ödeme bağlantısı için en kısa sürede e-posta ile dönüş yapılacaktır.",
    }


def _require_admin_or_internal(x_internal_token: Optional[str], kid_sess: Optional[str]) -> Optional[int]:
    settings = get_settings()
    if x_internal_token and settings.INTERNAL_TOKEN and x_internal_token == settings.INTERNAL_TOKEN:
        return None
    sub_id = get_session_subscriber_id(kid_sess)
    if sub_id:
        with db_session() as conn:
            row = conn.execute("SELECT role FROM subscribers WHERE id = ?", (sub_id,)).fetchone()
            if row and normalize_role(row["role"]) == "admin":
                return sub_id
    raise HTTPException(status_code=401, detail="Yönetici yetkisi gerekli")


@router.post("/admin/subscribers/{subscriber_id}/pro")
async def admin_toggle_pro(
    subscriber_id: int,
    body: AdminProToggleBody,
    x_internal_token: Optional[str] = Header(default=None),
    kid_sess: Optional[str] = Cookie(None),
):
    """Yönetici veya iç token ile aboneye Pro Destekçi rolü verir/kaldırır."""
    actor_id = _require_admin_or_internal(x_internal_token, kid_sess)

    with db_session() as conn:
        row = conn.execute(
            "SELECT id, role FROM subscribers WHERE id = ?", (subscriber_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Abone bulunamadı")

        old_role = normalize_role(row["role"])
        now_dt = datetime.now(timezone.utc)
        if body.enable:
            new_role = "pro" if old_role in ("newsletter", "kbd", "pro") else old_role
            pro_since = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            pro_expires = (now_dt + timedelta(days=body.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
            conn.execute(
                """UPDATE subscribers
                      SET role = ?, personalize = 1, pro_since = COALESCE(pro_since, ?),
                          pro_expires_at = ?, updated_at = datetime('now')
                    WHERE id = ?""",
                (new_role, pro_since, pro_expires, subscriber_id),
            )
        else:
            new_role = "kbd" if old_role == "pro" else old_role
            pro_expires = None
            conn.execute(
                """UPDATE subscribers
                      SET role = ?, pro_expires_at = NULL, updated_at = datetime('now')
                    WHERE id = ?""",
                (new_role, subscriber_id),
            )

        if new_role != old_role:
            conn.execute(
                """INSERT INTO role_changes (subscriber_id, old_role, new_role, changed_by, source)
                   VALUES (?, ?, ?, ?, 'admin_pro_toggle')""",
                (subscriber_id, old_role, new_role, actor_id),
            )

    return {"ok": True, "subscriber_id": subscriber_id, "role": new_role, "pro_expires_at": pro_expires}
