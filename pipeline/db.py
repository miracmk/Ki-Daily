"""news_archive.db şeması ve yardımcı erişim fonksiyonları.

İki tablo:
  raw_items — RSS'ten çekilen ham haberler + ilgililik durumu.
  articles  — Sonnet/Opus tarafından yazılmış, yayına hazır makaleler.

Tüm çağıranlar kendi try/except'ini kurmalı; burada sadece şema ve
küçük CRUD yardımcıları var, iş mantığı (relevance, yazım) burada değil.
"""
from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path

# KI_DAILY_DB ile override edilebilir — canlı arşive dokunmadan izole testler
# için (Dalga 3a doğrulama planı). Ortam değişkeni yoksa eski davranış aynen
# korunur.
DB_PATH = Path(os.environ.get("KI_DAILY_DB", str(Path(__file__).resolve().parent / "news_archive.db")))

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    guid            TEXT UNIQUE NOT NULL,
    link            TEXT,
    source_feed     TEXT NOT NULL,
    source_name     TEXT,
    bolge           TEXT,
    ilgi_alani      TEXT,
    title_raw       TEXT NOT NULL,
    content_raw     TEXT,
    published_at    TEXT,
    fetched_at      INTEGER NOT NULL,
    status          TEXT NOT NULL DEFAULT 'new',
    relevance_reason TEXT,
    error_note      TEXT
);
CREATE INDEX IF NOT EXISTS idx_raw_items_status ON raw_items(status);
CREATE INDEX IF NOT EXISTS idx_raw_items_bolge ON raw_items(bolge);

CREATE TABLE IF NOT EXISTS articles (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_item_id     INTEGER NOT NULL REFERENCES raw_items(id),
    headline        TEXT,
    ozet            TEXT,
    detay           TEXT,
    image_url       TEXT,
    source_name     TEXT,
    source_url      TEXT,
    bolge           TEXT,
    ilgi_alani      TEXT,
    sira            INTEGER,
    vardiya         TEXT,
    status          TEXT NOT NULL DEFAULT 'written',
    created_at      INTEGER NOT NULL,
    updated_at      INTEGER,
    published_at    INTEGER,
    notion_page_id  TEXT,
    error_note      TEXT,
    extra_sources   TEXT
);
CREATE INDEX IF NOT EXISTS idx_articles_status ON articles(status);
CREATE INDEX IF NOT EXISTS idx_articles_vardiya ON articles(vardiya);

CREATE TABLE IF NOT EXISTS run_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at      INTEGER NOT NULL,
    vardiya     TEXT,
    phase       TEXT NOT NULL,
    ok          INTEGER NOT NULL,
    detail      TEXT
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _ensure_columns(conn: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
    """Var olan bir DB dosyasında eksik sütun varsa ekler (basit migration).

    Şema ileride genişlerse eski news_archive.db dosyaları CREATE TABLE IF
    NOT EXISTS ile atlanıp eksik sütunla kalmasın diye buradayız.
    """
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    for col, coltype in columns.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {coltype}")


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        _ensure_columns(conn, "raw_items", {"source_name": "TEXT", "ilgi_alani": "TEXT"})
        _ensure_columns(conn, "articles", {"updated_at": "INTEGER", "extra_sources": "TEXT", "ilgi_alani": "TEXT"})
        conn.execute("CREATE INDEX IF NOT EXISTS idx_raw_items_ilgi_alani ON raw_items(ilgi_alani)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_articles_ilgi_alani ON articles(ilgi_alani)")
        # 2026-09-06 — 12 bölge taksonomi göçü: eski bölge değeri (Türkiye/
        # Amerika/... 9'lu) kalıcı olarak burada saklanır (Çin+Tayland→ASIA
        # birleşmesi geri döndürülemez, bu sütun tek geri dönüş yolu).
        _ensure_columns(conn, "raw_items", {"bolge_legacy": "TEXT"})
        _ensure_columns(conn, "articles", {"bolge_legacy": "TEXT"})
        conn.commit()
    finally:
        conn.close()


def log_run(vardiya: str | None, phase: str, ok: bool, detail: str = "") -> None:
    conn = connect()
    try:
        conn.execute(
            "INSERT INTO run_log (run_at, vardiya, phase, ok, detail) VALUES (?,?,?,?,?)",
            (int(time.time()), vardiya, phase, 1 if ok else 0, detail[:2000]),
        )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"news_archive.db hazır: {DB_PATH}")
