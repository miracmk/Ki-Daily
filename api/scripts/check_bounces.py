#!/usr/bin/env python3
"""
Bounce check script (Dalga D — Alt-bölüm 1)
Monitors IMAP mailbox for DSN (Delivery Status Notification) messages.
Updates subscriber status to 'bounced' for hard bounces (5.x.x).
"""
import os
import sys
import logging
import imaplib
import email
from email.header import decode_header
from datetime import datetime, timedelta
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import get_settings
from app.db import db_session


def parse_dsn_status(message_text: str) -> dict:
    """
    Parse DSN (Delivery Status Notification) message.
    Returns: {'recipient': 'email@example.com', 'status': '5.1.1', 'is_hard_bounce': True/False}
    """
    result = {
        'recipient': None,
        'status': None,
        'is_hard_bounce': False,
        'diagnostic': None
    }

    try:
        lines = message_text.split('\n')
        for i, line in enumerate(lines):
            line_lower = line.lower().strip()

            # Parse Final-Recipient
            if line_lower.startswith('final-recipient:'):
                # Format: "Final-Recipient: rfc822; email@example.com"
                parts = line.split(';', 1)
                if len(parts) > 1:
                    result['recipient'] = parts[1].strip()

            # Parse Status
            elif line_lower.startswith('status:'):
                # Format: "Status: 5.1.1"
                status_part = line.split(':', 1)[1].strip()
                result['status'] = status_part
                # Hard bounce: 5.x.x, Soft bounce: 4.x.x
                if status_part.startswith('5.'):
                    result['is_hard_bounce'] = True

            # Parse Diagnostic-Code
            elif line_lower.startswith('diagnostic-code:'):
                diagnostic_part = line.split(':', 1)[1].strip()
                result['diagnostic'] = diagnostic_part

    except Exception as e:
        logger.warning(f"Error parsing DSN: {e}")

    return result


def is_dsn_message(msg: email.message.Message) -> bool:
    """Check if message is a DSN (Delivery Status Notification)"""
    try:
        # Check Content-Type for delivery-status
        content_type = msg.get_content_type()
        if content_type == 'multipart/report':
            report_type = msg.get_param('report-type')
            if report_type == 'delivery-status':
                return True

        # Check for mailer daemon or postmaster
        from_addr = msg.get('From', '').lower()
        if 'mailer-daemon' in from_addr or 'postmaster' in from_addr:
            return True

    except Exception:
        pass

    return False


def extract_dsn_content(msg: email.message.Message) -> str:
    """Extract DSN (delivery-status) content from message"""
    try:
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == 'message/delivery-status':
                    payload = part.get_payload()
                    if isinstance(payload, str):
                        return payload
                    elif isinstance(payload, list):
                        return '\n'.join(str(p) for p in payload)
    except Exception as e:
        logger.warning(f"Error extracting DSN content: {e}")

    return ""


def check_bounces():
    """Main bounce check function"""
    settings = get_settings()

    logger.info("Starting bounce check")

    # Validate configuration
    if not settings.MAIL_IMAP or not settings.MAIL_ADDRESS or not settings.MAIL_PASSWORD:
        logger.error("IMAP configuration not set (KIDAILY_MAIL_IMAP, KIDAILY_MAIL_ADDRESS, KIDAILY_MAIL_PASSWORD)")
        return 1

    try:
        # KIDAILY_MAIL_IMAP "host:port" biçiminde olabilir (ör. "mail.kibusiness.co:993");
        # sadece host kısmını ayıklıyoruz, port her zaman 993/SSL.
        imap_host = settings.MAIL_IMAP.split(':')[0]

        # Connect to IMAP
        logger.info(f"Connecting to IMAP: {imap_host}")
        imap = imaplib.IMAP4_SSL(imap_host, 993)
        imap.login(settings.MAIL_ADDRESS, settings.MAIL_PASSWORD)

        # Select mailbox
        mailbox = settings.BOUNCE_MAILBOX
        logger.info(f"Selecting mailbox: {mailbox}")
        status, messages = imap.select(mailbox)
        if status != 'OK':
            logger.error(f"Failed to select mailbox: {status}")
            imap.logout()
            return 1

        # Search for unseen messages (since lookback days)
        lookback_date = datetime.now() - timedelta(days=settings.BOUNCE_LOOKBACK_DAYS)
        search_date = lookback_date.strftime("%d-%b-%Y")
        logger.info(f"Searching for unseen messages since {search_date}")

        status, message_ids = imap.search(None, f'UNSEEN SINCE {search_date}')
        if status != 'OK':
            logger.warning(f"Search failed: {status}")
            imap.logout()
            return 1

        message_list = message_ids[0].split()
        logger.info(f"Found {len(message_list)} unseen messages")

        dsn_count = 0
        hard_bounce_count = 0

        # Process each message
        for msg_id in message_list:
            try:
                status, msg_data = imap.fetch(msg_id, '(RFC822)')
                if status != 'OK':
                    logger.warning(f"Failed to fetch message {msg_id}")
                    continue

                # Parse message
                msg_bytes = msg_data[0][1]
                try:
                    msg = email.message_from_bytes(msg_bytes)
                except Exception as e:
                    logger.warning(f"Failed to parse message {msg_id}: {e}")
                    continue

                # Check if DSN
                if not is_dsn_message(msg):
                    continue

                dsn_count += 1
                logger.info(f"Processing DSN message {msg_id}")

                # Extract DSN content
                dsn_content = extract_dsn_content(msg)
                if not dsn_content:
                    logger.warning(f"No DSN content found in message {msg_id}")
                    # Mark as seen anyway
                    try:
                        imap.store(msg_id, '+FLAGS', '\\Seen')
                    except Exception:
                        pass
                    continue

                # Parse DSN
                dsn_info = parse_dsn_status(dsn_content)
                recipient = dsn_info['recipient']
                status_code = dsn_info['status']
                is_hard = dsn_info['is_hard_bounce']

                if not recipient:
                    logger.warning(f"No recipient found in DSN {msg_id}")
                    try:
                        imap.store(msg_id, '+FLAGS', '\\Seen')
                    except Exception:
                        pass
                    continue

                logger.info(f"DSN: recipient={recipient}, status={status_code}, hard_bounce={is_hard}")

                # Update subscriber status if hard bounce
                if is_hard:
                    hard_bounce_count += 1
                    try:
                        with db_session() as conn:
                            # Update status to 'bounced' (only for pending/active)
                            cursor = conn.execute(
                                "UPDATE subscribers SET status = 'bounced' WHERE email = ? AND status IN ('pending', 'active')",
                                (recipient,)
                            )
                            if cursor.rowcount > 0:
                                logger.info(f"Marked {recipient} as bounced")
                            else:
                                logger.info(f"Subscriber {recipient} not found or already inactive")
                    except Exception as e:
                        logger.exception(f"Error updating subscriber {recipient}: {e}")
                else:
                    # Soft bounce (4.x.x) — just log
                    logger.info(f"Soft bounce for {recipient}: {status_code}")

                # Mark message as seen
                try:
                    imap.store(msg_id, '+FLAGS', '\\Seen')
                except Exception as e:
                    logger.warning(f"Failed to mark message {msg_id} as seen: {e}")

            except Exception as e:
                logger.exception(f"Error processing message {msg_id}: {e}")

        logger.info(f"Bounce check completed: {dsn_count} DSN messages, {hard_bounce_count} hard bounces")
        imap.logout()
        return 0

    except Exception as e:
        logger.error(f"Bounce check failed: {e}")
        return 1


if __name__ == '__main__':
    exit_code = check_bounces()
    sys.exit(exit_code)
