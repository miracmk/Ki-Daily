"""
Abone verisini dışa aktarma (CSV, xlsx, Google Sheets)
Dalga H — H1/H5/H6
§2 (PLAN_SYNC_VE_PROFIL.md): first_name/last_name/phone/address alanları eklendi;
   SHEET_HEADER + sheet_row_for() paylaşılan satır formatı olarak buraya taşındı.
"""
import logging
from typing import List, Dict, Optional, Any
from .db import db_session

logger = logging.getLogger(__name__)

# Tüm dışa aktarımların (CSV / xlsx / Notion / Sheets) tek kanonik kolon sırası.
# DİKKAT: email İKİNCİ kolonda (B) olmak ZORUNDA —
# gsheets_sync._find_row_by_email 'B:B' aralığını tarar (§1.2).
EXPORT_COLUMNS = [
    'id', 'email', 'first_name', 'last_name', 'phone', 'address',
    'status', 'consent_text_version', 'personalize', 'digest_mode',
    'confirmed_at', 'unsubscribed_at', 'reminder_sent_at', 'created_at',
    'role',  # D1 — sona eklendi (mevcut sütun harfleri/gsheets B:B taraması bozulmasın)
    'address_district', 'address_city', 'address_country',  # 2026-09-05 — aynı gerekçeyle sona
    'birth_date', 'gender',  # 2026-09-05 — demografik veri, aynı gerekçeyle sona
]

# Google Sheets header satırı = EXPORT_COLUMNS ile birebir aynı sıra.
SHEET_HEADER = list(EXPORT_COLUMNS)

_SELECT_SQL = """
    SELECT
        id,
        email,
        COALESCE(first_name, '') as first_name,
        COALESCE(last_name, '')  as last_name,
        COALESCE(phone, '')      as phone,
        COALESCE(address, '')    as address,
        status,
        consent_text_version,
        COALESCE(personalize, 0) as personalize,
        COALESCE(digest_mode, 'full') as digest_mode,
        confirmed_at,
        unsubscribed_at,
        reminder_sent_at,
        created_at,
        COALESCE(role, 'newsletter') as role,
        COALESCE(address_district, '') as address_district,
        COALESCE(address_city, '') as address_city,
        COALESCE(address_country, '') as address_country,
        COALESCE(birth_date, '') as birth_date,
        COALESCE(gender, '') as gender
    FROM subscribers
"""


def get_subscribers_for_export() -> List[Dict]:
    """
    Dışa aktarma için TÜM abone listesini döndür.
    Kolonlar: EXPORT_COLUMNS (§2.2.1)

    H1 (CSV), H5 (xlsx) ve H6 (Sheets tam export) aynı fonksiyonu kullanır.
    """
    try:
        with db_session() as conn:
            rows = conn.execute(_SELECT_SQL + " ORDER BY id").fetchall()
            return [dict(row) for row in rows]
    except Exception as e:
        logger.exception(f"Error fetching subscribers for export: {e}")
        return []


def get_subscriber_for_export(subscriber_id: int) -> Optional[Dict]:
    """
    TEK aboneyi dışa aktarma formatında döndür (§1 gerçek zamanlı senkron için).
    Bulunamazsa veya hata olursa None.
    """
    try:
        with db_session() as conn:
            row = conn.execute(
                _SELECT_SQL + " WHERE id = ?", (subscriber_id,)
            ).fetchone()
            return dict(row) if row else None
    except Exception as e:
        logger.exception(f"Error fetching subscriber {subscriber_id} for export: {e}")
        return None


def sheet_row_for(sub: Dict) -> List[Any]:
    """
    Bir abone sözlüğünü Google Sheets satırına çevir (SHEET_HEADER sırasıyla).
    Serbest metin alanlarına CSV/formül enjeksiyonu savunması uygulanır —
    Sheets hücreleri de '=' ile başlayan değerleri formül olarak yorumlar.

    integrations.py:export_to_gsheets (manuel tam export) ve
    gsheets_sync.sync_subscriber_to_sheets (gerçek zamanlı) AYNI bu fonksiyonu kullanır.
    """
    free_text = {'email', 'first_name', 'last_name', 'phone', 'address',
                 'address_district', 'address_city', 'address_country'}
    row = []
    for col in SHEET_HEADER:
        value = sub.get(col)
        if col in free_text and isinstance(value, str):
            value = escape_csv_cell(value)
        row.append(value)
    return row


def escape_csv_cell(value: str) -> str:
    """
    CSV / Sheets formül enjeksiyonu savunması.
    Hücre =, +, -, @ ile başlıyorsa başına ' koy.
    """
    if not value:
        return value

    value_str = str(value).strip()
    if value_str and value_str[0] in ('=', '+', '-', '@'):
        return "'" + value_str
    return value_str
