"""
Abone verisini dışa aktarma (CSV, xlsx, Google Sheets)
Dalga H — H1/H5/H6
"""
import logging
from typing import List, Dict
from .db import db_session

logger = logging.getLogger(__name__)


def get_subscribers_for_export() -> List[Dict]:
    """
    Dışa aktarma için abone listesini döndür.
    Kolonlar: id, email, status, consent_text_version, personalize, digest_mode,
              confirmed_at, unsubscribed_at, reminder_sent_at, created_at

    H1 (CSV) ve H5 (xlsx) aynı fonksiyonu kullanır.
    """
    try:
        with db_session() as conn:
            subscribers = conn.execute("""
                SELECT
                    id,
                    email,
                    status,
                    consent_text_version,
                    COALESCE(personalize, 0) as personalize,
                    COALESCE(digest_mode, 'full') as digest_mode,
                    confirmed_at,
                    unsubscribed_at,
                    reminder_sent_at,
                    created_at
                FROM subscribers
                ORDER BY id
            """).fetchall()

            return [dict(row) for row in subscribers]
    except Exception as e:
        logger.exception(f"Error fetching subscribers for export: {e}")
        return []


def escape_csv_cell(value: str) -> str:
    """
    CSV enjeksiyonu savunması.
    Hücre =, +, -, @ ile başlıyorsa başına ' koy.
    """
    if not value:
        return value

    value_str = str(value).strip()
    if value_str and value_str[0] in ('=', '+', '-', '@'):
        return "'" + value_str
    return value_str
