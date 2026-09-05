import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from .config import get_settings

logger = logging.getLogger(__name__)


def send_email(
    recipient: str,
    subject: str,
    html_body: str,
    plain_text: Optional[str] = None
) -> bool:
    """
    Send email via SMTP.

    Always returns True even if mail fails (log exception, don't crash).
    This prevents build failures or request failures due to mail issues.

    Returns:
        bool: Always True to prevent cascade failures
    """
    settings = get_settings()

    if not settings.MAIL_SMTP or not settings.MAIL_ADDRESS or not settings.MAIL_PASSWORD:
        logger.warning("Mail credentials not configured")
        return True  # Fail gracefully

    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = f"{settings.MAIL_FROM_NAME} <{settings.MAIL_ADDRESS}>"
        msg['To'] = recipient

        # Add plain text if provided, otherwise strip HTML
        if not plain_text:
            # Very basic HTML stripping
            plain_text = subject + "\n\n(See HTML version)"

        msg.attach(MIMEText(plain_text, 'plain'))
        msg.attach(MIMEText(html_body, 'html'))

        # KIDAILY_MAIL_SMTP "host:port" biçiminde olabilir (ör. "mail.kibusiness.co:587");
        # burada her zaman 465/SSL kullanıyoruz, sadece host kısmını ayıklıyoruz.
        smtp_host = settings.MAIL_SMTP.split(':')[0]

        # Send via SMTP
        with smtplib.SMTP_SSL(smtp_host, 465) as server:
            server.login(settings.MAIL_ADDRESS, settings.MAIL_PASSWORD)
            server.send_message(msg)

        logger.info(f"Email sent to {recipient} with subject '{subject}'")
        return True

    except Exception as e:
        # Log but don't crash
        logger.exception(f"Failed to send email to {recipient}: {e}")
        return True  # Return True to prevent cascade failure
