import os
import sqlite3
import logging
from contextlib import contextmanager
from pathlib import Path

from .config import get_settings

logger = logging.getLogger(__name__)


def get_db_connection() -> sqlite3.Connection:
    """Get SQLite database connection"""
    settings = get_settings()

    # Create directory if needed
    db_dir = os.path.dirname(settings.DB_PATH)
    if db_dir:
        Path(db_dir).mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(settings.DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row

    # Enable foreign keys (required for CASCADE/SET NULL — Dalga G)
    conn.execute('PRAGMA foreign_keys=ON')

    # Isolation level handling for better concurrency
    conn.isolation_level = 'DEFERRED'

    # Enable WAL mode for better concurrency (if supported)
    try:
        mode = conn.execute('PRAGMA journal_mode=WAL').fetchone()[0]
        conn.execute('PRAGMA busy_timeout=10000')  # 10 second busy timeout
        logger.debug(f"Journal mode: {mode}")
    except Exception as e:
        logger.warning(f"Could not set WAL mode: {e}")

    return conn


@contextmanager
def db_session():
    """Context manager for database operations"""
    conn = get_db_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Initialize database schema"""
    settings = get_settings()
    schema_file = Path(__file__).parent.parent / 'schema.sql'

    if not schema_file.exists():
        raise FileNotFoundError(f"Schema file not found: {schema_file}")

    with open(schema_file, 'r', encoding='utf-8') as f:
        schema_sql = f.read()

    with db_session() as conn:
        # Split into individual statements and execute
        statements = [s.strip() for s in schema_sql.split(';') if s.strip()]
        for stmt in statements:
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError as e:
                # Table already exists is fine
                if 'already exists' not in str(e):
                    logger.error(f"Schema error: {e} for statement: {stmt[:50]}...")
                    raise

        # Dalga C: Personalize kolonu ekle (idempotent)
        _ensure_column(conn, 'subscribers', 'personalize', 'personalize INTEGER NOT NULL DEFAULT 0')

        # Dalga D: sessions.is_admin kolonu ekle (idempotent)
        _ensure_column(conn, 'sessions', 'is_admin', 'is_admin INTEGER NOT NULL DEFAULT 0')

        # Dalga F: Üyelik hatırlatması ve özet mod kolonları (idempotent)
        _ensure_column(conn, 'subscribers', 'reminder_sent_at', 'reminder_sent_at TEXT')
        _ensure_column(conn, 'subscribers', 'digest_mode', "digest_mode TEXT DEFAULT 'full'")

        # §2 (PLAN_SYNC_VE_PROFIL.md): Profil alanları (idempotent).
        # NOT NULL/CHECK YOK — SQLite ALTER TABLE ile eklenemez ve mevcut aboneleri bozar.
        # Zorunluluk API/Pydantic seviyesinde uygulanır (subs.py:SubscribeRequest).
        _ensure_column(conn, 'subscribers', 'first_name', 'first_name TEXT')
        _ensure_column(conn, 'subscribers', 'last_name',  'last_name TEXT')
        _ensure_column(conn, 'subscribers', 'phone',      'phone TEXT')
        _ensure_column(conn, 'subscribers', 'address',    'address TEXT')

        # Dalga D1 — Rol modeli (idempotent). CHECK eklenemez (SQLite kısıtı),
        # doğrulama api/app/roles.py + Pydantic seviyesinde. SQLite ALTER TABLE
        # ADD COLUMN sabit (non-NULL) DEFAULT ile NOT NULL kabul eder.
        _ensure_column(conn, 'subscribers', 'role', "role TEXT NOT NULL DEFAULT 'newsletter'")
        _ensure_column(conn, 'sessions',    'role', "role TEXT NOT NULL DEFAULT 'newsletter'")
        _ensure_column(conn, 'subscribers', 'role_promo_seen_at', 'role_promo_seen_at TEXT')

        # D6 — Konu bazlı uyarı opt-in (idempotent, varsayılan KAPALI)
        _ensure_column(conn, 'subscribers', 'topic_alerts_enabled', 'topic_alerts_enabled INTEGER NOT NULL DEFAULT 0')

        # Tek adım abonelik (2026-09-05, owner talebi) — yapılandırılmış adres alanları.
        # Eski `address` kolonu "sokak / açık adres" anlamına daralıyor, retroaktif
        # veri kaybı yok (mevcut serbest metin adresler orada kalır).
        _ensure_column(conn, 'subscribers', 'address_district', 'address_district TEXT')  # ilçe
        _ensure_column(conn, 'subscribers', 'address_city', 'address_city TEXT')          # il
        _ensure_column(conn, 'subscribers', 'address_country', 'address_country TEXT')    # ülke

        # Demografik veri (2026-09-05, owner talebi) — hangi kitle neyle ilgileniyor analizi için.
        # İkisi de isteğe bağlı, CHECK yok (SQLite ALTER kısıtı), doğrulama Pydantic'te.
        _ensure_column(conn, 'subscribers', 'birth_date', 'birth_date TEXT')  # YYYY-MM-DD
        _ensure_column(conn, 'subscribers', 'gender', 'gender TEXT')
        conn.execute("CREATE INDEX IF NOT EXISTS idx_subscribers_role ON subscribers(role)")

        # Pro Destekçi (100 TL/ay) ve kayıtlı çoklu filtre profilleri
        _ensure_column(conn, 'subscribers', 'pro_since', 'pro_since TEXT')
        _ensure_column(conn, 'subscribers', 'pro_expires_at', 'pro_expires_at TEXT')
        _ensure_column(conn, 'subscribers', 'saved_filters_json', "saved_filters_json TEXT DEFAULT '[]'")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pro_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                subscriber_id INTEGER REFERENCES subscribers(id) ON DELETE SET NULL,
                plan_code TEXT NOT NULL DEFAULT 'pro_monthly_100tl',
                amount_try INTEGER NOT NULL DEFAULT 100,
                note TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pro_requests_email ON pro_requests(email)")

        # Canlı döviz barı (Dalga 2) — frankfurter.dev'den çekilen son başarılı
        # kurların yedeği. Upstream düşerse bar boş kalmasın diye bu tablodaki
        # son değer servis edilir (bkz. routers/public.py:get_fx).
        conn.execute("""
            CREATE TABLE IF NOT EXISTS fx_rates (
                base TEXT NOT NULL,
                quote TEXT NOT NULL,
                rate REAL NOT NULL,
                fetched_at TEXT NOT NULL,
                PRIMARY KEY (base, quote)
            )
        """)

        # Tek seferlik backfill — schema_meta ile korumalı, idempotent.
        # personalize=1 → role='kbd' (mevcut KBD aboneleri); admin e-postası → role='admin'.
        already = conn.execute(
            "SELECT value FROM schema_meta WHERE key='role_backfill_v1'"
        ).fetchone()
        if not already:
            conn.execute(
                "UPDATE subscribers SET role='kbd' WHERE personalize=1 AND role='newsletter'"
            )
            if settings.ADMIN_EMAIL:
                conn.execute(
                    "UPDATE subscribers SET role='admin' WHERE lower(email)=lower(?)",
                    (settings.ADMIN_EMAIL,)
                )
            conn.execute(
                "INSERT INTO schema_meta(key, value) VALUES('role_backfill_v1', 'done')"
            )
            logger.info("Rol backfill (role_backfill_v1) uygulandı")

        conn.commit()
        logger.info("Database schema initialized")


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    """
    Idempotent column addition (used for Dalga D onwards).
    Only adds if column doesn't exist.
    """
    try:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")
            logger.info(f"Added column {column} to {table}")
    except sqlite3.OperationalError as e:
        if 'duplicate column' not in str(e):
            logger.warning(f"Column ensure error: {e}")
