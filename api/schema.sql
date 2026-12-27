-- Ki Daily Subscriber Management Schema
-- Abone yönetim ve takip sistemi

CREATE TABLE IF NOT EXISTS schema_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS subscribers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'active', 'unsubscribed', 'bounced')),
  consent_text_version TEXT NOT NULL DEFAULT 'v1',
  confirmed_at TEXT,
  unsubscribed_at TEXT,
  personalize INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS subscriber_preferences (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  topic_type TEXT NOT NULL DEFAULT 'bolge',
  topic_key TEXT NOT NULL,
  interest_level TEXT NOT NULL CHECK (interest_level IN ('want', 'dont_want')),
  source TEXT NOT NULL DEFAULT 'explicit' CHECK (source IN ('explicit', 'inferred')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (subscriber_id, topic_type, topic_key)
);

CREATE TABLE IF NOT EXISTS reading_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id INTEGER REFERENCES subscribers(id) ON DELETE SET NULL,
  edition_issue INTEGER,
  article_slug TEXT,
  topic_type TEXT NOT NULL DEFAULT 'bolge',
  topic_key TEXT,
  event_type TEXT NOT NULL CHECK (event_type IN ('email_open', 'email_click', 'web_view')),
  channel TEXT NOT NULL DEFAULT 'email' CHECK (channel IN ('email', 'web')),
  occurred_at TEXT NOT NULL DEFAULT (datetime('now')),
  ip_hash TEXT,
  user_agent TEXT
);

CREATE TABLE IF NOT EXISTS digest_optin_reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  edition_issue INTEGER,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected', 'expired')),
  proposed_preferences TEXT,
  accepted_preferences TEXT,
  responded_at TEXT,
  response_ip_hash TEXT,
  response_user_agent TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY,
  subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  is_admin INTEGER NOT NULL DEFAULT 0,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS used_tokens (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  token_nonce TEXT NOT NULL UNIQUE,
  purpose TEXT NOT NULL,
  subscriber_id INTEGER,
  used_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS send_jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  edition_issue INTEGER NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'completed')),
  total INTEGER NOT NULL DEFAULT 0,
  sent INTEGER NOT NULL DEFAULT 0,
  failed INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS send_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL REFERENCES send_jobs(id) ON DELETE CASCADE,
  subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  edition_issue INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'failed', 'skipped')),
  error_detail TEXT,
  sent_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (job_id, subscriber_id)
);

