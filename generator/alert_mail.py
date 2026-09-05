#!/usr/bin/env python3
"""Ki Daily uyarı e-postası gönderici.

Hem healthcheck.py hem notion_sync.py tarafından kullanılır.
Credential başarısızlığında sessizce başarısız döner; asla istisna fırlatmaz.
"""
import os
import smtplib
from pathlib import Path
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


def _load_env() -> dict:
    """
    /opt/credentials/kidaily-mail.env dosyasını oku.
    Dosya yoksa veya okunamazsa boş dict döner (sessiz başarısızlık).
    """
    env_path = Path("/opt/credentials/kidaily-mail.env")
    if not env_path.exists():
        return {}

    try:
        result = {}
        with open(env_path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    if "=" in line:
                        key, value = line.split("=", 1)
                        result[key.strip()] = value.strip()
        return result
    except Exception:
        return {}


def send_alert(subject: str, body: str) -> bool:
    """
    Uyarı e-postası gönder.

    Args:
        subject: E-posta konusu (otomatik olarak "[Ki Daily UYARI] " öneki eklenecek)
        body: Düz metin gövde

    Returns:
        True başarılı, False başarısız (hiçbir zaman istisna fırlatmaz)
    """
    try:
        env = _load_env()

        mail_address = env.get("KIDAILY_MAIL_ADDRESS")
        mail_password = env.get("KIDAILY_MAIL_PASSWORD")
        mail_smtp = env.get("KIDAILY_MAIL_SMTP")

        if not all([mail_address, mail_password, mail_smtp]):
            return False

        alert_to = os.environ.get("KIDAILY_ALERT_TO", mail_address)

        # E-postayı oluştur
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"[Ki Daily UYARI] {subject}"
        msg["From"] = f"Ki Daily Nöbetçi <{mail_address}>"
        msg["To"] = alert_to

        msg.attach(MIMEText(body, "plain", "utf-8"))

        # SMTP ile gönder
        with smtplib.SMTP_SSL(mail_smtp, 465) as server:
            server.login(mail_address, mail_password)
            server.sendmail(mail_address, alert_to, msg.as_string())

        return True
    except Exception:
        # Asla istisna fırlatma; sessizce başarısız döner
        return False
