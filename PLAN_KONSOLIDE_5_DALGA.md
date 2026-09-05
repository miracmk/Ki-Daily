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

---

# EK: Dalga F, G, H — Yeni Özellik Demeti (2026-09-05)

> Durum: ONAYLANMIŞ PLAN. Büyük Dalga A-E **tamamen kodlanmış ve gerçek çalıştırmayla doğrulanmıştır**;
> aşağıdaki üç dalga bu çalışan sistemin ÜZERİNE eklenir. Bölüm numaraları `PLAN_ABONE_SISTEMI.md`'nin
> §0-§21 numaralandırmasını sürdürür (bu dosyanın kendi iç bölümleri §0-§9'dur; §22'den itibaren
> orijinal planın numara ekseni devam eder — iki dosya arasında numara çakışması olmaması için).
> Mimari sabitler (§2 / K1-K6) sorgulanmadan aynen geçerlidir. Tek bilinçli istisna: Dalga H'de
> `openpyxl` ve `google-api-python-client` bağımlılıkları (§24.6'da gerekçelendirilmiştir).
> Kaynak: Fable analiz raporu + **kod doğrulaması** (aşağıdaki §22.0 sapma listesi).
> Sıra zorunlu: **F → G → H**.

---

## 22. Dalga F — Welcome Workflow + Özet Mod + Şema Hazırlığı

### 22.0 Kod doğrulaması: Fable raporundan zorunlu sapmalar

Bu dalga kodlanmaya başlamadan önce aşağıdaki beş madde **kanıtlanmış kod gerçeğidir** ve analiz
raporundaki varsayımların yerine geçer. Haiku bunları tartışmadan kabul eder.

| # | Fable raporundaki varsayım | Kodda doğrulanan gerçek | Sonuç |
|---|---|---|---|
| S1 | `/hesap` sayfası `api/templates/page_account.html` | **Böyle bir dosya YOK.** `/hesap` = `dist/hesap.html`, elle yazılmış 317 satırlık statik sayfa; istemci tarafı JS ile `/app-api/me` çağırıyor. `generator/templates/` altında kaynak şablonu da yok. | F ve G'de `dist/hesap.html` **doğrudan** düzenlenir. Jinja2 şablonu üretilmez. |
| S2 | `send.py:render_digest_html` içinde `sira` alanı hazır | `render_digest_html` `edition_data.get("sections", [])` okuyor; ama `generator/build.py:_edition_api_dict()` yayınlanan `/api/{issue}.json`'a **`sections` yazmıyor** — düz `articles` listesi yazıyor ve **`sira` ile `slug` alanlarını DÜŞÜRÜYOR**. Yani `sections` her zaman `[]`. | **F0 ön koşul düzeltmesi zorunlu** (§22.1). Bu düzeltme yapılmadan özet mod anlamsızdır. |
| S3 | `/me/preferences` `topic_type` için whitelist var, gevşetilecek | `api/app/routers/me.py`'de `topic_type` için **hiçbir doğrulama yok** — `pref.topic_type` doğrudan INSERT'e gidiyor, herhangi bir değer kabul ediliyor. | Whitelist **gevşetilmez, EKLENİR**: yalnız `'bolge'` ve `'ilgi_alani'` kabul edilir. Bu bir sıkılaştırmadır. |
| S4 | `api/templates/email_digest.html` kullanılıyor | Dosya var (2.5K) ama **ölü** — `send.py` HTML'i string birleştirmeyle üretiyor (`# Build HTML manually (simple version, no template file)`). `from jinja2 import Environment, FileSystemLoader` (send.py:11) **hiç kullanılmıyor**. | Dalga H'de bu dosya sıfırdan yazılır ve import aktif edilir. F'de dokunulmaz. |
| S5 | — | `api/app/db.py:init_db()` `schema.sql`'i **`;` karakterinden split ederek** çalıştırıyor (`executescript` DEĞİL). | Yeni DDL'lerde string literal içinde `;` KULLANILMAZ. G'deki tablolar bu kurala uygundur. |

### 22.1 Kapsam

Beş alt-bölüm, bu sırayla:

- **F0 — Ön koşul düzeltmesi (yeni, zorunlu):** `/api/{issue}.json` sözleşmesine `sections`, `sira` ve
  `slug` geri konur; digest e-postası gerçekten haber içerecek hale gelir.
- **F1 — Welcome mail:** `confirm_subscription` aktifleşmede tek seferlik "hoş geldin" maili gönderir.
- **F2 — Üyelik hatırlatması:** `personalize=0` kalan abonelere 3-5 gün sonra tek seferlik
  "Ki Business Daily Aboneliği" hatırlatması (yeni cron).
- **F3 — Özet mod:** Abone `digest_mode='ozet'` seçerse her bölümden yalnız öne çıkan 2 haber.
- **F4 — `topic_type` şema hazırlığı:** `'ilgi_alani'` değeri kabul edilir hale gelir (yalnız altyapı,
  veri kaynağı YOK).
- **F5 — Daily workflow doğrulaması:** Yeni kod yok, yalnız kabul kriteri.

### 22.2 Oluşturulacak dosyalar

```
api/scripts/send_membership_reminder.py          (F2 — check_bounces.py deseni: stdlib + db_session)
api/scripts/send_membership_reminder.sh          (F2 — run_bounce_check.sh deseninin birebir tekrarı)
```

Yeni router, yeni tablo, yeni container, yeni bağımlılık **YOK**.

### 22.3 Değiştirilecek dosyalar (tam yol)

- `/opt/ki-ecosystem/apps/Ki_Daily/generator/build.py` — **F0:** `_edition_api_dict()` (satır ~349)
  çıktısına `"sira"`, `"slug"` alanları ve `"sections"` anahtarı eklenir (aşağıda §22.4'te birebir).
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/send.py` — **F0:** `render_digest_html()`
  `sections` yoksa düz `articles` listesinden `bolge` bazında bölüm üretsin (geriye dönük uyum);
  **F3:** `digest_mode == 'ozet'` ise her bölümün `articles` listesi `sira` ASC sıralanıp ilk 2'ye
  kırpılır.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/subs.py` — **F1:** `confirm_subscription`
  imzasına `background_tasks: BackgroundTasks` eklenir, onay sonrası hoş geldin maili kuyruğa alınır.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/me.py` — **F3:** `/me` yanıtına `digest_mode`
  eklenir, `MePreferencesRequest`'e `digest_mode: Optional[str] = None` alanı ve iki değerli kod
  seviyesi kontrolü; **F4:** `PreferenceItem.topic_type` için `{'bolge','ilgi_alani'}` whitelist'i.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/db.py` — **F2/F3:** `init_db()` içine iki
  `_ensure_column()` çağrısı (Dalga C'deki `personalize` ve Dalga D'deki `is_admin` satırlarının
  AYNI deseniyle, hemen onların altına).
- `/opt/ki-ecosystem/apps/Ki_Daily/api/Dockerfile` — F2 script'i `COPY scripts ./scripts` ile zaten
  kapsanıyor; **değişiklik gerekmiyorsa dokunulmaz** (Haiku önce doğrular).
- `/opt/ki-ecosystem/apps/Ki_Daily/dist/hesap.html` — **F3:** "Bülten formatı" seçeneği (iki radio:
  *Tam bülten* / *Öne çıkan 2 haber*), `/app-api/me` yanıtından doldurulur, `PUT /me/preferences`
  ile kaydedilir. **S1 gereği bu dosya elle düzenlenir**; `_promote()` dosya bazında `os.replace`
  yaptığı için `python3 generator/build.py` çalıştırmak bu dosyayı SİLMEZ (doğrulanmıştır).
- Host `crontab` — **F2:** tek satır eklenir, mevcut 20 satır **korunarak**.

### 22.4 F0 — `/api/{issue}.json` sözleşme düzeltmesi (birebir)

`generator/build.py:_edition_api_dict()` içindeki article sözlüğüne iki alan eklenir ve dönen
sözlüğe `sections` anahtarı konur. Mevcut `articles` listesi **aynen korunur** (dist/, feed.xml,
site JS ve dış tüketiciler bozulmasın):

```python
def _edition_api_dict(edition):
    articles = []
    for section in edition["sections"]:
        for art in section["articles"]:
            articles.append({
                "headline": art["headline"],
                "ozet": art.get("ozet"),
                "detay": art.get("detay"),
                "image_url": art.get("image_url"),
                "source_name": art.get("source_name"),
                "source_url": art.get("source_url"),
                "bolge": art.get("bolge"),
                "section": section["label"],
                "page": art["page"],
                "sira": art.get("sira"),          # YENİ (F0) — özet mod bunu kullanır
                "slug": art["slug"],              # YENİ (F0) — /t takip linki bunu kullanır
                "url": f"{SITE_BASE}/articles/{art['slug']}.html",
            })
    return {
        "issue": edition["issue"],
        "date": edition["date"],
        "weekday_tr": edition["weekday_tr"],
        "date_display": edition["date_display"],
        "url": f"{SITE_BASE}/sayi/{edition['issue']}.html",
        "articles": articles,                     # DEĞİŞMEDİ — geriye dönük uyum
        "sections": [                             # YENİ (F0) — send.py'nin beklediği yapı
            {
                "key": s["key"],
                "label": s["label"],
                "articles": [
                    {**a, "url": f"{SITE_BASE}/articles/{a['slug']}.html"}
                    for a in s["articles"]
                ],
            }
            for s in edition["sections"]
        ],
    }
```

`send.py:render_digest_html()` içinde, `sections` okumasının hemen ardından geriye dönük yedek:

```python
sections = edition_data.get("sections", [])
if not sections:
    # F0 geriye dönük uyum: eski JSON dosyalarında sections yok, düz articles'tan üret
    from collections import defaultdict
    groups = defaultdict(list)
    for art in edition_data.get("articles", []):
        groups[(art.get("bolge") or "Diğer")].append(art)
    sections = [
        {"key": (b or "").lower().replace(" ", "-"), "label": b, "articles": arts}
        for b, arts in groups.items()
    ]
```

### 22.5 Şema ekleri — yeni tablo YOK, iki idempotent kolon

`schema.sql`'e **YAZILMAZ**; `api/app/db.py:init_db()` içinde mevcut `_ensure_column()` ile uygulanır
(Dalga D'deki `sessions.is_admin` deseninin birebir aynısı):

```sql
-- Mantıksal karşılık (doğrudan çalıştırılmaz, _ensure_column ile uygulanır):
ALTER TABLE subscribers ADD COLUMN reminder_sent_at TEXT;
ALTER TABLE subscribers ADD COLUMN digest_mode TEXT DEFAULT 'full';
```

```python
# api/app/db.py — init_db() içinde, mevcut is_admin satırının HEMEN ALTINA:
# Dalga F: üyelik hatırlatması + özet mod kolonları (idempotent)
_ensure_column(conn, 'subscribers', 'reminder_sent_at', 'reminder_sent_at TEXT')
_ensure_column(conn, 'subscribers', 'digest_mode', "digest_mode TEXT DEFAULT 'full'")
```

**CHECK kısıtı bilinçli olarak KONULMAZ** — SQLite'ta `ALTER TABLE ... ADD COLUMN` ile CHECK'li kolon
eklemek tabloyu yeniden yaratmayı gerektirebilir ve mevcut satır sayısı risk altına girer. `'full'` /
`'ozet'` ikili doğrulaması **yalnız kod seviyesinde** (`me.py`) yapılır; `render_digest_html` beklenmeyen
bir değer görürse `'full'` davranışına düşer (fail-safe).

### 22.6 F2 — hatırlatma script'i mantığı

`api/scripts/send_membership_reminder.py`, `check_bounces.py` deseniyle (stdlib + `app.db.db_session`
+ `app.mailer.send_email`, **yeni bağımlılık yok**), aşağıdaki tek sorguyu çalıştırır:

```sql
SELECT id, email
FROM subscribers
WHERE status = 'active'
  AND personalize = 0
  AND reminder_sent_at IS NULL
  AND confirmed_at IS NOT NULL
  AND julianday('now') - julianday(confirmed_at) BETWEEN 3 AND 5;
```

Her abone kendi `try/except Exception` bloğunda işlenir; mail başarılıysa (`send_email` `True`):

```sql
UPDATE subscribers SET reminder_sent_at = datetime('now'), updated_at = datetime('now') WHERE id = ?;
```

Script hiçbir koşulda sıfırdan farklı exit code vermez (cron log kirletmesin); sonunda
`reminder: found=<n> sent=<m> failed=<k>` satırı basar. Mail metni `send.py`'deki mevcut
`membership_cta` bloğunun metniyle **tutarlı** olur (aynı vaat, aynı `/hesap` linki), yeni bir vaat
icat edilmez.

Cron satırı (mevcut 20 satır korunarak):
```
30 9 * * * /bin/bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/send_membership_reminder.sh >> /var/log/kidaily_reminder.log 2>&1
```

### 22.7 F3 — Özet mod mantığı ve UI dili

`render_digest_html()` içinde, `sections_sorted` hazırlandıktan **sonra**, HTML üretiminden **önce**:

```python
# Dalga F3: özet mod — her bölümden yalnız öne çıkan 2 haber
if digest_mode == 'ozet':
    for section in sections_sorted:
        arts = section.get("articles", []) or []
        # sira yoksa (eski JSON) mevcut dizi sırası korunur — parser zaten sira'ya göre sıralıyor
        arts = sorted(arts, key=lambda a: (a.get("sira") is None, a.get("sira") or 0))
        section["articles"] = arts[:2]
```

`digest_mode`, mevcut `personalize` sorgusuyla **aynı** `SELECT` içinde çekilir (ek sorgu açılmaz):
`SELECT personalize, digest_mode FROM subscribers WHERE id = ?`.

**UI dili — zorunlu:** `dist/hesap.html`'deki etiket **"Öne çıkan 2 haber"** olur. "Önem skoruna göre",
"en önemli", "AI seçimi" gibi ifadeler **YASAK** — `sira` editoryal bir önem skoru değil, yalnız
yayın sırasıdır; kullanıcıya olmayan bir yetenek vaat edilmez (şeffaflık). Yeni bir "önem skoru"
alanı **İCAT EDİLMEZ**.

### 22.8 F4 — `topic_type` şema hazırlığı

`subscriber_preferences.topic_type` kolonunda CHECK kısıtı **yoktur** (yalnız `DEFAULT 'bolge'`) ve
`UNIQUE (subscriber_id, topic_type, topic_key)` kısıtı sayesinde aynı `topic_key` iki farklı
`topic_type` altında çakışmadan yaşayabilir — doğrulanmıştır (`api/schema.sql`). Yani **hiçbir
migrasyon gerekmez**. Bu dalgada yapılacak tek şey `me.py`'ye whitelist EKLEMEK (S3):

```python
ALLOWED_TOPIC_TYPES = {'bolge', 'ilgi_alani'}
ALLOWED_INTEREST_LEVELS = {'want', 'dont_want'}   # DB CHECK'iyle aynı, 500 yerine 400 dönmek için
```
Whitelist dışı değer → `HTTPException(status_code=400)`.

> **Owner notu (plana kalıcı olarak işlenir):** `topic_type='ilgi_alani'` şu an yalnız **altyapı
> hazırlığıdır**. Gerçek ilgi alanı/konu etiketi verisi Ki-Aetheris pipeline'ından gelecektir; o veri
> kaynağı netleşene kadar bu alan **boş kalacak**, `/hesap` sayfasında ilgi alanı seçenekleri
> **gösterilmeyecek** ve `render_digest_html` yalnız `topic_type='bolge'` tercihlerini filtrelemeye
> devam edecektir. Bu bilinçli bir kapsam sınırıdır, eksik iş değildir.

### 22.9 Kabul kriterleri (GERÇEK ÇALIŞTIRMA — sırayla F0 → F1 → F2 → F3 → F4 → F5)

**F0 — JSON sözleşmesi + digest içeriği:**
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
python3 generator/build.py generator/incoming/2026-09-04-sabah.json --force
python3 -c "import json;d=json.load(open('dist/api/latest.json'));print('sections:',len(d.get('sections',[])));print('article0:',sorted(d['articles'][0].keys()))"
# sections >= 1 OLMALI; article0 içinde 'sira' VE 'slug' OLMALI
python3 -c "import json;d=json.load(open('dist/api/latest.json'));print('sira ornek:',[a['sira'] for a in d['articles'][:5]])"   # None DEĞİL
curl -s https://daily.kibusiness.co/api/latest.json | python3 -c "import json,sys;print(len(json.load(sys.stdin).get('sections',[])))"   # >=1
docker compose up -d --build api
TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/email-preview > /tmp/prev_f0.html
grep -c "<h3>" /tmp/prev_f0.html      # >0 OLMALI (F0 öncesi 0'dı — asıl kanıt)
grep -c "app-api/t?tk=" /tmp/prev_f0.html   # >0 (slug geri geldi, takip linkleri çalışıyor)
```

**F1 — Welcome mail:**
```bash
curl -s -X POST https://daily.kibusiness.co/app-api/subscribe -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'
# gelen kutusundan ONAY linkine tıkla
docker logs kidaily-api 2>&1 | grep -i "welcome mail sent"        # >=1 satır
# GELEN KUTUSU (zorunlu, gözle): "hoş geldin" maili GELDİ, /hesap linki ve unsubscribe linki var
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(\"select status,confirmed_at from subscribers where email='kibusiness.global@gmail.com'\")))"   # active
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/confirm/<AYNI_TOKEN>"   # 400 (replay) — İKİNCİ welcome maili GİTMEMELİ
docker logs kidaily-api 2>&1 | grep -ci "welcome mail sent"       # yukarıdaki sayıyla AYNI kalmalı
```

**F2 — Üyelik hatırlatması:**
```bash
docker compose restart api && sleep 3 && docker compose restart api && sleep 3
docker exec kidaily-api python -c "import sqlite3;print([r[1] for r in sqlite3.connect('/app/data/kidaily.db').execute('PRAGMA table_info(subscribers)')])"
# reminder_sent_at VE digest_mode görünmeli
docker logs kidaily-api 2>&1 | grep -ci "duplicate column"        # 0
docker exec kidaily-api python -c "import py_compile;py_compile.compile('/app/scripts/send_membership_reminder.py',doraise=True);print('ok')"
# Yapay test verisi: 4 gün önce onaylanmış, personalize=0 bir abone
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
c.execute(\"insert or ignore into subscribers(email,status,confirmed_at,personalize) values('kibusiness.global@gmail.com','active',datetime('now','-4 days'),0)\")
c.execute(\"update subscribers set status='active',personalize=0,reminder_sent_at=NULL,confirmed_at=datetime('now','-4 days') where email='kibusiness.global@gmail.com'\");c.commit()"
docker exec kidaily-api python /app/scripts/send_membership_reminder.py; echo "exit=$?"       # exit=0, found=1 sent=1
# GELEN KUTUSU (zorunlu, gözle): hatırlatma maili GELDİ
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(\"select email,reminder_sent_at from subscribers where reminder_sent_at is not null\")))"
docker exec kidaily-api python /app/scripts/send_membership_reminder.py | grep -o 'found=[0-9]*'   # İKİNCİ çalıştırma found=0 (tek seferlik kanıtı)
# personalize=1 abone hatırlatma ALMAMALI:
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');c.execute(\"update subscribers set personalize=1,reminder_sent_at=NULL where email='kibusiness.global@gmail.com'\");c.commit()"
docker exec kidaily-api python /app/scripts/send_membership_reminder.py | grep -o 'found=[0-9]*'   # found=0
bash /opt/ki-ecosystem/apps/Ki_Daily/api/scripts/send_membership_reminder.sh; echo "exit=$?"   # exit=0
crontab -l | grep -c send_membership_reminder.sh   # 1
crontab -l | grep -c .                             # 21 (önceki 20 + 1 — hiçbir satır kaybolmadı)
```

**F3 — Özet mod:**
```bash
curl -s -b /tmp/c.txt https://daily.kibusiness.co/app-api/me | python3 -m json.tool | grep digest_mode   # "full"
curl -s -b /tmp/c.txt -X PUT https://daily.kibusiness.co/app-api/me/preferences -H 'Content-Type: application/json' -d '{"personalize":true,"digest_mode":"ozet"}'
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select email,digest_mode from subscribers where digest_mode is not null')))"
curl -s -b /tmp/c.txt -o /dev/null -w '%{http_code}\n' -X PUT https://daily.kibusiness.co/app-api/me/preferences -H 'Content-Type: application/json' -d '{"digest_mode":"saçma"}'   # 400
# Önizlemeyle bölüm başına haber sayısı karşılaştırması:
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/email-preview > /tmp/prev_full.html
# aboneyi ozet yap, tekrar önizle (önizleme admin abonesini kullanır — admin'in digest_mode'unu değiştir)
grep -c "<h3>" /tmp/prev_full.html      # N
# ozet moda alıp tekrar: her bölümde en fazla 2 <h3> olmalı
python3 - <<'EOF'
import re
h=open('/tmp/prev_ozet.html',encoding='utf-8').read()
blocks=re.split(r'<h2[^>]*>',h)[2:]        # ilk ikisi başlık/tarih
print([len(re.findall(r'<h3',b)) for b in blocks])   # her eleman <= 2 OLMALI
EOF
# GELEN KUTUSU (zorunlu, gözle): ozet modda her bölümde 2 haber, tam modda hepsi
curl -s https://daily.kibusiness.co/hesap | grep -c "Öne çıkan 2 haber"        # 1
curl -s https://daily.kibusiness.co/hesap | grep -ci "önem skor"               # 0 (YASAK ifade)
python3 generator/build.py generator/incoming/2026-09-04-sabah.json --force
ls -l dist/hesap.html && curl -s https://daily.kibusiness.co/hesap | grep -c "Öne çıkan 2 haber"   # 1 — build hesap.html'i SİLMEDİ
```

**F4 — `topic_type` hazırlığı:**
```bash
curl -s -b /tmp/c.txt -X PUT https://daily.kibusiness.co/app-api/me/preferences -H 'Content-Type: application/json' -d '{"personalize":true,"preferences":[{"topic_type":"ilgi_alani","topic_key":"yapay-zeka","interest_level":"want"}]}'
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select topic_type,topic_key,interest_level,source from subscriber_preferences')))"
# topic_type='ilgi_alani' satırı VAR, hata YOK
curl -s -b /tmp/c.txt -o /dev/null -w '%{http_code}\n' -X PUT https://daily.kibusiness.co/app-api/me/preferences -H 'Content-Type: application/json' -d '{"preferences":[{"topic_type":"kotu_deger","topic_key":"x","interest_level":"want"}]}'   # 400
curl -s -b /tmp/c.txt -o /dev/null -w '%{http_code}\n' -X PUT https://daily.kibusiness.co/app-api/me/preferences -H 'Content-Type: application/json' -d '{"preferences":[{"topic_type":"bolge","topic_key":"Türkiye","interest_level":"belki"}]}'   # 400 (500 DEĞİL)
# ilgi_alani tercihi digest'i BOZMAMALI (yalnız bolge filtreleniyor):
curl -s -b /tmp/admin.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/email-preview   # 200
curl -s https://daily.kibusiness.co/hesap | grep -ci "ilgi alanı"   # 0 (UI'da gösterilmiyor — kapsam sınırı)
```

**F5 — Daily workflow doğrulaması (yeni kod yok):**
```bash
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
jobs=list(c.execute(\"select id,edition_issue,status,total,sent,failed from send_jobs where created_at >= datetime('now','-3 days') order by id\"))
print('son 3 gun isleri:',jobs)
assert jobs, 'HATA: son 3 gunde hic send_job yok — gunluk workflow calismiyor'
for j in jobs:
    assert j[2]=='completed', f'HATA: job {j[0]} status={j[2]}'
    n=list(c.execute(\"select count(*) from send_log where job_id=? and status='sent'\",(j[0],)))[0][0]
    assert n>=1, f'HATA: job {j[0]} icin sent kaydi yok'
    print(f'job {j[0]} OK: sent={n}')
print('F5 GECTI')"
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select edition_issue,count(*) from send_jobs group by 1 having count(*)>1')))"   # [] (idempotency korundu)
docker logs kidaily-api 2>&1 | tail -30 | grep -ci traceback     # 0
```

### 22.10 Haiku görev tanımı — Dalga F

> `PLAN_KONSOLIDE_5_DALGA.md` **§22 (Dalga F)**'yi uygula. Büyük Dalga A-E **çalışan production
> kodudur** — bozmadan üzerine ekle.
>
> **ÖNCE §22.0'daki S1-S5 sapma tablosunu oku ve kabul et.** Fable raporunun `page_account.html`,
> `sira` hazır ve "whitelist gevşetilecek" varsayımları KODA UYMUYOR; §22.0 bağlayıcıdır.
>
> Altı alt-bölümü **bu sırayla** bitir ve her birinin kabul kriterlerini gerçekten çalıştırdıktan
> SONRA bir sonrakine geç: **F0 → F1 → F2 → F3 → F4 → F5.**
>
> **F0 (ön koşul, atlanamaz):** `generator/build.py:_edition_api_dict()`'e §22.4'teki üç eklemeyi
> **birebir** yap — mevcut `articles` listesini ve alan adlarını DEĞİŞTİRME (dist/, feed.xml,
> sitemap ve site JS'i ona bağlı). `send.py:render_digest_html()`'e §22.4'teki geriye dönük yedeği
> ekle (eski JSON dosyaları `sections` içermiyor). F0'ın kanıtı `grep -c "<h3>" /tmp/prev_f0.html`
> çıktısının **0'dan büyük** olmasıdır — bu düzeltme öncesi digest e-postaları hiç haber içermiyordu.
>
> **F1:** `subs.py:confirm_subscription` imzasına `background_tasks: BackgroundTasks` ekle ve
> `background_tasks.add_task(...)` ile hoş geldin maili gönder. **K1/K6:** mevcut
> `api/app/mailer.py:send_email(recipient, subject, html_body, plain_text=None)` kullanılır; yeni
> tablo, yeni kuyruk, Celery/Redis **YOK**. Mail gönderimi başarısız olsa bile `confirm` akışı 200
> dönmeye devam etmeli (`send_email` zaten hatayı yutuyor). Welcome maili **yalnız gerçek geçişte**
> gider — replay edilen token 400 döndüğü için ikinci mail gitmez, bunu kabul kriterinde kanıtla.
> Mail gövdesine unsubscribe linki koy (`create_token('unsubscribe', ...)`), href'i ile görünen
> metni AYNI olsun (Dalga B kuralı).
>
> **F2:** `api/scripts/send_membership_reminder.py` + `.sh` çiftini `check_bounces.py` /
> `run_bounce_check.sh` desenini **birebir tekrar ederek** yaz. Yalnız stdlib + mevcut
> `app.db.db_session` + `app.mailer.send_email`; `requirements.txt`'ye **DOKUNMA**. §22.6'daki SQL'i
> aynen kullan. Her abone kendi `try/except Exception` bloğunda; script asla sıfırdan farklı exit
> code vermez. `reminder_sent_at` yalnız `send_email` `True` dönerse işaretlenir (aksi halde bir
> sonraki gün tekrar denenir). `personalize=1` olan aboneye **asla** hatırlatma gitmez. Kolonları
> `schema.sql`'e **YAZMA** — §22.5'teki `_ensure_column()` çağrılarını `db.py:init_db()` içindeki
> mevcut `is_admin` satırının hemen altına ekle; art arda iki `docker compose restart api`
> "duplicate column name" vermemeli. Kolonlara **CHECK kısıtı EKLEME** (§22.5'teki gerekçe). Cron
> satırını `crontab -l` çıktısını **KORUYARAK** ekle — kabul kriterindeki `crontab -l | grep -c .`
> sayısı 21 olmalı, 1 olmamalı.
>
> **F3:** `digest_mode`'u mevcut `personalize` SELECT'ine ekleyerek çek, **ek sorgu açma**. Kırpma
> mantığı §22.7'deki kod bloğuyla aynı olsun; `sira` yoksa dizi sırasını koru. Beklenmeyen
> `digest_mode` değeri `'full'` davranışına düşsün (fail-safe, exception atma). `dist/hesap.html`'i
> **elle** düzenle (Jinja2 şablonu üretme, `api/templates/page_account.html` oluşturma — S1);
> sayfanın mevcut istemci tarafı JS akışını (`checkSession`, `showAccount`) bozma, yalnız iki radio
> + `PUT` gövdesine `digest_mode` alanı ekle. **UI metni "Öne çıkan 2 haber" olacak; "önem skoru",
> "en önemli", "AI seçimi" gibi ifadeler YASAK** (§22.7 şeffaflık kuralı) ve yeni bir önem skoru
> alanı İCAT ETME.
>
> **F4:** `me.py`'ye §22.8'deki iki whitelist'i EKLE (mevcut bir whitelist'i gevşetmiyorsun — hiç
> yoktu, S3). Whitelist dışı değer 400 dönsün, 500 DEĞİL. `subscriber_preferences` tablosuna,
> `topic_type` kolonuna veya `schema.sql`'e **HİÇBİR** değişiklik yapma — CHECK kısıtı yok, migrasyon
> gerekmiyor. `/hesap`'a ilgi alanı seçeneği **EKLEME** ve `render_digest_html`'in bölge filtresini
> `ilgi_alani`'nı kapsayacak şekilde **GENİŞLETME** — §22.8'deki owner notu bu dalganın kapsam
> sınırıdır.
>
> **F5:** Yeni kod yazmayacaksın; yalnız §22.9'daki F5 doğrulama script'ini çalıştır ve çıktısını
> raporla. `assert` patlarsa bunu **başarısızlık olarak bildir**, gizlemeye çalışma veya veri uydurma.
>
> Bitirince **altı alt-bölümün kabul kriterlerinin TAMAMINI gerçekten çalıştır** — F1, F2 ve F3'teki
> "GELEN KUTUSU (zorunlu, gözle)" adımlarını gerçek gelen kutusunda doğrula. Yalnız `python -m
> py_compile` / syntax kontrolü **yeterli DEĞİLDİR**. Çıktıları komut komut raporla; çalıştıramadığın
> bir kriter varsa hangisi ve neden olduğunu açıkça yaz.

---

## 23. Dalga G — Referral/Paylaşım Sistemi + KVKK Etkisi

**Ön koşul: Dalga F tamamlanmış olmalı** (`dist/hesap.html` F3'te zaten düzenlendi; G aynı dosyaya
ikinci kez dokunur — çakışmayı önlemek için sıra zorunludur).

### 23.1 Kapsam

Abonenin kendi imzalı paylaşım linkini üretip 8 kanalda dağıtabilmesi, tıklamaların gizlilik-korumalı
biçimde sayılması ve tıklamanın aboneliğe dönüşmesinin eşleştirilmesi. KVKK açısından kritik olan
şey **iki farklı FK silme davranışı**dır (§23.3).

Kapsam dışı (bilinçli, over-engineering yasağı): 30 günlük dönüşüm penceresi, referral cookie'si,
partner API-key sistemi, RSS'e otomatik referral item enjeksiyonu, ödül/gamification.

### 23.2 Oluşturulacak dosyalar

```
api/app/routers/referral.py                  (yeni router)
generator/templates/embed.html               (iframe dostu statik gömme sayfası kaynağı)
```

### 23.3 Şema ekleri — `api/schema.sql`'in SONUNA (mevcut tablolara DOKUNULMAZ)

```sql
-- Referral / Paylaşım Sistemi (Dalga G)
CREATE TABLE IF NOT EXISTS referral_links (
  id                     INTEGER PRIMARY KEY AUTOINCREMENT,
  referrer_subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
  platform               TEXT NOT NULL CHECK (platform IN ('x','instagram','facebook','linkedin','bluesky','embed','rss','api')),
  token_nonce            TEXT NOT NULL UNIQUE,
  label                  TEXT,
  created_at             TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_referral_links_referrer ON referral_links(referrer_subscriber_id);

CREATE TABLE IF NOT EXISTS referral_clicks (
  id                      INTEGER PRIMARY KEY AUTOINCREMENT,
  referral_link_id        INTEGER NOT NULL REFERENCES referral_links(id) ON DELETE CASCADE,
  clicked_at              TEXT NOT NULL DEFAULT (datetime('now')),
  ip_hash                 TEXT,
  user_agent              TEXT,
  referer_header          TEXT,
  converted_subscriber_id INTEGER REFERENCES subscribers(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_referral_clicks_link ON referral_clicks(referral_link_id);
```

Ek bir `UNIQUE` kısıtı ihtiyacı: aynı abone + aynı platform için ikinci link üretilmemeli. Bu
**kod seviyesinde** (INSERT öncesi SELECT) sağlanır — tablo kısıtı olarak eklenmez, çünkü ileride
etiketli (`label`) çoklu link ihtimali kapatılmasın.

> **KVKK — FK davranışı, ŞEMA YARATILIRKEN DOĞRU VERİLMELİ (Haiku'ya kritik uyarı):**
> - `referral_links.referrer_subscriber_id` → **`ON DELETE CASCADE`**: davet eden kişi KVKK md.11
>   kapsamında hesabını silerse ürettiği tüm linkler ve (ikinci CASCADE ile) o linklerin tıklamaları
>   da silinir. Silinen kullanıcıya ait hiçbir iz kalmaz.
> - `referral_clicks.converted_subscriber_id` → **`ON DELETE SET NULL`**: davet EDİLEN kişi hesabını
>   silerse tıklama satırı korunur ama kişiye bağlantısı NULL'a düşer. Böylece davet edenin "1 tık,
>   1 dönüşüm" istatistiği bozulmaz, ama silinen kişinin kişisel verisi sistemde kalmaz.
> **SQLite'ta bir FK'nın silme davranışını sonradan değiştirmek `ALTER TABLE` ile MÜMKÜN DEĞİLDİR** —
> tabloyu yeniden yaratıp veriyi kopyalamayı gerektirir. Bu iki satır ilk yazımda doğru olmak
> ZORUNDADIR. Yazdıktan sonra `sqlite_master`'daki DDL'i okuyup iki davranışı ayrı ayrı doğrula
> (kabul kriterinde var).

`api/app/db.py:init_db()` `schema.sql`'i `;` karakterinden split ederek çalıştırıyor (S5) — yukarıdaki
DDL bu kurala uygundur (string literal içinde `;` yok). `PRAGMA foreign_keys` **her bağlantıda ayrıca
açılmalıdır**; `db.py:get_db_connection()` şu an bunu yapmıyor, bu yüzden CASCADE/SET NULL testleri
`PRAGMA foreign_keys=ON` ile açıkça çalıştırılır ve Haiku `get_db_connection()`'a
`conn.execute('PRAGMA foreign_keys=ON')` satırını **ekler** (Dalga E'nin `DELETE /me` CASCADE
davranışı da bundan fayda görür; mevcut davranışı bozmaz).

### 23.4 Token mekanizması — `used_tokens` bypass kararı ve KANITI

Referral token'ı **yeni bir mekanizma değildir**: mevcut `api/app/tokens.py`'nin
`create_token`/`verify_token` çifti `purpose='referral'` ile kullanılır (K1 — tek token mekanizması).

**Replay engelinin bypass edilmesi kod düzeyinde doğrulanmıştır.** `verify_token` içindeki tek
kontrol şudur:

```python
# api/app/tokens.py — mevcut kod, DEĞİŞTİRİLMEZ
if expected_purpose in ['confirm', 'login', 'review']:
    ...  # used_tokens SELECT + INSERT (tek kullanımlık)
```

`'referral'` bu listede olmadığı için `used_tokens` mantığı **hiç devreye girmez** — tıpkı hâlihazırda
sınırsız kullanılan `'unsubscribe'` ve `'track'` purpose'ları gibi. Yani referral linkinin sınırsız
kullanılabilirliği için **hiçbir kod değişikliği gerekmez ve bu listeye `'referral'` EKLENMEZ**.
Haiku bu davranışı kabul kriterinde aynı token'ı 3 kez çağırarak kanıtlar. TTL: `create_token`
`ttl_seconds=None` ile çağrıldığında payload'daki `e` alanı `None` olur ve süre kontrolü atlanır —
referral linkleri süresizdir (doğrulanmıştır).

**Gerekli tek imza genişletmesi (geriye dönük uyumlu):** `create_token()` nonce'u kendi içinde üretiyor
ve **dışarıya dönmüyor**; bu yüzden `referral_links.token_nonce` doldurulamaz. İki opsiyonel parametre
eklenir, mevcut beş çağrı noktası (confirm/login/unsubscribe/review/track) **hiç etkilenmez**:

```python
def create_token(
    purpose: str,
    subscriber_id: int,
    ttl_seconds: Optional[int] = None,
    nonce: Optional[str] = None,        # YENİ (G) — verilmezse eskisi gibi generate_nonce()
    extra: Optional[Dict] = None,       # YENİ (G) — payload'a ek alan (referral için {"pl": platform})
) -> str:
```
`nonce = nonce or generate_nonce()`, payload `extra` ile `payload.update(extra)` şeklinde genişletilir.
`verify_token` **zaten** `nonce`'u döndürüyor; `platform` bilgisinin **yetkili kaynağı payload değil,
`referral_links` satırıdır** (payload'daki `pl` yalnız teşhis içindir — güvenlik kararı buna
dayandırılmaz).

### 23.5 Yeni endpoint'ler

| Metot | Yol | Auth | Açıklama |
|---|---|---|---|
| POST | `/referral/create` | `kid_sess` oturumu (401) | `{"platform":"x"}` → varsa mevcut linki, yoksa `referral_links` INSERT + imzalı token → `{"share_url":"https://daily.kibusiness.co/r/<token>","platform":"x"}` |
| GET | `/r/{token}` | yok (herkese açık) | `verify_token(token,'referral')` → `referral_clicks` INSERT → **302** `{SITE_BASE}/?ref=<nonce>` |
| GET | `/referral/stats` | `kid_sess` oturumu | Kullanıcının kendi linkleri + **agregatif** tık/dönüşüm sayıları (ham IP/UA **YOK**) |

`GET /r/{token}` davranış kuralları (Dalga B'deki `/t` felsefesinin birebir tekrarı):
- **Her koşulda 302 döner** — bozuk/eksik token da dahil; bozuk token'da yalnız `referral_clicks`
  satırı yazılmaz ve `?ref=` eklenmez. 4xx/5xx **asla** dönmez.
- IP asla düz yazılmaz: `api/app/privacy.py:ip_hash()` kullanılır (mevcut hâli tuzsuz sha256[:16] —
  bu dalgada değiştirilmez, ama `referer_header` en fazla 255 karaktere kırpılır ve `user_agent`
  255 karaktere kırpılır; sınırsız kullanıcı girdisi DB'ye yazılmaz).
- Açık yönlendirme yasağı: yönlendirme hedefi **daima** `settings.SITE_BASE` ile başlar; token
  payload'ından veya query'den gelen hiçbir değer hedefe konmaz.

### 23.6 Dönüşüm eşleştirmesi (basit, bilinçli olarak dar)

- `generator/templates/base.html` — mevcut `ki-daily-subscribe-form` submit handler'ındaki
  `fetch('https://daily.kibusiness.co/app-api/subscribe', ...)` gövdesine, sayfa URL'sinde `?ref=`
  varsa `ref` alanı eklenir:
  `const ref = new URLSearchParams(location.search).get('ref');` → `body: JSON.stringify({email, ...(ref ? {ref} : {})})`.
  **Modal / ki-player / diğer script'lere DOKUNULMAZ.**
- `api/app/routers/subs.py` — `SubscribeRequest`'e `ref: Optional[str] = None` eklenir; değeri
  `subscribers` tablosuna **yazılmaz**, yalnız pending kaydın id'siyle birlikte geçici olarak
  taşınır. Eşleştirme aboneliğin **`active` olduğu anda** (`confirm_subscription`) yapılabilmesi için
  `ref` nonce'u onay token'ının `extra` alanında taşınır (yeni tablo/kolon gerekmez):

```sql
-- confirm_subscription içinde, status='active' UPDATE'inden SONRA:
UPDATE referral_clicks
   SET converted_subscriber_id = ?
 WHERE id = (
   SELECT rc.id FROM referral_clicks rc
     JOIN referral_links rl ON rl.id = rc.referral_link_id
    WHERE rl.token_nonce = ?
      AND rc.converted_subscriber_id IS NULL
    ORDER BY rc.clicked_at DESC
    LIMIT 1
 );
```

**Kapsam dışı (uygulanmaz):** 30 günlük pencere, referral cookie'si, çok-dokunuşlu atıf. Eşleştirme
yalnız "aynı akış içinde taşınan `ref` nonce'u" ile yapılır; eşleşme bulunamazsa **sessizce geçilir**
(abonelik akışı hiçbir koşulda bundan etkilenmez, `try/except Exception` içinde).

### 23.7 `/hesap` — 8 platform butonu

`dist/hesap.html`'e (Dalga F3'te zaten dokunulan dosya) 8 buton eklenir; her biri
`POST /app-api/referral/create` çağırır ve dönen `share_url`'i kopyalanabilir bir input'ta gösterir.

| Platform | Davranış |
|---|---|
| `x`, `instagram`, `facebook`, `linkedin`, `bluesky` | Paylaşım metni + `share_url` gösterilir (platformun kendi paylaşım URL'si açılabilir) |
| `embed` | `share_url` + `<iframe src="https://daily.kibusiness.co/embed.html?ref=<nonce>">` gömme kodu gösterilir |
| `rss` | **Yalnız paylaşım metni + link üretir.** `dist/feed.xml`'e DOKUNULMAZ, RSS item'larına referral linki **ENJEKTE EDİLMEZ** |
| `api` | Yalnız "API erişimi için iletişime geç" notu/linki. **Gerçek partner API-key sistemi bu dalganın kapsamında DEĞİL** |

**Embed sayfası:** `generator/templates/embed.html` (yeni Jinja2 şablonu — son sayının manşetlerini
gösteren, iframe dostu, harici CDN/JS içermeyen basit sayfa). `generator/build.py:_render_into()`
içine tek satır render eklenir:

```python
embed_tpl = env.get_template("embed.html")
(out_dir / "embed.html").write_text(
    embed_tpl.render(edition=editions_sorted[-1]), encoding="utf-8"
)
```
`_verify_render()`'ın zorunlu dosya listesine (`build.py` ~satır 294) **eklenmez** — ilk çalıştırmada
doğrulamayı kırmasın.

### 23.8 `/me/export` — agregatif referral eklemesi (KVKK)

`api/app/routers/me.py:export_user_data()` çıktısına yeni bir anahtar eklenir. **Ham `ip_hash`,
`user_agent`, `referer_header` DÖNDÜRÜLMEZ** — kullanıcının kendi verisi olmayan üçüncü kişi
tıklamalarına ait teknik veriyi kendisine açmak yeni bir gizlilik yüzeyi yaratır:

```sql
SELECT rl.id,
       rl.platform,
       rl.label,
       rl.created_at,
       COUNT(rc.id)                          AS click_count,
       COUNT(rc.converted_subscriber_id)     AS conversion_count
  FROM referral_links rl
  LEFT JOIN referral_clicks rc ON rc.referral_link_id = rl.id
 WHERE rl.referrer_subscriber_id = ?
 GROUP BY rl.id
 ORDER BY rl.created_at;
```
`token_nonce` **export'a dahil edilmez** (linkin kendisi `/hesap`'tan alınır; export dosyası bir
paylaşım artefaktına dönüşmemeli). `/referral/stats` aynı SQL'i kullanır.

### 23.9 Kabul kriterleri (GERÇEK ÇALIŞTIRMA — sırayla)

**G1 — Şema ve FK davranışları (en kritik):**
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
docker compose up -d --build api
docker compose restart api && sleep 3 && docker compose restart api && sleep 3
docker logs kidaily-api 2>&1 | grep -ci "already exists\|duplicate column\|traceback"    # 0
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');print(sorted(r[0] for r in c.execute(\"select name from sqlite_master where type='table'\")))"
# referral_links VE referral_clicks listede
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');print(list(c.execute(\"select sql from sqlite_master where name='referral_links'\"))[0][0])" | grep -c "ON DELETE CASCADE"      # 1
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');print(list(c.execute(\"select sql from sqlite_master where name='referral_clicks'\"))[0][0])" | grep -c "ON DELETE CASCADE"     # 1 (referral_link_id)
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');print(list(c.execute(\"select sql from sqlite_master where name='referral_clicks'\"))[0][0])" | grep -c "ON DELETE SET NULL"    # 1 (converted_subscriber_id)
# Mevcut tablolar DEĞİŞMEDİ:
docker exec kidaily-api python -c "import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');print(list(c.execute(\"select sql from sqlite_master where name='reading_events'\"))[0][0])"
docker exec kidaily-api python -c "import sqlite3;print('satirlar:',list(sqlite3.connect('/app/data/kidaily.db').execute('select (select count(*) from subscribers),(select count(*) from reading_events),(select count(*) from send_log)')))"   # hiçbiri düşmedi
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('PRAGMA foreign_keys')))"   # (1,) — get_db_connection açıyor
```

**G2 — Token: sınırsız kullanım (used_tokens bypass kanıtı):**
```bash
curl -s -b /tmp/c.txt -X POST https://daily.kibusiness.co/app-api/referral/create -H 'Content-Type: application/json' -d '{"platform":"x"}'
# {"share_url":"https://daily.kibusiness.co/r/<TOKEN>","platform":"x"}
REF_URL=$(curl -s -b /tmp/c.txt -X POST https://daily.kibusiness.co/app-api/referral/create -H 'Content-Type: application/json' -d '{"platform":"x"}' | python3 -c "import json,sys;print(json.load(sys.stdin)['share_url'])")
echo "$REF_URL"
for i in 1 2 3; do curl -s -o /dev/null -w "$i: %{http_code} %{redirect_url}\n" "$REF_URL"; done
# ÜÇ kez de 302 + Location .../?ref=<nonce> — replay engeli DEVREYE GİRMEMELİ
docker exec kidaily-api python -c "import sqlite3;print('used_tokens referral:',list(sqlite3.connect('/app/data/kidaily.db').execute(\"select count(*) from used_tokens where purpose='referral'\")))"   # 0 — BYPASS KANITI
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select count(*) from referral_clicks')))"   # 3
# aynı platformda ikinci create yeni satır AÇMAZ:
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(\"select platform,count(*) from referral_links group by 1\")))"   # x -> 1
# mevcut tek kullanımlık token'lar BOZULMADI:
curl -s -X POST https://daily.kibusiness.co/app-api/auth/login -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'
# gelen kutusundan magic-linki al, İKİ kez çağır:
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/auth/callback/<LOGIN_TOKEN>"   # 302
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/auth/callback/<AYNI_TOKEN>"    # 400 — login replay engeli HÂLÂ ÇALIŞIYOR
```

**G3 — `/r/{token}` dayanıklılığı ve gizlilik:**
```bash
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' "https://daily.kibusiness.co/app-api/r/bozuktoken"        # 302, ?ref= YOK
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/r/"                                  # 302 veya 404, 5xx ASLA
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select count(*) from referral_clicks')))"   # bozuk token satır EKLEMEDİ (3'te kaldı)
curl -s -o /dev/null "$REF_URL" -H 'Referer: https://x.com/someuser/status/123' -A 'TestAgent/1.0'
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select ip_hash,user_agent,referer_header from referral_clicks order by id desc limit 1')))"
# ip_hash HASH (nokta içeren IP DEĞİL); user_agent/referer <=255 karakter
docker exec kidaily-api python -c "
import sqlite3;r=list(sqlite3.connect('/app/data/kidaily.db').execute('select ip_hash from referral_clicks'))
assert not any('.' in (x[0] or '') for x in r), 'HATA: düz IP yazılmış'
print('ip gizliligi OK')"
# açık yönlendirme denemesi:
curl -s -o /dev/null -w '%{redirect_url}\n' "$REF_URL&next=https://evil.example.com"   # daima daily.kibusiness.co ile başlar
docker logs kidaily-api 2>&1 | tail -20 | grep -ci traceback    # 0
```

**G4 — Dönüşüm eşleştirmesi:**
```bash
NONCE=$(curl -s -o /dev/null -w '%{redirect_url}' "$REF_URL" | sed 's/.*ref=//')
echo "nonce=$NONCE"
curl -s -X POST https://daily.kibusiness.co/app-api/subscribe -H 'Content-Type: application/json' -d "{\"email\":\"kibusiness.global@gmail.com\",\"ref\":\"$NONCE\"}"
# gelen kutusundan ONAY linkine tıkla
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select id,referral_link_id,converted_subscriber_id from referral_clicks order by id')))"
# EN AZ BİR satırda converted_subscriber_id DOLU
# ref OLMADAN abonelik akışı bozulmuyor:
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/subscribe -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'   # 200
# geçersiz ref abonelik akışını ÇÖKERTMİYOR:
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/subscribe -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com","ref":"yokboylenonce"}'   # 200
python3 generator/build.py generator/incoming/2026-09-04-sabah.json --force
grep -c "ref" dist/index.html                      # >=1
grep -c "URLSearchParams" dist/index.html          # >=1
# Tarayıcı (zorunlu): daily.kibusiness.co/?ref=<NONCE> aç → habere tıkla → MODAL AÇILMALI (bozulmadı)
```

**G5 — KVKK: iki FK davranışının GERÇEK silme testi:**
```bash
# (a) Davet EDİLEN kişi silinirse → SET NULL, tıklama satırı KALIR
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');c.execute('PRAGMA foreign_keys=ON')
sid=list(c.execute('select converted_subscriber_id from referral_clicks where converted_subscriber_id is not null limit 1'))[0][0]
before=list(c.execute('select count(*) from referral_clicks'))[0][0]
c.execute('delete from subscribers where id=?',(sid,));c.commit()
after=list(c.execute('select count(*) from referral_clicks'))[0][0]
nulled=list(c.execute('select count(*) from referral_clicks where converted_subscriber_id is null'))[0][0]
print(f'once={before} sonra={after} null={nulled}')
assert before==after, 'HATA: SET NULL yerine satir silindi'
print('SET NULL OK — istatistik korundu, kisisel veri gitti')"

# (b) Davet EDEN kişi silinirse → CASCADE, link VE tıklamaları SİLİNİR
docker exec kidaily-api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');c.execute('PRAGMA foreign_keys=ON')
rid=list(c.execute('select referrer_subscriber_id from referral_links limit 1'))[0][0]
lid=list(c.execute('select id from referral_links where referrer_subscriber_id=?',(rid,)))
print('silinecek linkler:',lid)
c.execute('delete from subscribers where id=?',(rid,));c.commit()
print('kalan link:',list(c.execute('select count(*) from referral_links where referrer_subscriber_id=?',(rid,))))
print('kalan tik:',list(c.execute('select count(*) from referral_clicks where referral_link_id in (%s)'%','.join(str(x[0]) for x in lid) if lid else 'select 0')))
print('CASCADE OK')"
# DELETE /me üzerinden uçtan uca (Dalga E endpoint'i, bozulmadı):
curl -s -b /tmp/c.txt -X DELETE https://daily.kibusiness.co/app-api/me -o /dev/null -w '%{http_code}\n'   # 200
```

**G6 — `/hesap`, embed, RSS ve export:**
```bash
curl -s https://daily.kibusiness.co/hesap > /tmp/hesap_g.html
for p in x instagram facebook linkedin bluesky embed rss api; do echo -n "$p: "; grep -ci "$p" /tmp/hesap_g.html; done   # 8'i de >=1
grep -c "Öne çıkan 2 haber" /tmp/hesap_g.html      # 1 — Dalga F3 eklemesi BOZULMADI
grep -ci "referral/create" /tmp/hesap_g.html       # >=1
python3 generator/build.py generator/incoming/2026-09-04-sabah.json --force; echo "exit=$?"   # exit=0
ls -l dist/embed.html
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/embed.html          # 200
curl -s https://daily.kibusiness.co/embed.html | grep -ci "cdn\.\|googleapis\|<script src=\"http"   # 0 (harici bağımlılık yok)
# RSS'e DOKUNULMADI:
curl -s https://daily.kibusiness.co/feed.xml | grep -ci "app-api/r/\|?ref="   # 0
git diff --stat -- dist/feed.xml generator/build.py | tail -3                 # feed.xml çıktısında referral YOK
# export agregatif mi:
curl -s -b /tmp/c2.txt https://daily.kibusiness.co/app-api/me/export | python3 -m json.tool > /tmp/exp.json
grep -c "referral_links" /tmp/exp.json           # 1
grep -c "click_count" /tmp/exp.json              # >=1
grep -ci "token_nonce\|referer_header" /tmp/exp.json   # 0 — nonce ve ham teknik veri SIZMIYOR
python3 -c "
import json;d=json.load(open('/tmp/exp.json'))
for r in d.get('referral_links',[]):
    assert 'ip_hash' not in r and 'user_agent' not in r, 'HATA: ham teknik veri export edilmis'
print('export gizliligi OK')"
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/referral/create -X POST -H 'Content-Type: application/json' -d '{"platform":"x"}'   # 401 (oturumsuz)
curl -s -b /tmp/c2.txt -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/referral/create -H 'Content-Type: application/json' -d '{"platform":"myspace"}'   # 400 (whitelist)
# Diğer akışlar bozulmadı:
curl -s -b /tmp/admin.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/dashboard   # 200
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/    # 200
```

### 23.10 Haiku görev tanımı — Dalga G

> `PLAN_KONSOLIDE_5_DALGA.md` **§23 (Dalga G)**'yi uygula. **Ön koşul: Dalga F bitmiş olmalı** —
> `dist/hesap.html`'e ikinci kez dokunacaksın, F3'ün "Öne çıkan 2 haber" bölümünü **silme**.
>
> **EN KRİTİK MADDE — §23.3'teki FK davranışları.** `referral_links.referrer_subscriber_id`
> **`ON DELETE CASCADE`**, `referral_clicks.converted_subscriber_id` **`ON DELETE SET NULL`**
> olacak. **SQLite'ta bir FK'nın silme davranışı sonradan `ALTER TABLE` ile DEĞİŞTİRİLEMEZ** —
> tabloyu yeniden yaratmayı ve veri kopyalamayı gerektirir. Bu iki satırı ilk yazımda doğru yaz,
> sonra `sqlite_master`'dan DDL'i okuyup üç `grep -c` kontrolüyle (G1) ayrı ayrı doğrula. İkisini
> karıştırma: davet EDEN silinince izleri tamamen gider (CASCADE), davet EDİLEN silinince istatistik
> kalır ama kişi bağlantısı kopar (SET NULL).
>
> **Yeni tabloları `api/schema.sql`'in SONUNA** `CREATE TABLE IF NOT EXISTS` ile ekle. **Mevcut
> HİÇBİR tabloya DOKUNMA** — `subscribers`, `subscriber_preferences`, `reading_events`,
> `engagement_events` DDL'leri bit bit aynı kalacak (CHECK kısıtları SQLite'ta genişletilemez).
> `db.py:init_db()` `schema.sql`'i `;` karakterinden **split ederek** çalıştırıyor — DDL'de string
> literal içinde `;` KULLANMA. `db.py:get_db_connection()`'a `conn.execute('PRAGMA foreign_keys=ON')`
> satırını **ekle** (CASCADE/SET NULL bunsuz çalışmaz), başka hiçbir şeyi değiştirme.
>
> **Token:** `api/app/tokens.py`'nin mevcut `create_token`/`verify_token` çiftini
> `purpose='referral'`, `ttl_seconds=None` ile kullan — **yeni token mekanizması YAZMA** (K1).
> `verify_token`'daki `if expected_purpose in ['confirm','login','review']:` satırına **`'referral'`
> EKLEME**; bu liste dışında kalmak referral'ın `used_tokens` replay engelini otomatik bypass
> etmesini sağlar (§23.4'te kod düzeyinde doğrulanmıştır, `unsubscribe`/`track` ile aynı davranış).
> Bunu G2'de aynı linki **3 kez** çağırıp üçünde de 302 alarak ve
> `select count(*) from used_tokens where purpose='referral'` → **0** göstererek KANITLA. Aynı testte
> `auth/callback` replay'inin **hâlâ 400 döndüğünü** de doğrula — mevcut güvenliği bozmadığının kanıtı.
> `create_token`'a §23.4'teki iki **opsiyonel** parametreyi (`nonce`, `extra`) ekle; mevcut beş çağrı
> noktasının imzası ve davranışı değişmemeli.
>
> **`GET /r/{token}` Dalga B'deki `/t` felsefesini birebir izler:** hiçbir koşulda 4xx/5xx dönmez,
> **her zaman 302**. Bozuk token'da satır yazma ve `?ref=` ekleme. Yönlendirme hedefi **daima**
> `settings.SITE_BASE` ile başlasın — query'den veya payload'dan gelen hiçbir değeri hedefe koyma
> (açık yönlendirme yasağı). IP'yi `privacy.ip_hash()` ile yaz, `user_agent` ve `referer_header`'ı
> **255 karaktere kırp**.
>
> **Dönüşüm eşleştirmesi DAR tutulacak (over-engineering yasağı):** 30 günlük pencere, referral
> cookie'si, çok-dokunuşlu atıf **YAZMA**. §23.6'daki tek `UPDATE` yeterli. Eşleşme bulunamazsa
> sessizce geç — `try/except Exception` içinde, abonelik akışı hiçbir koşulda etkilenmesin (geçersiz
> `ref` ile `/subscribe` yine 200 dönmeli).
>
> **`/hesap`:** `dist/hesap.html`'i **elle** düzenle, 8 platform butonu ekle (Jinja2 şablonu
> ÜRETME — §22.0/S1). **RSS:** `dist/feed.xml`'e ve `build.py:write_rss()`'e **DOKUNMA**; RSS
> item'larına referral linki **ENJEKTE ETME** — "rss" platformu yalnız paylaşım metni/linki üretir.
> **API:** yalnız bir iletişim notu/linki koy; partner API-key sistemi, rate limit, kota bu dalganın
> kapsamında **DEĞİL**. **Embed:** `generator/templates/embed.html` + `_render_into()`'ya §23.7'deki
> **tek satır**; harici CDN/JS/font kullanma; `_verify_render()`'ın zorunlu dosya listesine ekleme.
>
> **`base.html`:** SADECE subscribe form handler'ının fetch gövdesine `ref` alanını ekle. Modal,
> ki-player, `sendBeacon`, scroll/dwell script'lerine **DOKUNMA** — tarayıcıda modalın açıldığını
> gözle doğrula (G4).
>
> **`/me/export`:** yalnız §23.8'deki **agregatif** SQL'i ekle. Ham `ip_hash`, `user_agent`,
> `referer_header` ve `token_nonce` export'a **GİRMEYECEK** — G6'daki `grep -ci` kontrolü 0 dönmeli.
>
> Bitirince **G1-G6'nın TAMAMINI gerçekten çalıştır.** G5'teki iki gerçek silme testi (SET NULL ve
> CASCADE) ve G4'teki tarayıcı modal kontrolü **atlanamaz**. Yalnız syntax kontrolü yeterli
> **DEĞİLDİR**. Çıktıları komut komut raporla.

---

## 24. Dalga H — Dışa Aktarma + E-posta Tasarımı

**Ön koşul: Dalga G tamamlanmış olmalı.** İç sıra zorunlu ve karmaşıklık/risk artışına göre
dizilmiştir: **H1 CSV → H2 Webhook → H3 Notion → H4 E-posta tasarımı → H5 xlsx → H6 Google Sheets.**
Erken alt-bölümler yeni bağımlılık gerektirmez; risk sona toplanmıştır.

### 24.1 Kapsam ve K6 istisnası

Owner'ın abone verisini sistem dışına taşıyabilmesi (CSV/xlsx/Sheets/Notion/webhook) + digest
e-postasının string birleştirmeden gerçek bir Jinja2 şablonuna taşınıp e-posta client uyumlu hale
getirilmesi.

> **K6 istisnası — bilinçli ve gerekçeli.** §2/K6 "ORM/migration aracı/kuyruk yok" der; bu dalgada
> **iki yeni pip bağımlılığı** eklenir: `openpyxl` (H5) ve `google-api-python-client` +
> `google-auth` (H6). Gerekçe: xlsx ve Google Sheets biçimleri stdlib ile üretilemez; alternatif
> (elle XML/ZIP üretimi, ham REST + JWT imzalama) hem daha fazla kod hem daha fazla güvenlik yüzeyi
> demektir. Bu istisna **yalnız bu iki kütüphaneyi** kapsar; ORM, migration aracı, kuyruk sistemi,
> WYSIWYG editör, harici CDN yasağı **aynen** yürürlüktedir. H1-H4 hiçbir yeni bağımlılık
> kullanmaz; H5/H6'nın bağımlılıkları ayrı satırlar olarak `requirements.txt`'ye eklenir ve yanına
> `# Dalga H — K6 istisnası (§24.1)` yorumu düşülür.

### 24.2 Oluşturulacak dosyalar

```
api/app/exports.py                            (H1/H5/H6 — ortak abone sorgusu + biçimlendiriciler)
api/app/routers/integrations.py               (H2/H3 — webhook + Notion, admin auth)
api/templates/email_digest.html               (H4 — MEVCUT ÖLÜ DOSYA SIFIRDAN YAZILIR, bkz. §22.0/S4)
```

### 24.3 Değiştirilecek dosyalar (tam yol)

- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/admin_dashboard.py` — H1/H5/H6 export
  endpoint'leri **bu dosyaya** eklenir (Dalga E kuralı: yeni admin router AÇILMAZ, mevcut
  `get_admin_user()` yeniden kullanılır).
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/send.py` — H4: `render_digest_html()` gövdesi
  Jinja2 şablon çağrısına indirgenir; satır 11'deki `from jinja2 import Environment, FileSystemLoader`
  **aktif edilir** (S4). H2: gönderim tamamlanınca webhook bildirimi.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/subs.py` — H2: abonelik `active` olunca webhook
  bildirimi.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/schema.sql` — H2/H3: `admin_settings`'e üç
  `INSERT OR IGNORE` anahtarı (yeni tablo YOK).
- `/opt/ki-ecosystem/apps/Ki_Daily/api/app/main.py` — `integrations` router include (tek satır).
- `/opt/ki-ecosystem/apps/Ki_Daily/api/requirements.txt` — H5/H6, §24.1'deki istisna notuyla.
- `/opt/ki-ecosystem/apps/Ki_Daily/api/templates/page_admin_dashboard.html` — **BÖYLE BİR DOSYA
  YOK**; admin panel HTML'i `admin_dashboard.py` içinde satır içi üretiliyor. Export/entegrasyon
  butonları **o satır içi HTML'e** eklenir.

### 24.4 Şema ekleri — yeni tablo YOK, üç ayar anahtarı

`api/schema.sql`'in sonundaki mevcut `INSERT OR IGNORE INTO admin_settings` bloğuna **ayrı bir
ikinci blok** olarak eklenir (mevcut dört satır DEĞİŞTİRİLMEZ):

```sql
-- Dalga H — Entegrasyon ayarları
INSERT OR IGNORE INTO admin_settings(key,value) VALUES
  ('webhook_url',        ''),
  ('notion_database_id', ''),
  ('gsheets_spreadsheet_id', '');
```

Boş değer = **kapalı** anlamına gelir (fail-closed). `webhook_url` boşsa hiçbir HTTP çağrısı
yapılmaz; `notion_database_id` boşsa Notion butonu 400 döner.

### 24.5 H1-H3 — CSV, Webhook, Notion

**H1 — CSV (`GET /admin/export/subscribers.csv`):** `get_admin_user()` ile korunur (oturumsuz 403).
Stdlib `csv` modülü + `io.StringIO`, **yeni bağımlılık YOK**. Kolonlar: `id, email, status,
consent_text_version, personalize, digest_mode, confirmed_at, unsubscribed_at, reminder_sent_at,
created_at`. `Content-Disposition: attachment; filename="kidaily-subscribers-<YYYYMMDD>.csv"`.
**BOM (`utf-8-sig`) yazılır** — Excel'in Türkçe karakterleri bozmaması için. CSV enjeksiyonu
savunması: `=`, `+`, `-`, `@` ile başlayan hücrelerin önüne `'` konur.

**H2 — Webhook çıkışı:** `admin_settings.webhook_url` doluysa iki olayda POST atılır:
`subscriber.activated` (subs.py, onay sonrası) ve `send.completed` (send.py, `send_jobs` completed
olduğunda). Gövde:

```json
{"event":"subscriber.activated","at":"2026-09-05T10:00:00Z","data":{"subscriber_id":42,"status":"active"}}
```

**`generator/notify.py`'nin "asla çökertmez" felsefesi birebir uygulanır:** çağrı
`try/except Exception` içinde, `requests.post(..., timeout=5)`, hata yalnız `logger.warning`;
retry/kuyruk **YOK** (K6). **E-posta adresi webhook gövdesine KONULMAZ** — yalnız `subscriber_id`
gider (KVKK: kişisel veri, owner'ın belirlediği üçüncü taraf uca isteği dışında sızmasın; owner
e-posta istiyorsa `admin_settings`'e ayrı bir açık onay anahtarı gerekir — bu dalganın kapsamı
dışında, plana not düşülür).

**H3 — Notion (manuel, tek seferlik):** `POST /admin/integrations/notion/export`. Ki-Aetheris
pipeline'ında (`publish.py`) mevcut Notion entegrasyonunun **credential kaynağı** yeniden kullanılır
— Haiku önce o dosyayı okuyup API key'in nerede/nasıl saklandığını (env var mı, credential dosyası
mı) **tespit eder ve raporlar**, yeni bir credential mekanizması icat etmez. Kaynak bulunamazsa
endpoint iskelet olarak bırakılır ve **503** döner (H6 ile aynı desen). Gerçek zamanlı senkron
**YOK** — yalnız admin panelinden tetiklenen tek seferlik aktarım. `requests` zaten
`requirements.txt`'de var, yeni bağımlılık gerekmez.

### 24.6 H4 — E-posta tasarımı (Jinja2'ye taşıma)

`api/templates/email_digest.html` **sıfırdan yazılır** (mevcut dosya ölü, S4) ve
`render_digest_html()` şu iskelete indirgenir:

```python
# send.py — modül seviyesinde, bir kez
_TPL_DIR = Path(__file__).parent.parent.parent / 'templates'
_env = Environment(loader=FileSystemLoader(str(_TPL_DIR)), autoescape=True)

# render_digest_html() sonunda, string birleştirmenin YERİNE:
return _env.get_template('email_digest.html').render(
    settings=admin_settings, edition=edition_data, sections=sections_sorted,
    issue=edition_issue, track_token=track_token, unsub_token=unsub_token,
    site_base=settings.SITE_BASE, show_membership_cta=not is_ki_business_daily_member,
)
```

**`autoescape=True` zorunludur** — haber başlıkları ve özetleri dış kaynaklıdır; mevcut string
birleştirmede kaçış YOK (bu geçiş aynı zamanda bir HTML enjeksiyonu düzeltmesidir).

**E-posta client uyumluluğu — şablonun uyması gereken ilkeler:**
- Layout **`<table>` tabanlı** (flexbox/grid/float YOK — Outlook `<div>` tabanlı layout'u bozar).
- Her yapısal tabloda `role="presentation" cellpadding="0" cellspacing="0" border="0"`.
- **Tüm CSS inline `style=""`** olarak; `<head><style>` yalnız yedek olarak kalır (Gmail `<style>`
  bloğunu kısmen atar, `<link>`/harici CSS'i tamamen atar).
- Sabit genişlik 600px, `max-width:600px` + yüzdelik iç tablolar (mobil).
- Web fontu **YOK** — sistem font yığını (`-apple-system, 'Segoe UI', Roboto, Arial, sans-serif`).
- Görseller `width`/`height` attribute'lu + `alt` metinli; arka plan görseli **YOK** (Outlook desteklemez).
- Renkler için `background-color` **hem** attribute **hem** inline CSS.
- Footer unsubscribe linkinin **href'i ile görünen metni AYNI** (Dalga B'den devralınan kural).
- Dalga F3 özet mod kırpması şablona **girmez** — kırpma `send.py`'de yapılır, şablon sadece
  verilen listeyi basar.

### 24.7 H5-H6 — xlsx ve Google Sheets

**H5 — xlsx (`GET /admin/export/subscribers.xlsx`):** `openpyxl` ile, H1 ile **aynı** kolon
listesi ve **aynı** sorgu (`api/app/exports.py`'deki ortak fonksiyon — iki uçta iki farklı kolon
seti oluşmasın). `write_only=True` modu kullanılır (bellek). Başlık satırı kalın + dondurulmuş
(`freeze_panes='A2'`). MIME:
`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`.

**H6 — Google Sheets (`POST /admin/integrations/gsheets/export`) — İSKELET:**

> **BU ALT-BÖLÜM CREDENTIAL OWNER TARAFINDAN SAĞLANANA KADAR "TAM DOĞRULANMIŞ" SAYILMAZ.**
> Endpoint, `/opt/credentials/kidaily-gsheets.json` service-account dosyasını okur.
> **Bu dosyayı Haiku ÜRETEMEZ, üretmeye ÇALIŞMAZ, sahte/örnek içerikle DOLDURMAZ** — Google Cloud
> Console'da service account oluşturmak, JSON key indirmek ve hedef spreadsheet'i o service
> account'un e-postasıyla paylaşmak **owner'ın manuel işidir**. Haiku'nun teslim edeceği şey:
> 1. Dosya **yoksa veya okunamıyorsa** endpoint **HTTP 503** ve
>    `{"detail":"Google Sheets credential yapılandırılmadı (/opt/credentials/kidaily-gsheets.json)"}`
>    döner — 500 patlaması, sessiz geçiş veya sahte başarı **YOK**.
> 2. Dosya varsa gerçek aktarımı yapan kod yolu **eksiksiz yazılır** (bağımlılık, scope
>    `https://www.googleapis.com/auth/spreadsheets`, `values().update()` çağrısı,
>    `admin_settings.gsheets_spreadsheet_id` okuması) — sonradan credential gelince kod değişikliği
>    gerekmemeli.
> 3. Kabul kriteri **yalnız 503 yolunu** kanıtlar (§24.8/H6). Haiku raporunda bu alt-bölümü
>    **açıkça "İSKELET — credential bekliyor, uçtan uca doğrulanmadı"** olarak işaretler ve
>    "tamamlandı" **demez**. Owner credential'ı sağladıktan sonra 200 yolunun doğrulanması
>    **ayrı bir görev** olarak kalır; bu dalganın "bitti" sayılması H6'nın 503 davranışının
>    doğrulanmasına bağlıdır, 200 davranışına değil.

Credential dosyası geldiğinde `chmod 600` olmalı ve **git'e girmemeli** (`/opt/credentials/` zaten
repo dışı). `openpyxl` ve `google-api-python-client` import'ları **modül seviyesinde değil, fonksiyon
içinde** yapılır (`try: import ... except ImportError: raise HTTPException(503)`) — kütüphane
kurulmamışsa tüm API'nin başlatılamaması riski ortadan kalkar.

### 24.8 Kabul kriterleri (GERÇEK ÇALIŞTIRMA — sırayla H1 → H2 → H3 → H4 → H5 → H6)

**H1 — CSV:**
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
docker compose up -d --build api
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/export/subscribers.csv          # 403 (oturumsuz)
curl -s -b /tmp/c.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/export/subscribers.csv   # 403 (admin OLMAYAN abone)
curl -s -b /tmp/admin.txt -D /tmp/h.txt https://daily.kibusiness.co/app-api/admin/export/subscribers.csv -o /tmp/subs.csv
grep -i "content-disposition\|content-type" /tmp/h.txt      # attachment; filename="kidaily-subscribers-...csv"
head -1 /tmp/subs.csv                                        # kolon başlıkları
python3 -c "
import csv
rows=list(csv.reader(open('/tmp/subs.csv',encoding='utf-8-sig')))
print('satir:',len(rows),'kolon:',len(rows[0]))
assert len(rows)>1
print('BOM:', open('/tmp/subs.csv','rb').read(3)==b'\xef\xbb\xbf')   # True
print('turkce ok:', any('ı' in c or 'ş' in c or 'ğ' in c for r in rows for c in r) or 'turkce veri yok')
for r in rows[1:]:
    for c in r:
        assert not c.startswith(('=','+','@')), f'CSV enjeksiyon riski: {c[:20]}'
print('enjeksiyon savunmasi OK')"
docker exec kidaily-api python -c "import sqlite3;print('db satir:',list(sqlite3.connect('/app/data/kidaily.db').execute('select count(*) from subscribers')))"   # CSV satır sayısı-1 ile aynı
git diff --stat api/requirements.txt | wc -l    # 0 — H1 yeni bağımlılık EKLEMEDİ
```

**H2 — Webhook:**
```bash
docker compose restart api && sleep 3 && docker compose restart api && sleep 3
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select key,value from admin_settings order by key')))"   # 7 anahtar (4 eski + 3 yeni)
docker logs kidaily-api 2>&1 | grep -ci "duplicate\|already exists"   # 0
# webhook_url BOŞ iken hiçbir çağrı yapılmıyor:
curl -s -X POST https://daily.kibusiness.co/app-api/subscribe -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'
docker logs kidaily-api 2>&1 | grep -ci "webhook"    # 0 veya "webhook disabled"
# Yerel dinleyici kur ve ayarla:
python3 -m http.server 9099 --bind 127.0.0.1 > /tmp/hook.log 2>&1 &
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/email-settings --data-urlencode 'webhook_url=http://127.0.0.1:9099/hook'
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute(\"select value from admin_settings where key='webhook_url'\")))"
# onay akışını tamamla (gelen kutusundan tıkla), sonra:
grep -c "POST /hook" /tmp/hook.log     # >=1
# ERİŞİLEMEYEN webhook akışı ÇÖKERTMEZ (en kritik test):
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/email-settings --data-urlencode 'webhook_url=http://127.0.0.1:1/olmayan'
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/subscribe -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'   # 200
docker logs kidaily-api 2>&1 | tail -20 | grep -ci "traceback"   # 0
docker logs kidaily-api 2>&1 | grep -ci "webhook.*fail\|webhook.*error"   # >=1 (yalnız warning)
TOKEN=$(grep KIDAILY_INTERNAL_TOKEN /opt/credentials/kidaily-api.env | cut -d= -f2)
curl -s -X POST https://daily.kibusiness.co/app-api/internal/edition-published -H "X-Internal-Token: $TOKEN" -H 'Content-Type: application/json' -d '{"issue":13,"date":"2026-09-05","date_display":"5 Eylül 2026","url":"https://daily.kibusiness.co/sayi/13.html"}'
sleep 20; docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select edition_issue,status,sent,failed from send_jobs order by id desc limit 1')))"   # completed
# KVKK: e-posta adresi webhook gövdesinde OLMAMALI
grep -ci "@gmail\|@kibusiness" /tmp/hook.log   # 0
kill %1
```

**H3 — Notion:**
```bash
export TOKENSAVE_DISABLE_GREP_HOOK=1
grep -rn "notion\|NOTION" /opt/ki-ecosystem/Ki-Aetheris --include=*.py -il | head    # credential kaynağını TESPİT ET ve RAPORLA
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/admin/integrations/notion/export   # 403 (oturumsuz)
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/integrations/notion/export -w '\n%{http_code}\n'
# notion_database_id BOŞ → 400; credential bulunamadı → 503; ikisi de varsa → 200 + aktarılan satır sayısı
docker logs kidaily-api 2>&1 | tail -20 | grep -ci traceback   # 0
git diff api/requirements.txt | grep -ci notion    # 0 — requests yeterli, yeni bağımlılık YOK
```

**H4 — E-posta tasarımı:**
```bash
docker exec kidaily-api python -c "import py_compile;py_compile.compile('/app/app/routers/send.py',doraise=True);print('ok')"
docker exec kidaily-api python -c "
from jinja2 import Environment, FileSystemLoader
e=Environment(loader=FileSystemLoader('/app/templates'),autoescape=True)
t=e.get_template('email_digest.html');print('template yuklendi, autoescape ON')"
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/email-preview > /tmp/prev_h4.html
python3 - <<'EOF'
h=open('/tmp/prev_h4.html',encoding='utf-8').read()
import re
print('table sayisi:', h.count('<table'))
print('role=presentation:', h.count('role="presentation"'))
assert h.count('<table')>0, 'HATA: table tabanli layout yok'
assert h.count('role="presentation"')>=h.count('<table')-1, 'HATA: role=presentation eksik'
assert 'display:flex' not in h and 'display: flex' not in h, 'HATA: flexbox kullanilmis'
assert 'display:grid' not in h and 'display: grid' not in h, 'HATA: grid kullanilmis'
assert 'fonts.googleapis' not in h, 'HATA: web fontu yuklenmis'
assert '<link' not in h.lower() or 'stylesheet' not in h.lower(), 'HATA: harici CSS'
print('<h3> haber sayisi:', h.count('<h3')+len(re.findall(r'class="headline"',h)))
print('H4 layout kontrolleri GECTI')
EOF
grep -c "app-api/unsubscribe/" /tmp/prev_h4.html    # >=1
python3 - <<'EOF'
import re
h=open('/tmp/prev_h4.html',encoding='utf-8').read()
m=re.findall(r'href="([^"]*unsubscribe[^"]*)"[^>]*>([^<]+)<',h)
for href,text in m: print('href==metin:', href.strip()==text.strip(), text[:60])
EOF
# HTML enjeksiyonu düzeltmesi kanıtı (autoescape):
docker exec kidaily-api python -c "
import sys;sys.path.insert(0,'/app')
from app.routers.send import render_digest_html
ed={'date_display':'test','sections':[{'key':'turkiye','label':'Türkiye','articles':[{'headline':'<script>alert(1)</script>','ozet':'x','slug':'s','sira':1}]}]}
h=render_digest_html(ed,1,99)
assert '<script>alert(1)</script>' not in h, 'HATA: HTML enjeksiyonu kacisi yok'
assert '&lt;script&gt;' in h, 'HATA: autoescape calismiyor'
print('autoescape OK — enjeksiyon kacisi dogrulandi')"
# GERÇEK GÖNDERİM + GELEN KUTUSU (zorunlu, gözle): Gmail web + Gmail mobil + varsa Outlook'ta aç.
# Kontrol: layout kaymamış, logo/başlık/footer yerinde, linkler tıklanabilir, unsubscribe görünür,
# Dalga F3 ozet modda 2 haber, tam modda hepsi, Türkçe karakterler bozulmamış.
docker exec kidaily-api python -c "import sqlite3;print(list(sqlite3.connect('/app/data/kidaily.db').execute('select status,count(*) from send_log group by 1')))"   # 'failed' ARTMADI
```

**H5 — xlsx:**
```bash
grep -c "openpyxl" api/requirements.txt          # 1
grep -c "K6 istisnası" api/requirements.txt      # >=1 (gerekçe notu yazılmış)
docker compose up -d --build api && sleep 5
docker exec kidaily-api python -c "import openpyxl;print('openpyxl',openpyxl.__version__)"
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/export/subscribers.xlsx    # 403
curl -s -b /tmp/admin.txt -D /tmp/hx.txt https://daily.kibusiness.co/app-api/admin/export/subscribers.xlsx -o /tmp/subs.xlsx
grep -i content-type /tmp/hx.txt   # spreadsheetml.sheet
python3 -c "
import openpyxl
wb=openpyxl.load_workbook('/tmp/subs.xlsx');ws=wb.active
print('boyut:',ws.max_row,'x',ws.max_column)
print('baslik:',[c.value for c in ws[1]])
import csv
csvrows=list(csv.reader(open('/tmp/subs.csv',encoding='utf-8-sig')))
assert [c.value for c in ws[1]]==csvrows[0], 'HATA: xlsx ve csv kolonlari FARKLI'
assert ws.max_row==len(csvrows), 'HATA: satir sayilari farkli'
print('CSV/xlsx tutarliligi OK')"
docker logs kidaily-api 2>&1 | tail -20 | grep -ci traceback   # 0
# API bir bütün olarak hâlâ ayakta (import fonksiyon içinde):
curl -s https://daily.kibusiness.co/app-api/health   # {"status":"ok",...}
```

**H6 — Google Sheets (YALNIZ 503 YOLU DOĞRULANIR):**
```bash
ls -l /opt/credentials/kidaily-gsheets.json 2>&1    # "No such file" BEKLENEN durum
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/admin/integrations/gsheets/export   # 403 (oturumsuz)
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/integrations/gsheets/export -w '\n%{http_code}\n'
# BEKLENEN: 503 + "Google Sheets credential yapılandırılmadı (/opt/credentials/kidaily-gsheets.json)"
# 500 OLMAMALI, sessiz 200 OLMAMALI
docker logs kidaily-api 2>&1 | tail -20 | grep -ci traceback   # 0
curl -s https://daily.kibusiness.co/app-api/health              # API ayakta (503 tüm servisi düşürmedi)
grep -c "google-api-python-client" api/requirements.txt          # 1
export TOKENSAVE_DISABLE_GREP_HOOK=1
grep -rc "private_key\|BEGIN PRIVATE KEY" api/ 2>/dev/null | grep -v ":0" | wc -l   # 0 — sahte credential ÜRETİLMEMİŞ
git status --porcelain | grep -c "gsheets.json"                  # 0 — credential repoya girmemiş
# Panelde buton var ve durumu dürüst gösteriyor:
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/dashboard | grep -ci "sheets"   # >=1
```

**H-son — Regresyon (tüm dalgalar hâlâ çalışıyor):**
```bash
curl -s https://daily.kibusiness.co/app-api/health
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/                                        # 200
curl -s -b /tmp/c.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/me                # 200
curl -s -b /tmp/admin.txt -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/app-api/admin/dashboard  # 200
curl -s -o /dev/null -w '%{http_code}\n' "$REF_URL"                                                          # 302 (Dalga G)
curl -s https://daily.kibusiness.co/hesap | grep -c "Öne çıkan 2 haber"                                      # 1 (Dalga F)
docker exec kidaily-api python /app/scripts/send_membership_reminder.py; echo "exit=$?"                      # exit=0 (Dalga F)
docker exec kidaily-api python /app/scripts/check_bounces.py; echo "exit=$?"                                 # exit=0 (Dalga D)
python3 generator/build.py generator/incoming/2026-09-04-sabah.json --force; echo "exit=$?"                  # exit=0
docker logs kidaily-api 2>&1 | tail -40 | grep -ci traceback                                                 # 0
```

### 24.9 Haiku görev tanımı — Dalga H

> `PLAN_KONSOLIDE_5_DALGA.md` **§24 (Dalga H)**'yi uygula. **Ön koşul: Dalga G bitmiş olmalı.**
> Altı alt-bölümü **bu sırayla** bitir ve her birinin kabul kriterlerini gerçekten çalıştırdıktan
> SONRA bir sonrakine geç: **H1 CSV → H2 Webhook → H3 Notion → H4 E-posta tasarımı → H5 xlsx →
> H6 Google Sheets.** Sıra risk sırasıdır; **atlamak veya sonu başa almak YASAK**.
>
> **Router kuralı:** Export endpoint'lerini **`api/app/routers/admin_dashboard.py` İÇİNE** ekle,
> mevcut `get_admin_user()` yardımcısını kullan. Yeni admin router **AÇMA**, yeni auth/parola/HTTP
> Basic mekanizması **KURMA** (K1). `api/app/routers/admin.py` (Dalga E, KVKK) dosyasına
> **DOKUNMA**. `api/templates/page_admin_dashboard.html` **YOKTUR** — panel HTML'i
> `admin_dashboard.py` içinde satır içi üretiliyor, butonları oraya ekle. Tüm admin uçları
> oturumsuzken ve admin-olmayan aboneyle **403** dönmeli (fail-closed).
>
> **H1:** Stdlib `csv` + `io.StringIO`, **`requirements.txt`'ye DOKUNMA** (kabul kriterinde
> `git diff --stat api/requirements.txt` boş olmalı). `utf-8-sig` (BOM) yaz — Excel Türkçe
> karakterleri bozmasın. `=`, `+`, `-`, `@` ile başlayan hücrelerin önüne `'` koy (CSV enjeksiyonu).
> Abone sorgusunu **`api/app/exports.py`'de tek bir ortak fonksiyona** koy — H5 aynı fonksiyonu
> kullanacak, iki uçta iki farklı kolon seti oluşmasın.
>
> **H2:** `generator/notify.py`'nin **"asla çökertmez"** felsefesini birebir uygula: her webhook
> çağrısı `try/except Exception` içinde, `timeout=5`, hata yalnız `logger.warning`. Retry, kuyruk,
> Celery/Redis **YOK** (K6). `webhook_url` boşsa **hiçbir HTTP çağrısı yapma**. **Webhook gövdesine
> e-posta adresi KOYMA** — yalnız `subscriber_id` (KVKK; kabul kriterinde `grep -ci "@gmail"` → 0).
> En kritik test: erişilemeyen bir `webhook_url` ayarlıyken `/subscribe` **yine 200** dönmeli ve
> loglarda traceback olmamalı.
>
> **H3:** Önce `/opt/ki-ecosystem/Ki-Aetheris`'teki mevcut Notion entegrasyonunu (`publish.py`) OKU
> ve API key'in nerede saklandığını **tespit edip raporunda yaz**. O kaynağı yeniden kullan, **yeni
> credential mekanizması icat etme**. Kaynak bulunamazsa endpoint'i iskelet bırak ve **503** dön.
> Gerçek zamanlı senkron **YAZMA** — yalnız admin panelinden tetiklenen tek seferlik aktarım.
> `requests` zaten kurulu, yeni bağımlılık ekleme.
>
> **H4:** `api/templates/email_digest.html` **ölü bir dosyadır** (§22.0/S4) — sıfırdan yaz.
> `send.py` satır 11'deki kullanılmayan `Environment, FileSystemLoader` import'unu **aktif et**,
> `autoescape=True` ile (haber başlıkları dış kaynaklı; bu geçiş aynı zamanda mevcut bir HTML
> enjeksiyonu açığını kapatıyor — kabul kriterinde `<script>` kaçışını kanıtla). **E-posta client
> uyumluluğu ilkelerine uy** (§24.6): `<table>` tabanlı layout, her yapısal tabloda
> `role="presentation"`, **tüm CSS inline**, flexbox/grid **YOK**, web fontu **YOK**, 600px sabit
> genişlik, `alt` metinli görseller, arka plan görseli yok, `background-color` hem attribute hem
> inline. Gmail ve Outlook `<div>`+flex layout'u bozar — bu bir tasarım/görsel kalite işidir,
> "çalışıyor" yeterli değil. Footer unsubscribe linkinin **href'i ile görünen metni AYNI** kalsın
> (Dalga B kuralı). Dalga F3'ün özet mod kırpmasını **şablona taşıma** — kırpma `send.py`'de kalır.
> Dalga E'nin `render_digest_html(...)` çağrı imzasını ve `/admin/email-preview`'un SMTP
> çağırmama / `send_log`'a yazmama davranışını **bozma**. **Gerçek gönderim yapıp gelen kutusunda
> Gmail web + Gmail mobil (varsa Outlook) gözle kontrol et** — bu adım atlanamaz.
>
> **H5:** `openpyxl`'i `requirements.txt`'ye ekle ve yanına `# Dalga H — K6 istisnası (§24.1)`
> yorumunu **yaz** (kabul kriteri bu notu arıyor). `import openpyxl`'i **fonksiyon içinde** yap
> (`except ImportError: raise HTTPException(503)`) — kütüphane kurulmazsa tüm API'nin
> başlatılamaması riskini alma. Kolonlar ve sorgu **H1 ile birebir aynı** ortak fonksiyondan gelsin
> (kabul kriteri CSV/xlsx başlıklarını karşılaştırıyor).
>
> **H6 — EN ÖNEMLİ SINIR:** `/opt/credentials/kidaily-gsheets.json` service-account dosyasını
> **ÜRETMEYE ÇALIŞMA**, sahte/örnek/placeholder içerikle **DOLDURMA**, `openssl`/`ssh-keygen` ile
> anahtar **YARATMA**. O dosya **owner'ın manuel işidir** (Google Cloud Console'da service account
> + JSON key + spreadsheet paylaşımı). Senin teslim edeceğin: (1) dosya yoksa **HTTP 503** ve
> `{"detail":"Google Sheets credential yapılandırılmadı (/opt/credentials/kidaily-gsheets.json)"}`
> — 500 patlaması, sessiz geçiş veya sahte başarı **YOK**; (2) credential geldiğinde çalışacak
> **eksiksiz** kod yolu (scope `.../auth/spreadsheets`, `values().update()`,
> `admin_settings.gsheets_spreadsheet_id`), sonradan kod değişikliği gerekmesin.
> **Raporunda bu alt-bölümü açıkça "İSKELET — credential owner'dan bekleniyor, uçtan uca
> DOĞRULANMADI" olarak işaretle ve "tamamlandı"/"çalışıyor" DEME.** Yalnız 503 yolunu doğrula;
> 200 yolunun testi credential geldikten sonra **ayrı bir görevdir**.
>
> Bitirince **H1-H6 ve H-son regresyon kriterlerinin TAMAMINI gerçekten çalıştır.** H4'teki gelen
> kutusu kontrolü ve H-son'daki regresyon paketi **atlanamaz** — Dalga A-G'nin hiçbir davranışı
> bozulmamış olmalı. Yalnız syntax kontrolü yeterli **DEĞİLDİR**. Çıktıları komut komut raporla;
> çalıştıramadığın bir kriter varsa hangisi ve neden olduğunu açıkça yaz.

---

## 25. Güncellenmiş Dalga Özeti (A-H)

### 25.1 Bağımlılık ve sıra tablosu

| Dalga | İçerik | Bağımlı olduğu dalga(lar) | Yeni tablo | Yeni kolon | Yeni bağımlılık | Demo noktası | Durum |
|---|---|---|---|---|---|---|---|
| **A** | Backend iskeleti + abonelik (1+2) | — | 7 tablo (tümü) | — | — | Double opt-in çalışıyor | ✅ Tamamlandı |
| **B** | Gönderim motoru + takip (3+4) | A | — | — | — | Gerçek digest maili gidiyor | ✅ Tamamlandı |
| **C** | Magic-link + kişiselleştirme + aylık öneri (5+6) | A, B | — | `subscribers.personalize` | — | Hesap + "sadece istediğim haberler" | ✅ Tamamlandı |
| **D** | Bounce + admin dashboard (8+9) | B, C | — | `sessions.is_admin` | — | Bounce temizliği + owner paneli | ✅ Tamamlandı |
| **E** | Migrasyon/n8n kapatma + e-posta ayarı + scroll/dwell+DNS (7+10+11) | A, B, C, D | `admin_settings`, `engagement_events` | — | — | n8n kapandı, tek sistem | ✅ Tamamlandı |
| **F** | **Welcome workflow + özet mod + şema hazırlığı** | E (`admin_settings`, `/hesap`) | — | `subscribers.reminder_sent_at`, `subscribers.digest_mode` | — | Digest gerçekten haber içeriyor (F0); hoş geldin + hatırlatma + özet mod | ⬜ Planlandı |
| **G** | **Referral/paylaşım sistemi + KVKK etkisi** | F (`dist/hesap.html`) | `referral_links`, `referral_clicks` | — | — | Abone kendi linkiyle davet ediyor, dönüşüm sayılıyor | ⬜ Planlandı |
| **H** | **Dışa aktarma + e-posta tasarımı** | G | — | — | `openpyxl`, `google-api-python-client` (K6 istisnası §24.1) | CSV/xlsx/Notion/webhook export + client-uyumlu e-posta | ⬜ Planlandı (H6 iskelet) |

**Kritik yol:** A → B (owner'ın asıl şikayeti). **Kişiselleştirme/görünürlük:** C → D.
**Kapanış:** E. **Büyüme katmanı:** F → G. **Dışa açılma katmanı:** H.

### 25.2 Neden F → G → H bu sırada

1. **F önce:** `dist/hesap.html`'e ilk dokunan dalga F'dir (özet mod seçeneği) ve **F0 ön koşul
   düzeltmesi** (§22.4) olmadan digest e-postaları hiç haber içermiyor — G'nin paylaştığı link ve
   H'nin tasarladığı e-posta boş bir bültene işaret ederdi. F ayrıca `topic_type` whitelist'ini
   ekleyerek G/H'nin dokunacağı `me.py` yüzeyini sağlamlaştırır.
2. **G ortada:** G, F'nin dokunduğu `dist/hesap.html` dosyasına **ikinci kez** dokunur; paralel
   çalıştırılırsa iki dalga aynı elle yazılmış statik dosyada çakışır. G ayrıca
   `db.py:get_db_connection()`'a `PRAGMA foreign_keys=ON` ekler — H'nin export sorguları bundan
   etkilenmez ama sıranın tersi FK testlerini anlamsızlaştırır.
3. **H sonda:** H tek yeni bağımlılık getiren dalgadır (K6 istisnası) ve `render_digest_html()`'i
   temelden yeniden yazar. F3'ün özet mod kırpması ve G'nin hiçbir eklemesi bu yeniden yazımdan
   önce yerinde olmalı; aksi halde H4'ün şablonu eksik bir veri sözleşmesine göre tasarlanır.

### 25.3 Mimari sabitlerin (K1-K6) F/G/H'de durumu

| Sabit | F | G | H |
|---|---|---|---|
| **K1** Parola yok, HMAC token tek mekanizma | Korundu (yeni token purpose yok) | Korundu — `purpose='referral'` mevcut `tokens.py` ile, `used_tokens` listesi **değiştirilmedi** | Korundu (admin auth = mevcut `get_admin_user()`) |
| **K3** Konu ekseni yalnız `bolge` | **Genişletildi (yalnız altyapı):** `'ilgi_alani'` kabul edilir, VERİ YOK, UI'da gösterilmez | Etkilenmedi | Etkilenmedi |
| **K4** n8n kapalı | Etkilenmedi | Etkilenmedi | Etkilenmedi |
| **K5** SQLite, Postgres yok | Korundu | Korundu | Korundu |
| **K6** ORM/migration/kuyruk yok | Korundu — `_ensure_column()`, yeni bağımlılık yok | Korundu — `schema.sql` + `IF NOT EXISTS`, yeni bağımlılık yok | **İki istisna:** `openpyxl`, `google-api-python-client` (§24.1'de gerekçeli). ORM/kuyruk/WYSIWYG hâlâ YASAK |
| Yeni container yok | Korundu | Korundu | Korundu |

### 25.4 Şema evrimi özeti (F/G/H sonrası nihai durum)

```
Tablolar (11):  schema_meta, subscribers, subscriber_preferences, reading_events,
                digest_optin_reviews, sessions, used_tokens, send_jobs, send_log,
                admin_settings, engagement_events
                + referral_links (G), referral_clicks (G)          → toplam 13

subscribers kolonları: ... personalize (C), reminder_sent_at (F), digest_mode (F)
sessions kolonları:    ... is_admin (D)

_ensure_column ile eklenen (schema.sql'de YOK): personalize, is_admin, reminder_sent_at, digest_mode
schema.sql'e eklenen tablolar: admin_settings (E), engagement_events (E), referral_links (G), referral_clicks (G)
admin_settings anahtarları: 4 (E) + webhook_url, notion_database_id, gsheets_spreadsheet_id (H) = 7
```

**Hiçbir dalgada `reading_events`, `subscriber_preferences` veya `subscribers` tablosunun DDL'i
yeniden yaratılmadı** — SQLite'ta CHECK kısıtı ve FK davranışı `ALTER TABLE` ile değiştirilemediği
için tüm genişletmeler ya yeni tablo ya da CHECK'siz yeni kolon olarak yapıldı. Bu kural F/G/H'de de
bozulmaz.

### 25.5 Açık kalan/owner'a bağlı maddeler

| # | Madde | Dalga | Kim çözer | Durum |
|---|---|---|---|---|
| O1 | `/opt/credentials/kidaily-gsheets.json` service-account dosyası | H6 | **Owner** (Google Cloud Console) | Bekliyor — endpoint 503 döner, H6 "iskelet" olarak işaretlenir |
| O2 | `topic_type='ilgi_alani'` için gerçek konu/kategori etiketi verisi | F4 | Ki-Aetheris pipeline kararı | Bekliyor — alan boş, UI'da gösterilmiyor |
| O3 | Notion API key'inin kanonik saklama yeri | H3 | Haiku tespit eder, owner onaylar | H3'te raporlanacak |
| O4 | Webhook gövdesinde e-posta adresi paylaşımı (KVKK açık onay) | H2 | Owner kararı | Kapsam dışı — şimdilik yalnız `subscriber_id` gönderilir |
| O5 | `privacy.ip_hash()` tuzsuz sha256 kullanıyor (per-deployment salt yok) | B'den devralındı | Owner/güvenlik kararı | F/G/H'de değiştirilmedi, ayrı iş olarak not edildi |
| O6 | `dist/hesap.html` elle yazılmış, generator kaynağı yok | C'den devralındı | Mimari borç | F/G elle düzenler; `_promote()` dosya bazında olduğu için build silmez (doğrulandı) |
