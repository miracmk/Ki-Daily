import html as _html
import logging
import requests
from typing import Optional
from fastapi import APIRouter, HTTPException, Request, BackgroundTasks
from pydantic import BaseModel, EmailStr, Field, field_validator
from jinja2 import Template
import os

from ..db import db_session
from ..tokens import create_token, verify_token
from ..mailer import send_email
from ..config import get_settings
from ..gsheets_sync import sync_subscriber_to_sheets   # §1 (PLAN_SYNC_VE_PROFIL.md)
from .send import get_admin_settings

logger = logging.getLogger(__name__)
router = APIRouter()


def _send_webhook_notification(event: str, data: dict) -> None:
    """
    Webhook bildirim gönder (Dalga H — H2).
    Hiçbir zaman exception fırlatmaz, yalnız warning loglar.
    """
    try:
        # admin_settings'den webhook_url'yi al
        settings = get_admin_settings()
        webhook_url = settings.get('webhook_url', '').strip()

        if not webhook_url:
            # Webhook kapalı
            return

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
        else:
            logger.warning(f"Webhook failed: {event} → {response.status_code}")

    except Exception as e:
        # Webhook başarısızlığı hiçbir zaman subscribe/confirm işlemini çökertmez (K6)
        logger.warning(f"Webhook error ({event}): {e}")


# §2 (PLAN_SYNC_VE_PROFIL.md): consent metni yeni veri kapsamını (isim/soyisim/telefon/adres)
# içerdiği için YENİ abonelerde consent sürümü v2'ye çıkarılır. Mevcut v1 / legacy-n8n
# abonelere RETROAKTİF UYGULANMAZ.
CONSENT_TEXT_VERSION = 'v2'

# Serbest metin alanları için üst sınırlar (DB'de CHECK yok — §2.1)
MAX_NAME_LEN = 80
MAX_PHONE_LEN = 32
MAX_ADDRESS_LEN = 500


class SubscribeRequest(BaseModel):
    email: str
    first_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    last_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    phone: Optional[str] = Field(None, max_length=MAX_PHONE_LEN)
    address: Optional[str] = Field(None, max_length=MAX_ADDRESS_LEN)
    ref: Optional[str] = None  # Referral nonce (Dalga G)

    @field_validator('first_name', 'last_name')
    @classmethod
    def _strip_required(cls, v: str) -> str:
        v = (v or '').strip()
        if not v:
            raise ValueError('boş olamaz')
        return v

    @field_validator('phone', 'address')
    @classmethod
    def _strip_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