-- Admin Settings (Dalga E/10 — E-posta Ayarları)
CREATE TABLE IF NOT EXISTS admin_settings (
  key        TEXT PRIMARY KEY,
  value      TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO admin_settings(key,value) VALUES
  ('subject_template', 'Ki Business Daily — Sayı {issue} · {date_display}'),
  ('logo_url',         'https://daily.kibusiness.co/assets/logo.png'),
  ('header_text',      'Ki Business Daily'),
  ('footer_note',      'Bu bülteni Ki Business Daily aboneliğiniz nedeniyle alıyorsunuz.');

-- Dalga H — Entegrasyon ayarları
INSERT OR IGNORE INTO admin_settings(key,value) VALUES
  ('webhook_url',        ''),
  ('notion_database_id', ''),
  ('gsheets_spreadsheet_id', '');

-- Engagement Events (Dalga E/11 — Scroll/Dwell Takibi)
CREATE TABLE IF NOT EXISTS engagement_events (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id  INTEGER REFERENCES subscribers(id) ON DELETE SET NULL,
  edition_issue  INTEGER,
  article_slug   TEXT,
  topic_type     TEXT NOT NULL DEFAULT 'bolge',
  topic_key      TEXT,
  metric         TEXT NOT NULL CHECK (metric IN ('scroll_depth','dwell_time')),
  value_num      INTEGER NOT NULL,
  channel        TEXT NOT NULL DEFAULT 'web' CHECK (channel IN ('email','web')),
  occurred_at    TEXT NOT NULL DEFAULT (datetime('now')),
  ip_hash        TEXT,
  user_agent     TEXT
);

-- Referral / Paylaşım Sistemi (Dalga G)
CREATE TABLE IF NOT EXISTS referral_links (
  id                     INTEGER PRIMARY KEY AUTOINCREMENT,
  referrer_subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  platform               TEXT NOT NULL CHECK (platform IN ('x','instagram','facebook','linkedin','bluesky','embed','rss','api')),
  token_nonce            TEXT NOT NULL UNIQUE,
  label                  TEXT,
  created_at             TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS referral_clicks (
  id                      INTEGER PRIMARY KEY AUTOINCREMENT,
  referral_link_id        INTEGER NOT NULL REFERENCES referral_links(id) ON DELETE CASCADE,
  clicked_at              TEXT NOT NULL DEFAULT (datetime('now')),
  ip_hash                 TEXT,
  user_agent              TEXT,
  referer_header          TEXT,
  converted_subscriber_id INTEGER REFERENCES subscribers(id) ON DELETE SET NULL
);

-- Indices
CREATE INDEX IF NOT EXISTS idx_subscribers_email ON subscribers(email);
CREATE INDEX IF NOT EXISTS idx_subscribers_status ON subscribers(status);
CREATE INDEX IF NOT EXISTS idx_subscriber_preferences_sub ON subscriber_preferences(subscriber_id);
CREATE INDEX IF NOT EXISTS idx_reading_events_sub_time ON reading_events(subscriber_id, occurred_at);
CREATE INDEX IF NOT EXISTS idx_reading_events_topic ON reading_events(topic_key);
CREATE INDEX IF NOT EXISTS idx_digest_reviews_sub ON digest_optin_reviews(subscriber_id);
CREATE INDEX IF NOT EXISTS idx_sessions_sub ON sessions(subscriber_id);
CREATE INDEX IF NOT EXISTS idx_send_jobs_issue ON send_jobs(edition_issue);
CREATE INDEX IF NOT EXISTS idx_send_log_job ON send_log(job_id);
CREATE INDEX IF NOT EXISTS idx_send_log_sub ON send_log(subscriber_id);
CREATE INDEX IF NOT EXISTS idx_engagement_sub_time ON engagement_events(subscriber_id, occurred_at);
CREATE INDEX IF NOT EXISTS idx_engagement_topic ON engagement_events(topic_key, metric);
CREATE INDEX IF NOT EXISTS idx_referral_links_referrer ON referral_links(referrer_subscriber_id);
CREATE INDEX IF NOT EXISTS idx_referral_clicks_link ON referral_clicks(referral_link_id);

-- §2 (PLAN_SYNC_VE_PROFIL.md) — subscribers profil kolonları db.py:_ensure_column ile eklenir:
--   first_name TEXT, last_name TEXT, phone TEXT, address TEXT
-- (SQLite ALTER TABLE NOT NULL desteklemediği için bu tabloya DDL olarak yazılmaz)
--
-- D1 — subscribers.role / sessions.role / subscribers.role_promo_seen_at da
-- db.py:_ensure_column ile eklenir (aynı gerekçeyle).

-- D2 — Rol değişikliği denetim kaydı
CREATE TABLE IF NOT EXISTS role_changes (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id  INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  old_role       TEXT NOT NULL,
  new_role       TEXT NOT NULL,
  changed_by     INTEGER REFERENCES subscribers(id) ON DELETE SET NULL,
  reason         TEXT,
  source         TEXT NOT NULL DEFAULT 'admin_ui',
  created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_role_changes_sub ON role_changes(subscriber_id, created_at);

-- D4 — "Sonra oku" listesi
CREATE TABLE IF NOT EXISTS saved_articles (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  article_slug  TEXT NOT NULL,
  edition_issue INTEGER,
  headline      TEXT,
  bolge         TEXT,
  created_at    TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (subscriber_id, article_slug)
);
CREATE INDEX IF NOT EXISTS idx_saved_articles_sub ON saved_articles(subscriber_id, created_at);

-- D6 — Tepki butonları (mevcut reading_events/engagement_events CHECK'lerine DOKUNMAZ —
-- SQLite'ta CHECK constraint sonradan ALTER edilemiyor, o yüzden tamamen ayrı tablo).
CREATE TABLE IF NOT EXISTS article_reactions (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  article_slug  TEXT NOT NULL,
  edition_issue INTEGER,
  reaction      TEXT NOT NULL,
  subscriber_id INTEGER REFERENCES subscribers(id) ON DELETE SET NULL,
  ip_hash       TEXT,
  occurred_at   TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (article_slug, reaction, ip_hash)
);
CREATE INDEX IF NOT EXISTS idx_reactions_slug ON article_reactions(article_slug);

-- D6 — Editöryel yayından kaldırma/düzeltme (build.py'nin ana akışını bozmadan,
-- "yayın sonrası gizle" tasarımı — bkz. proje hafızası)
CREATE TABLE IF NOT EXISTS editorial_overrides (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  article_slug  TEXT NOT NULL UNIQUE,
  action        TEXT NOT NULL DEFAULT 'hide',
  note          TEXT,
  created_by    INTEGER REFERENCES subscribers(id) ON DELETE SET NULL,
  created_at    TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- D6 — Konu bazlı uyarı gönderim kaydı (spam koruması — abone başına aynı konuda
-- 20 saatte bir e-posta)
CREATE TABLE IF NOT EXISTS topic_alert_log (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  topic_key     TEXT NOT NULL,
  edition_issue INTEGER,
  sent_at       TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_topic_alert_sub_time ON topic_alert_log(subscriber_id, sent_at);

-- PWA Web Push Subscriptions (Bölge & Konu Özelleştirilebilir Bildirimler)
CREATE TABLE IF NOT EXISTS push_subscriptions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  endpoint TEXT NOT NULL UNIQUE,
  p256dh TEXT NOT NULL,
  auth TEXT NOT NULL,
  bolgeler TEXT NOT NULL DEFAULT '[]',
  konular TEXT NOT NULL DEFAULT '[]',
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
