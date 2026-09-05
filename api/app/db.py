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