@router.post("/subscribe")
async def subscribe(req: SubscribeRequest):
    """
    Subscribe to newsletter.

    Returns 200 always (enumeration protection).
    """
    settings = get_settings()
    email = req.email.lower().strip()
    subscriber_id = None
    token = None
    unsub_token = None

    try:
        # Step 1: Create or update subscriber (might already be pending)
        with db_session() as conn:
            # Check if already exists
            existing = conn.execute(
                "SELECT id, status FROM subscribers WHERE email = ?",
                (email,)
            ).fetchone()

            if existing:
                # Already subscribed or pending
                if existing['status'] in ['active', 'pending']:
                    # Don't send another mail
                    return {"ok": True}
                elif existing['status'] == 'unsubscribed':
                    # Reactivate (§2: form yeniden dolduruldu, profili tazele)
                    conn.execute(
                        """UPDATE subscribers
                              SET status = ?,
                                  first_name = ?,
                                  last_name = ?,
                                  phone = COALESCE(?, phone),
                                  address = COALESCE(?, address),
                                  consent_text_version = ?,
                                  updated_at = datetime('now')
                            WHERE id = ?""",
                        ('pending', req.first_name, req.last_name,
                         req.phone, req.address, CONSENT_TEXT_VERSION, existing['id'])
                    )
                    subscriber_id = existing['id']
                else:
                    return {"ok": True}
            else:
                # Create new subscriber (§2: profil alanları)
                cursor = conn.execute(
                    """INSERT INTO subscribers
                           (email, status, consent_text_version,
                            first_name, last_name, phone, address)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (email, 'pending', CONSENT_TEXT_VERSION,
                     req.first_name, req.last_name, req.phone, req.address)
                )
                subscriber_id = cursor.lastrowid

        # Step 2: Generate tokens (separate from DB session to avoid lock)
        if subscriber_id:
            try:
                # Extra dict for referral tracking (Dalga G)
                extra = {}
                if req.ref:
                    extra['ref'] = req.ref

                token = create_token(
                    purpose='confirm',
                    subscriber_id=subscriber_id,
                    ttl_seconds=settings.TOKEN_TTL_CONFIRM,
                    extra=extra if extra else None
                )

                unsub_token = create_token(
                    purpose='unsubscribe',
                    subscriber_id=subscriber_id
                )
            except Exception as token_error:
                logger.exception(f"Token creation error: {token_error}")
                # Continue without tokens - mail will work but no validation

        # Step 3: Send confirmation email
        if subscriber_id and token:
            confirm_url = f"{settings.SITE_BASE}/app-api/confirm/{token}"
            unsub_url = f"{settings.SITE_BASE}/app-api/unsubscribe/{unsub_token}"
            greeting_name = _html.escape(req.first_name)

            html_body = f"""
            <h2>{greeting_name}, Newsletter Aboneliğini Onayla</h2>
            <p>Aşağıdaki linke tıklayarak aboneliğinizi onaylayın:</p>
            <p><a href="{confirm_url}">Aboneliği Onayla</a></p>
            <p>Bu link 3 gün geçerlidir.</p>
            <div style="background:#f0f6ff;border:1px solid #cfe0ff;border-radius:8px;padding:16px;margin:24px 0;">
                <p style="margin:0 0 8px 0;">
                    Newsletter aboneliği standart bir deneyim sunar. Onayladıktan sonra istersen
                    <strong>Ki Business Daily Aboneliği</strong>'ne de geçebilirsin — sadece
                    ilgilendiğin bölge ve konulardaki haberleri gördüğün, daha temiz ve hedef odaklı
                    bir deneyim. Şu an bu da tamamen ücretsiz.
                </p>
                <p style="margin:0;">
                    <a href="{settings.SITE_BASE}/hesap" style="background:#0066cc;color:#fff;padding:8px 16px;border-radius:4px;text-decoration:none;display:inline-block;">Kayıt Ol / Özelleştir</a>
                </p>
            </div>
            <p>---</p>
            <p><small><a href="{unsub_url}">Bültenin dışına çık</a></small></p>
            """

            send_email(
                recipient=email,
                subject="Ki Business Daily — Newsletter Aboneliğini Onayla",
                html_body=html_body
            )
            logger.info(f"Confirm mail sent to {email}")

    except Exception as e:
        logger.exception(f"Subscription error for {email}: {e}")

    # Always return 200 (even if mail failed)
    return {"ok": True}


@router.get("/confirm/{token}")
async def confirm_subscription(token: str, background_tasks: BackgroundTasks):
    """
    Confirm subscription via token.

    Returns 400 if token invalid/replayed/expired.
    """
    result = verify_token(token, expected_purpose='confirm')

    if not result:
        # Invalid, replayed, or expired
        raise HTTPException(status_code=400, detail="Invalid or expired token")

    subscriber_id = result['subscriber_id']

    try:
        with db_session() as conn:
            conn.execute(
                "UPDATE subscribers SET status = ?, confirmed_at = datetime('now'), updated_at = datetime('now') WHERE id = ?",
                ('active', subscriber_id)
            )

            # Referral conversion tracking (Dalga G)
            ref_nonce = result.get('ref')
            if ref_nonce:
                try:
                    conn.execute("""
                        UPDATE referral_clicks
                           SET converted_subscriber_id = ?
                         WHERE id = (
                           SELECT rc.id FROM referral_clicks rc
                             JOIN referral_links rl ON rl.id = rc.referral_link_id
                            WHERE rl.token_nonce = ?
                              AND rc.converted_subscriber_id IS NULL
                            ORDER BY rc.clicked_at DESC
                            LIMIT 1
                         )
                    """, (subscriber_id, ref_nonce))
                except Exception as e:
                    logger.warning(f"Failed to link referral conversion: {e}")

            # Load subscriber for response
            sub = conn.execute(
                "SELECT email FROM subscribers WHERE id = ?",
                (subscriber_id,)
            ).fetchone()

            email = sub['email'] if sub else '?'

        logger.info(f"Subscriber {subscriber_id} ({email}) confirmed")

        # Webhook bildirimi (Dalga H — H2)
        _send_webhook_notification("subscriber.activated", {
            "subscriber_id": subscriber_id,
            "status": "active"
        })

        # Google Sheets gerçek zamanlı senkron (§1) — arka plan, hata dışa sızmaz
        background_tasks.add_task(sync_subscriber_to_sheets, subscriber_id, "activated")

        # Send welcome mail in background (F1)
        settings = get_settings()
        unsub_token = create_token(purpose='unsubscribe', subscriber_id=subscriber_id)

        def send_welcome_mail():
            unsub_url = f"{settings.SITE_BASE}/app-api/unsubscribe/{unsub_token}"
            account_url = f"{settings.SITE_BASE}/hesap"

            welcome_html = f"""
            <h2>Hoş Geldiniz, Ki Business Daily'e!</h2>
            <p>Aboneliğiniz başarıyla onaylandı. Artık her gün en son ve en önemli haberler doğrudan gelen kutunuza gelecek.</p>
            <div style="background:#f0f6ff;border:1px solid #cfe0ff;border-radius:8px;padding:16px;margin:24px 0;">
                <p style="margin:0 0 12px 0;">
                    <strong>Daha fazla kontrol ister misin?</strong> Ki Business Daily Aboneliği'ne geçerek sadece ilgilendiğin bölgelerden haber al:
                </p>
                <p style="margin:0;">
                    <a href="{account_url}" style="background:#0066cc;color:#fff;padding:10px 20px;border-radius:4px;text-decoration:none;display:inline-block;">Hesabımı Özelleştir</a>
                </p>
            </div>
            <p>---</p>
            <p><small><a href="{unsub_url}">Bu e-postayı almak istemiyorum</a></small></p>
            """

            if send_email(
                recipient=email,
                subject="Hoş Geldiniz — Ki Business Daily",
                html_body=welcome_html
            ):
                logger.info(f"Welcome mail sent to {email} (subscriber {subscriber_id})")
            else:
                logger.warning(f"Failed to send welcome mail to {email}")

        background_tasks.add_task(send_welcome_mail)

        # Return success page
        return {
            "status": "success",
            "message": "Aboneliğiniz başarıyla onaylandı!"
        }

    except Exception as e:
        logger.exception(f"Confirmation error: {e}")
        raise HTTPException(status_code=500, detail="Error confirming subscription")


@router.get("/unsubscribe/{token}")
async def unsubscribe_get(token: str):
    """
    GET unsubscribe: show confirmation page
    """
    result = verify_token(token, expected_purpose='unsubscribe')

    if not result:
        raise HTTPException(status_code=400, detail="Invalid token")

    html_body = """
    <h2>Bültenin Dışına Çık</h2>
    <p>Aşağıdaki formu göndererek bültenin dışına çıkabilirsiniz.</p>
    <form method="POST">
        <button type="submit">Çıkış Yap</button>
    </form>
    """

    return {"status": "confirm", "html": html_body}


@router.post("/unsubscribe/{token}")
async def unsubscribe_post(token: str, background_tasks: BackgroundTasks):
    """
    POST unsubscribe: actually unsubscribe
    """
    result = verify_token(token, expected_purpose='unsubscribe')

    if not result:
        raise HTTPException(status_code=400, detail="Invalid token")

    subscriber_id = result['subscriber_id']

    try:
        with db_session() as conn:
            conn.execute(
                "UPDATE subscribers SET status = ?, unsubscribed_at = datetime('now'), updated_at = datetime('now') WHERE id = ?",
                ('unsubscribed', subscriber_id)
            )

        logger.info(f"Subscriber {subscriber_id} unsubscribed")

        # Webhook bildirimi (Dalga H — H2 deseniyle simetri)
        _send_webhook_notification("subscriber.unsubscribed", {
            "subscriber_id": subscriber_id,
            "status": "unsubscribed"
        })

        # Google Sheets gerçek zamanlı senkron (§1) — arka plan, hata dışa sızmaz
        background_tasks.add_task(sync_subscriber_to_sheets, subscriber_id, "unsubscribed")

        return {"status": "success", "message": "Başarıyla çıkış yaptınız"}

    except Exception as e:
        logger.exception(f"Unsubscribe error: {e}")
        raise HTTPException(status_code=500, detail="Error unsubscribing")
