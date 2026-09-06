"""
Magic-link authentication (Dalga C - Alt-bölüm 1)
"""
import hashlib
import logging
import secrets
import sqlite3
import time
from typing import Optional
from fastapi import APIRouter, HTTPException, Response, Cookie
from pydantic import BaseModel, EmailStr
from datetime import datetime, timedelta

from ..config import get_settings
from ..db import db_session
from ..mailer import send_email
from ..roles import normalize_role
from ..tokens import create_token, verify_token

logger = logging.getLogger(__name__)
router = APIRouter()


class LoginRequest(BaseModel):
    email: str


class AdminLoginRequest(BaseModel):
    password: str


def _create_admin_session(conn, subscriber_id: int, is_admin: int, role: str = "admin") -> str:
    """Mevcut magic-link callback'in kullandığıyla aynı session oluşturma mantığı.

    D1: `role`, `is_admin` ile BİRLİKTE, aynı yerde yazılır — bu ikisinin senkron
    kalmasını sağlayan TEK nokta burasıdır (bkz. api/app/roles.py).
    """
    conn.execute("DELETE FROM sessions WHERE subscriber_id = ?", (subscriber_id,))
    session_id = secrets.token_urlsafe(32)
    expires_at = datetime.utcnow() + timedelta(days=180)
    conn.execute(
        "INSERT INTO sessions (id, subscriber_id, is_admin, role, expires_at) VALUES (?, ?, ?, ?, ?)",
        (session_id, subscriber_id, is_admin, role, expires_at.isoformat())
    )
    return session_id


@router.post("/auth/admin-login")
async def admin_login(req: AdminLoginRequest, response: Response):
    """
    Sabit admin şifresiyle giriş — magic-link'e alternatif, SADECE admin paneli için.
    Abone/subscriber tarafındaki parola-yok kararını (K1) DEĞİŞTİRMEZ; bu ayrı,
    tek bir sabit hesaba (KIDAILY_ADMIN_EMAIL) bağlı bir kısayoldur.
    Şifre PBKDF2-HMAC-SHA256 (200000 iterasyon) ile hash'lenmiş olarak
    /opt/credentials/kidaily-api.env'de tutulur, hiçbir yerde düz metin saklanmaz.
    """
    settings = get_settings()

    # Timing attack'a karşı sabit gecikme
    time.sleep(0.2)

    if not settings.ADMIN_PASSWORD_HASH or not settings.ADMIN_PASSWORD_SALT or not settings.ADMIN_EMAIL:
        raise HTTPException(status_code=503, detail="Admin şifre girişi yapılandırılmamış")

    try:
        salt_bytes = bytes.fromhex(settings.ADMIN_PASSWORD_SALT)
        candidate_hash = hashlib.pbkdf2_hmac(
            'sha256', req.password.encode(), salt_bytes, 200000
        ).hex()
    except Exception:
        raise HTTPException(status_code=401, detail="Geçersiz giriş")

    if not secrets.compare_digest(candidate_hash, settings.ADMIN_PASSWORD_HASH):
        logger.warning("Admin password login failed (wrong password)")
        raise HTTPException(status_code=401, detail="Geçersiz şifre")

    try:
        with db_session() as conn:
            subscriber = conn.execute(
                "SELECT id FROM subscribers WHERE email = ? AND status = 'active'",
                (settings.ADMIN_EMAIL,)
            ).fetchone()
            if not subscriber:
                logger.error("Admin email not found among active subscribers, cannot create admin session")
                raise HTTPException(status_code=503, detail="Admin hesabı bulunamadı")

            # Bu endpoint yalnızca KIDAILY_ADMIN_EMAIL için çalışır (yukarıdaki
            # sorgu zaten settings.ADMIN_EMAIL ile filtreliyor) — role='admin'
            # olarak sabitle, backfill kaçırmışsa burada telafi edilsin.
            conn.execute(
                "UPDATE subscribers SET role='admin' WHERE id=? AND role!='admin'",
                (subscriber['id'],)
            )
            session_id = _create_admin_session(conn, subscriber['id'], is_admin=1, role='admin')

        response.set_cookie(
            key="kid_sess",
            value=session_id,
            max_age=15552000,
            httponly=True,
            secure=True,
            samesite="lax"
        )
        logger.info("Admin password login succeeded")
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error in admin_login: {e}")
        raise HTTPException(status_code=500, detail="Giriş işlemi başarısız")


