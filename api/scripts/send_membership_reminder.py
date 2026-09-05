#!/usr/bin/env python3
"""
Dalga F2 — Üyelik Hatırlatması
3-5 gün sonra personalize=0 abonelere tek seferlik hatırlatma maili gönder.
Desenle check_bounces.py'yi takip eder (stdlib + db_session + send_email, yeni bağımlılık yok).
"""
import sys
import os
import logging
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db import db_session
from app.mailer import send_email
from app.config import get_settings

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def send_membership_reminders():
    """
    Find and send membership reminder emails to eligible subscribers.
    """
    settings = get_settings()
    found = 0
    sent = 0
    failed = 0

    try:
        with db_session() as conn:
            # Find subscribers who are eligible:
            # - status='active'
            # - personalize=0 (not yet in Ki Business Daily membership)
            # - reminder_sent_at IS NULL (not yet reminded)
            # - confirmed_at IS NOT NULL (actually confirmed)
            # - confirmed 3-5 days ago
            subs = conn.execute("""
                SELECT id, email
                FROM subscribers
                WHERE status = 'active'
                  AND personalize = 0
                  AND reminder_sent_at IS NULL
                  AND confirmed_at IS NOT NULL
                  AND julianday('now') - julianday(confirmed_at) BETWEEN 3 AND 5
                ORDER BY id
            """).fetchall()

            found = len(subs)
            logger.info(f"Found {found} subscribers eligible for reminder")

            # Send reminder to each subscriber
            for sub in subs:
                sub_id = sub['id']
                email = sub['email']

                try:
                    account_url = f"{settings.SITE_BASE}/hesap"

                    reminder_html = f"""
                    <h2>Ki Business Daily Aboneliği Yaptın Mı?</h2>
                    <p>Haberler seni takip ediyor! 📰</p>
                    <p>
                        Şu anda tüm bölgelerden ve konulardan haber alıyorsun. Daha hedef odaklı bir deneyim
                        istersen, <strong>Ki Business Daily Aboneliği</strong>'ne geçebilirsin — sadece
                        istediğin bölgelerden ve konulardan haber al.
                    </p>
                    <p style="text-align: center; margin: 24px 0;">
                        <a href="{account_url}" style="background:#0066cc;color:#fff;padding:12px 24px;border-radius:4px;text-decoration:none;display:inline-block;font-size:16px;">Aboneliğimi Özelleştir</a>
                    </p>
                    <p>Elbette hiçbir şey değiştirmeyebilirsin — Newsletter olarak kalmaya devam edebilirsin.</p>
                    """

                    if send_email(
                        recipient=email,
                        subject="Ki Business Daily Aboneliği Yaptın Mı?",
                        html_body=reminder_html
                    ):
                        # Update reminder_sent_at
                        conn.execute(
                            "UPDATE subscribers SET reminder_sent_at = datetime('now'), updated_at = datetime('now') WHERE id = ?",
                            (sub_id,)
                        )
                        sent += 1
                        logger.info(f"Reminder sent to {email} (subscriber {sub_id})")
                    else:
                        failed += 1
                        logger.warning(f"Failed to send reminder to {email}")

                except Exception as e:
                    logger.exception(f"Error sending reminder to {email}: {e}")
                    failed += 1

    except Exception as e:
        logger.exception(f"Membership reminder error: {e}")
        return 1

    # Print summary (used by cron and tests)
    print(f"reminder: found={found} sent={sent} failed={failed}")
    return 0


if __name__ == '__main__':
    sys.exit(send_membership_reminders())
