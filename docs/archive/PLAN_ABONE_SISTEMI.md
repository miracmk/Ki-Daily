# Ki Daily — Abone / Kişiselleştirme Sistemi Uygulama Planı

> Durum: ONAYLANMIŞ PLAN (auto mode). Kod yazımı Haiku ajanı tarafından **dalga dalga** yapılacak.
> Kaynak: Fable analiz raporu + repo teyidi (2026-09-04).
> Hedef repo kökü: `/opt/ki-ecosystem/apps/Ki_Daily/`

---

## 0. Kök Neden ve Hedef

**Kök neden:** n8n'deki `Ki Daily - Send Edition` workflow'unu (id `OH2oToeMTovPlwM6`) hiçbir şey tetiklemiyor. `build.py` / `notion_sync.py` yeni sayı ürettiğinde hiçbir bildirim göndermiyor. Abone verisi de repo dışında (n8n Data Table `5bn9jNMOUCX0tU9A` + Google Sheets "Newsletter Subs"); repodaki `n8n/` klasörü boş.

**Hedef (owner talebi):**
1. Yeni sayı yayınlanınca abonelere gerçek digest e-postası **otomatik** gitsin.
2. Abone/müşteri verisi **Ki Daily'nin kendi içinde** tutulsun.
3. Abone iletişim tercihi belirleyebilsin (istediği bölge/konu, istemediği bölge/konu).
4. Kullanım alışkanlığı (hangi bölgenin haberini daha çok okuyor) kayıt altına alınsın.
5. Ayda bir "tercihlerini şöyle iyileştirelim mi?" önerisi sunulsun, **kabul ederse** uygulansın.
6. Kendi hesabıyla giriş yapan kullanıcı sitede **sadece istediği haberleri** görebilsin.

---

## 1. Karar Verilen Açık Sorular

Fable'ın bıraktığı açık sorular owner'a tekrar sorulmadan aşağıdaki gibi karara bağlanmıştır.

### K1 — Login: parola değil, **magic-link**
**Karar:** Parola yok. `password_hash` kolonu şemaya **hiç eklenmiyor**. Giriş, e-postaya gönderilen tek kullanımlık imzalı link ile yapılır (15 dk geçerli), link tıklanınca 180 gün ömürlü `HttpOnly; Secure; SameSite=Lax` session cookie yazılır.

**Gerekçe:**
- Kullanıcı kitlesi küçük ve zaten e-posta doğrulamalı (double opt-in) — e-posta erişimi kimlik kanıtı olarak yeterli.
- Parola = hash politikası, sıfırlama akışı, sızıntı riski, KVKK'da ek "özel önlem" yükü. Hiçbiri bu ölçekte değmiyor.
- Aynı imzalı-token altyapısı (HMAC) hem double opt-in, hem unsubscribe, hem tıklama takibi, hem aylık öneri onayı için de kullanılacak — **tek mekanizma, dört yerde**. Kod tekrarını ve Haiku'nun hata yüzeyini düşürür.

### K2 — Aylık iyileştirme önerisi: **e-posta ile gider, onay web'de verilir**
**Karar:** Ayın 1'inde cron; son 30 günde en az 3 okuma olayı olan abonelere "Tercih İyileştirme Önerisi" e-postası gider. E-postadaki tek buton kullanıcıyı `/app-api/oneri/<token>` sayfasına götürür; kullanıcı orada **öneriyi görür, tek tek işaretleyebilir, Kabul Et / Şimdilik Kalsın** der.

**Gerekçe:**
- Sadece web'de göstermek = kimse görmez (kullanıcıların çoğu siteye login olmuyor, e-posta okuyor).
- Sadece e-postadaki tek tıkla otomatik uygulamak = KVKK açısından zayıf ("açık rıza" için bilgilendirilmiş ve ayırt edilebilir olmalı) ve yanlış tıklamada tercihi bozar.
- E-posta bildirir + web onaylar → hem görülür hem rıza logu düzgün tutulur (`digest_optin_reviews.status` + IP/UA + zaman).

### K3 — Konu ekseni: **şimdilik yalnızca `bolge`**, ama şema ileriye dönük hazır
**Karar:** Faz 1'de tek taksonomi `build.py:BOLGE_ORDER` (Türkiye, E-Ticaret, Amerika, İngiltere, Avrupa Birliği, Çin, Rusya, Tayland, BAE/MENA). Ayrı bir kategori (ekonomi/hukuk/teknoloji) taksonomisi **oluşturulmayacak**. Ancak tercih ve olay tablolarındaki kolon adı `topic_type` + `topic_key` olacak; `topic_type` şimdilik hep `'bolge'`. İleride Notion'a "Kategori" property'si eklenirse **migrasyon gerekmeden** `topic_type='kategori'` satırları yazılabilir.

**Gerekçe:**
- Notion DB'de bugün kategori alanı yok; sınıflandırmayı LLM/keyword ile uydurmak doğruluğu düşük, doğrulaması pahalı ve owner'ın acil sorununu (haber gitmiyor) çözmüyor.
- `E-Ticaret` zaten bölge değil konu — mevcut taksonomi pratikte hibrit ve owner'ın işine yetiyor.
- Kolon adını genelleştirmek sıfır maliyet, sonradan tablo migrasyonundan kurtarır.

### K4 — n8n: **aşamalı kapatma**, Dalga 7'de tamamen devre dışı
**Karar:**
- Dalga 2'de site formu yeni API'ye geçer → n8n Subscribe workflow'u trafiksiz kalır ama **açık bırakılır** (eski sekmesi açık kullanıcı/bot kaynaklı kayıp olmasın).
- Dalga 7'de mevcut aboneler migre edilir, ardından Subscribe / Unsubscribe / Send Edition workflow'ları `unpublish_workflow` ile **devre dışı** bırakılır (silinmez, 30 gün geri dönüş için durur).
- `MCP Server` (id `iW9gGxo3EHC8Ay5e`) **salt-okunur, hiç dokunulmaz**.

**Gerekçe:** Big-bang kesme, migrasyon sırasında gelen kaydı düşürür. Aşamalı geçişte iki yol da kısa süre açık kalır, yeni sistem doğrulandıktan sonra eskisi kapanır.

### K5 (ek karar) — Veritabanı: **SQLite**, Postgres değil
Abone sayısı 4 haneli olana kadar SQLite fazlasıyla yeterli; WAL modunda tek yazıcı + çok okuyucu bu iş yükü için sorunsuz. Ekosistemdeki `ki_postgres`'e bağlanmak Ki Daily'yi başka bir servisin yaşam döngüsüne bağımlı kılar (owner'ın istediği "kendi içinde tutsun"a aykırı). Dosya: `api/data/kidaily.db`, host'ta bind-mount → yedeklemesi `cp` kadar basit.

### K6 (ek karar) — Ekstra bağımlılık minimumu
ORM (SQLAlchemy) **yok**, migration aracı (alembic) **yok**, arka plan kuyruğu (celery/redis) **yok**. Şema düz SQL dosyasından uygulanır, gönderim FastAPI `BackgroundTasks` + tek thread'lik gönderim döngüsü ile yapılır. Gerekçe: kodu yazacak ajan junior seviye; her ek soyutlama hata yüzeyi.

---

## 2. Mimari

```
                    Internet
                       │
                 npm-app-1 (Nginx Proxy Manager)
                 daily.kibusiness.co → kidaily-website:80
                       │
              ┌────────┴─────────┐  (docker network: kidaily-net)
              │ kidaily-website  │
              │  nginx:alpine    │
              │  /            → dist/ (statik)
              │  /api/*.json  → dist/api (MEVCUT, DOKUNULMAZ)
              │  /app-api/    → proxy_pass http://api:8000/
              └────────┬─────────┘
                       │
              ┌────────┴─────────┐
              │   kidaily-api    │  python:3.12-slim + FastAPI + uvicorn
              │   SQLite (WAL)   │  api/data/kidaily.db
              │   smtplib → Stalwart SMTP (465/SSL)
              └──────────────────┘
                       ▲
                       │ POST /app-api/internal/edition-published
                       │ (X-Internal-Token)
              generator/build.py  (cron: 0,10,20 8 ve 22 * * *)
```

**Doğrulanmış gerçekler (repo/host teyidi):**
- `docker network inspect kidaily-net` → üyeler: `npm-app-1`, `kidaily-website`. Yani **NPM üzerinde hiçbir değişiklik gerekmez**; `/app-api/` yönlendirmesi `nginx.conf` içinde çözülür.
- `kidaily-website` NPM'e `kidaily-website:80` olarak bağlı; yeni `api` servisi host'a port **publish etmez** (yalnız iç ağ).
- `SITE_BASE = "https://daily.kibusiness.co"` (`generator/build.py:37`).
- `/opt/credentials/kidaily-mail.env` mevcut (mod 600), anahtarlar: `KIDAILY_MAIL_ADDRESS`, `KIDAILY_MAIL_PASSWORD`, `KIDAILY_MAIL_SMTP`, `KIDAILY_MAIL_IMAP`.
- SMTP sunucusu ekosistemdeki `stalwart` container'ı (25/465/587 host'ta açık).

### Neden ayrı `api` servisi
Statik site container'ı `dist/`i **read-only** mount ediyor; içine dinamik bir şey koymak mimariyi bozar. Ayrı container: siteyi bozmadan geliştirilir, `docker compose restart api` ile siteyi kesintiye uğratmadan deploy edilir.

### Prefix seçimi
Mevcut statik JSON API `dist/api/*.json` yolunda. Çakışmayı önlemek için dinamik backend **`/app-api/`** prefix'i alır. Bu iki yol asla karışmaz.

### Credential kullanımı
`docker-compose.yml`'de:
```yaml
    env_file:
      - /opt/credentials/kidaily-mail.env
      - /opt/credentials/kidaily-api.env
```
`kidaily-api.env` **Dalga 1'de oluşturulur** (mod 600, root:root), içeriği:
```
KIDAILY_SECRET_KEY=<openssl rand -hex 32 çıktısı>
KIDAILY_INTERNAL_TOKEN=<openssl rand -hex 24 çıktısı>
KIDAILY_SITE_BASE=https://daily.kibusiness.co
KIDAILY_MAIL_FROM_NAME=Ki Business Daily
KIDAILY_SEND_RATE_PER_MIN=30
```
Bu dosya **repoya girmez**; `.gitignore`'a `api/data/` ve `*.env` eklenir.

---

## 3. Veri Şeması

Dosya: `/opt/ki-ecosystem/apps/Ki_Daily/api/schema.sql`
Uygulama açılışta bu dosyayı `executescript` ile çalıştırır (hepsi `IF NOT EXISTS`), böylece migration aracına gerek kalmaz. Şema sürümü `schema_meta` tablosunda tutulur.

```sql
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS schema_meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

-- 1) Aboneler
CREATE TABLE IF NOT EXISTS subscribers (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  email             TEXT NOT NULL UNIQUE COLLATE NOCASE,
  status            TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','active','unsubscribed','bounced')),
  digest_frequency  TEXT NOT NULL DEFAULT 'every_edition'
                    CHECK (digest_frequency IN ('every_edition','daily','weekly','off')),
  personalize       INTEGER NOT NULL DEFAULT 0,   -- 1 ise digest tercihe göre filtrelenir
  locale            TEXT NOT NULL DEFAULT 'tr',
  created_at        TEXT NOT NULL DEFAULT (datetime('now')),
  confirmed_at      TEXT,
  unsubscribed_at   TEXT,
  last_email_at     TEXT,
  -- KVKK rıza kaydı (double opt-in kanıtı)
  consent_ip_hash   TEXT,
  consent_user_agent TEXT,
  consent_text_version TEXT
);
CREATE INDEX IF NOT EXISTS idx_subscribers_status ON subscribers(status);

-- 2) Tercihler (bölge/konu bazlı)
CREATE TABLE IF NOT EXISTS subscriber_preferences (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id  INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  topic_type     TEXT NOT NULL DEFAULT 'bolge' CHECK (topic_type IN ('bolge','kategori')),
  topic_key      TEXT NOT NULL,                 -- ör. 'Türkiye', 'E-Ticaret'
  interest_level TEXT NOT NULL CHECK (interest_level IN ('want','dont_want','neutral')),
  source         TEXT NOT NULL DEFAULT 'explicit' CHECK (source IN ('explicit','inferred')),
  updated_at     TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(subscriber_id, topic_type, topic_key)
);

-- 3) Okuma/tıklama olayları
CREATE TABLE IF NOT EXISTS reading_events (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id  INTEGER REFERENCES subscribers(id) ON DELETE SET NULL,
  edition_issue  INTEGER,
  article_slug   TEXT,
  topic_type     TEXT NOT NULL DEFAULT 'bolge',
  topic_key      TEXT,
  event_type     TEXT NOT NULL CHECK (event_type IN ('email_open','email_click','web_view')),
  channel        TEXT NOT NULL DEFAULT 'email' CHECK (channel IN ('email','web')),
  occurred_at    TEXT NOT NULL DEFAULT (datetime('now')),
  ip_hash        TEXT,
  user_agent     TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_sub_time ON reading_events(subscriber_id, occurred_at);
CREATE INDEX IF NOT EXISTS idx_events_topic ON reading_events(topic_key);

-- 4) Aylık tercih iyileştirme önerileri (rıza logu)
CREATE TABLE IF NOT EXISTS digest_optin_reviews (
  id                    INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id         INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  period_start          TEXT NOT NULL,
  period_end            TEXT NOT NULL,
  proposed_preferences  TEXT NOT NULL,   -- JSON: [{"topic_type","topic_key","interest_level","reason"}]
  status                TEXT NOT NULL DEFAULT 'proposed'
                        CHECK (status IN ('proposed','accepted','partially_accepted','rejected','expired')),
  accepted_preferences  TEXT,            -- JSON: kullanıcının gerçekten onayladıkları
  created_at            TEXT NOT NULL DEFAULT (datetime('now')),
  responded_at          TEXT,
  response_ip_hash      TEXT,
  response_user_agent   TEXT
);
CREATE INDEX IF NOT EXISTS idx_reviews_sub ON digest_optin_reviews(subscriber_id, created_at);

-- 5) Oturumlar (magic-link sonrası)
CREATE TABLE IF NOT EXISTS sessions (
  id             TEXT PRIMARY KEY,             -- 32 byte urlsafe random
  subscriber_id  INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  created_at     TEXT NOT NULL DEFAULT (datetime('now')),
  expires_at     TEXT NOT NULL,
  last_seen_at   TEXT,
  ip_hash        TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_sub ON sessions(subscriber_id);

-- 6) Tek kullanımlık token kayıtları (replay engelleme)
CREATE TABLE IF NOT EXISTS used_tokens (
  token_hash  TEXT PRIMARY KEY,   -- sha256(token)
  purpose     TEXT NOT NULL,      -- 'confirm' | 'login' | 'unsubscribe' | 'review'
  used_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 7) Gönderim kuyruğu / gönderim logu
CREATE TABLE IF NOT EXISTS send_jobs (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  edition_issue INTEGER NOT NULL,
  status        TEXT NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued','running','done','failed')),
  total         INTEGER NOT NULL DEFAULT 0,
  sent          INTEGER NOT NULL DEFAULT 0,
  failed        INTEGER NOT NULL DEFAULT 0,
  created_at    TEXT NOT NULL DEFAULT (datetime('now')),
  finished_at   TEXT,
  error         TEXT,
  UNIQUE(edition_issue)            -- aynı sayı iki kez gönderilmesin (idempotency)
);

CREATE TABLE IF NOT EXISTS send_log (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id        INTEGER NOT NULL REFERENCES send_jobs(id) ON DELETE CASCADE,
  subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  status        TEXT NOT NULL CHECK (status IN ('sent','failed','skipped')),
  detail        TEXT,
  occurred_at   TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(job_id, subscriber_id)    -- yeniden çalıştırmada aynı kişiye ikinci mail gitmesin
);
```

