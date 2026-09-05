# Ki Daily — Abone Sistemi: 5 Büyük Dalgaya Konsolide Uygulama Planı

> Durum: ONAYLANMIŞ PLAN (auto mode), **PLAN_ABONE_SISTEMI.md'nin (11 dalga, §0-§21) konsolidasyonu**.
> Bu dosya `PLAN_ABONE_SISTEMI.md`'yi **değiştirmez, silmez** — onu referans alarak 11 dalgayı
> bağımlılık sırasına sadık kalarak **en fazla 5 "büyük dalga"** halinde yeniden gruplar.
> Amaç: her büyük dalganın tek bir Haiku ajanı oturumunda gerçek çalıştırmayla doğrulanabilecek
> büyüklükte olması. Mimari sabitler (§0-K1..K6 — SQLite, ORM yok, HMAC token, `BackgroundTasks`,
> magic-link/parola yok, yeni container yok) sorgulanmadan aynen uygulanır.
> Kaynak: Fable 5.1 analiz + konsolidasyon (2026-09-05).
> Hedef repo kökü: `/opt/ki-ecosystem/apps/Ki_Daily/`

---

## 0. Neden konsolidasyon ve neden bu gruplama

Orijinal plan 11 dalga tanımlıyor (§6-§12 = Dalga 1-7 onaylanmış temel plan; §17-§20 = Dalga 8-11
sonradan eklenen bounce/admin/e-posta ayarı/scroll-dwell+DNS). 11 ayrı Haiku oturumu yerine, birbirine
zaten sıkı bağımlı olan çiftleri/üçlüleri tek oturumda birleştirerek 5 büyük dalgaya indiriyoruz.
Gruplama saf bağımlılık grafiğinden çıkıyor — hiçbir büyük dalga, içindeki alt-dalgaların
bağımlılıklarını ihlal etmiyor.

### Eşleme tablosu

| Eski Dalga (§) | Konu | Yeni Büyük Dalga | Neden bu grupta |
|---|---|---|---|
| 1 (§6) | Backend iskeleti | **A** | Her şeyin önkoşulu, en başta |
| 2 (§7) | Abonelik + double opt-in | **A** | Dalga 1'in şemasına/servisine dokunur, ilk demo A'nın sonunda tamamlanır |
| 3 (§8) | Gönderim motoru | **B** | Dalga 2'nin `subscribers`/token altyapısına bağımlı |
| 4 (§9) | Okuma/tıklama takibi | **B** | Dalga 3'ün digest linklerini takip token'ıyla donatır — aynı oturumda mantıklı |
| 5 (§10) | Magic-link + kişiselleştirme | **C** | Dalga 2'nin token mekanizmasını kullanır; kişiselleştirilmiş gönderim Dalga 3'e (B) dokunur |
| 6 (§11) | Aylık tercih önerisi | **C** | Dalga 4'ün (B) `reading_events` verisine bağımlı; C'nin ikinci yarısı |
| 8 (§17) | Bounce yakalama | **D** | Dalga 3'ün (B) `send_log`/gönderim altyapısına bağımlı |
| 9 (§18) | Admin dashboard | **D** | Dalga 5'in (C) `sessions`/auth'una VE Dalga 8'in (D, aynı grup) bounce verisine bağımlı |
| 7 (§12) | Migrasyon + n8n kapatma | **E** | Dalga 2-6'nın (A-C) TAMAMI bitmeden yapılamaz (bkz. §1 eleştiri) — en sona |
| 10 (§19) | E-posta ayar paneli | **E** | Dalga 9'un (D) admin auth'unu yeniden kullanır |
| 11 (§20) | Scroll/dwell + DNS izleme | **E** | Dalga 4'ün (B) üzerine ek, düşük öncelik, Dalga 9'un (D) paneline de dokunur |

**Sıra:** A → B → C → D → E (bağımlılık grafiğiyle birebir uyumlu, aşağıda §1'de doğrulanmıştır).

---

## 1. Taslak eleştirisi (kullanıcının önerdiği A-E taslağı üzerinden)

Kullanıcının önerdiği taslak (A=1+2, B=3+4, C=5+6, D=8+9, E=7+10+11) **doğru** — aşağıdaki üç
noktayı doğrulayıp netleştiriyorum, değişiklik gerekmedi:

1. **E içindeki Dalga 7 (migrasyon) gerçekten Dalga 2-6 bitmeden yapılamaz mı?** Evet, kesin.
   Dalga 7'nin kabul kriterleri `/app-api/me/export` ve `DELETE /me` gibi Dalga 5 (C) auth'una,
   `subscriber_preferences`/`reading_events` gibi Dalga 4-6 (B-C) verisine ve n8n'den aktarılan
   abonelerin **gerçek bir digest** alıp almadığının doğrulanmasına (Dalga 3, B) bağımlıdır. E,
   zaten sondaki grup olduğu için bu bağımlılık **otomatik olarak** karşılanıyor — E'yi ayrıca
   bölmeye gerek yok, sadece E'nin İÇİNDE alt-sıra önemli: **7 önce, sonra 10, sonra 11** (10 ve 11
   D'deki admin panelini genişletiyor; 7 ise n8n'i kapatıp KVKK uçlarını açıyor — mantıksal olarak
   "önce eski sistemi kapat/veriyi taşı, sonra panele son rötuşları ekle" sırası daha temiz).
2. **Her büyük dalga tek oturumda kodlanabilir mi?** A, B, C, D iki eski dalgayı birleştiriyor —
   bu, orijinal plandaki tek-dalga kabul kriter sayısının (7-10 madde) yaklaşık iki katı (14-18
   madde) demek; kabul edilebilir ama Haiku'ya verilen görev tanımında **"önce alt-bölüm 1'i bitir
   ve doğrula, SONRA alt-bölüm 2'ye geç"** sırası açıkça yazılmalı (aşağıdaki her büyük dalganın
   Haiku görev tanımında bu var). E, üç eski dalgayı birleştiriyor (7+10+11) — bu en büyük parça,
   ama bağımlılık grafiği E'yi daha fazla bölmeye izin vermiyor (11, hem B hem D'ye bağımlı olduğu
   için D'den önce hiçbir gruba giremez; dolayısıyla 5 büyük dalga sınırı içinde 7/10/11 zorunlu
   olarak aynı son grupta toplanır). Bunu telafi etmek için E'nin Haiku görev tanımında üç
   alt-bölümün **sırayla ve her birinin kendi kabul kriterleriyle** bitirilmesi şart koşulur.
