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


# Tek adım abonelik (2026-09-05, owner talebi): SADECE e-posta zorunlu, ad/soyad/telefon/
# adres artık isteğe bağlı — toplanacaksa /hesap üzerinden abonelik sonrası tamamlanır.
# Bu yüzden consent metni de sadeleşti (v3): sadece e-posta saklanacağını anlatıyor.
CONSENT_TEXT_VERSION = 'v3'

# Serbest metin alanları için üst sınırlar (DB'de CHECK yok — §2.1)
MAX_NAME_LEN = 80
MAX_PHONE_LEN = 32
MAX_ADDRESS_LEN = 500


class SubscribeRequest(BaseModel):
    email: str
    first_name: Optional[str] = Field(None, max_length=MAX_NAME_LEN)
    last_name: Optional[str] = Field(None, max_length=MAX_NAME_LEN)
    phone: Optional[str] = Field(None, max_length=MAX_PHONE_LEN)
    address: Optional[str] = Field(None, max_length=MAX_ADDRESS_LEN)
    ref: Optional[str] = None  # Referral nonce (Dalga G)

    @field_validator('first_name', 'last_name', 'phone', 'address')
    @classmethod
    def _strip_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


@router.post("/subscribe")
async def subscribe(req: SubscribeRequest, background_tasks: BackgroundTasks):
    """
    Tek adım abonelik (2026-09-05, owner talebi): SADECE e-posta ile, çift onay
    YOK — abone anında 'active' olur ve onay linki yerine doğrudan bülten
    aboneliği hoş geldin e-postası (KBD'ye yükseltme CTA'lı) gönderilir.

    Returns 200 always (enumeration protection).
    """
    settings = get_settings()
    email = req.email.lower().strip()
    subscriber_id = None

    try:
        with db_session() as conn:
            existing = conn.execute(
                "SELECT id, status FROM subscribers WHERE email = ?",
                (email,)
            ).fetchone()

            if existing and existing['status'] == 'active':
                # Zaten aktif abone — tekrar mail gönderme, ama profil alanları
                # verilmişse (ör. hesap.html'den değil, başka bir formdan geldiyse) güncelle.
                if req.first_name or req.last_name or req.phone or req.address:
                    conn.execute(
                        """UPDATE subscribers SET
                               first_name = COALESCE(?, first_name),
                               last_name = COALESCE(?, last_name),
                               phone = COALESCE(?, phone),
                               address = COALESCE(?, address),
                               updated_at = datetime('now')
                             WHERE id = ?""",
                        (req.first_name, req.last_name, req.phone, req.address, existing['id'])
                    )
                return {"ok": True}
            elif existing:
                # pending (eski çift-onay kalıntısı) veya unsubscribed — anında aktive et
                conn.execute(
                    """UPDATE subscribers
                          SET status = 'active',
                              first_name = COALESCE(?, first_name),
                              last_name = COALESCE(?, last_name),
                              phone = COALESCE(?, phone),
                              address = COALESCE(?, address),
                              consent_text_version = ?,
                              confirmed_at = datetime('now'),
                              unsubscribed_at = NULL,
                              updated_at = datetime('now')
                        WHERE id = ?""",
                    (req.first_name, req.last_name, req.phone, req.address,
                     CONSENT_TEXT_VERSION, existing['id'])
                )
                subscriber_id = existing['id']
            else:
                cursor = conn.execute(
                    """INSERT INTO subscribers
                           (email, status, consent_text_version,
                            first_name, last_name, phone, address, confirmed_at)
                       VALUES (?, 'active', ?, ?, ?, ?, ?, datetime('now'))""",
                    (email, CONSENT_TEXT_VERSION, req.first_name, req.last_name, req.phone, req.address)
                )
                subscriber_id = cursor.lastrowid

        if not subscriber_id:
            return {"ok": True}

        # Referral dönüşümü (Dalga G) — artık confirm token'ı yok, ref doğrudan burada işlenir
        if req.ref:
            try:
                with db_session() as conn:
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
                    """, (subscriber_id, req.ref))
            except Exception as e:
                logger.warning(f"Failed to link referral conversion: {e}")

        _send_webhook_notification("subscriber.activated", {
            "subscriber_id": subscriber_id, "status": "active"
        })
        background_tasks.add_task(sync_subscriber_to_sheets, subscriber_id, "activated")

        unsub_token = create_token(purpose='unsubscribe', subscriber_id=subscriber_id)
        unsub_url = f"{settings.SITE_BASE}/app-api/unsubscribe/{unsub_token}"
        account_url = f"{settings.SITE_BASE}/hesap"
        greeting = _html.escape(req.first_name) if req.first_name else "Merhaba"

        html_body = f"""
        <h2>{greeting}, Ki Business Daily Bültenine Hoş Geldin!</h2>
        <p>Aboneliğin aktif — her gün en son ve en önemli haberler doğrudan gelen kutuna gelecek.</p>
        <div style="background:#fdf3f0;border:1px solid #7a1f1f;border-radius:8px;padding:20px;margin:24px 0;text-align:center;">
            <p style="margin:0 0 4px;font-weight:bold;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#7a1f1f;">Ki Business Daily Aboneliği</p>
            <p style="margin:0 0 14px;font-size:15px;color:#332f28;">
                Sadece ilgilendiğin bölge ve konulardaki haberleri gör, okuma alışkanlıklarını takip et,
                profilini (ad soyad, telefon, adres, ilgi alanların) tamamla. Tamamen ücretsiz.
            </p>
            <a href="{account_url}" style="background:#7a1f1f;color:#fff;padding:12px 26px;border-radius:4px;
               text-decoration:none;display:inline-block;font-weight:bold;">Ki Business Daily Abonesi Ol →</a>
        </div>
        <p>---</p>
        <p><small><a href="{unsub_url}">Bültenden çık</a></small></p>
        """

        send_email(
            recipient=email,
            subject="Ki Business Daily — Bülten Aboneliğin Aktif",
            html_body=html_body
        )
        logger.info(f"Tek adım abonelik e-postası gönderildi: {email} (subscriber {subscriber_id})")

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