### Token tasarımı (tek mekanizma, dört kullanım)
HMAC-SHA256, `KIDAILY_SECRET_KEY` ile. Format:
```
<base64url(payload_json)>.<base64url(hmac)>
payload_json = {"p":"confirm|login|unsubscribe|review|track","s":<subscriber_id>,"e":<unix_exp>,"n":"<8 hex nonce>"}
```
- E-posta adresi **hiçbir zaman** URL'de düz taşınmaz — yalnız `subscriber_id`.
- `confirm`/`login`/`review` tek kullanımlık → kullanıldığında `used_tokens`'a `sha256(token)` yazılır.
- `unsubscribe` çok kullanımlık ama süresizdir (`e` yok) — abone eski maildeki linkten de çıkabilmeli.
- `track` süresizdir, salt okuma sinyali taşır.

---

## 4. API Yüzeyi (tam liste)

Hepsi `/app-api/` prefix'i altında (nginx dışarıdan), container içinde kök yolda.

| Metot | Yol | Dalga | Açıklama |
|---|---|---|---|
| GET | `/health` | 1 | `{"status":"ok","db":"ok","version":"..."}` |
| POST | `/subscribe` | 2 | `{email}` → pending kayıt + onay maili. Her zaman 200 (e-posta enumeration'a karşı) |
| GET | `/confirm/{token}` | 2 | Double opt-in onayı → status=active, HTML teşekkür sayfası |
| GET | `/unsubscribe/{token}` | 2 | **Onay sayfası gösterir** (silmez) |
| POST | `/unsubscribe/{token}` | 2 | Gerçek çıkış → status=unsubscribed |
| POST | `/internal/edition-published` | 3 | `X-Internal-Token` zorunlu. `{issue,date,date_display,url}` → send_job kuyruğa |
| GET | `/internal/send-status/{issue}` | 3 | Gönderim ilerlemesi |
| GET | `/t` | 4 | `?tk=<token>&issue=&slug=&topic=` → olay yaz + 302 redirect |
| GET | `/px.gif` | 4 | `?tk=` → 1x1 gif, `email_open` olayı |
| POST | `/auth/login` | 5 | `{email}` → magic-link maili (her zaman 200) |
| GET | `/auth/callback/{token}` | 5 | Session cookie yaz + `/hesap`'a redirect |
| POST | `/auth/logout` | 5 | Session sil |
| GET | `/me` | 5 | Session'lı abone + tercihleri (JSON) |
| PUT | `/me/preferences` | 5 | Tercihleri güncelle (`source='explicit'`) |
| GET | `/me/feed` | 5 | Tercihe göre filtrelenmiş haber listesi (JSON) |
| GET | `/hesap` | 5 | Sunucu tarafı render tercih paneli (HTML) |
| GET | `/oneri/{token}` | 6 | Aylık öneri sayfası (HTML) |
| POST | `/oneri/{token}` | 6 | Kabul/red/kısmi kabul |
| POST | `/internal/run-monthly-review` | 6 | Cron tetikleyici (`X-Internal-Token`) |
| POST | `/internal/import-subscribers` | 7 | Migrasyon (`X-Internal-Token`), JSON liste |
| GET | `/me/export` | 7 | KVKK veri taşınabilirliği — kendi verisini JSON indir |
| DELETE | `/me` | 7 | KVKK silme hakkı — hesabı ve olaylarını sil |

---

## 5. Dosya Yerleşimi (çakışmasız)

```
/opt/ki-ecosystem/apps/Ki_Daily/
├── docker-compose.yml            [DEĞİŞTİRİLİR — Dalga 1]
├── nginx.conf                    [DEĞİŞTİRİLİR — Dalga 1]
├── .gitignore                    [DEĞİŞTİRİLİR — Dalga 1]
├── README.md                     [DEĞİŞTİRİLİR — Dalga 7]
├── PLAN_ABONE_SISTEMI.md         [bu dosya]
├── api/                          [YENİ KLASÖR — tüm backend burada]
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── schema.sql
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py               # FastAPI app + router include + startup migrate
│   │   ├── config.py             # env okuma
│   │   ├── db.py                 # sqlite3 connection helper + init_db()
│   │   ├── tokens.py             # HMAC token üret/doğrula + used_tokens
│   │   ├── mailer.py             # smtplib SSL gönderim + rate limit
│   │   ├── privacy.py            # ip_hash, ua kısaltma
│   │   └── routers/
│   │       ├── __init__.py
│   │       ├── health.py         # Dalga 1
│   │       ├── subs.py           # Dalga 2
│   │       ├── send.py           # Dalga 3
│   │       ├── track.py          # Dalga 4
│   │       ├── auth.py           # Dalga 5
│   │       ├── me.py             # Dalga 5
│   │       ├── review.py         # Dalga 6
│   │       └── admin.py          # Dalga 7
│   ├── templates/                # Jinja2 — e-posta + basit HTML sayfalar
│   │   ├── email_confirm.html
│   │   ├── email_digest.html
│   │   ├── email_login.html
│   │   ├── email_review.html
│   │   ├── page_layout.html
│   │   ├── page_message.html
│   │   ├── page_unsubscribe.html
│   │   ├── page_account.html
│   │   └── page_review.html
│   ├── data/                     # .gitignore — SQLite dosyası (bind mount)
│   │   └── .gitkeep
│   └── scripts/
│       ├── export_n8n_subscribers.py   # Dalga 7
│       └── run_monthly_review.sh       # Dalga 6 cron wrapper
├── generator/
│   ├── build.py                  [DEĞİŞTİRİLİR — Dalga 3, 4]
│   ├── notion_sync.py            [DEĞİŞTİRİLİR — Dalga 3]
│   ├── notify.py                 [YENİ — Dalga 3, ortak bildirim fonksiyonu]
│   └── templates/base.html       [DEĞİŞTİRİLİR — Dalga 2, 4, 5]
└── dist/                         [build çıktısı — elle dokunulmaz]
```

**Dokunulmayacaklar:** `generator_backup_20260902/` (yedek), `dist/api/*.json` (statik API), `n8n/` (boş, Dalga 7'de doldurulur), `.tokensave/`.

### `api/requirements.txt` (nihai)
```
fastapi==0.115.6
uvicorn[standard]==0.34.0
jinja2==3.1.5
python-multipart==0.0.20
email-validator==2.2.0
```
`sqlite3`, `smtplib`, `hmac`, `hashlib`, `secrets`, `json` → stdlib. Başka hiçbir paket eklenmeyecek.

### `api/Dockerfile`
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY schema.sql .
COPY app ./app
COPY templates ./templates
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

## 6. Dalga 1 — Backend İskeleti (siteyi bozmadan)

### Kapsam
Çalışan, sağlıklı, boş bir FastAPI servisi + SQLite şeması + nginx proxy. **Hiçbir iş mantığı yok.**

### Oluşturulacak dosyalar
- `/opt/ki-ecosystem/apps/Ki_Daily/api/Dockerfile`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/requirements.txt`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/schema.sql` (§3'teki SQL'in tamamı, tüm tablolar birden)
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/__init__.py`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/config.py`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/db.py`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/main.py`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/__init__.py`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/health.py`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/data/.gitkeep`
- `/opt/credentials/kidaily-api.env` (mod 600)

### Değiştirilecek dosyalar
`docker-compose.yml` — yeni servis (mevcut `website` bloğu **aynen kalır**):
```yaml
  api:
    build: ./api
    image: kidaily-api
    container_name: kidaily-api
    restart: unless-stopped
    networks:
      - kidaily-net
    env_file:
      - /opt/credentials/kidaily-mail.env
      - /opt/credentials/kidaily-api.env
    volumes:
      - ./api/data:/app/data
    environment:
      - KIDAILY_DB_PATH=/app/data/kidaily.db
```

`nginx.conf` — mevcut `location /` ve `/arsiv` **aynen kalır**, üstüne eklenir:
```nginx
  location /app-api/ {
    proxy_pass http://api:8000/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
  }
```

`.gitignore` — ekle: `api/data/`, `*.env`, `api/**/__pycache__/`

### Kabul kriterleri (GERÇEK ÇALIŞTIRMA)
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
docker compose up -d --build
docker ps --filter name=kidaily-api --format '{{.Status}}'      # "Up ..." göstermeli
docker exec kidaily-website wget -qO- http://api:8000/health    # {"status":"ok","db":"ok",...}
curl -s https://daily.kibusiness.co/app-api/health              # aynı JSON
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/          # 200 (site BOZULMADI)
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/api/latest.json  # 200 (statik API BOZULMADI)
ls -l api/data/kidaily.db                                       # dosya oluşmuş
docker exec kidaily-api python -c "import sqlite3;print(sorted(r[0] for r in sqlite3.connect('/app/data/kidaily.db').execute(\"select name from sqlite_master where type='table'\")))"
# ['digest_optin_reviews','reading_events','schema_meta','send_jobs','send_log','sessions','subscriber_preferences','subscribers','used_tokens'] içermeli
docker logs kidaily-api 2>&1 | tail -20                         # traceback OLMAMALI
```

### Haiku görev tanımı (kopyala-yapıştır)
> `/opt/ki-ecosystem/apps/Ki_Daily/PLAN_ABONE_SISTEMI.md` dosyasının **Dalga 1** bölümünü uygula. Sadece o bölümdeki dosyaları oluştur/değiştir; başka hiçbir dosyaya dokunma. `api/schema.sql` içeriğini planın §3 bölümünden birebir al (tüm tablolar tek seferde oluşturulacak, sonraki dalgalarda şema değişmeyecek). `app/db.py` bir `get_conn()` (row_factory=sqlite3.Row, `PRAGMA foreign_keys=ON`) ve bir `init_db()` (schema.sql'i `executescript` ile çalıştırır) sağlasın; `init_db()` FastAPI lifespan startup'ında çağrılsın. `app/config.py` ortam değişkenlerini okusun ve `KIDAILY_SECRET_KEY` yoksa açılışta hata versin. `/health` endpoint'i DB'ye `SELECT 1` atıp `{"status":"ok","db":"ok","version":"1"}` döndürsün. `/opt/credentials/kidaily-api.env` dosyasını `openssl rand -hex 32` / `-hex 24` ile üretilmiş değerlerle oluştur ve `chmod 600` yap. Bitirince planın "Kabul kriterleri" bölümündeki **tüm komutları gerçekten çalıştır** ve çıktılarını raporla — sadece syntax kontrolü yeterli DEĞİL.

---

## 7. Dalga 2 — Abonelik: double opt-in + token'lı çıkış

### Kapsam
Kendi abone kaydımız çalışır hale gelir; site formu n8n yerine bize gelir.

### Oluşturulacak
- `api/app/tokens.py` — `make_token(purpose, subscriber_id, ttl_seconds=None)`, `verify_token(token, purpose)` (imza + süre + `used_tokens` replay kontrolü), `burn_token(token, purpose)`
- `api/app/privacy.py` — `ip_hash(ip)` = `sha256(SECRET_KEY + ip)[:32]`, `short_ua(ua)` = ilk 200 karakter
- `api/app/mailer.py` — `send_mail(to, subject, html)` : `smtplib.SMTP_SSL(KIDAILY_MAIL_SMTP, 465)`, login `KIDAILY_MAIL_ADDRESS`/`KIDAILY_MAIL_PASSWORD`, `From: "Ki Business Daily" <KIDAILY_MAIL_ADDRESS>`, `List-Unsubscribe` ve `List-Unsubscribe-Post` başlıkları
- `api/app/routers/subs.py`
- `api/templates/email_confirm.html`, `page_layout.html`, `page_message.html`, `page_unsubscribe.html`

### Değiştirilecek
- `api/app/main.py` — `subs` router include
- `generator/templates/base.html` — abone formu (satır ~303-325 civarındaki fetch bloğu): URL `https://n8n.kibusiness.co/webhook/ki-daily-subscribe` yerine `/app-api/subscribe`; başarı mesajı **"Teşekkürler! Abone oldun."** yerine **"E-postana onay linki gönderdik, tıklamayı unutma."**; formun altına KVKK aydınlatma satırı (§11) ve zorunlu onay checkbox'ı eklenir.

### Akış (double opt-in)
1. `POST /app-api/subscribe {email}` → e-posta normalize (lowercase, trim), doğrula.
2. Kayıt yoksa `status='pending'` ile oluştur; varsa ve `active` ise **yeni mail atma**, yine de 200 dön (enumeration engelleme). `unsubscribed` ise `pending`'e çevirip yeni onay maili at.
3. `consent_ip_hash`, `consent_user_agent`, `consent_text_version='v1'` yaz.
4. `confirm` token'ı (TTL 7 gün) ile onay maili gönder.
5. `GET /app-api/confirm/{token}` → token doğrula+yak, `status='active'`, `confirmed_at=now`, teşekkür sayfası.
6. Unsubscribe: `GET` **sadece onay sayfası** gösterir; gerçek çıkış `POST` ile (bot/prefetch koruması). `List-Unsubscribe-Post: List-Unsubscribe=One-Click` desteği için `POST /app-api/unsubscribe/{token}` aynı endpoint'i kullanır.

### Kabul kriterleri
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily && docker compose up -d --build api

# 1) Kayıt
curl -s -X POST https://daily.kibusiness.co/app-api/subscribe \
  -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'
# {"ok":true,"message":"..."} ve 200

# 2) DB'de pending kayıt var mı
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print(list(c.execute('select id,email,status,consent_text_version from subscribers')))"
# [(1, 'kibusiness.global@gmail.com', 'pending', 'v1')]

# 3) Mail gerçekten gitti mi
docker logs kidaily-api 2>&1 | grep -i "confirm mail sent"
# Ayrıca gerçek gelen kutusunu kontrol et; onay linkine tıkla.

# 4) Onay sonrası
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print(list(c.execute('select status,confirmed_at from subscribers')))"
# [('active', '2026-...')]

# 5) Token replay engellendi mi — aynı confirm linkine 2. kez git
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/confirm/<AYNI_TOKEN>"   # 400

# 6) Aynı e-postayla 2. kez subscribe → yeni mail GİTMEMELİ, yine 200
curl -s -X POST https://daily.kibusiness.co/app-api/subscribe -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'

# 7) GET unsubscribe SİLMEZ
curl -s "https://daily.kibusiness.co/app-api/unsubscribe/<UNSUB_TOKEN>" | grep -i "onayl"
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select status from subscribers')))"   # hâlâ active
curl -s -X POST "https://daily.kibusiness.co/app-api/unsubscribe/<UNSUB_TOKEN>" -o /dev/null -w '%{http_code}\n'   # 200
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select status from subscribers')))"   # unsubscribed

# 8) Site formu yeni API'ye gidiyor mu
cd /opt/ki-ecosystem/apps/Ki_Daily && python3 generator/build.py generator/incoming/2026-09-03-akşam.json --force
grep -c "n8n.kibusiness.co" dist/index.html    # 0 olmalı
grep -c "/app-api/subscribe" dist/index.html   # >=1 olmalı
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **Dalga 2** bölümünü uygula. Şema zaten Dalga 1'de oluştu — `schema.sql`'i DEĞİŞTİRME. `tokens.py` planın §3 "Token tasarımı" bölümündeki formata birebir uysun (HMAC-SHA256, base64url, purpose kontrolü, `used_tokens` ile replay engelleme). `mailer.py` `/opt/credentials/kidaily-mail.env`'den gelen `KIDAILY_MAIL_SMTP` host'una `SMTP_SSL` 465 ile bağlanacak; gönderim başarısız olursa exception yut, `logging.exception` ile logla ve `False` dön (istek 500 vermesin). `generator/templates/base.html` içindeki abone formu JS'inde SADECE fetch URL'sini, başarı mesajını değiştir ve KVKK onay checkbox'ı ekle — dosyanın geri kalanına (modal, ki-player script'leri) DOKUNMA. Bitirince kabul kriterlerindeki **8 adımın hepsini gerçekten çalıştır**, gerçek gelen kutusunda onay mailini gör ve linke tıkla, çıktıları raporla.

---

## 8. Dalga 3 — Gönderim motoru (asıl sorunun çözümü)

### Kapsam
Yeni sayı üretilince abonelere **gerçek digest** e-postası otomatik gitsin.

### Oluşturulacak
- `generator/notify.py` — `notify_edition_published(edition)`: `POST {SITE_BASE}/app-api/internal/edition-published`, header `X-Internal-Token`, timeout 10s, hata durumunda **build'i düşürmez**, sadece stderr'e loglar. Token `/opt/credentials/kidaily-api.env`'den okunur.
- `api/app/routers/send.py`
- `api/templates/email_digest.html` — gerçek digest: manşet, bölüm bölüm (BOLGE_LABELS sırasıyla) başlık + 1-2 cümle özet + "Devamını oku" linki, footer'da **çalışan** unsubscribe linki ve tercih paneli linki.

### Değiştirilecek
- `generator/build.py` — `main()` sonunda, `print("[tamam] ...")` satırından hemen sonra `notify.notify_edition_published(edition)` çağrısı. **Sadece `skipped=False` iken.**
- `generator/notion_sync.py` — aynı çağrı, kendi `main()` akışında yeni sayı üretildiğinde.

### Gönderim mantığı
1. `POST /internal/edition-published {issue,date,date_display,headline,url}` → `send_jobs` tablosuna `UNIQUE(edition_issue)` ile insert. **Zaten varsa 200 + `{"already_queued":true}`** (idempotent — cron aynı gün 3 kez çalışıyor: `0,10,20 8 * * *`).
2. Digest içeriği için backend `dist/api/{issue}.json`'ı **HTTP ile** `{SITE_BASE}/api/{issue}.json`'dan çeker (container'a `dist/` mount etmeye gerek yok, statik site zaten servis ediyor).
3. `BackgroundTasks` ile gönderim döngüsü: `status='active'` VE `digest_frequency != 'off'` aboneler; her mail sonrası `send_log`'a yaz; `KIDAILY_SEND_RATE_PER_MIN` (varsayılan 30) → mailler arası `60/30 = 2s` bekleme.
4. `send_log` `UNIQUE(job_id, subscriber_id)` sayesinde job yeniden çalıştırılsa bile kimseye ikinci mail gitmez.
5. Kişiselleştirme **bu dalgada yok** — herkese tam digest. (Dalga 5'te `personalize=1` olanlar filtrelenecek.)

### Kabul kriterleri
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily && docker compose up -d --build api

# 1) Doğrudan endpoint testi
TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -X POST https://daily.kibusiness.co/app-api/internal/edition-published \
  -H "X-Internal-Token: $TOKEN" -H 'Content-Type: application/json' \
  -d '{"issue":8,"date":"2026-09-03","date_display":"3 Eylül 2026","url":"https://daily.kibusiness.co/sayi/8.html"}'
# {"ok":true,"job_id":1,"queued":N}

# 2) Yetkisiz istek reddediliyor mu
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/internal/edition-published \
  -H 'Content-Type: application/json' -d '{"issue":8}'     # 401

# 3) İdempotency — aynı issue 2. kez
curl -s -X POST ... (aynı body)                             # {"already_queued":true}, YENİ MAİL GİTMEMELİ

# 4) Gerçekten mail gitti mi
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print(list(c.execute('select edition_issue,status,total,sent,failed from send_jobs')))
print(list(c.execute('select subscriber_id,status,detail from send_log')))"
# job status='done', sent>=1, failed=0
docker logs kidaily-api 2>&1 | grep -i "digest sent"

# 5) GELEN KUTUSU KONTROLÜ (zorunlu, gözle):
#    - Konu satırı doğru mu
#    - Manşet + bölüm başlıkları + haber özetleri VAR mı (sadece link değil)
#    - "Devamını oku" linkleri doğru makaleye gidiyor mu
#    - Unsubscribe linki ÇALIŞIYOR mu (n8n'deki bozuk link hatası tekrarlanmasın: href ile görünen metin AYNI olmalı)

# 6) Uçtan uca — build tetikleyince gidiyor mu
python3 generator/build.py generator/incoming/2026-09-03-sabah.json --force
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select edition_issue,status,sent from send_jobs')))"
# ilgili issue için yeni bir job satırı görünmeli

# 7) Backend kapalıyken build ÇÖKMEMELİ
docker compose stop api
python3 generator/build.py generator/incoming/2026-09-02.json --force ; echo "exit=$?"   # exit=0
docker compose start api
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **Dalga 3** bölümünü uygula. En kritik nokta: `generator/notify.py` **asla build'i çökertmemeli** — tüm ağ çağrısı `try/except Exception` içinde olsun, hata sadece stderr'e yazılsın. `build.py` ve `notion_sync.py`'de sadece `main()` sonuna tek satır çağrı ekle, başka hiçbir şeyi refactor etme (kod tekrarı temizliği bu dalganın kapsamında DEĞİL). `email_digest.html` sadece link değil, **gerçek digest** olsun: manşet + bölüm bölüm (Türkiye, E-Ticaret, Amerika, İngiltere, Avrupa Birliği, Çin, Rusya, Tayland, BAE/MENA sırasıyla) her haberin başlığı ve 1-2 cümle özeti + makale linki. Footer'daki unsubscribe linkinin `href`'i ile görünen metni tutarlı olsun ve `{SITE_BASE}/app-api/unsubscribe/<token>`'a gitsin. `send_jobs.UNIQUE(edition_issue)` ve `send_log.UNIQUE(job_id,subscriber_id)` kısıtlarına güvenerek idempotency sağla — cron günde 3 kez çalışıyor, ikinci mail KESİNLİKLE gitmemeli. Kabul kriterlerinin **7 adımını da gerçekten çalıştır**, 5. adımda gelen kutusunu gözle kontrol et.

---

## 9. Dalga 4 — Okuma/tıklama takibi

### Kapsam
"Hangi kullanıcı hangi bölgenin haberini okuyor" verisi toplanmaya başlar.

### Oluşturulacak
- `api/app/routers/track.py`

### Değiştirilecek
- `api/templates/email_digest.html` — makale linkleri `{SITE_BASE}/app-api/t?tk=<track_token>&issue=8&slug=<slug>&topic=<bolge>` üzerinden geçer; body sonuna 1x1 pixel `<img src=".../app-api/px.gif?tk=...&issue=8">`
- `generator/templates/base.html` — `a.clip-link` click handler'ına (satır ~289 civarı) modal açılmadan **önce** `navigator.sendBeacon('/app-api/t?...&web=1')` çağrısı eklenir. Modal davranışı **değişmez**.
- `generator/build.py` — makale linklerine `data-slug` ve `data-topic` (bölge) attribute'ları eklenmesi için `front.html`/`article.html` şablonlarında `clip-link` üretimi. (Bölge bilgisi zaten `edition["sections"][*]["key"]` içinde mevcut.)

### Tasarım kararları
- Token'da yalnız `subscriber_id` var, **e-posta yok**.
- `/t` her zaman 302 döner — takip hatası kullanıcıyı asla engellemez (`try/except` + yine de redirect).
- Web tarafında session cookie varsa `subscriber_id` ondan alınır; yoksa `subscriber_id=NULL` ile anonim `web_view` yazılır (istatistik için değerli, kişiye bağlanmaz).
- `email_open` **ikincil sinyal**: Gmail/Apple proxy'leri yüzünden gürültülü. Dalga 6'daki öneri algoritmasında `email_click` ağırlığı 3, `web_view` 2, `email_open` 0 (sadece raporlama için saklanır).

### Kabul kriterleri
```bash
docker compose up -d --build api

# 1) Redirect çalışıyor
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' \
  "https://daily.kibusiness.co/app-api/t?tk=<TOKEN>&issue=8&slug=sayi-8-tmo-dan-rekor-sezon-12-1-milyon-ton-alim&topic=T%C3%BCrkiye"
# 302 https://daily.kibusiness.co/articles/sayi-8-tmo-dan-rekor-sezon-12-1-milyon-ton-alim.html

# 2) Olay yazıldı mı
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(
 'select subscriber_id,event_type,topic_key,article_slug,channel from reading_events order by id desc limit 5')))"

# 3) BOZUK token da 302 dönmeli (kullanıcı engellenmemeli), olay YAZILMAMALI
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/t?tk=bozuk&issue=8&slug=x"   # 302

# 4) Pixel
curl -s -o /dev/null -w '%{http_code} %{content_type}\n' "https://daily.kibusiness.co/app-api/px.gif?tk=<TOKEN>&issue=8"
# 200 image/gif

# 5) E-posta linkleri takipten geçiyor mu — yeni test gönderimi yap ve gelen kutusundaki linke SAĞ TIK > adresi kopyala
#    /app-api/t?tk= içermeli

# 6) Site modal'ı BOZULMADI — tarayıcıda daily.kibusiness.co aç, bir habere tıkla, modal açılsın
curl -s https://daily.kibusiness.co/ | grep -c "sendBeacon"     # >=1
python3 generator/build.py generator/incoming/2026-09-03-akşam.json --force && \
  curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/    # 200

# 7) IP düz kaydedilmiyor doğrulaması
docker exec kidaily-api python -c "
import sqlite3;r=list(sqlite3.connect('/app/data/kidaily.db').execute('select ip_hash from reading_events limit 3'));print(r)"
# 64 hex karakterlik hash, '.' içeren bir IP OLMAMALI
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **Dalga 4** bölümünü uygula. `/t` endpoint'i **hiçbir koşulda 5xx dönmemeli** — token bozuksa, DB yazımı hata verirse bile `slug` parametresinden türetilen makale URL'sine 302 dön. Slug'ı doğrula (yalnız `[a-z0-9-]`, aksi halde site köküne yönlendir — açık yönlendirme açığı olmasın). IP'yi asla düz yazma, `privacy.ip_hash()` kullan. `base.html`'de `a.clip-link` handler'ına sadece `navigator.sendBeacon` satırı ekle, mevcut modal mantığını değiştirme. Kabul kriterlerinin 7 adımını da gerçekten çalıştır, 6. adımda tarayıcıda modal'ın hâlâ açıldığını doğrula.

---

## 10. Dalga 5 — Magic-link giriş + kişiselleştirilmiş görünüm

### Kapsam
Owner'ın "kendi hesabıyla giriş yaparsa sadece istediği haberleri görebilir" talebi.

### Oluşturulacak
- `api/app/routers/auth.py`, `api/app/routers/me.py`
- `api/templates/email_login.html`, `page_account.html`

### Değiştirilecek
- `generator/templates/base.html` — footer'a "Hesabım / Tercihlerim" linki (`/app-api/hesap`). Ayrıca sayfa yüklenince `fetch('/app-api/me', {credentials:'include'})`; oturum varsa ve `personalize=1` ise `dont_want` işaretli bölge bölümleri **CSS ile gizlenir** (progressive enhancement — JS kapalıysa/oturum yoksa site bugünkü haliyle çalışır).
- `api/app/routers/send.py` — `personalize=1` olan abonelere digest'te `dont_want` bölgeler çıkarılır; `want` bölgeler öne alınır. Hiç haber kalmazsa mail gönderilmez, `send_log.status='skipped'`.

### Tasarım kararları
- Magic-link TTL 15 dk, tek kullanımlık. Session cookie: `kid_sess`, `HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=15552000` (180 gün).
- `POST /auth/login` her zaman 200 döner (kayıtlı olmayan e-posta için mail gitmez ama cevap aynı) — enumeration engelleme.
- Statik siteyi dinamik hale getirmiyoruz: kişiselleştirme **istemci tarafında gizleme** ile yapılır. Sunucu tarafı render gerektiren tam kişisel akış `/app-api/me/feed` JSON'u üzerinden ileride ayrı sayfa olarak eklenebilir; bu dalganın kapsamında değil.
- `/hesap` sayfası: e-posta, 9 bölge için üç durumlu seçim (İstiyorum / Nötr / İstemiyorum), `personalize` anahtarı, `digest_frequency` seçimi, "Verilerimi indir" ve "Hesabımı sil" linkleri (Dalga 7'de aktifleşir).

### Kabul kriterleri
```bash
docker compose up -d --build api

curl -s -X POST https://daily.kibusiness.co/app-api/auth/login \
  -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'   # {"ok":true}
# Gelen kutusundan magic-linki al, tarayıcıda aç → /app-api/hesap açılmalı

# Cookie'li API testi
curl -s -c /tmp/c.txt "https://daily.kibusiness.co/app-api/auth/callback/<TOKEN>" -o /dev/null -w '%{http_code}\n'  # 302
curl -s -b /tmp/c.txt https://daily.kibusiness.co/app-api/me     # {"email":...,"preferences":[...]}
curl -s -b /tmp/c.txt -X PUT https://daily.kibusiness.co/app-api/me/preferences \
  -H 'Content-Type: application/json' \
  -d '{"personalize":true,"preferences":[{"topic_type":"bolge","topic_key":"Rusya","interest_level":"dont_want"},{"topic_type":"bolge","topic_key":"Türkiye","interest_level":"want"}]}'
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(
 'select topic_key,interest_level,source from subscriber_preferences')))"
# [('Rusya','dont_want','explicit'), ('Türkiye','want','explicit')]

# Magic-link replay engeli
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/auth/callback/<AYNI_TOKEN>"   # 400

# Oturumsuz erişim
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/me    # 401

# Kişiselleştirilmiş digest — test gönderimi yap, gelen kutusunda "Rusya" bölümü OLMAMALI
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select status,detail from send_log order by id desc limit 3')))"

# Site oturumsuz hâlâ çalışıyor mu
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/    # 200
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **Dalga 5** bölümünü uygula. Magic-link 15 dakika geçerli ve tek kullanımlık olsun (`tokens.py`'daki mevcut `used_tokens` mekanizmasını kullan, yeni mekanizma yazma). Session cookie adı `kid_sess`, bayrakları `HttpOnly; Secure; SameSite=Lax`. `/auth/login` kayıtlı olmayan e-posta için de 200 dönsün ama mail göndermesin. `base.html`'deki kişiselleştirme **progressive enhancement** olmalı: JS hata verirse veya oturum yoksa sayfa bugünkü haliyle görünsün — hiçbir bölüm kaybolmasın. `/hesap` sayfası tam sunucu tarafı HTML (SPA framework KULLANMA), 9 bölge planın §1-K3 bölümündeki listeden gelsin. Kabul kriterlerinin tamamını gerçekten çalıştır; magic-linki gerçek gelen kutusundan alıp tarayıcıda aç.

---

## 11. Dalga 6 — Aylık tercih iyileştirme önerisi

### Kapsam
Owner'ın "ayda bir kullanım geçmişi iyileştirmesi kabul ederse ona göre haberler göndeririz" talebi.

### Oluşturulacak
- `api/app/routers/review.py`
- `api/templates/email_review.html`, `page_review.html`
- `api/scripts/run_monthly_review.sh` — `curl -s -X POST http://localhost/app-api/internal/run-monthly-review -H "X-Internal-Token: $..."`

### Cron (host crontab'a eklenir)
```
0 9 1 * * /bin/bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/run_monthly_review.sh >> /opt/ki-ecosystem/apps/Ki_Daily/api/data/review.log 2>&1
```

### Öneri algoritması (basit, açıklanabilir — LLM kullanılmaz)
Son 30 gün, kişi başına:
- Ağırlıklı skor: `email_click` = 3, `web_view` = 2, `email_open` = 0.
- Toplam skor `< 5` ise o kişiye öneri **gönderilmez** (veri yetersiz, gürültü).
- Bölge payı `>= %30` ve en az 3 olay → `want` önerilir.
- Aynı bölge digest'te yer aldığı halde 30 günde **sıfır** olay → `dont_want` önerilir (ancak kullanıcı o bölgeyi daha önce `explicit` olarak `want` yaptıysa **önerilmez** — açık tercih çıkarımı ezer).
- En fazla 3 `want` + 2 `dont_want` önerilir (öneri kalabalığı olmasın).
- `explicit` kaynaklı mevcut tercihler asla otomatik değiştirilmez; sadece `inferred` yazılır ve yalnız **kullanıcı kabul ederse**.

### Akış
1. Cron → `POST /internal/run-monthly-review`.
2. Uygun her abone için `digest_optin_reviews` satırı (`status='proposed'`) + `review` token'lı e-posta.
3. Kullanıcı `/app-api/oneri/{token}` sayfasında önerileri tek tek onaylar → `POST` → onaylananlar `subscriber_preferences`'a `source='inferred'` ile yazılır, satır `accepted` / `partially_accepted` / `rejected` olur, `responded_at` + `response_ip_hash` + `response_user_agent` yazılır (rıza kanıtı).
4. 30 gün cevapsız kalan `proposed` satırlar bir sonraki çalıştırmada `expired` yapılır; hiçbir tercih değişmez.

### Kabul kriterleri
```bash
docker compose up -d --build api

# Test verisi üret
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
for i in range(10): c.execute(\"insert into reading_events(subscriber_id,edition_issue,article_slug,topic_key,event_type,channel) values(1,8,'x','Türkiye','email_click','email')\")
c.commit()"

TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -X POST https://daily.kibusiness.co/app-api/internal/run-monthly-review -H "X-Internal-Token: $TOKEN"
# {"ok":true,"reviewed":N,"emails_sent":N}

docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(
 'select id,status,proposed_preferences from digest_optin_reviews')))"
# status='proposed', proposed_preferences içinde 'Türkiye' + 'want'

# Gelen kutusunda öneri maili gör, linke tıkla, sayfada önerileri gör, KABUL ET
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print(list(c.execute('select status,responded_at,accepted_preferences from digest_optin_reviews')))
print(list(c.execute(\"select topic_key,interest_level,source from subscriber_preferences where source='inferred'\")))"
# accepted + ('Türkiye','want','inferred')

# Reddetme senaryosu: yeni bir review üret, sayfada "Şimdilik Kalsın" de
# → status='rejected', subscriber_preferences DEĞİŞMEMELİ

# Veri yetersiz kullanıcıya öneri gitmemeli
# → reading_events'i olmayan bir abone ekle, run-monthly-review çalıştır, ona mail GİTMEMELİ (send log/uygulama logu ile doğrula)

# Cron wrapper gerçekten çalışıyor mu
bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/run_monthly_review.sh; echo "exit=$?"   # exit=0
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **Dalga 6** bölümünü uygula. Öneri algoritmasını planda yazıldığı gibi **birebir** kodla — LLM çağrısı YOK, sadece SQL toplama + eşik kuralları. En kritik kural: kullanıcının `source='explicit'` olan tercihleri asla otomatik olarak ezilmemeli ve `dont_want` önerisi böyle bir tercihle çelişiyorsa hiç önerilmemeli. `POST /oneri/{token}` yalnız kullanıcının işaretlediği önerileri uygulasın (hepsini değil), ve `responded_at`/`response_ip_hash`/`response_user_agent`'ı rıza kanıtı olarak kaydetsin. Cron satırını host crontab'a ekle (`crontab -l` ile mevcut satırları KORUYARAK). Kabul kriterlerinin tamamını gerçekten çalıştır, hem kabul hem red senaryosunu gelen kutusundan test et.

---

## 12. Dalga 7 — Migrasyon, n8n kapatma, dokümantasyon

### Kapsam
Eski dünyanın kapatılması + KVKK haklarının tamamlanması.

### Oluşturulacak
- `api/scripts/export_n8n_subscribers.py` — n8n API'sinden Data Table `5bn9jNMOUCX0tU9A` satırlarını çeker, `api/data/n8n_export_<tarih>.json` yazar.
- `api/app/routers/admin.py` — `POST /internal/import-subscribers`, `GET /me/export`, `DELETE /me`
- `n8n/README.md` + `n8n/workflows/*.json` — arşivlenen workflow tanımları (repoda iz kalsın)

### Değiştirilecek
- `README.md` — yeni mimari, `/app-api/` endpoint listesi, `docker compose up -d --build`, credential dosyaları, yedekleme (`api/data/kidaily.db`), abone yönetimi
- `DEVELOPMENT.md` — yerel geliştirme akışı
- `/opt/backups/backup.sh` — `api/data/kidaily.db` için `sqlite3 .backup` satırı (bozuk kopya riskini önler; düz `cp` KULLANMA)

### Migrasyon ve rıza sorunu (önemli karar)
Eski aboneler **double opt-in'den geçmemiş** (n8n sadece e-posta topluyordu). Bunlar için karar:
- `status='active'` olarak import edilirler (mevcut bir abonelik ilişkisi var, sıfırdan onay istemek listeyi yok eder), ancak `consent_text_version='legacy-n8n'` işaretlenir.
- İlk gönderilen digest'in en üstüne **bir kereliğine** "Bu bülteni daha önce abone olduğun için alıyorsun; tercihlerini şuradan yönetebilir, tek tıkla çıkabilirsin" bilgi kutusu konur.
- Böylece hem liste korunur hem şeffaflık sağlanır. Yeni kayıtlar **istisnasız** double opt-in'den geçer.

### Kabul kriterleri
```bash
# 1) Export
docker exec kidaily-api python /app/scripts/export_n8n_subscribers.py   # veya host'tan
ls -l api/data/n8n_export_*.json && python3 -c "import json,glob;d=json.load(open(sorted(glob.glob('api/data/n8n_export_*.json'))[-1]));print(len(d),'kayıt')"

# 2) Import (dry-run önce)
TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -X POST "https://daily.kibusiness.co/app-api/internal/import-subscribers?dry_run=true" \
  -H "X-Internal-Token: $TOKEN" -H 'Content-Type: application/json' --data-binary @api/data/n8n_export_<tarih>.json
# {"would_create":N,"would_skip":M}
curl -s -X POST https://daily.kibusiness.co/app-api/internal/import-subscribers ... (dry_run olmadan)

docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print(list(c.execute('select status,consent_text_version,count(*) from subscribers group by 1,2')))"
# ('active','legacy-n8n',N) ve ('active','v1',M)

# 3) Tekrar import → duplicate OLUŞMAMALI (email UNIQUE)
curl -s -X POST ... (aynı dosya tekrar)     # would_create:0 / created:0

# 4) KVKK endpoint'leri
curl -s -b /tmp/c.txt https://daily.kibusiness.co/app-api/me/export | python3 -m json.tool | head
curl -s -b /tmp/c.txt -X DELETE https://daily.kibusiness.co/app-api/me -o /dev/null -w '%{http_code}\n'   # 200
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print('sub:',list(c.execute('select count(*) from subscribers where id=1')))
print('prefs:',list(c.execute('select count(*) from subscriber_preferences where subscriber_id=1')))
print('sessions:',list(c.execute('select count(*) from sessions where subscriber_id=1')))"
# hepsi 0 (ON DELETE CASCADE çalıştı)

# 5) n8n workflow'ları kapatıldı — n8n arayüzünden/MCP'den doğrula:
#    kGB0lLb4jRKBcw1F (Subscribe)     → inactive
#    79Nf10J7bQjYNO75 (Unsubscribe)   → inactive
#    OH2oToeMTovPlwM6 (Send Edition)  → inactive
#    iW9gGxo3EHC8Ay5e (MCP Server)    → DOKUNULMADI, aktif kalmalı
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://n8n.kibusiness.co/webhook/ki-daily-subscribe \
  -H 'Content-Type: application/json' -d '{"email":"x@y.z"}'    # 404 (devre dışı)

# 6) Yedekleme
sqlite3 api/data/kidaily.db ".backup /tmp/test-backup.db" && ls -l /tmp/test-backup.db
grep -c "kidaily.db" /opt/backups/backup.sh    # >=1

# 7) Uçtan uca son test: yeni bir sayı üret, abonelere gitsin
python3 generator/build.py generator/incoming/<yeni>.json
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select edition_issue,status,total,sent,failed from send_jobs order by id desc limit 1')))"
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **Dalga 7** bölümünü uygula. Import endpoint'i **`?dry_run=true` desteklemek zorunda** ve mevcut e-postalar için `INSERT OR IGNORE` benzeri davranışla duplicate oluşturmamalı. Import edilen kayıtlar `status='active'`, `consent_text_version='legacy-n8n'` olsun. `DELETE /me` gerçekten satırları silsin (soft-delete değil) ve `ON DELETE CASCADE` sayesinde tercih/olay/oturum satırlarının da gittiğini doğrula. n8n workflow'larını `unpublish_workflow` ile **devre dışı bırak, SİLME**; `iW9gGxo3EHC8Ay5e` (MCP Server) workflow'una **kesinlikle dokunma**. `/opt/backups/backup.sh`'a `sqlite3 ... .backup` satırı ekle (düz `cp` kullanma — açık DB'nin kopyası bozuk olabilir). Son olarak `.cron_resume.sh`'ın kendini silmesi için `/opt/ki-ecosystem/apps/Ki_Daily/.kidaily_subscribers_done` dosyasını oluştur. Kabul kriterlerinin 7 adımını da gerçekten çalıştır.

---

## 13. Riskler ve Uyumluluk

### R1 — E-posta teslim edilebilirliği (YÜKSEK)
Yeni gönderim hacmi itibar sorunu yaratabilir. Dalga 3 öncesi doğrulanmalı:
```bash
dig +short TXT kibusiness.co | grep -i spf
dig +short TXT _dmarc.kibusiness.co
# DKIM selector'ı Stalwart'tan öğren, TXT kaydını doğrula
```
Eksikse önce DNS düzeltilir. Ayrıca `KIDAILY_SEND_RATE_PER_MIN=30` ile başlanır, kademeli artırılır.

### R2 — n8n'deki bozuk unsubscribe linki tekrarlanmamalı
Fable raporundaki hata (href ile görünen metin uyuşmuyor, href site köküne gidiyor) Dalga 3 kabul kriterinde **gözle kontrol** maddesi olarak sabitlendi.

### R3 — GET ile silme açığı
Eski n8n Unsubscribe workflow'u GET ile siliyordu (mail tarayıcı prefetch'i aboneyi düşürebilir). Yeni sistemde GET yalnız onay sayfası gösterir. `List-Unsubscribe-Post` one-click akışı POST kullanır.

### R4 — Cron çift gönderim
`notion_sync.py` günde 3 kez çalışıyor (`0,10,20 8` ve `0,10,20 22`). `send_jobs.UNIQUE(edition_issue)` + `send_log.UNIQUE(job_id,subscriber_id)` iki katmanlı koruma sağlar.

### R5 — Build çökmesi
`notify.py` tüm hataları yutar. Backend kapalıyken bile site derlenmeye devam eder (Dalga 3, kriter 7).

### R6 — Secret sızması
`KIDAILY_SECRET_KEY` değişirse **tüm token'lar geçersiz olur** (aktif magic-linkler, unsubscribe linkleri dahil). `/opt/credentials/kidaily-api.env` yedeklenmeli, rotasyon planlanmamalı.

### R7 — SQLite kilit çakışması
WAL modu + `timeout=10` ile `sqlite3.connect`. Gönderim döngüsü uzun transaction açmamalı (her mail sonrası commit).

---

## 14. KVKK / GDPR Uyum

### Double opt-in akışı (zorunlu, Dalga 2)
```
Form (KVKK metni + zorunlu onay kutusu)
  → POST /app-api/subscribe
  → status='pending', rıza kaydı (ip_hash, UA, metin sürümü, zaman)
  → onay maili (7 gün geçerli tek kullanımlık token)
  → GET /app-api/confirm/{token}
  → status='active', confirmed_at
```
Onaylanmayan `pending` kayıtlara **hiçbir digest gönderilmez**.

### Aydınlatma metni yer tutucusu
`api/templates/page_layout.html` içinde `{% include "_kvkk.html" %}` olarak ayrılır; içerik owner tarafından doldurulacak. Placeholder (`consent_text_version='v1'`):

> **[YER TUTUCU — owner tarafından revize edilecek]**
> Ki Business Daily bültenine abone olduğunuzda e-posta adresiniz, bülten gönderimi ve tercihlerinizin yönetimi amacıyla Ki Business tarafından işlenir. Bültendeki bağlantılara tıklamanız ve sitedeki okuma hareketleriniz, size daha ilgili haberler sunabilmek amacıyla kaydedilir; IP adresiniz düz metin olarak saklanmaz, tek yönlü olarak özetlenir (hash). Kullanım geçmişinize dayalı tercih önerileri **yalnızca sizin açık onayınızla** uygulanır. Her e-postadaki bağlantıdan tek tıkla abonelikten çıkabilir, `daily.kibusiness.co/app-api/hesap` adresinden verilerinizi indirebilir veya hesabınızı tamamen silebilirsiniz. KVKK md. 11 kapsamındaki haklarınız için: **[e-posta adresi]**.

Metin değiştiğinde `consent_text_version` `v2` yapılır; eski kayıtların hangi metne onay verdiği izlenebilir kalır.

### Uygulanan teknik önlemler
| Gereklilik | Karşılık |
|---|---|
| Açık rıza + kanıt | `subscribers.consent_*` + double opt-in |
| Veri minimizasyonu | Yalnız e-posta; ad/soyad/telefon toplanmaz |
| IP anonimleştirme | `ip_hash = sha256(SECRET+ip)`, düz IP hiç yazılmaz |
| Çıkış kolaylığı | Her mailde link + `List-Unsubscribe` başlığı |
| Erişim/taşınabilirlik hakkı | `GET /app-api/me/export` (Dalga 7) |
| Silme hakkı | `DELETE /app-api/me` + `ON DELETE CASCADE` (Dalga 7) |
| Profilleme rızası | `digest_optin_reviews` — öneri asla otomatik uygulanmaz |
| Saklama süresi | `reading_events` 13 aydan eski kayıtlar aylık cron ile silinir (Dalga 6'ya eklenir) |
| Kişiye özel URL güvenliği | E-posta hiçbir URL'de düz taşınmaz, yalnız `subscriber_id` + HMAC |

---

## 15. n8n Kapatma Planı

| Workflow | ID | Dalga 2-6 | Dalga 7 | Not |
|---|---|---|---|---|
| Ki Daily - Subscribe | `kGB0lLb4jRKBcw1F` | Açık kalır (trafiksiz) | `unpublish` | Data Table verisi önce export edilir |
| Ki Daily - Unsubscribe | `79Nf10J7bQjYNO75` | Açık kalır | `unpublish` | GET-ile-silme açığı böylece kapanır |
| Ki Daily - Send Edition | `OH2oToeMTovPlwM6` | Zaten tetiklenmiyor | `unpublish` | SMTP credential'ı n8n'de kalır, silinmez |
| Ki Daily - MCP Server | `iW9gGxo3EHC8Ay5e` | **Dokunulmaz** | **Dokunulmaz** | Salt-okunur |

**Adımlar (Dalga 7):**
1. Data Table `5bn9jNMOUCX0tU9A` → JSON export → `api/data/n8n_export_<tarih>.json`
2. Google Sheets "Newsletter Subs" → CSV indir, export JSON'u ile birleştir (e-posta bazlı tekilleştir)
3. `POST /internal/import-subscribers?dry_run=true` ile sayıları doğrula
4. Gerçek import
5. Yeni sistemden **bir test digest'i** gönder, teslimatı doğrula
6. Üç workflow'u `unpublish_workflow` ile devre dışı bırak (silme yok)
7. Workflow JSON'larını `n8n/workflows/` altına arşivle, `n8n/README.md`'ye "bu workflow'lar 2026-09 itibarıyla devre dışıdır, yerine `api/` servisi geçti" notu düş
8. **30 gün geri dönüş penceresi**: bu sürede sorun çıkarsa workflow'lar tekrar `publish` edilebilir. 30 gün sonra silinebilir.

**Geri alma (rollback):** Herhangi bir dalgada sorun çıkarsa `docker compose stop api` + `nginx.conf`'tan `/app-api/` bloğunu çıkar + `base.html`'deki form URL'sini n8n webhook'una geri al → site ve eski akış aynen çalışmaya devam eder. `api/` klasörü ve DB kalır, veri kaybı olmaz.

---

## 16. Dalga Özeti

| # | Konu | Ana çıktı | Site riski |
|---|---|---|---|
| 1 | Backend iskeleti | `/app-api/health` çalışıyor, şema kurulu | Yok (ek servis) |
| 2 | Abonelik + double opt-in | Kendi abone DB'miz, form yeni API'de | Düşük (form JS) |
| 3 | Gönderim motoru | **Haberler gerçekten gidiyor** | Düşük (build'e 1 satır) |
| 4 | Okuma/tıklama takibi | `reading_events` doluyor | Düşük (modal handler) |
| 5 | Magic-link + kişiselleştirme | Giriş + "sadece istediğim haberler" | Orta (base.html JS) |
| 6 | Aylık öneri | Rızalı tercih iyileştirme | Yok |
| 7 | Migrasyon + n8n kapatma | Tek sistem, KVKK tamam | Yok |

**Kritik yol:** Dalga 1 → 2 → 3 owner'ın asıl şikayetini (haberler dağıtılmıyor) çözer. Dalga 4-6 kişiselleştirme katmanı. Dalga 7 temizlik.

---

> **Ek dalgalar (8-11) hakkında.** Aşağıdaki dört bölüm, Dalga 1-7 onaylandıktan sonra owner'ın
> eklediği dört talebin karara bağlanmış halidir (bounce yakalama, admin paneli, e-posta ayar
> paneli, scroll/dwell + DNS izleme). Hepsi §1'deki K1-K6 kararlarına **sadıktır**: SQLite, ORM yok,
> HMAC token, `BackgroundTasks`, magic-link (parola yok), SPA framework yok, yeni container yok.
> Dalga 8-11 **mevcut `kidaily-api` container'ına** yeni router/script ekleyerek ilerler;
> `docker-compose.yml`'e ikinci bir servis **eklenmez**.
>
> **Doğrulanmış ekosistem gerçekleri (2026-09-05 teyidi):**
> - `/opt/credentials/kidaily-mail.env` içindeki `KIDAILY_MAIL_IMAP` zaten Stalwart'a IMAP erişimi
>   veriyor → bounce yakalamak için ek kurulum, ek servis veya sağlayıcı webhook'u **gerekmez**.
> - SPF, DKIM (`default._domainkey`, `dkim._domainkey`) ve DMARC (`p=quarantine; pct=100`) kayıtları
>   `kibusiness.co` için **zaten mevcut ve doğrudur**. §13-R1 "eksik olabilir" varsayımıyla yazılmıştı;
>   pratikte sağlam. Bu nedenle Dalga 11 DNS'i **kurmaz**, yalnızca **izler** (regresyon tespiti).

---

## 17. Dalga 8 — Bounce Yakalama

### Kapsam
Geçersiz/kapanmış adreslere gönderim yapılmaya devam edilmesi teslim itibarını (§13-R1) bozar.
Bu dalga, gönderilen digest'lerin geri dönen (bounce) DSN mesajlarını **IMAP ile okuyup** ilgili
aboneyi `status='bounced'` yaparak listeyi kendi kendine temizler.

### Yöntem kararı — IMAP polling, VERP/webhook DEĞİL
- Stalwart kendi SMTP'si; harici sağlayıcı (SES/Postmark) webhook'u **yok**, bu yüzden webhook seçeneği
  fiilen mevcut değil.
- VERP (`bounce+<id>@kibusiness.co`) kurmak Stalwart tarafında alias/catch-all yapılandırması gerektirir;
  bu, e-posta altyapısına dokunmak demektir ve Ki Daily'nin kapsamı dışıdır.
- IMAP polling `imaplib` + `email` (ikisi de **stdlib**) ile çözülür → §1-K6'ya (ekstra bağımlılık
  minimumu) tam uyumlu. **`requirements.txt` DEĞİŞMEZ.**

### Oluşturulacak
- `/opt/ki-ecosystem/apps/Ki_Daily/api/scripts/check_bounces.py`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/scripts/run_bounce_check.sh` (Dalga 6'daki
  `run_monthly_review.sh` deseninin birebir aynısı: cron wrapper)

### Değiştirilecek
- `/opt/ki-ecosystem/apps/Ki_Daily/api/Dockerfile` — `COPY scripts ./scripts` satırı eklenir
  (Dalga 6'da eklenmediyse). Başka hiçbir satır değişmez.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/send.py` — alıcı sorgusuna açık `status='active'`
  filtresine ek olarak **yorum satırıyla belgelenmiş** bir savunma: `AND status <> 'bounced'`.
  (`bounced` zaten `active` değildir; bu filtre niyeti kodda görünür kılmak ve ileride `status`
  mantığı değişirse regresyonu önlemek içindir.)
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/config.py` — `KIDAILY_BOUNCE_MAILBOX` (varsayılan `INBOX`)
  ve `KIDAILY_BOUNCE_LOOKBACK_DAYS` (varsayılan `7`) okunur.

### Şema
**Yeni tablo yok.** `subscribers.status` CHECK kısıtı zaten `'bounced'` değerini içeriyor (§3, tablo 1)
— bu dalga için **hiçbir `ALTER TABLE` gerekmez**. Yalnızca aşağıdaki `UPDATE` çalıştırılır:

```sql
-- check_bounces.py içinde, eşleşen her Final-Recipient için:
UPDATE subscribers
   SET status = 'bounced'
 WHERE email = ? COLLATE NOCASE
   AND status IN ('pending','active');   -- unsubscribed olanı geri diriltme

-- ayrıca gönderim izine iz düşülür (job_id: o adrese en son gönderilen job):
INSERT OR IGNORE INTO send_log (job_id, subscriber_id, status, detail)
VALUES (?, ?, 'failed', ?);             -- detail = kısaltılmış Diagnostic-Code
```

### `check_bounces.py` mantığı (sıra ile)
1. `imaplib.IMAP4_SSL(KIDAILY_MAIL_IMAP, 993)` → login `KIDAILY_MAIL_ADDRESS` / `KIDAILY_MAIL_PASSWORD`.
2. `select(KIDAILY_BOUNCE_MAILBOX)`, `search(None, 'UNSEEN', 'SINCE', <lookback tarihi>)`.
3. Her mesaj için `email.parser.BytesParser(policy=email.policy.default).parsebytes(raw)`.
4. **DSN tespiti:** `Content-Type: multipart/report; report-type=delivery-status` VEYA gönderen
   `MAILER-DAEMON` / `postmaster@` ile başlıyorsa DSN kabul edilir.
5. `message/delivery-status` parçasından `Final-Recipient` (formatı `rfc822; adres`) ve
   `Diagnostic-Code`, `Status` alanları okunur.
6. **Sert/yumuşak ayrımı:** `Status` alanı `5.x.x` ise **hard bounce** → `status='bounced'` yazılır.
   `4.x.x` ise **soft bounce** → yalnız loglanır, abone durumu **DEĞİŞTİRİLMEZ** (geçici doluluk /
   greylisting yüzünden abone düşürülmez). `Status` alanı hiç yoksa `Diagnostic-Code` içindeki
   `smtp; 5` öneki aranır; o da yoksa mesaj **atlanır**.
7. İşlenen mesaj `\\Seen` işaretlenir (aynı mesaj ikinci kez işlenmesin).
8. **Tolerans kuralı (§13-R5 ile aynı felsefe, `notify.py` gibi):** her mesajın ayrıştırması kendi
   `try/except Exception` bloğundadır; tanınmayan/bozuk format `logging.warning` ile loglanıp
   **atlanır**, script çökmez ve diğer mesajlar işlenmeye devam eder. Script çıkış kodu, en az bir
   mesaj işlenebildiyse `0`'dır.
9. Özet satırı stdout'a: `[bounce] taranan=N dsn=M hard=X soft=Y atlanan=Z`.

### Cron (host crontab'a eklenir, mevcut satırlar korunarak)
```
17 * * * * /bin/bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/run_bounce_check.sh >> /opt/ki-ecosystem/apps/Ki_Daily/api/data/bounce.log 2>&1
```
Saatte bir yeterlidir: DSN'ler gönderimden dakikalar-saatler içinde döner, gerçek zamanlılık gerekmez.
`run_bounce_check.sh` içeriği (Dalga 6 wrapper deseni):
```bash
#!/bin/bash
set -euo pipefail
docker exec kidaily-api python /app/scripts/check_bounces.py
```

### Kabul kriterleri (GERÇEK ÇALIŞTIRMA)
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily && docker compose up -d --build api

# 1) Script container içinde var mı ve import edilebiliyor mu
docker exec kidaily-api ls -l /app/scripts/check_bounces.py
docker exec kidaily-api python -c "import py_compile;py_compile.compile('/app/scripts/check_bounces.py',doraise=True);print('ok')"

# 2) IMAP bağlantısı gerçekten kuruluyor mu (kimlik doğrulama testi)
docker exec kidaily-api python -c "
import os,imaplib
m=imaplib.IMAP4_SSL(os.environ['KIDAILY_MAIL_IMAP'],993)
m.login(os.environ['KIDAILY_MAIL_ADDRESS'],os.environ['KIDAILY_MAIL_PASSWORD'])
print(m.select('INBOX')); m.logout()"
# ('OK', [b'<sayı>']) dönmeli

# 3) Kuru çalıştırma — hiç DSN yoksa da 0 ile çıkmalı, traceback OLMAMALI
docker exec kidaily-api python /app/scripts/check_bounces.py ; echo "exit=$?"
# [bounce] taranan=... satırı + exit=0

# 4) GERÇEK BOUNCE TESTİ (zorunlu):
#    a) Kesin geçersiz bir adres ekle ve aktifleştir
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
c.execute(\"insert or ignore into subscribers(email,status,confirmed_at,consent_text_version) values('yok-boyle-bir-kutu-9f3a@kibusiness.co','active',datetime('now'),'v1')\")
c.commit();print(list(c.execute(\"select id,email,status from subscribers where email like 'yok-boyle%'\")))"
#    b) Bu adrese test digest'i gönder (Dalga 3 endpoint'i ile yeni bir issue kuyrukla)
#    c) Birkaç dakika bekle, sonra:
docker exec kidaily-api python /app/scripts/check_bounces.py
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(
 \"select email,status from subscribers where email like 'yok-boyle%'\")))"
# [('yok-boyle-bir-kutu-9f3a@kibusiness.co', 'bounced')]

# 5) Bounce olan abone bir sonraki gönderimde alıcı listesine GİRMEMELİ
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print(list(c.execute(\"select count(*) from subscribers where status='active' and digest_frequency<>'off'\")))"
# sayı, bounce eklenmeden önceki değere eşit olmalı
# ardından yeni bir issue kuyrukla ve send_log'da bu subscriber_id OLMAMALI:
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print(list(c.execute(\"select sl.subscriber_id,s.email,sl.status from send_log sl join subscribers s on s.id=sl.subscriber_id where sl.job_id=(select max(id) from send_jobs)\")))"

# 6) Bozuk/DSN olmayan mail script'i ÇÖKERTMEMELİ
#    Gelen kutusuna elle sıradan bir mail at, sonra:
docker exec kidaily-api python /app/scripts/check_bounces.py ; echo "exit=$?"   # exit=0
docker exec kidaily-api python /app/scripts/check_bounces.py 2>&1 | grep -ci traceback   # 0

# 7) İkinci çalıştırma aynı mesajı TEKRAR işlememeli (\\Seen bayrağı)
docker exec kidaily-api python /app/scripts/check_bounces.py | grep -o 'dsn=[0-9]*'   # dsn=0

# 8) Cron wrapper
bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/run_bounce_check.sh ; echo "exit=$?"   # exit=0
crontab -l | grep -c run_bounce_check.sh    # 1
```

### Haiku görev tanımı (kopyala-yapıştır)
> `/opt/ki-ecosystem/apps/Ki_Daily/PLAN_ABONE_SISTEMI.md` dosyasının **Dalga 8 (§17)** bölümünü uygula.
> SADECE şu dosyalara dokun: `api/scripts/check_bounces.py` (yeni), `api/scripts/run_bounce_check.sh` (yeni),
> `api/Dockerfile` (sadece `COPY scripts ./scripts` satırı), `api/app/config.py` (sadece iki yeni env
> okuması), `api/app/routers/send.py` (sadece alıcı SQL'ine `AND status <> 'bounced'` eklemesi).
> **Başka hiçbir router'a, `schema.sql`'e, `requirements.txt`'ye veya `docker-compose.yml`'ye DOKUNMA** —
> `subscribers.status` CHECK kısıtı `'bounced'` değerini zaten içeriyor, şema değişikliği GEREKMEZ ve
> yeni container AÇILMAZ. Yalnız `imaplib` ve `email` (stdlib) kullan, üçüncü parti kütüphane EKLEME.
> `4.x.x` soft bounce'ta aboneyi **asla** `bounced` yapma, sadece logla; yalnız `5.x.x` hard bounce
> abone durumunu değiştirsin ve `status IN ('pending','active')` koşuluyla — `unsubscribed` bir aboneyi
> geri diriltme. Her mesajın ayrıştırması kendi `try/except Exception` bloğunda olsun; tanınmayan DSN
> formatı `logging.warning` ile loglanıp atlansın, script **hiçbir koşulda traceback ile çökmesin**
> (`generator/notify.py`'deki hata yutma felsefesiyle birebir aynı). Cron satırını host crontab'a
> `crontab -l` çıktısını KORUYARAK ekle. Bitirince kabul kriterlerindeki **8 adımın hepsini gerçekten
> çalıştır** — özellikle 4. adımdaki gerçek bounce testini uçtan uca yap — ve çıktıları raporla;
> sadece syntax kontrolü yeterli DEĞİL.

---

## 18. Dalga 9 — Admin Dashboard

### Kapsam
Owner'ın sistemi tek bakışta görebileceği sunucu tarafı render edilmiş bir yönetim paneli:
abone dağılımı, bounce oranı, son 30 günde en çok/en az ilgi gören bölgeler.

### Kimlik doğrulama kararı — mevcut magic-link + owner bayrağı, AYRI PAROLA YOK
§1-K1 "parola yok" kararı **ihlal edilmez**. Owner da diğer herkes gibi `POST /auth/login` ile
magic-link alır; tek fark, doğrulanan e-posta `KIDAILY_ADMIN_EMAIL`'e eşitse oluşturulan session
satırına `is_admin=1` yazılmasıdır. İkinci bir kimlik sistemi, parola tablosu veya HTTP Basic **yoktur**.

### Şema — `sessions` tablosuna tek kolon
`schema.sql` her açılışta `executescript` ile çalıştığı ve `ALTER TABLE ... ADD COLUMN` **idempotent
olmadığı** için (kolon varsa `OperationalError: duplicate column name` verir), bu ekleme
`schema.sql`'e **doğrudan yazılmaz**. `app/db.py` içine küçük bir yardımcı eklenir:

```python
def _ensure_column(conn, table: str, column: str, ddl: str) -> None:
    """SQLite'da ALTER TABLE ADD COLUMN idempotent değildir; PRAGMA ile kontrol edip ekler."""
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")
```
`init_db()` içinde `executescript(schema.sql)` çağrısından **hemen sonra**:
```python
_ensure_column(conn, "sessions", "is_admin", "is_admin INTEGER NOT NULL DEFAULT 0")
```
Uygulanan DDL, referans olarak:
```sql
ALTER TABLE sessions ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0;
```

### Oluşturulacak
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/admin_dashboard.py`
  **(Dalga 7'deki `api/app/routers/admin.py` ile KARIŞTIRMA — o dosya KVKK import/export/silme
  içindir ve bu dalgada hiç açılmaz.)**
- `/opt/ki-ecosystem/apps/Ki_Daily/api/templates/page_admin_dashboard.html`

### Değiştirilecek
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/config.py` — `KIDAILY_ADMIN_EMAIL` okunur (zorunlu değil;
  tanımsızsa panel herkese 403 döner).
- `/opt/credentials/kidaily-api.env` — yeni satır: `KIDAILY_ADMIN_EMAIL=kibusiness.global@gmail.com`
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/db.py` — yukarıdaki `_ensure_column` + `init_db()` çağrısı.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/auth.py` — **yalnız** `/auth/callback/{token}`
  içindeki session INSERT satırı: doğrulanan abonenin e-postası `KIDAILY_ADMIN_EMAIL` ile
  büyük/küçük harf duyarsız eşleşiyorsa `is_admin=1`, aksi halde `0`. Login akışının geri kalanı,
  token TTL'i, cookie bayrakları **değişmez**.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/main.py` — `admin_dashboard` router include.

### API yüzeyine eklenen satır (§4 tablosunun devamı)
| Metot | Yol | Dalga | Açıklama |
|---|---|---|---|
| GET | `/admin/dashboard` | 9 | Owner paneli (HTML). `is_admin=0` veya oturumsuz → 403 |

### Panel metrikleri (SQL, birebir)
```sql
-- A) Abone dağılımı
SELECT status, COUNT(*) FROM subscribers GROUP BY status;

-- B) Son 30 gün bounce oranı
SELECT
  (SELECT COUNT(*) FROM send_log
    WHERE status='sent' AND occurred_at >= datetime('now','-30 days'))          AS sent_30d,
  (SELECT COUNT(*) FROM subscribers
    WHERE status='bounced' AND COALESCE(last_email_at, created_at) >= datetime('now','-30 days')) AS bounced_30d;
-- oran = bounced_30d / NULLIF(sent_30d,0), yüzde olarak; sent_30d=0 ise "veri yok" yazılır.

-- C) Son 30 gün en çok / en az ilgi gören bölgeler
--    (Dalga 6 öneri algoritmasıyla AYNI ağırlıklar: email_click=3, web_view=2, email_open=0)
SELECT topic_key,
       SUM(CASE event_type WHEN 'email_click' THEN 3
                           WHEN 'web_view'    THEN 2
                           ELSE 0 END) AS score,
       COUNT(*)                        AS olay_sayisi
  FROM reading_events
 WHERE occurred_at >= datetime('now','-30 days')
   AND topic_key IS NOT NULL
 GROUP BY topic_key
 ORDER BY score DESC;

-- D) Son 10 gönderim işi
SELECT edition_issue, status, total, sent, failed, created_at, finished_at
  FROM send_jobs ORDER BY id DESC LIMIT 10;
```

### Sunum kararı
Tam sunucu tarafı Jinja2 render. **SPA framework, Chart.js veya herhangi bir harici JS/CSS CDN'i
KULLANILMAZ** (§1-K6 ve Dalga 5'teki "SPA framework kullanma" ilkesi). Bar grafikler saf CSS ile:
```html
<div class="bar" style="width: {{ (row.score / max_score * 100) | round(1) }}%"></div>
```
Sayfa `page_layout.html`'i extend eder, stil `<style>` bloğunda gömülüdür.

### Kabul kriterleri (GERÇEK ÇALIŞTIRMA)
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily && docker compose up -d --build api

# 1) Kolon gerçekten eklendi mi ve açılış idempotent mi (iki kez restart)
docker compose restart api && sleep 3 && docker compose restart api && sleep 3
docker exec kidaily-api python -c "
import sqlite3;print([r[1] for r in sqlite3.connect('/app/data/kidaily.db').execute('PRAGMA table_info(sessions)')])"
# [...,'is_admin'] içermeli
docker logs kidaily-api 2>&1 | grep -ci "duplicate column"    # 0

# 2) Oturumsuz erişim reddediliyor mu
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/dashboard   # 403

# 3) NORMAL (admin olmayan) abone ile giriş yap → yine 403
curl -s -X POST https://daily.kibusiness.co/app-api/auth/login \
  -H 'Content-Type: application/json' -d '{"email":"<admin-olmayan-abone>"}'
# gelen kutusundan magic-linki al:
curl -s -c /tmp/normal.txt "https://daily.kibusiness.co/app-api/auth/callback/<TOKEN>" -o /dev/null
curl -s -b /tmp/normal.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/dashboard   # 403
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select id,subscriber_id,is_admin from sessions order by created_at desc limit 3')))"
# en yeni satırda is_admin=0

# 4) OWNER e-postası ile giriş → 200 ve is_admin=1
curl -s -X POST https://daily.kibusiness.co/app-api/auth/login \
  -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'
curl -s -c /tmp/admin.txt "https://daily.kibusiness.co/app-api/auth/callback/<OWNER_TOKEN>" -o /dev/null
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select is_admin from sessions order by created_at desc limit 1')))"
# [(1,)]
curl -s -b /tmp/admin.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/dashboard   # 200

# 5) İçerik gerçekten dolu mu
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/dashboard > /tmp/dash.html
grep -ci "abone" /tmp/dash.html        # >=1
grep -ci "bounce" /tmp/dash.html       # >=1
grep -c "Türkiye" /tmp/dash.html       # >=1 (reading_events'te veri varsa)
grep -ci "chart.js\|cdn.jsdelivr\|cdnjs\|unpkg" /tmp/dash.html   # 0  (harici JS YOK)

# 6) SQL'ler tek tek doğru mu (panel rakamlarıyla karşılaştır)
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print('durum:',list(c.execute('select status,count(*) from subscribers group by status')))
print('gonderim:',list(c.execute(\"select count(*) from send_log where status='sent' and occurred_at>=datetime('now','-30 days')\")))
print('bolge:',list(c.execute(\"select topic_key,sum(case event_type when 'email_click' then 3 when 'web_view' then 2 else 0 end) from reading_events where occurred_at>=datetime('now','-30 days') and topic_key is not null group by topic_key order by 2 desc\")))"

# 7) Diğer akışlar bozulmadı
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/me | head -c 200        # 200 JSON
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/                  # 200
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/health    # 200
docker logs kidaily-api 2>&1 | tail -20    # traceback OLMAMALI
```

### Haiku görev tanımı (kopyala-yapıştır)
> `PLAN_ABONE_SISTEMI.md` **Dalga 9 (§18)** bölümünü uygula. Yeni router dosyasının adı
> **`api/app/routers/admin_dashboard.py`** olacak; `api/app/routers/admin.py` (Dalga 7, KVKK) dosyasını
> **AÇMA ve DEĞİŞTİRME**. Yeni bir parola sistemi, HTTP Basic veya ikinci bir kimlik mekanizması
> **KURMA** — §1-K1 gereği tek giriş yolu magic-link'tir; senin ekleyeceğin tek şey
> `/auth/callback/{token}` içindeki session INSERT'üne `is_admin` değerinin yazılmasıdır ve
> `auth.py`'de başka **hiçbir** satırı değiştirme. `sessions.is_admin` kolonunu `schema.sql`'e
> **YAZMA**; planda verilen `_ensure_column()` yardımcısını `app/db.py`'ye ekleyip `init_db()` içinde
> çağır — `docker compose restart api` iki kez üst üste çalıştırıldığında "duplicate column name"
> hatası **kesinlikle çıkmamalı**. Panel tamamen sunucu tarafı Jinja2 render olsun: Chart.js, herhangi
> bir CDN, herhangi bir SPA framework **KULLANMA**; bar grafikleri saf CSS genişlik yüzdesiyle çiz.
> `KIDAILY_ADMIN_EMAIL` tanımsızsa endpoint herkese 403 dönsün (fail-closed). SQL sorgularını planın
> "Panel metrikleri" bölümündeki haliyle **birebir** kullan; ağırlıklar Dalga 6 ile aynı kalsın
> (`email_click`=3, `web_view`=2, `email_open`=0). Bitirince kabul kriterlerindeki **7 adımın hepsini
> gerçekten çalıştır**; 3. ve 4. adımda hem admin olmayan hem owner hesabıyla gerçek magic-link alıp
> tarayıcıda/curl ile dene ve çıktıları raporla.

---

## 19. Dalga 10 — Hafif E-posta Ayar Paneli

### Kapsam
Owner'ın digest e-postasının konu satırını, logosunu, üst başlık metnini ve alt not metnini
**kod dağıtımı yapmadan** değiştirebilmesi; ve değişikliği **mail göndermeden** gerçek veriyle
önizleyebilmesi.

### Kapsam dışı kararı — WYSIWYG editör YOK
GrapesJS / Unlayer / TinyMCE gibi bir sürükle-bırak veya zengin metin editörü **eklenmez**. Gerekçe:
- Yeni ve ağır bir JS bağımlılığı, §1-K6 (ekstra bağımlılık minimumu) ve §18'deki "harici CDN yok"
  kararıyla doğrudan çelişir.
- Bu ölçekte (tek şablon, dört alan) aşırı mühendisliktir; şablonun HTML yapısı zaten Dalga 3'te
  sabitlendi ve teslim edilebilirlik açısından **değişmemesi tercih edilir**.
Yerine gelen çözüm: **şablon değişkeni formu + gerçek veriyle canlı önizleme**.

### Oluşturulacak
- `/opt/ki-ecosystem/apps/Ki_Daily/api/templates/page_admin_email_settings.html`

### Değiştirilecek
- `/opt/ki-ecosystem/apps/Ki_Daily/api/schema.sql` — **sonuna** yeni tablo eklenir (tamamı
  `IF NOT EXISTS`, mevcut tabloların hiçbiri değişmez).
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/admin_dashboard.py` — Dalga 9'un devamı; admin
  kontrolü zaten burada, yeni bir auth yazılmaz. Üç endpoint eklenir.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/send.py` — digest render edilirken sabit kodlu
  konu/başlık/logo/alt not yerine `admin_settings` okunur.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/templates/email_digest.html` — sabit metinler
  `{{ settings.header_text }}`, `{{ settings.logo_url }}`, `{{ settings.footer_note }}` değişkenlerine
  çevrilir. **Şablonun HTML iskeleti, tablo yapısı ve unsubscribe linki (§13-R2) DEĞİŞMEZ.**

### Şema
```sql
-- 8) Yönetim ayarları (anahtar-değer, tek satırlık sabit anahtar kümesi)
CREATE TABLE IF NOT EXISTS admin_settings (
  key        TEXT PRIMARY KEY,
  value      TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Varsayılanlar (INSERT OR IGNORE → her açılışta güvenle çalışır, mevcut değeri EZMEZ)
INSERT OR IGNORE INTO admin_settings(key,value) VALUES
  ('subject_template', 'Ki Business Daily — Sayı {issue} · {date_display}'),
  ('logo_url',         'https://daily.kibusiness.co/assets/logo.png'),
  ('header_text',      'Ki Business Daily'),
  ('footer_note',      'Bu bülteni Ki Business Daily aboneliğiniz nedeniyle alıyorsunuz.');
```

### `subject_template` yer tutucuları
Yalnız üç yer tutucu desteklenir: `{issue}`, `{date}`, `{date_display}`. Render `str.format_map()`
ile **beyaz listeli** bir sözlük üzerinden yapılır; tanınmayan yer tutucu varsa `format_map` yerine
şablon **olduğu gibi** kullanılır (`try/except KeyError` → ham metin). Jinja2 ifadesi
**değerlendirilmez** — ayar metni şablon enjeksiyonuna açılmaz.

### Eklenen endpoint'ler (§4 tablosunun devamı)
| Metot | Yol | Dalga | Açıklama |
|---|---|---|---|
| GET | `/admin/email-settings` | 10 | Ayar formu (HTML). `is_admin` yoksa 403 |
| POST | `/admin/email-settings` | 10 | Ayarları kaydet, forma geri dön |
| GET | `/admin/email-preview` | 10 | **Mail göndermeden** son yayınlanan sayının gerçek verisiyle render edilmiş `email_digest.html` (`text/html`) |

### Önizleme mekanizması
- `send.py`'deki digest render kodu, gönderim döngüsünden **ayrılır** ve saf bir fonksiyona alınır:
  ```python
  def render_digest_html(edition: dict, subscriber: dict | None, settings: dict) -> str: ...
  ```
  Gönderim döngüsü de, önizleme endpoint'i de **aynı** fonksiyonu çağırır → önizleme ile gerçek mail
  arasında sapma olamaz.
- `/admin/email-preview` en son `send_jobs.edition_issue` değerini alır, sayı verisini Dalga 3'teki
  yolla `{SITE_BASE}/api/{issue}.json`'dan HTTP ile çeker, `subscriber=None` (kişiselleştirme yok,
  tam digest) ile render eder ve **`text/html` döner. Hiçbir SMTP çağrısı yapılmaz.**
- Ayar sayfasındaki "Önizle" butonu bu endpoint'i `<iframe src="/app-api/admin/email-preview">`
  içinde gösterir. Yeni JS kütüphanesi yok; iframe `src`'ini yenilemek için tek satırlık inline JS
  yeterlidir.

### Kabul kriterleri (GERÇEK ÇALIŞTIRMA)
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily && docker compose up -d --build api

# 1) Tablo ve varsayılanlar oluştu mu; iki kez restart idempotent mi
docker compose restart api && sleep 3 && docker compose restart api && sleep 3
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select key,value from admin_settings order by key')))"
# 4 anahtar: footer_note, header_text, logo_url, subject_template
docker logs kidaily-api 2>&1 | grep -ci "unique constraint\|traceback"   # 0

# 2) Yetki (Dalga 9 oturumu /tmp/admin.txt ile)
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/email-settings          # 403
curl -s -b /tmp/normal.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/email-settings   # 403
curl -s -b /tmp/admin.txt  -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/email-settings   # 200

# 3) Kaydetme çalışıyor mu
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/email-settings \
  --data-urlencode 'subject_template=Ki Daily · Sayı {issue} ({date_display})' \
  --data-urlencode 'header_text=Ki Business Daily — Test Başlık' \
  --data-urlencode 'logo_url=https://daily.kibusiness.co/assets/logo.png' \
  --data-urlencode 'footer_note=Test alt not' -o /dev/null -w '%{http_code}\n'   # 200 veya 303
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(\"select key,value from admin_settings where key in ('subject_template','header_text')\")))"
# yeni değerler görünmeli

# 4) ÖNİZLEME mail GÖNDERMEDEN çalışıyor mu (en kritik kontrol)
docker exec kidaily-api python -c "
import sqlite3;print('once:',list(sqlite3.connect('/app/data/kidaily.db').execute('select count(*) from send_log')))"
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/email-preview > /tmp/preview.html
grep -c "Ki Business Daily — Test Başlık" /tmp/preview.html    # >=1
grep -c "Test alt not" /tmp/preview.html                        # >=1
grep -ci "unsubscribe\|abonelikten" /tmp/preview.html           # >=1
docker exec kidaily-api python -c "
import sqlite3;print('sonra:',list(sqlite3.connect('/app/data/kidaily.db').execute('select count(*) from send_log')))"
# 'once' ile 'sonra' AYNI olmalı — önizleme hiçbir gönderim kaydı yaratmamalı
docker logs kidaily-api 2>&1 | tail -30 | grep -ci "smtp\|digest sent"   # 0

# 5) Gerçek gönderimde ayarlar UYGULANIYOR mu
TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -X POST https://daily.kibusiness.co/app-api/internal/edition-published \
  -H "X-Internal-Token: $TOKEN" -H 'Content-Type: application/json' \
  -d '{"issue":901,"date":"2026-09-05","date_display":"5 Eylül 2026","url":"https://daily.kibusiness.co/sayi/901.html"}'
# GELEN KUTUSU KONTROLÜ (zorunlu, gözle):
#   - Konu satırı "Ki Daily · Sayı 901 (5 Eylül 2026)" olmalı
#   - Üst başlıkta "Ki Business Daily — Test Başlık" görünmeli
#   - Alt notta "Test alt not" görünmeli
#   - Unsubscribe linki hâlâ ÇALIŞMALI (§13-R2: href ile görünen metin aynı)

# 6) Bozuk yer tutucu şablonu çökertmemeli
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/email-settings \
  --data-urlencode 'subject_template=Sayı {bilinmeyen_alan}' -o /dev/null -w '%{http_code}\n'
curl -s -b /tmp/admin.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/email-preview   # 200
docker logs kidaily-api 2>&1 | tail -20 | grep -ci traceback   # 0
# ardından ayarı geri al

# 7) Dalga 9 paneli ve diğer akışlar bozulmadı
curl -s -b /tmp/admin.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/dashboard   # 200
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/health    # 200
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/                  # 200
```

### Haiku görev tanımı (kopyala-yapıştır)
> `PLAN_ABONE_SISTEMI.md` **Dalga 10 (§19)** bölümünü uygula. Sürükle-bırak veya zengin metin editörü
> (GrapesJS, Unlayer, TinyMCE vb.) **KURMA**; hiçbir yeni JS/CSS bağımlılığı veya CDN ekleme. Çözüm
> sadece bir HTML form + iframe önizlemedir. `admin_settings` tablosunu `schema.sql`'in **sonuna**
> `CREATE TABLE IF NOT EXISTS` ve `INSERT OR IGNORE` ile ekle; mevcut tabloların hiçbirinin tanımını
> **DEĞİŞTİRME** ve varsayılan `INSERT`'lerin mevcut değerleri ezmediğinden emin ol (art arda iki
> `docker compose restart api` sonrası kaydedilmiş değerler korunmalı). Yeni endpoint'leri
> **`api/app/routers/admin_dashboard.py`** içine ekle; yeni bir router dosyası açma, `admin.py`'ye
> dokunma, yeni bir auth mekanizması yazma — Dalga 9'daki `is_admin` kontrolünü yeniden kullan.
> `send.py`'de digest HTML üretimini `render_digest_html(edition, subscriber, settings)` adlı saf bir
> fonksiyona **ayır** ve hem gönderim döngüsü hem önizleme endpoint'i **aynı** fonksiyonu çağırsın;
> `/admin/email-preview` **hiçbir koşulda SMTP çağrısı yapmasın ve `send_log`'a satır yazmasın**.
> `subject_template`'i `str.format_map()` ile sadece `{issue}`, `{date}`, `{date_display}` beyaz
> listesiyle işle, `KeyError` durumunda ham metni kullan — ayar değerini Jinja2 ile
> **değerlendirme** (şablon enjeksiyonu riski). `email_digest.html`'de yalnız dört metni değişkene
> çevir; HTML iskeletini, tablo yapısını ve unsubscribe linkinin `href`/metin tutarlılığını (§13-R2)
> **BOZMA**. Bitirince kabul kriterlerindeki **7 adımın hepsini gerçekten çalıştır**; 4. adımdaki
> "önizleme mail göndermiyor" doğrulamasını ve 5. adımdaki gelen kutusu kontrolünü atlama.

---

## 20. Dalga 11 — Scroll-Depth / Dwell-Time + Sürekli DNS İzleme

### Kapsam
"Hangi bölgeyi daha çok okuyor" sinyalini tıklamanın ötesine taşımak (haber gerçekten okundu mu,
ne kadar süre kaldı) ve §13-R1'deki DNS kayıtlarının zamanla bozulmasını erken yakalamak.
**Öncelik: en düşük ("nice to have")** — Dalga 8-10 tamamlanmadan başlanmaz.

### Kapsam dışı kararları
- **Piksel-piksel heatmap YOK.** Hotjar/Clarity benzeri bir kayıt/heatmap katmanı hem ağır bir
  üçüncü parti JS'i, hem KVKK açısından yeni bir aydınlatma yükü (§14) getirir. Yerine sadece
  **eşik tabanlı scroll-depth + saniye cinsinden dwell-time** özet metrikleri toplanır.
- **Harici izleme servisi YOK.** Google Postmaster Tools / MXToolbox entegrasyonu kurulmaz; DNS
  kontrolü host'ta zaten kurulu olan `dig` ile yapılır.
- **DNS kaydı OLUŞTURULMAZ.** SPF, DKIM (`default._domainkey`, `dkim._domainkey`) ve DMARC
  (`p=quarantine; pct=100`) kayıtları `kibusiness.co` için **halihazırda mevcut ve doğrudur**;
  bu dalga yalnızca **regresyon izler**, DNS'e yazma yapmaz.
- **Bounce oranı burada TEKRAR HESAPLANMAZ** — Dalga 8'de toplanır, Dalga 9 panelinde gösterilir.

### Şema kararı — neden yeni tablo (kritik migration detayı)
`reading_events.event_type` kolonu §3'te şu kısıtla tanımlıdır:
```sql
event_type TEXT NOT NULL CHECK (event_type IN ('email_open','email_click','web_view'))
```
SQLite'da:
- `ALTER TABLE ... ADD COLUMN` **desteklenir** (yeni `event_meta TEXT` kolonu eklenebilir),
- ancak **mevcut bir CHECK kısıtı `ALTER TABLE` ile ne düşürülebilir ne değiştirilebilir**
  (`DROP CONSTRAINT` yoktur). Genişletmenin tek yolu, resmi "12 adımlı tablo yeniden yaratma"
  prosedürüdür: yeni tablo yarat → `INSERT INTO ... SELECT` ile veriyi taşı → eski tabloyu düşür →
  yeniden adlandır → indeksleri ve foreign key'leri yeniden kur.

**Karar: (a) şıkkı — yeni `engagement_events` tablosu açılır. `reading_events` TABLOSUNA
DOKUNULMAZ.** Gerekçe:
1. Tablo yeniden yaratma, canlı veri (rıza kanıtı değeri taşıyan okuma geçmişi) üzerinde yapılan
   yıkıcı bir işlemdir; `foreign_keys=ON` altında `DROP TABLE` + rename adımı yanlış sırada
   yapılırsa `reading_events`'e bağlı satırlar sessizce kaybolabilir. Bu risk, "nice to have"
   önceliğindeki bir dalga için kabul edilemez.
2. `schema.sql` her açılışta `executescript` ile çalışıyor (§3); yeniden yaratma prosedürü
   idempotent yazılması zor, `CREATE TABLE IF NOT EXISTS` ise doğası gereği idempotenttir.
3. İki olay ailesinin şekli zaten farklı: `reading_events` ayrık olaylar, `engagement_events`
   sayısal ölçümler (`value_num`) taşır. Ayrı tablo daha temiz ve Dalga 6 öneri algoritmasının
   mevcut SQL'ini **hiç etkilemez** (algoritma değişmez, ağırlıklar aynı kalır).

```sql
-- 9) Etkileşim ölçümleri (scroll-depth / dwell-time)
--    reading_events'ten AYRI tablodur: oradaki event_type CHECK kısıtı SQLite'da
--    ALTER TABLE ile genişletilemez, tabloyu yeniden yaratmak ise canlı veriyi riske atar.
CREATE TABLE IF NOT EXISTS engagement_events (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  subscriber_id  INTEGER REFERENCES subscribers(id) ON DELETE SET NULL,
  edition_issue  INTEGER,
  article_slug   TEXT,
  topic_type     TEXT NOT NULL DEFAULT 'bolge',
  topic_key      TEXT,
  metric         TEXT NOT NULL CHECK (metric IN ('scroll_depth','dwell_time')),
  value_num      INTEGER NOT NULL,   -- scroll_depth: 25|50|75|100 (yüzde)
                                     -- dwell_time  : saniye (0-3600 arası kırpılır)
  channel        TEXT NOT NULL DEFAULT 'web' CHECK (channel IN ('email','web')),
  occurred_at    TEXT NOT NULL DEFAULT (datetime('now')),
  ip_hash        TEXT,
  user_agent     TEXT
);
CREATE INDEX IF NOT EXISTS idx_engagement_sub_time ON engagement_events(subscriber_id, occurred_at);
CREATE INDEX IF NOT EXISTS idx_engagement_topic ON engagement_events(topic_key, metric);
```
`ON DELETE SET NULL` sayesinde Dalga 7'deki `DELETE /me` (KVKK silme hakkı) bu tabloda da doğru
davranır; ayrıca §14'teki 13 aylık saklama temizliği `reading_events` ile **aynı** aylık cron'a
`engagement_events` için bir `DELETE` satırı olarak eklenir.

### Oluşturulacak
- `/opt/ki-ecosystem/apps/Ki_Daily/api/scripts/check_dns_health.sh`

### Değiştirilecek
- `/opt/ki-ecosystem/apps/Ki_Daily/api/schema.sql` — **sonuna** yukarıdaki `engagement_events`
  bloğu eklenir. **`reading_events` tanımına, CHECK kısıtına veya indekslerine DOKUNULMAZ.**
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/track.py` — Dalga 4'ün devamı; yeni endpoint
  `POST /e` (beacon alıcısı). Mevcut `/t` ve `/px.gif` davranışı **değişmez**.
- `/opt/ki-ecosystem/apps/Ki_Daily/generator/templates/base.html` — Dalga 4'teki `sendBeacon`
  deseniyle **tutarlı** iki blok eklenir; mevcut `a.clip-link` handler'ı ve modal mantığı **değişmez**.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/admin_dashboard.py` — Dalga 9 paneline tek bir
  "Scroll / Dwell özeti" bölümü eklenir.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/templates/page_admin_dashboard.html` — aynı bölümün HTML'i.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/review.py` — §14'teki 13 aylık saklama
  temizliğine `engagement_events` için tek `DELETE` satırı. **Öneri algoritması DEĞİŞMEZ.**

### Eklenen endpoint (§4 tablosunun devamı)
| Metot | Yol | Dalga | Açıklama |
|---|---|---|---|
| POST | `/e` | 11 | `sendBeacon` alıcısı: `{metric,value,issue,slug,topic}` → `engagement_events`. Her zaman 204 |

`POST /e` **hiçbir koşulda 5xx dönmez** (Dalga 4'teki `/t` felsefesi): doğrulama başarısızsa,
DB yazımı hata verirse bile `204 No Content` döner. Doğrulama:
`metric ∈ {scroll_depth, dwell_time}`, `scroll_depth` için `value ∈ {25,50,75,100}`,
`dwell_time` için `0 <= value <= 3600` (üstü kırpılır), `slug` yalnız `[a-z0-9-]`.
Oturum cookie'si varsa `subscriber_id` ondan alınır; yoksa `NULL` (anonim) yazılır — Dalga 4'teki
`web_view` davranışının aynısı. IP asla düz yazılmaz, `privacy.ip_hash()` kullanılır.

### `base.html`'e eklenecek istemci mantığı (yeni kütüphane YOK, saf tarayıcı API'leri)
```html
<script>
(function () {
  try {
    var slug  = document.body.dataset.slug  || '';
    var topic = document.body.dataset.topic || '';
    var issue = document.body.dataset.issue || '';
    if (!slug) return;
    var send = function (metric, value) {
      try {
        navigator.sendBeacon('/app-api/e', new Blob(
          [JSON.stringify({metric: metric, value: value, issue: issue, slug: slug, topic: topic})],
          {type: 'application/json'}));
      } catch (e) { /* takip hatası kullanıcıyı asla etkilemez */ }
    };

    // 1) Scroll-depth — IntersectionObserver, her eşik için TEK SEFER
    var fired = {};
    [25, 50, 75, 100].forEach(function (pct) {
      var m = document.createElement('div');
      m.style.cssText = 'position:absolute;width:1px;height:1px;pointer-events:none;left:0;top:' + pct + '%';
      document.body.appendChild(m);
      new IntersectionObserver(function (entries, obs) {
        if (entries[0].isIntersecting && !fired[pct]) { fired[pct] = 1; send('scroll_depth', pct); obs.disconnect(); }
      }).observe(m);
    });

    // 2) Dwell-time — sekme gizlenince veya sayfa kapanınca, TEK SEFER
    var t0 = Date.now(), sent = false;
    var flush = function () {
      if (sent) return; sent = true;
      send('dwell_time', Math.min(3600, Math.round((Date.now() - t0) / 1000)));
    };
    document.addEventListener('visibilitychange', function () { if (document.hidden) flush(); });
    window.addEventListener('pagehide', flush);
    window.addEventListener('beforeunload', flush);
  } catch (e) { /* sessizce geç — sayfa her koşulda normal çalışsın */ }
})();
</script>
```
`data-slug` / `data-topic` / `data-issue` attribute'ları Dalga 4'te `build.py`'de zaten üretiliyor;
burada yalnız `<body>` etiketine taşınırlar. **Progressive enhancement zorunlu:** JS hata verirse,
`IntersectionObserver` desteklenmiyorsa veya beacon başarısızsa sayfa bugünkü haliyle çalışmaya
devam eder — hiçbir içerik gizlenmez, hiçbir tıklama engellenmez.

### Panele eklenen özet SQL (Dalga 9'un devamı)
```sql
-- Son 30 gün: bölge bazlı ortalama scroll derinliği ve ortalama okuma süresi
SELECT topic_key,
       ROUND(AVG(CASE WHEN metric='scroll_depth' THEN value_num END), 1) AS ort_scroll_yuzde,
       ROUND(AVG(CASE WHEN metric='dwell_time'  THEN value_num END), 1) AS ort_sure_sn,
       COUNT(*)                                                          AS olcum_sayisi
  FROM engagement_events
 WHERE occurred_at >= datetime('now','-30 days')
   AND topic_key IS NOT NULL
 GROUP BY topic_key
 ORDER BY ort_sure_sn DESC;