3. **D (admin dashboard) gerçekten C'den (magic-link) SONRA mı gelmeli?** Evet — Dalga 9'un
   `is_admin` bayrağı Dalga 5'teki `/auth/callback` session INSERT'üne eklenir; C bitmeden D'nin
   auth'u çalışmaz. Ayrıca D içindeki Dalga 9, aynı grup içindeki Dalga 8'in bounce verisini panelde
   gösterir — bu yüzden D'nin içinde de **8 önce, 9 sonra** sırası korunmalı.

Sonuç: taslak olduğu gibi kabul edildi, sadece her büyük dalganın **iç sırası** ve Haiku görev
tanımlarındaki "önce X'i bitir, doğrula, sonra Y'ye geç" talimatı netleştirildi.

---

## 2. Ortak mimari sabitler (tüm büyük dalgalar için, PLAN_ABONE_SISTEMI.md §1, §2, §5'ten)

Bunlar sorgulanmaz, her büyük dalgada aynen geçerlidir:

- **K1:** Parola yok. Giriş HMAC imzalı magic-link ile (`api/app/tokens.py`, tek mekanizma dört
  kullanım: confirm/login/unsubscribe/review/track).
- **K3:** Konu ekseni yalnız `bolge` (kolon adı ileriye dönük `topic_type`+`topic_key`).
- **K4:** n8n aşamalı kapatılır, tamamen devre dışı bırakma yalnız Büyük Dalga E'de.
- **K5:** SQLite (`api/data/kidaily.db`, WAL), Postgres'e bağlanılmaz.
- **K6:** ORM/migration aracı/kuyruk yok; şema `schema.sql` + `executescript` (`IF NOT EXISTS`);
  gönderim `BackgroundTasks` + tek thread'lik döngü.
- Dosya yerleşimi PLAN_ABONE_SISTEMI.md §5'teki ağaçla **birebir aynı** — `api/app/routers/*.py`,
  `api/templates/*.html`, `generator/notify.py`. Yeni container açılmaz; Dalga 8-11 mevcut
  `kidaily-api` container'ına eklenir.
- Mimari diyagram, prefix seçimi (`/app-api/`), credential dosyaları (`/opt/credentials/kidaily-mail.env`,
  `/opt/credentials/kidaily-api.env`) PLAN_ABONE_SISTEMI.md §2'de tanımlandığı gibi kullanılır —
  tekrar üretilmez.
- Veri şeması **tek dosyada** (`api/schema.sql`) birikir: Büyük Dalga A'da PLAN_ABONE_SISTEMI.md
  §3'teki 7 tablonun TAMAMI tek seferde yaratılır (ileride hiçbir tabloya `ALTER` gerekmeyecek
  şekilde — bu, orijinal planın kendi kararıdır ve korunur). Büyük Dalga D ve E'de yalnız
  `sessions.is_admin` kolonu (idempotent `_ensure_column` yardımcısıyla) ve iki yeni tablo
  (`admin_settings`, `engagement_events`, ikisi de `CREATE TABLE IF NOT EXISTS`) eklenir.

---

## 3. Büyük Dalga A — Backend İskeleti + Abonelik (eski Dalga 1+2)