@router.post("/auth/login")
async def login(req: LoginRequest):
    """
    İstek al, magic-link maili gönder.
    Her zaman 200 döner (enumeration engeli).
    Zaten oturum varsa yeni mail gönderilmez.
    """
    settings = get_settings()

    # Email normalize et
    email = req.email.strip().lower()

    # Sanal gecikme (timing attack koruması)
    import time
    time.sleep(0.1)

    try:
        with db_session() as conn:
            # Abonemiz var mı?
            subscriber = conn.execute(
                "SELECT id FROM subscribers WHERE email = ? AND status = 'active'",
                (email,)
            ).fetchone()

            if not subscriber:
                # Kullanıcı yok veya aktif değil — sessiz geç
                logger.info(f"Login attempt for non-existent or inactive email: {email}")
                return {"ok": True}

            subscriber_id = subscriber['id']

            # Zaten aktif session var mı?
            session_check = conn.execute(
                "SELECT id FROM sessions WHERE subscriber_id = ? AND expires_at > datetime('now')",
                (subscriber_id,)
            ).fetchone()

            if session_check:
                # Zaten oturum var
                logger.info(f"Active session exists for {email}")
                return {"ok": True}

            # Magic-link token oluştur (15 dakika TTL)
            try:
                token = create_token(
                    purpose='login',
                    subscriber_id=subscriber_id,
                    ttl_seconds=settings.TOKEN_TTL_LOGIN
                )
            except Exception as e:
                logger.exception(f"Error creating login token: {e}")
                return {"ok": True}

            # Email gönder
            callback_url = f"{settings.SITE_BASE}/app-api/auth/callback/{token}"

            html_body = f"""
            <html>
            <head>
                <meta charset="UTF-8">
                <title>Ki Business Daily - Giriş Linki</title>
            </head>
            <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;">
                <h2>Ki Business Daily - Giriş Linki</h2>
                <p>Hesabınıza giriş yapmak için aşağıdaki linke tıklayınız:</p>
                <p><a href="{callback_url}" style="background-color: #0066cc; color: white; padding: 10px 20px; text-decoration: none; border-radius: 4px; display: inline-block;">Giriş Yap</a></p>
                <p><strong>Ya da bu linki tarayıcınıza kopyalayınız:</strong></p>
                <p><code>{callback_url}</code></p>
                <hr style="border: 0; border-top: 1px solid #ddd; margin: 20px 0;">
                <p style="font-size: 12px; color: #999;">Bu link 15 dakika geçerlidir ve tek kullanımlıktır.</p>
            </body>
            </html>
            """

            if send_email(
                recipient=email,
                subject="Ki Business Daily — Giriş Linki",
                html_body=html_body
            ):
                logger.info(f"Login email sent to {email}")
            else:
                logger.warning(f"Failed to send login email to {email}")

        return {"ok": True}

    except Exception as e:
        logger.exception(f"Error in login endpoint: {e}")
        return {"ok": True}


@router.get("/auth/callback/{token}")
async def auth_callback(token: str, response: Response):
    """
    Magic-link callback.
    Token doğrula, session oluştur, oturum cookie'si set et.
    Başarılı: 302 redirect /hesap
    Başarısız: 400 Unauthorized
    """
    settings = get_settings()

    try:
        # Token doğrula
        token_data = verify_token(token, 'login')
        if not token_data:
            logger.warning(f"Invalid or expired login token")
            raise HTTPException(status_code=400, detail="Geçersiz veya süresi dolmuş giriş linki")

        subscriber_id = token_data['subscriber_id']

        # Abone check
        with db_session() as conn:
            subscriber = conn.execute(
                "SELECT id, email, role FROM subscribers WHERE id = ? AND status = 'active'",
                (subscriber_id,)
            ).fetchone()

            if not subscriber:
                raise HTTPException(status_code=400, detail="Abone bulunamadı")

            # Mevcut session'ları temizle
            conn.execute(
                "DELETE FROM sessions WHERE subscriber_id = ?",
                (subscriber_id,)
            )

            # Yeni session oluştur
            session_id = secrets.token_urlsafe(32)
            expires_at = datetime.utcnow() + timedelta(days=180)  # 180 gün

            # D1: role subscribers.role'dan okunur; is_admin ondan TÜRETİLİR
            # (tek kaynak: role). ADMIN_EMAIL eşleşmesi ek bir güvenlik ağı.
            role = normalize_role(subscriber['role'])
            if subscriber['email'] == settings.ADMIN_EMAIL and role != 'admin':
                role = 'admin'
                conn.execute("UPDATE subscribers SET role='admin' WHERE id=?", (subscriber_id,))
            is_admin = 1 if role == 'admin' else 0

            conn.execute(
                "INSERT INTO sessions (id, subscriber_id, is_admin, role, expires_at) VALUES (?, ?, ?, ?, ?)",
                (session_id, subscriber_id, is_admin, role, expires_at.isoformat())
            )

            logger.info(f"Session created for subscriber {subscriber_id}, role={role}")

        # Session cookie set et
        response.set_cookie(
            key="kid_sess",
            value=session_id,
            max_age=15552000,  # 180 gün (saniye cinsinden)
            httponly=True,
            secure=True,  # HTTPS only
            samesite="lax"
        )

        # /hesap'a yönlendir
        response.status_code = 302
        response.headers["Location"] = f"{settings.SITE_BASE}/hesap"

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error in auth callback: {e}")
        raise HTTPException(status_code=400, detail="Giriş işlemi başarısız")


@router.get("/auth/logout")
async def logout(response: Response):
    """
    Oturumu kapat.
    """
    response.set_cookie(
        key="kid_sess",
        value="",
        max_age=0,
        httponly=True,
        secure=True,
        samesite="lax"
    )
    response.status_code = 302
    response.headers["Location"] = "/"
    return response