```

### `check_dns_health.sh` (günlük cron)
```bash
#!/bin/bash
# DNS regresyon izleyicisi. Kayıt OLUŞTURMAZ, yalnız varlığını doğrular.
DOMAIN=kibusiness.co
FAIL=0
chk() { # $1=etiket $2=sorgu adı $3=beklenen desen
  OUT=$(dig +short TXT "$2" | tr -d '"')
  if echo "$OUT" | grep -qi "$3"; then echo "[dns] OK   $1: $OUT"
  else echo "[dns] FAIL $1: beklenen '$3' bulunamadı (çıktı: '${OUT:-BOŞ}')"; FAIL=1; fi
}
chk "SPF"   "$DOMAIN"                      "v=spf1"
chk "DKIM1" "default._domainkey.$DOMAIN"   "v=DKIM1"
chk "DKIM2" "dkim._domainkey.$DOMAIN"      "v=DKIM1"
chk "DMARC" "_dmarc.$DOMAIN"               "v=DMARC1"
[ "$FAIL" -eq 0 ] && echo "[dns] tüm kayıtlar sağlam" || echo "[dns] UYARI: en az bir kayıt eksik/bozuk"
exit "$FAIL"
```
Cron (host crontab'a, mevcut satırlar korunarak):
```
40 6 * * * /bin/bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/check_dns_health.sh >> /opt/ki-ecosystem/apps/Ki_Daily/api/data/dns_health.log 2>&1
```

### Kabul kriterleri (GERÇEK ÇALIŞTIRMA)
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily && docker compose up -d --build api

# 1) Yeni tablo oluştu, reading_events BOZULMADI (en kritik kontrol)
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print('tablolar:',sorted(r[0] for r in c.execute(\"select name from sqlite_master where type='table'\")))
print('reading_events DDL:',list(c.execute(\"select sql from sqlite_master where name='reading_events'\"))[0][0])"
# 'engagement_events' listede OLMALI
# reading_events DDL'inde CHECK (event_type IN ('email_open','email_click','web_view')) AYNEN durmalı

# 2) reading_events verisi KAYBOLMADI
docker exec kidaily-api python -c "
import sqlite3;print('reading_events satır:',list(sqlite3.connect('/app/data/kidaily.db').execute('select count(*) from reading_events')))"
# Dalga 10 sonundaki sayıya EŞİT veya daha büyük olmalı (kesinlikle 0'a düşmemeli)

# 3) Açılış idempotent (iki kez restart)
docker compose restart api && sleep 3 && docker compose restart api && sleep 3
docker logs kidaily-api 2>&1 | grep -ci "already exists\|duplicate column\|traceback"   # 0

# 4) POST /e çalışıyor ve her zaman 204
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/e \
  -H 'Content-Type: application/json' \
  -d '{"metric":"scroll_depth","value":50,"issue":8,"slug":"test-slug","topic":"Türkiye"}'   # 204
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/e \
  -H 'Content-Type: application/json' \
  -d '{"metric":"dwell_time","value":42,"issue":8,"slug":"test-slug","topic":"Türkiye"}'     # 204

# 5) BOZUK girdi de 204 dönmeli, satır YAZILMAMALI
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/e \
  -H 'Content-Type: application/json' -d '{"metric":"heatmap","value":99999}'   # 204
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/e \
  -H 'Content-Type: application/json' -d 'bu json degil'                        # 204
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(
 'select metric,value_num,topic_key,subscriber_id,ip_hash from engagement_events order by id desc limit 5')))"
# sadece scroll_depth/50 ve dwell_time/42 satırları; 'heatmap' OLMAMALI

# 6) IP düz kaydedilmiyor
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select ip_hash from engagement_events limit 3')))"
# hash; nokta içeren bir IP OLMAMALI

# 7) Site tarafı — beacon var, modal BOZULMADI
python3 generator/build.py generator/incoming/2026-09-03-akşam.json --force
grep -c "app-api/e" dist/index.html          # >=1
grep -c "IntersectionObserver" dist/index.html   # >=1
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/    # 200
# Tarayıcıda daily.kibusiness.co aç: bir habere tıkla → modal AÇILMALI;
# sayfayı aşağı kaydır → DevTools > Network'te /app-api/e beacon'ları görünmeli;
# sekmeyi değiştir → dwell_time beacon'ı gitmeli.
docker exec kidaily-api python -c "
import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(
 \"select metric,value_num,count(*) from engagement_events group by 1,2\")))"

# 8) Dalga 9 paneline özet eklendi mi
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/dashboard > /tmp/dash2.html
grep -ci "scroll\|okuma süresi" /tmp/dash2.html    # >=1
grep -ci "chart.js\|cdn\." /tmp/dash2.html          # 0

# 9) DNS izleyici
bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/check_dns_health.sh ; echo "exit=$?"
# 4 satır "[dns] OK ..." + "tüm kayıtlar sağlam" + exit=0
# Negatif test: script içindeki DOMAIN'i geçici olarak var-olmayan bir alan adıyla değiştir → exit=1
crontab -l | grep -c check_dns_health.sh    # 1

# 10) Dalga 6 öneri algoritması ETKİLENMEDİ
TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -X POST https://daily.kibusiness.co/app-api/internal/run-monthly-review -H "X-Internal-Token: $TOKEN"
# {"ok":true,...} — hata OLMAMALI
```