### Kapsam
Çalışan FastAPI servisi + SQLite şeması ayakta, nginx proxy kurulu; abonelik akışı (double opt-in +
token'lı çıkış) çalışıyor; site formu n8n yerine kendi API'mize gidiyor. **İlk gerçek demo noktası:**
bir kullanıcı siteden abone olabilir, onay maili alır, tıklar, `active` olur, isterse çıkar.

### Oluşturulacak dosyalar
```
api/Dockerfile
api/requirements.txt
api/schema.sql                          (PLAN_ABONE_SISTEMI.md §3 — 7 tablonun TAMAMI, tek seferde)
api/app/__init__.py
api/app/config.py
api/app/db.py
api/app/main.py
api/app/tokens.py
api/app/privacy.py
api/app/mailer.py
api/app/routers/__init__.py
api/app/routers/health.py
api/app/routers/subs.py
api/templates/email_confirm.html
api/templates/page_layout.html
api/templates/page_message.html
api/templates/page_unsubscribe.html
api/data/.gitkeep
/opt/credentials/kidaily-api.env         (mod 600)
```

### Değiştirilecek dosyalar
- `docker-compose.yml` — yeni `api` servisi (PLAN_ABONE_SISTEMI.md §6, "Değiştirilecek dosyalar" bloğu, birebir).
- `nginx.conf` — `/app-api/` proxy bloğu (§6, aynı yer).
- `.gitignore` — `api/data/`, `*.env`, `api/**/__pycache__/`.
- `generator/templates/base.html` — abone formu fetch URL'si + başarı mesajı + KVKK checkbox (§7).

### Şema ve token tasarımı
PLAN_ABONE_SISTEMI.md §3'ten birebir kopyalanır: `subscribers`, `subscriber_preferences`,
`reading_events`, `digest_optin_reviews`, `sessions`, `used_tokens`, `send_jobs`, `send_log` — tüm
`CREATE TABLE IF NOT EXISTS` + indeksler tek `schema.sql` dosyasında. Token formatı:
```
<base64url(payload_json)>.<base64url(hmac)>
payload_json = {"p":"confirm|login|unsubscribe|review|track","s":<subscriber_id>,"e":<unix_exp>,"n":"<8 hex nonce>"}
```
E-posta URL'de asla düz taşınmaz. `confirm`/`login`/`review` tek kullanımlık (`used_tokens`);
`unsubscribe` süresiz çok-kullanımlık; `track` süresiz salt-okuma.

### API yüzeyi (bu dalgada açılanlar)
| Metot | Yol | Açıklama |
|---|---|---|
| GET | `/health` | `{"status":"ok","db":"ok","version":"..."}` |
| POST | `/subscribe` | `{email}` → pending + onay maili, her zaman 200 |
| GET | `/confirm/{token}` | Double opt-in onayı → `active` |
| GET/POST | `/unsubscribe/{token}` | GET=onay sayfası, POST=gerçek çıkış |

### Kabul kriterleri (GERÇEK ÇALIŞTIRMA — önce alt-bölüm 1 [Dalga 1], sonra alt-bölüm 2 [Dalga 2])

**Alt-bölüm 1 — İskelet:**
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
docker compose up -d --build
docker ps --filter name=kidaily-api --format '{{.Status}}'      # "Up ..."
docker exec kidaily-website wget -qO- http://api:8000/health    # {"status":"ok","db":"ok",...}
curl -s https://daily.kibusiness.co/app-api/health
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/                          # 200
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/api/latest.json           # 200
ls -l api/data/kidaily.db
docker exec kidaily-api python -c "import sqlite3;print(sorted(r[0] for r in sqlite3.connect('/app/data/kidaily.db').execute(\"select name from sqlite_master where type='table'\")))"
# tüm 8 (7 iş tablosu + schema_meta) tablo görünmeli
docker logs kidaily-api 2>&1 | tail -20      # traceback OLMAMALI
```

**Alt-bölüm 2 — Abonelik:**
```bash
curl -s -X POST https://daily.kibusiness.co/app-api/subscribe -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select id,email,status,consent_text_version from subscribers')))"
docker logs kidaily-api 2>&1 | grep -i "confirm mail sent"     # gerçek mail — gelen kutusundan tıkla
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select status,confirmed_at from subscribers')))"   # active
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/confirm/<AYNI_TOKEN>"   # 400 (replay)
curl -s -X POST https://daily.kibusiness.co/app-api/subscribe -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'   # yine 200, YENİ mail YOK
curl -s "https://daily.kibusiness.co/app-api/unsubscribe/<UNSUB_TOKEN>" | grep -i "onayl"          # GET = onay sayfası
curl -s -X POST "https://daily.kibusiness.co/app-api/unsubscribe/<UNSUB_TOKEN>" -o /dev/null -w '%{http_code}\n'   # 200
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select status from subscribers')))"   # unsubscribed
python3 generator/build.py generator/incoming/2026-09-03-akşam.json --force
grep -c "n8n.kibusiness.co" dist/index.html    # 0
grep -c "/app-api/subscribe" dist/index.html   # >=1
```

### Haiku görev tanımı
> `PLAN_KONSOLIDE_5_DALGA.md` dosyasının **Büyük Dalga A** bölümünü uygula; ayrıntı için
> `PLAN_ABONE_SISTEMI.md` **§6 (Dalga 1)** ve **§7 (Dalga 2)**'yi birebir referans al. İki alt-bölüm
> halinde ilerle: ÖNCE §6'daki iskeleti kur ve "Alt-bölüm 1" kabul kriterlerinin tamamını gerçekten
> çalıştırıp doğrula; ANCAK ondan sonra §7'deki abonelik akışına geç ve "Alt-bölüm 2" kriterlerini
> çalıştır. `api/schema.sql` içeriğini §3'ten birebir al — tüm 7 tablo TEK SEFERDE oluşturulacak,
> sonraki büyük dalgalarda (D, E) yalnız `_ensure_column`/yeni tablo ile genişletilecek, bu dalgada
> hiçbir tabloyu eksik bırakma. `tokens.py` §3 "Token tasarımı" formatına (HMAC-SHA256, base64url,
> purpose kontrolü, `used_tokens` replay engeli) birebir uysun. `mailer.py` gönderim hatasını yutsun
> (`logging.exception`, `False` dön, 500 verme). `generator/templates/base.html`'de SADECE fetch
> URL'si, başarı mesajı ve KVKK checkbox'ı değişsin — modal/ki-player script'lerine dokunma.
> `/opt/credentials/kidaily-api.env`'i `openssl rand -hex 32`/`-hex 24` ile üret, `chmod 600` yap.
> Bitirince HER İKİ alt-bölümün kabul kriterlerini gerçekten çalıştır (gerçek gelen kutusunda onay
> mailini gör, linke tıkla) ve çıktıları raporla — sadece syntax kontrolü yeterli DEĞİL.

---

## 4. Büyük Dalga B — Gönderim Motoru + Okuma/Tıklama Takibi (eski Dalga 3+4)

### Kapsam
Owner'ın asıl şikayeti burada çözülür: yeni sayı üretilince abonelere **gerçek digest** e-postası
otomatik gider. Aynı oturumda, digest linkleri takip token'ıyla donatılıp `reading_events` doldurulmaya
başlar (kişiye bağlı bölge ilgisi verisi — Dalga 5-6'nın önkoşulu).

### Oluşturulacak
```
generator/notify.py
api/app/routers/send.py
api/app/routers/track.py
api/templates/email_digest.html
```

### Değiştirilecek
- `generator/build.py` — `main()` sonunda (yalnız `skipped=False` iken) `notify.notify_edition_published(edition)`.
- `generator/notion_sync.py` — aynı çağrı kendi akışında.
- `generator/templates/base.html` — `a.clip-link` handler'ına `navigator.sendBeacon('/app-api/t?...&web=1')` (modal davranışı değişmez).
- `generator/build.py` — makale linklerine `data-slug`/`data-topic` attribute'ları.

### Mantık (PLAN_ABONE_SISTEMI.md §8, §9'dan)
- `POST /internal/edition-published` (`X-Internal-Token` zorunlu) → `send_jobs` (`UNIQUE(edition_issue)`, idempotent — cron günde 3 kez çalışıyor).
- İçerik `{SITE_BASE}/api/{issue}.json`'dan HTTP ile çekilir.
- `BackgroundTasks` gönderim döngüsü, `send_log` (`UNIQUE(job_id,subscriber_id)`) ile tekil gönderim.
- `notify.py` **asla build'i çökertmez** — tüm ağ çağrısı `try/except Exception`, hata yalnız stderr.
- `/t` her koşulda 302 döner (bozuk token dahil, olay yazılmaz); IP asla düz yazılmaz (`privacy.ip_hash()`).
- `/px.gif` → `email_open` olayı. `email_click` ağırlığı ileride (Dalga C) 3, `web_view` 2, `email_open` 0.

### Kabul kriterleri (önce alt-bölüm 1 [gönderim], sonra alt-bölüm 2 [takip])

**Alt-bölüm 1 — Gönderim:**
```bash
docker compose up -d --build api
TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -X POST https://daily.kibusiness.co/app-api/internal/edition-published -H "X-Internal-Token: $TOKEN" -H 'Content-Type: application/json' -d '{"issue":8,"date":"2026-09-03","date_display":"3 Eylül 2026","url":"https://daily.kibusiness.co/sayi/8.html"}'
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/internal/edition-published -H 'Content-Type: application/json' -d '{"issue":8}'    # 401
curl -s -X POST ... (aynı body)   # {"already_queued":true} — YENİ MAİL YOK
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');print(list(c.execute('select edition_issue,status,total,sent,failed from send_jobs')));print(list(c.execute('select subscriber_id,status,detail from send_log')))"
# GELEN KUTUSU (zorunlu, gözle): konu, manşet+bölümler+özetler VAR, "Devamını oku" doğru, unsubscribe href=metin
python3 generator/build.py generator/incoming/2026-09-03-sabah.json --force
docker compose stop api; python3 generator/build.py generator/incoming/2026-09-02.json --force; echo "exit=$?"; docker compose start api   # exit=0
```

**Alt-bölüm 2 — Takip:**
```bash
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' "https://daily.kibusiness.co/app-api/t?tk=<TOKEN>&issue=8&slug=sayi-8-tmo-dan-rekor-sezon-12-1-milyon-ton-alim&topic=T%C3%BCrkiye"   # 302
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select subscriber_id,event_type,topic_key,article_slug,channel from reading_events order by id desc limit 5')))"
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/t?tk=bozuk&issue=8&slug=x"   # 302, olay YAZILMAZ
curl -s -o /dev/null -w '%{http_code} %{content_type}\n' "https://daily.kibusiness.co/app-api/px.gif?tk=<TOKEN>&issue=8"   # 200 image/gif
curl -s https://daily.kibusiness.co/ | grep -c "sendBeacon"     # >=1
docker exec kidaily-api python -c "import sqlite3;r=list(sqlite3.connect('/app/data/kidaily.db').execute('select ip_hash from reading_events limit 3'));print(r)"   # hash, IP YOK
# Tarayıcıda daily.kibusiness.co aç, habere tıkla → modal AÇILMALI (bozulmadı)
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **§8 (Dalga 3)** ve **§9 (Dalga 4)**'ü sırayla uygula. ÖNCE gönderim
> motorunu bitir ve "Alt-bölüm 1" kriterlerini gerçekten çalıştır (5. adımdaki gelen kutusu kontrolünü
> gözle yap), SONRA takip sistemine geç. `notify.py` build'i **asla** çökertmez — tüm ağ çağrısı
> `try/except Exception` içinde, hata yalnız stderr. `build.py`/`notion_sync.py`'de sadece tek satır
> ekle, refactor yapma. `email_digest.html` gerçek digest olsun (manşet + BOLGE_ORDER sırasıyla bölüm
> başlığı+özet+link), footer unsubscribe linkinin href'i ile görünen metni AYNI olsun. `send_jobs`/
> `send_log` UNIQUE kısıtlarına güvenerek idempotency sağla. `/t` hiçbir koşulda 5xx dönmesin, slug'ı
> doğrula (`[a-z0-9-]`, açık yönlendirme olmasın), IP'yi `privacy.ip_hash()` ile yaz. `base.html`'de
> sadece `sendBeacon` satırını ekle, modal mantığını değiştirme. Her iki alt-bölümün kabul
> kriterlerinin TAMAMINI gerçekten çalıştır ve çıktıları raporla.

---

## 5. Büyük Dalga C — Magic-Link Girişi + Kişiselleştirme + Aylık Öneri (eski Dalga 5+6)

### Kapsam
Owner'ın "kendi hesabıyla giriş yaparsa sadece istediği haberleri görsün" talebi + "ayda bir kullanım
geçmişine göre tercih iyileştirme önerisi" talebi. Kullanıcı hesabı ve akıllı öneri katmanı burada
tamamlanır.

### Oluşturulacak
```
api/app/routers/auth.py
api/app/routers/me.py
api/app/routers/review.py
api/templates/email_login.html
api/templates/page_account.html
api/templates/email_review.html
api/templates/page_review.html
api/scripts/run_monthly_review.sh
```

### Değiştirilecek
- `generator/templates/base.html` — "Hesabım/Tercihlerim" linki + `fetch('/app-api/me')` ile progressive-enhancement gizleme.
- `api/app/routers/send.py` — `personalize=1` abonelerde `dont_want` bölgeler çıkarılır, hiç haber kalmazsa `send_log.status='skipped'`.
- Host crontab — `0 9 1 * * ... run_monthly_review.sh` (mevcut satırlar korunarak).

### Tasarım kararları (PLAN_ABONE_SISTEMI.md §10, §11'den)
- Magic-link TTL 15 dk tek kullanımlık; session cookie `kid_sess`, `HttpOnly; Secure; SameSite=Lax; Max-Age=15552000`.
- `/auth/login` kayıtsız e-posta için de 200 döner (enumeration engeli).
- Kişiselleştirme istemci tarafı CSS gizleme ile (SPA yok); JS/oturum yoksa site bugünkü gibi çalışır.
- Öneri algoritmasü: `email_click`=3, `web_view`=2, `email_open`=0 ağırlık; toplam skor <5 → öneri yok;
  bölge payı >=%30 ve >=3 olay → `want`; 30 gün sıfır olay → `dont_want` (ANCAK `explicit` tercihle
  çelişiyorsa önerilmez); en fazla 3 `want`+2 `dont_want`. `explicit` tercihler asla otomatik ezilmez.

### Kabul kriterleri (önce alt-bölüm 1 [auth+kişiselleştirme], sonra alt-bölüm 2 [aylık öneri])

**Alt-bölüm 1:**
```bash
docker compose up -d --build api
curl -s -X POST https://daily.kibusiness.co/app-api/auth/login -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'   # {"ok":true}
curl -s -c /tmp/c.txt "https://daily.kibusiness.co/app-api/auth/callback/<TOKEN>" -o /dev/null -w '%{http_code}\n'   # 302
curl -s -b /tmp/c.txt https://daily.kibusiness.co/app-api/me
curl -s -b /tmp/c.txt -X PUT https://daily.kibusiness.co/app-api/me/preferences -H 'Content-Type: application/json' -d '{"personalize":true,"preferences":[{"topic_type":"bolge","topic_key":"Rusya","interest_level":"dont_want"},{"topic_type":"bolge","topic_key":"Türkiye","interest_level":"want"}]}'
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select topic_key,interest_level,source from subscriber_preferences')))"
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/auth/callback/<AYNI_TOKEN>"   # 400 replay
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/me    # 401 (oturumsuz)
# test gönderimi yap, gelen kutusunda "Rusya" bölümü OLMAMALI
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/    # 200 (oturumsuz site bozulmadı)
```

**Alt-bölüm 2:**
```bash
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
for i in range(10): c.execute(\"insert into reading_events(subscriber_id,edition_issue,article_slug,topic_key,event_type,channel) values(1,8,'x','Türkiye','email_click','email')\")
c.commit()"
TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -X POST https://daily.kibusiness.co/app-api/internal/run-monthly-review -H "X-Internal-Token: $TOKEN"   # {"ok":true,...}
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select id,status,proposed_preferences from digest_optin_reviews')))"
# gelen kutusunda öneri maili, linke tıkla, KABUL ET
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');print(list(c.execute('select status,responded_at,accepted_preferences from digest_optin_reviews')));print(list(c.execute(\"select topic_key,interest_level,source from subscriber_preferences where source='inferred'\")))"
# Reddetme senaryosu ayrıca test edilir: status='rejected', preferences DEĞİŞMEZ
# Veri yetersiz aboneye mail GİTMEMELİ
bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/run_monthly_review.sh; echo "exit=$?"   # exit=0
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **§10 (Dalga 5)** ve **§11 (Dalga 6)**'yı sırayla uygula. ÖNCE magic-link
> girişi ve kişiselleştirmeyi bitir, "Alt-bölüm 1" kriterlerini gerçekten çalıştır (magic-linki
> gerçek gelen kutusundan al), SONRA aylık öneriye geç. `tokens.py`'deki (Büyük Dalga A) mevcut
> `used_tokens` mekanizmasını kullan, yeni mekanizma yazma. Session cookie `kid_sess`,
> `HttpOnly; Secure; SameSite=Lax`. Kişiselleştirme **progressive enhancement** olmalı — JS hata
> verirse veya oturum yoksa hiçbir bölüm kaybolmaz. `/hesap` tam sunucu tarafı HTML (SPA framework
> YOK), 9 bölge §1-K3 listesinden. Öneri algoritmasını planda yazıldığı gibi birebir kodla — LLM
> çağrısı YOK. `source='explicit'` tercihler asla otomatik ezilmez; `dont_want` önerisi böyle bir
> tercihle çelişiyorsa hiç önerilmez. `POST /oneri/{token}` yalnız işaretlenen önerileri uygular,
> `responded_at`/`response_ip_hash`/`response_user_agent` rıza kanıtı olarak kaydedilir. Cron satırını
> `crontab -l` çıktısını KORUYARAK ekle. Her iki alt-bölümün kabul kriterlerinin TAMAMINI gerçekten
> çalıştır (hem kabul hem red senaryosunu gelen kutusundan test et) ve çıktıları raporla.

---

## 6. Büyük Dalga D — Bounce Yakalama + Admin Dashboard (eski Dalga 8+9)

### Kapsam
Teslim edilebilirlik (geçersiz adresler listeyi kirletmesin) + owner'ın sistemi tek bakışta görebileceği
panel. **Bu dalga Büyük Dalga C'den SONRA gelmek zorunda** — panelin `is_admin` bayrağı C'deki
magic-link session akışına eklenir.

### Oluşturulacak
```
api/scripts/check_bounces.py
api/scripts/run_bounce_check.sh
api/app/routers/admin_dashboard.py
api/templates/page_admin_dashboard.html
```

### Değiştirilecek
- `api/Dockerfile` — `COPY scripts ./scripts`.
- `api/app/routers/send.py` — alıcı SQL'ine yorumlu `AND status <> 'bounced'` savunması.
- `api/app/config.py` — `KIDAILY_BOUNCE_MAILBOX` (`INBOX`), `KIDAILY_BOUNCE_LOOKBACK_DAYS` (`7`), `KIDAILY_ADMIN_EMAIL`.
- `/opt/credentials/kidaily-api.env` — `KIDAILY_ADMIN_EMAIL=kibusiness.global@gmail.com`.
- `api/app/db.py` — `_ensure_column()` yardımcısı + `init_db()` içinde çağrı (aşağıda).
- `api/app/routers/auth.py` — **yalnız** `/auth/callback/{token}`'daki session INSERT satırı: e-posta `KIDAILY_ADMIN_EMAIL`'e eşitse `is_admin=1`.
- `api/app/main.py` — `admin_dashboard` router include.

### Şema — yeni tablo YOK, tek idempotent kolon
```sql
-- schema.sql'e YAZILMAZ; app/db.py'deki _ensure_column() ile init_db() içinde uygulanır:
ALTER TABLE sessions ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0;
```
```python
def _ensure_column(conn, table: str, column: str, ddl: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")
```
`subscribers.status` CHECK kısıtı `'bounced'`'ı zaten içeriyor (§3) — bounce için hiçbir şema değişikliği gerekmez.

### `check_bounces.py` mantığı (PLAN_ABONE_SISTEMI.md §17'den, birebir)
IMAP polling (`imaplib`+`email`, stdlib, **yeni bağımlılık yok**): `IMAP4_SSL` → `UNSEEN SINCE
<lookback>` → DSN tespiti (`multipart/report;report-type=delivery-status` veya `MAILER-DAEMON`/
`postmaster@`) → `Final-Recipient`+`Status`+`Diagnostic-Code` ayrıştır → `5.x.x` hard bounce →
`status='bounced'` (`WHERE status IN ('pending','active')`, `unsubscribed` diriltilmez); `4.x.x` soft
bounce → yalnız logla. Her mesaj kendi `try/except Exception`; işlenen mesaj `\Seen` işaretlenir.

### Panel metrikleri (PLAN_ABONE_SISTEMI.md §18'den, birebir SQL)
Abone dağılımı, son-30-gün bounce oranı, bölge bazlı ilgi skoru (Dalga C ile aynı ağırlık:
`email_click`=3, `web_view`=2, `email_open`=0), son 10 gönderim işi. Tam sunucu tarafı Jinja2,
**Chart.js/CDN/SPA yok** — bar grafikler saf CSS genişlik yüzdesiyle.

### Kabul kriterleri (önce alt-bölüm 1 [bounce], sonra alt-bölüm 2 [admin panel])

**Alt-bölüm 1 — Bounce:**
```bash
docker compose up -d --build api
docker exec kidaily-api python -c "import py_compile;py_compile.compile('/app/scripts/check_bounces.py',doraise=True);print('ok')"
docker exec kidaily-api python -c "import os,imaplib;m=imaplib.IMAP4_SSL(os.environ['KIDAILY_MAIL_IMAP'],993);m.login(os.environ['KIDAILY_MAIL_ADDRESS'],os.environ['KIDAILY_MAIL_PASSWORD']);print(m.select('INBOX'));m.logout()"
docker exec kidaily-api python /app/scripts/check_bounces.py; echo "exit=$?"    # exit=0
# GERÇEK BOUNCE TESTİ: geçersiz adres ekle+aktifleştir → test digest gönder → bekle → check_bounces.py çalıştır
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(\"select email,status from subscribers where email like 'yok-boyle%'\")))"   # bounced
# bounced abone bir sonraki gönderimde ALICI OLMAMALI (send_log'da subscriber_id yok)
docker exec kidaily-api python /app/scripts/check_bounces.py 2>&1 | grep -ci traceback   # 0
docker exec kidaily-api python /app/scripts/check_bounces.py | grep -o 'dsn=[0-9]*'      # ikinci çalıştırma dsn=0 (\Seen)
bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/run_bounce_check.sh; echo "exit=$?"; crontab -l | grep -c run_bounce_check.sh
```

**Alt-bölüm 2 — Admin panel:**
```bash
docker compose restart api && sleep 3 && docker compose restart api && sleep 3
docker exec kidaily-api python -c "import sqlite3;print([r[1] for r in sqlite3.connect('/app/data/kidaily.db').execute('PRAGMA table_info(sessions)')])"   # is_admin var
docker logs kidaily-api 2>&1 | grep -ci "duplicate column"    # 0
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/dashboard   # 403 (oturumsuz)
# admin-olmayan abone ile giriş → yine 403; owner e-postasıyla giriş → 200, is_admin=1
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/dashboard > /tmp/dash.html
grep -ci "abone" /tmp/dash.html; grep -ci "bounce" /tmp/dash.html; grep -ci "chart.js\|cdn" /tmp/dash.html   # 0
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/me | head -c 200        # diğer akışlar bozulmadı
docker logs kidaily-api 2>&1 | tail -20
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **§17 (Dalga 8)** ve **§18 (Dalga 9)**'u sırayla uygula. ÖNCE bounce
> yakalamayı bitir ve "Alt-bölüm 1" kriterlerini (özellikle gerçek bounce testini uçtan uca) çalıştır,
> SONRA admin paneline geç. Yalnız `imaplib`/`email` (stdlib) kullan, `requirements.txt`'ye
> DOKUNMA. `4.x.x` soft bounce'ta aboneyi asla `bounced` yapma. Yeni router adı
> **`admin_dashboard.py`** olacak — Büyük Dalga E'de gelecek `admin.py` (KVKK) ile KARIŞTIRMA, o
> dosya henüz yok. `sessions.is_admin` kolonunu `schema.sql`'e YAZMA, planda verilen
> `_ensure_column()`'u kullan — art arda iki `docker compose restart api` "duplicate column name"
> vermemeli. Yeni parola/HTTP Basic/ikinci kimlik mekanizması KURMA — tek değişiklik
> `/auth/callback`'teki session INSERT'e `is_admin` eklemek. Panel tamamen sunucu tarafı Jinja2,
> harici CDN/SPA framework YOK. `KIDAILY_ADMIN_EMAIL` tanımsızsa fail-closed (403). Her iki
> alt-bölümün kabul kriterlerinin TAMAMINI gerçekten çalıştır (admin olmayan VE owner hesabıyla
> gerçek magic-link alıp dene) ve çıktıları raporla.

---

## 7. Büyük Dalga E — Migrasyon/n8n Kapatma + E-posta Ayar Paneli + Scroll/Dwell+DNS İzleme (eski Dalga 7+10+11)

### Kapsam
Temizlik ve son rötuşlar. **İç sıra zorunlu: önce 7 (migrasyon/kapatma), sonra 10 (e-posta ayarı),
sonra 11 (scroll/dwell+DNS)** — mantık: önce eski sistemi kapatıp tek sistemi kalıcı hale getir, sonra
panele/digeste son rötuşları ekle. Üçü de birbirine değil, önceki büyük dalgalara (A-D) bağımlı; aynı
grupta toplanmalarının nedeni yalnızca hiçbirinin D'den önce bir gruba giremiyor olması (§1'deki
eleştiriye bakınız).

### Oluşturulacak
```
api/scripts/export_n8n_subscribers.py
api/app/routers/admin.py                      (KVKK — Dalga 9'daki admin_dashboard.py'den AYRI)
n8n/README.md, n8n/workflows/*.json
api/templates/page_admin_email_settings.html
api/scripts/check_dns_health.sh
```

### Değiştirilecek
- `README.md`, `DEVELOPMENT.md`, `/opt/backups/backup.sh` (`sqlite3 .backup`, düz `cp` DEĞİL).
- `api/schema.sql` — **sonuna** iki yeni tablo: `admin_settings` (Dalga 10) ve `engagement_events`
  (Dalga 11), ikisi de `CREATE TABLE IF NOT EXISTS`. **Mevcut hiçbir tabloya, özellikle
  `reading_events`'e DOKUNULMAZ** — CHECK kısıtı SQLite'da `ALTER TABLE` ile genişletilemez.
- `api/app/routers/send.py` — `render_digest_html(edition, subscriber, settings)` saf fonksiyona ayrılır (Dalga 10); gönderim VE önizleme aynı fonksiyonu çağırır.
- `api/app/routers/admin_dashboard.py` — Dalga 10'un 3 endpoint'i + Dalga 11'in "Scroll/Dwell özeti" bölümü eklenir (yeni router AÇILMAZ).
- `api/templates/email_digest.html` — sabit metinler `{{ settings.* }}` değişkenine çevrilir (HTML iskelet/unsubscribe DEĞİŞMEZ).
- `api/app/routers/track.py` — `POST /e` eklenir (Dalga 11; mevcut `/t`/`/px.gif` DEĞİŞMEZ).
- `generator/templates/base.html` — scroll-depth/dwell-time script bloğu (Dalga 11, PLAN_ABONE_SISTEMI.md §20'deki kod birebir).
- `api/app/routers/review.py` — 13 aylık saklama temizliğine `engagement_events` için tek `DELETE` satırı (öneri algoritması DEĞİŞMEZ).

### Şema ekleri (PLAN_ABONE_SISTEMI.md §19, §20'den birebir)
```sql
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
CREATE INDEX IF NOT EXISTS idx_engagement_sub_time ON engagement_events(subscriber_id, occurred_at);
CREATE INDEX IF NOT EXISTS idx_engagement_topic ON engagement_events(topic_key, metric);
```

### Migrasyon ve rıza kararı (PLAN_ABONE_SISTEMI.md §12'den)
Eski n8n aboneleri double opt-in'den geçmemiş → `status='active'`, `consent_text_version='legacy-n8n'`
ile import edilir; ilk digest'te bir kereliğine şeffaflık kutusu. Yeni kayıtlar istisnasız double
opt-in'den geçer. Import `?dry_run=true` destekler, `email` UNIQUE sayesinde duplicate oluşmaz.

### API yüzeyi eklemeleri
| Metot | Yol | Alt-dalga | Açıklama |
|---|---|---|---|
| POST | `/internal/import-subscribers` | 7 | Migrasyon (`X-Internal-Token`) |
| GET | `/me/export` | 7 | KVKK veri taşınabilirliği |
| DELETE | `/me` | 7 | KVKK silme (`ON DELETE CASCADE`) |
| GET/POST | `/admin/email-settings` | 10 | Ayar formu (fail-closed 403) |
| GET | `/admin/email-preview` | 10 | Mail göndermeden önizleme (`send_log`'a YAZMAZ) |
| POST | `/e` | 11 | `sendBeacon` alıcısı, her zaman 204 |

### Kabul kriterleri (önce alt-bölüm 1 [migrasyon], sonra 2 [e-posta ayarı], sonra 3 [scroll/dwell+DNS])

**Alt-bölüm 1 — Migrasyon/n8n kapatma:**
```bash
docker exec kidaily-api python /app/scripts/export_n8n_subscribers.py
ls -l api/data/n8n_export_*.json
TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -X POST "https://daily.kibusiness.co/app-api/internal/import-subscribers?dry_run=true" -H "X-Internal-Token: $TOKEN" -H 'Content-Type: application/json' --data-binary @api/data/n8n_export_<tarih>.json
curl -s -X POST https://daily.kibusiness.co/app-api/internal/import-subscribers -H "X-Internal-Token: $TOKEN" -H 'Content-Type: application/json' --data-binary @api/data/n8n_export_<tarih>.json
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select status,consent_text_version,count(*) from subscribers group by 1,2')))"
curl -s -X POST ... (aynı dosya tekrar)     # duplicate OLUŞMAZ
curl -s -b /tmp/c.txt https://daily.kibusiness.co/app-api/me/export | python3 -m json.tool | head
curl -s -b /tmp/c.txt -X DELETE https://daily.kibusiness.co/app-api/me -o /dev/null -w '%{http_code}\n'   # 200
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');print(list(c.execute('select count(*) from subscribers where id=1')));print(list(c.execute('select count(*) from subscriber_preferences where subscriber_id=1')))"   # 0,0 (CASCADE)
# n8n workflow'ları unpublish (MCP Server iW9gGxo3EHC8Ay5e DOKUNULMAZ):
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://n8n.kibusiness.co/webhook/ki-daily-subscribe -H 'Content-Type: application/json' -d '{"email":"x@y.z"}'    # 404
sqlite3 api/data/kidaily.db ".backup /tmp/test-backup.db" && ls -l /tmp/test-backup.db
grep -c "kidaily.db" /opt/backups/backup.sh
```

**Alt-bölüm 2 — E-posta ayar paneli:**
```bash
docker compose restart api && sleep 3 && docker compose restart api && sleep 3
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select key,value from admin_settings order by key')))"   # 4 anahtar
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/email-settings          # 403 oturumsuz
curl -s -b /tmp/admin.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/email-settings   # 200
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/email-settings --data-urlencode 'subject_template=Ki Daily · Sayı {issue} ({date_display})' --data-urlencode 'header_text=Test Başlık' --data-urlencode 'logo_url=https://daily.kibusiness.co/assets/logo.png' --data-urlencode 'footer_note=Test alt not'
docker exec kidaily-api python -c "import sqlite3;print('once:',list(sqlite3.connect('/app/data/kidaily.db').execute('select count(*) from send_log')))"
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/email-preview > /tmp/preview.html
grep -c "Test Başlık" /tmp/preview.html; grep -c "Test alt not" /tmp/preview.html
docker exec kidaily-api python -c "import sqlite3;print('sonra:',list(sqlite3.connect('/app/data/kidaily.db').execute('select count(*) from send_log')))"   # once==sonra
# gerçek gönderimde ayarlar uygulanıyor mu — GELEN KUTUSU gözle kontrol
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/email-settings --data-urlencode 'subject_template=Sayı {bilinmeyen_alan}'
curl -s -b /tmp/admin.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/email-preview   # 200, çökme yok
```

**Alt-bölüm 3 — Scroll/Dwell + DNS izleme:**
```bash
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');print('tablolar:',sorted(r[0] for r in c.execute(\"select name from sqlite_master where type='table'\")));print('DDL:',list(c.execute(\"select sql from sqlite_master where name='reading_events'\"))[0][0])"
# engagement_events var; reading_events DDL AYNEN duruyor
docker exec kidaily-api python -c "import sqlite3;print('reading_events satır:',list(sqlite3.connect('/app/data/kidaily.db').execute('select count(*) from reading_events')))"   # düşmedi
docker compose restart api && sleep 3 && docker compose restart api && sleep 3
docker logs kidaily-api 2>&1 | grep -ci "already exists\|duplicate column\|traceback"   # 0
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/e -H 'Content-Type: application/json' -d '{"metric":"scroll_depth","value":50,"issue":8,"slug":"test-slug","topic":"Türkiye"}'   # 204
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/e -H 'Content-Type: application/json' -d '{"metric":"heatmap","value":99999}'   # 204, satır YOK
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select ip_hash from engagement_events limit 3')))"   # hash, IP yok
python3 generator/build.py generator/incoming/2026-09-03-akşam.json --force
grep -c "app-api/e" dist/index.html; grep -c "IntersectionObserver" dist/index.html
# Tarayıcı: modal açılıyor mu, /app-api/e beacon'ları Network'te görünüyor mu
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/dashboard > /tmp/dash2.html
grep -ci "scroll\|okuma süresi" /tmp/dash2.html; grep -ci "chart.js\|cdn\." /tmp/dash2.html   # 0
bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/check_dns_health.sh; echo "exit=$?"   # 4x OK + exit=0
crontab -l | grep -c check_dns_health.sh
curl -s -X POST https://daily.kibusiness.co/app-api/internal/run-monthly-review -H "X-Internal-Token: $TOKEN"   # Dalga C algoritması etkilenmedi
```

### Haiku görev tanımı
> `PLAN_ABONE_SISTEMI.md` **§12 (Dalga 7)**, **§19 (Dalga 10)**, **§20 (Dalga 11)**'i bu SIRAYLA uygula
> — her alt-bölümü bitirip kendi kabul kriterlerini gerçekten çalıştırdıktan SONRA bir sonrakine geç.
> **Alt-bölüm 1 (migrasyon):** Import endpoint'i `?dry_run=true` destekler, duplicate oluşturmaz
> (email UNIQUE); import edilenler `status='active'`, `consent_text_version='legacy-n8n'`. `DELETE /me`
> gerçekten siler (soft-delete DEĞİL), `ON DELETE CASCADE` doğrulanır. n8n workflow'larını
> `unpublish_workflow` ile devre dışı bırak, **SİLME**; `iW9gGxo3EHC8Ay5e` (MCP Server)'a
> **DOKUNMA**. `/opt/backups/backup.sh`'a `sqlite3 ... .backup` ekle (düz `cp` DEĞİL).
> **Alt-bölüm 2 (e-posta ayarı):** WYSIWYG editör (GrapesJS/Unlayer/TinyMCE) veya yeni CDN/JS
> bağımlılığı KURMA. `admin_settings`'i `schema.sql`'in SONUNA `IF NOT EXISTS`+`INSERT OR IGNORE`
> ile ekle, mevcut tabloları DEĞİŞTİRME. Yeni endpoint'leri **`admin_dashboard.py`** (Büyük Dalga
> D'de oluşan dosya) İÇİNE ekle — yeni router açma, `admin.py`'ye (alt-bölüm 1'de oluşan KVKK
> dosyası) dokunma, yeni auth yazma. `render_digest_html()` saf fonksiyonuna ayır, önizleme SMTP
> çağırmasın ve `send_log`'a yazmasın. `subject_template`'i yalnız `str.format_map()` beyaz
> listesiyle işle (Jinja2 DEĞERLENDİRME — enjeksiyon riski).
> **Alt-bölüm 3 (scroll/dwell+DNS):** **`reading_events` tablosuna KESİNLİKLE DOKUNMA** — CHECK
> kısıtını genişletmeye çalışma, tabloyu yeniden yaratma; ayrı `engagement_events` tablosu aç
> (`schema.sql` sonuna, `IF NOT EXISTS`). `POST /e` mevcut `track.py` içine eklenir, `/t`/`/px.gif`
> davranışı DEĞİŞMEZ, her koşulda 204 döner. `base.html`'e script bloğunu OLDUĞU GİBİ ekle, modal/
> ki-player'a dokunma. `check_dns_health.sh` DNS kaydı OLUŞTURMAZ, yalnız `dig` ile doğrular. Cron
> satırlarını `crontab -l` çıktısını KORUYARAK ekle. Üç alt-bölümün kabul kriterlerinin TAMAMINI
> gerçekten çalıştır (özellikle `reading_events` bütünlük kontrolünü ve tarayıcı doğrulamasını
> atlama) ve çıktıları raporla.

---

## 8. Beş Büyük Dalganın Bağımlılık/Sıra Tablosu

| Büyük Dalga | İçerdiği eski dalgalar | Bağımlı olduğu büyük dalga(lar) | Demo noktası |
|---|---|---|---|
| **A** | 1, 2 | — (önkoşul) | Backend ayakta + abonelik double opt-in çalışıyor |
| **B** | 3, 4 | A | **Gerçek digest maili gidiyor** + okuma/tıklama kaydediliyor |
| **C** | 5, 6 | A (token), B (kişiselleştirilmiş gönderim + tracking verisi) | Magic-link girişi + "sadece istediğim haberler" + aylık öneri |
| **D** | 8, 9 | B (send_log), C (auth/sessions) | Bounce'lar otomatik temizleniyor + owner paneli çalışıyor |
| **E** | 7, 10, 11 | A, B, C (migrasyon içeriği) + D (admin auth, panel) | n8n kapandı, tek sistem; e-posta ayarı + scroll/dwell+DNS izleme aktif |

**Kritik yol (owner'ın asıl şikayetini çözen):** A → B. **Kişiselleştirme + görünürlük katmanı:** C → D.
**Kapanış:** E, yalnızca A-D tamamen bitince başlar.

---

## 9. Ortak riskler ve KVKK — değişmez

PLAN_ABONE_SISTEMI.md §13 (R1-R7) ve §14 (KVKK/GDPR) bu konsolide planda **aynen** geçerlidir; hiçbir
büyük dalga bu risk azaltıcı önlemleri (SPF/DKIM/DMARC ön kontrolü, GET-ile-silme yasağı, cron çift
gönderim koruması, `notify.py`/`check_bounces.py`/`POST /e`'nin hata yutma felsefesi, IP anonimleştirme,
double opt-in, KVKK md.11 hakları) atlayamaz. Ayrıntı için orijinal dosyaya bakılmalıdır — burada
tekrar üretilmemiştir.