### Haiku görev tanımı (kopyala-yapıştır)
> `PLAN_ABONE_SISTEMI.md` **Dalga 11 (§20)** bölümünü uygula. **EN KRİTİK KISIT:
> `reading_events` tablosuna KESİNLİKLE DOKUNMA** — CHECK kısıtını genişletmeye çalışma, tabloyu
> yeniden yaratma, `DROP TABLE` / `INSERT INTO ... SELECT` / rename prosedürünü **UYGULAMA**.
> SQLite'da mevcut bir CHECK kısıtı `ALTER TABLE` ile değiştirilemez ve tabloyu yeniden yaratmak canlı
> okuma verisini riske atar; plan bu yüzden **yeni ve ayrı `engagement_events` tablosu** açmayı
> kararlaştırdı. Bu tabloyu `schema.sql`'in **sonuna** `CREATE TABLE IF NOT EXISTS` + iki
> `CREATE INDEX IF NOT EXISTS` olarak ekle, başka hiçbir tablo tanımını değiştirme; art arda iki
> `docker compose restart api` sonrası tek bir hata satırı bile çıkmamalı ve
> `select count(*) from reading_events` sonucu düşmemeli.
> `POST /e` endpoint'ini **mevcut `api/app/routers/track.py`** içine ekle; yeni router dosyası açma,
> `/t` ve `/px.gif` davranışını değiştirme. `/e` **hiçbir koşulda 5xx dönmesin**, geçersiz girdi dahil
> her zaman `204` dönsün ve geçersiz girdide DB'ye satır yazmasın (`metric` beyaz listesi,
> `scroll_depth ∈ {25,50,75,100}`, `dwell_time` 0-3600 kırpma, `slug` yalnız `[a-z0-9-]`). IP'yi asla
> düz yazma, `privacy.ip_hash()` kullan. `generator/templates/base.html`'e planda verilen script
> bloğunu **olduğu gibi** ekle; mevcut `a.clip-link` handler'ına, modal mantığına veya ki-player
> script'lerine **DOKUNMA** — JS hata verse bile sayfa bugünkü haliyle çalışmalı. Dalga 9 paneline
> yalnız tek bir "Scroll / Dwell özeti" bölümü ekle, harici CDN veya grafik kütüphanesi kullanma.
> `check_dns_health.sh` DNS kaydı **OLUŞTURMAZ, DEĞİŞTİRMEZ** — yalnız `dig` ile varlık doğrular;
> SPF/DKIM/DMARC kayıtları zaten mevcut ve doğrudur. Cron satırlarını host crontab'a `crontab -l`
> çıktısını KORUYARAK ekle. Bitirince kabul kriterlerindeki **10 adımın hepsini gerçekten çalıştır**;
> özellikle 1-2. adımdaki `reading_events` bütünlük kontrolünü ve 7. adımdaki tarayıcı doğrulamasını
> atlama.

---

## 21. Dalga Özeti (güncel — Dalga 1-11)

| # | Konu | Ana çıktı | Site riski | Öncelik |
|---|---|---|---|---|
| 1 | Backend iskeleti | `/app-api/health` çalışıyor, şema kurulu | Yok (ek servis) | Kritik yol |
| 2 | Abonelik + double opt-in | Kendi abone DB'miz, form yeni API'de | Düşük (form JS) | Kritik yol |
| 3 | Gönderim motoru | **Haberler gerçekten gidiyor** | Düşük (build'e 1 satır) | Kritik yol |
| 4 | Okuma/tıklama takibi | `reading_events` doluyor | Düşük (modal handler) | Yüksek |
| 5 | Magic-link + kişiselleştirme | Giriş + "sadece istediğim haberler" | Orta (base.html JS) | Yüksek |
| 6 | Aylık öneri | Rızalı tercih iyileştirme | Yok | Orta |
| 7 | Migrasyon + n8n kapatma | Tek sistem, KVKK tamam | Yok | Orta |
| 8 | **Bounce yakalama** | IMAP polling → `status='bounced'`, liste kendini temizler | Yok (yalnız script + cron) | **En yüksek (8-11 içinde)** |
| 9 | **Admin dashboard** | Owner paneli: abone/bounce/bölge metrikleri, `sessions.is_admin` | Yok (yeni endpoint) | Yüksek |
| 10 | **E-posta ayar paneli** | `admin_settings` + mail göndermeden canlı önizleme | Yok (e-posta şablonu) | Orta |
| 11 | **Scroll/dwell + DNS izleme** | `engagement_events` + günlük DNS regresyon kontrolü | Düşük (base.html JS) | Düşük ("nice to have") |

**Kritik yol:** Dalga 1 → 2 → 3 owner'ın asıl şikayetini (haberler dağıtılmıyor) çözer.
Dalga 4-6 kişiselleştirme katmanı. Dalga 7 temizlik.

**Ek dalgaların bağımlılıkları:**
- Dalga 8, **Dalga 3'ten sonra** yapılabilir (gönderim olmadan bounce olmaz). Dalga 4-7'yi beklemez.
- Dalga 9, **Dalga 5'e bağlıdır** (magic-link + `sessions` tablosu) ve bounce oranı için **Dalga 8'e**.
- Dalga 10, **Dalga 9'a bağlıdır** (admin auth'unu yeniden kullanır) ve Dalga 3'e (`email_digest.html`).
- Dalga 11, **Dalga 4 ve 9'a bağlıdır**; en son yapılır, hiçbir dalga onu beklemez.

**Ek dalgaların ortak sabitleri:** yeni container yok (hepsi `kidaily-api` içinde), yeni Python paketi
yok (`requirements.txt` §5'teki haliyle kalır), yeni kimlik mekanizması yok (magic-link + `is_admin`),
harici JS/CSS CDN'i yok, harici izleme servisi yok, DNS'e yazma yok.
