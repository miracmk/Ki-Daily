# Ki Daily — Yayın Kesintisi Kök Neden Düzeltme Planı (HOTFIX)

> Durum: UYGULANMAYI BEKLEYEN PLAN. Kod yazımı Haiku ajanı tarafından **düzeltme düzeltme** yapılacak.
> Kaynak: Fable canlı arıza analizi (4-5 Eylül 2026) + repo teyidi.
> Hedef repo kökü: `/opt/ki-ecosystem/apps/Ki_Daily/`
>
> ⚠️ **Bu plan `PLAN_ABONE_SISTEMI.md`'nin bir dalgası DEĞİLDİR.** O plan yeni bir ürün özelliği (abonelik / kişiselleştirme) kurar; bu plan ise **hâlihazırda canlıda olan yayın hattındaki üç veri bütünlüğü hatasını** kapatır. İkisi bağımsız olarak, herhangi bir sırada uygulanabilir. Tek temas noktası `generator/build.py:main()` ve `generator/notion_sync.py:main()` fonksiyonlarının son satırlarıdır; §6'da açıkça ele alınmıştır.

---

## 1. Özet — Kök Neden Zinciri

Ki Daily'nin bugünkü gerçek yayın hattı **Ki-Aetheris tarafındaki Hermes pipeline**'ıdır: `.hermes/scripts/ki_daily_pipeline/run_agency.py` → `publish.py`. `publish.py` yazılmış makaleleri `generator/incoming/<tarih>-<vardiya>.json` dosyasına döker ve **kritik yol** olarak `python3 generator/build.py <json> --force` çağırır (bkz. `publish.py:run_build()`, satır 80-98). Site, RSS, JSON API ve arşiv bu tek çağrıdan doğar. Repodaki `generator/notion_sync.py` ise **ikincil/eski** bir yoldur: crontab'da günde altı kez (`0,10,20 8` ve `0,10,20 22`) çalışır, Notion "Ki Daily Haberler" data source'unu sorgular ve orada satır bulamazsa hiçbir şey yapmadan çıkar. 4-5 Eylül'de gözlemlenen "site güncellenmiyor" tablosunun altında bu iki yolun birbirinden habersiz olması ve aşağıdaki üç hata yatmaktadır.

**Bulgu C (veri bütünlüğü — en kritik):** `build.py:main()` içinde `save_state(state)` çağrısı `render_site(state)`'ten **önce** yapılıyor (satır 452-453). `render_site()` bir Jinja2 istisnası, bozuk şablon, disk dolması veya süreç kesilmesi (`publish.py`'deki 120 sn timeout dahil) yüzünden yarıda kalırsa, `editions.json`'da yeni sayı **zaten kalıcı olarak yazılmış** olur ama `dist/sayi/{issue}.html` hiç üretilmez. Sonraki koşuda `existing` bulunduğu için sayı "zaten var" sayılır ve delik kalıcılaşır. 4-5 Eylül'de tam olarak bu görüldü: state'te 9/10/11 vardı, `dist/` yalnızca 8'e kadar HTML içeriyordu (elle düzeltildi, şu an temiz). Ayrıca `render_site()` doğrudan canlı `dist/` üzerine yazdığı için, yarım kalan bir render sırasında nginx'in servis ettiği dizin **tutarsız bir ara durumda** kalır.

**Bulgu D (sessiz sayı enflasyonu):** `main()` içinde `existing` bulunup `force=True` olduğunda, `existing["issue"]` hiçbir yere aktarılmıyor (satır 446-450). `build_edition_from_haberler()` / `build_edition()` yalnızca girdi JSON'undaki `"sayi"` alanına bakar (satır 124-129 ve 184-189); `publish.py`'nin ürettiği payload'da bu alan **yok** (bkz. `publish.py:build_incoming_payload()`), dolayısıyla `state["next_issue"]`'dan **yeni** bir numara tüketilir. Bu elle tetiklenen bir kaza değildir: `publish.py:run_build()` **her** yayın koşusunda `--force` geçer; aynı tarih+vardiya için ikinci bir yayın denemesi (retry, kısmi hata sonrası tekrar, ajanın ikinci turu) aynı içeriği yeni bir sayı numarasıyla ikinci kez yayına sokar ve arşivde çift kayıt üretir.

**Bulgu E (sessiz kesinti):** `notion_sync.py:main()` (satır 299-301) `rows` boş dönerse yalnızca `[uyarı] Bugün için haber bulunamadı.` yazıp çıkar. Sayaç yok, eskalasyon yok, kimseye haber gitmez. 4-5 Eylül'de bu durum üç gün fark edilmeden tekrarlandı; o sefer zararsızdı (asıl pipeline çalışıyordu) ama **gerçek** bir kesinti de tam olarak aynı şekilde günlerce sessiz kalırdı.

Bu üç hata birbirini besler: D yeni sayı numarası üretir, C o sayının HTML'i olmadan state'e yazılmasına izin verir, E de sonucun kimse tarafından fark edilmemesini garanti eder. Plan bu zinciri üç bağımsız düzeltmeyle kırar.

---

## 2. Düzeltme 1 — Render/State Atomikliği (Bulgu C)

### Kapsam
`render_site()` artık canlı `dist/` üzerine doğrudan yazmaz; önce bir **hazırlık (staging) dizinine** eksiksiz render eder, bütünlüğünü doğrular, ancak ondan sonra dosyaları `dist/` içine taşır. `save_state()` çağrısı `render_site()`'in **arkasına** alınır, böylece render başarısızsa `editions.json` hiç değişmemiş olur ve bir sonraki koşu aynı sayıyı temiz biçimde yeniden üretebilir. Ek olarak her cron koşusundan sonra state↔dist tutarlılığını denetleyen bağımsız bir `healthcheck.py` eklenir.

### Atomiklik mekanizması — seçilen yaklaşım ve gerekçesi
**Seçim: hazırlık dizini + dosya bazında `os.replace()` ile terfi. Dizin seviyesinde swap YAPILMAYACAK.**

`docker-compose.yml`'de `./dist` dizini `kidaily-website` (nginx:alpine) konteynerine `:ro` bind-mount edilmiştir. Bind-mount **inode'a** bağlanır: `dist` dizinini `os.replace` ile yeni bir dizinle takas etmek konteynerin eski (artık silinmiş) inode'u servis etmeye devam etmesine yol açar ve siteyi kalıcı olarak dondurur. Bu yüzden `dist` dizininin **kendi inode'u korunmalıdır**. Çözüm:

1. Tüm çıktı `APP_ROOT/.render-staging/` altına render edilir (aynı dosya sistemi → `os.replace` atomiktir).
2. Render bittikten sonra bir **bütünlük kontrolü** yapılır (aşağıda).
3. Kontrol geçerse staging ağacı gezilir ve **her dosya tek tek** `os.replace(staging_file, dist_file)` ile yerine konur. `os.replace()` POSIX'te `rename(2)`'dir: aynı dosya sisteminde atomiktir, okuyucu (nginx) ya eski ya yeni dosyayı görür, hiçbir zaman yarım dosya görmez.
4. Staging dizini silinir.

Tek tek dosya terfisi "tüm site tek anda değişir" garantisi vermez (birkaç yüz ms boyunca `index.html` yeni, bir makale eski olabilir) — ama bind-mount'u kırmaz ve asıl hedefi (**state ile dist'in ayrışmaması**) tam olarak sağlar. Dizin swap'ı bu bedeli ödemeye değmez.

### Değiştirilecek dosya: `generator/build.py`

**a) `render_site(state)` (satır 212-262) — imza DEĞİŞMEZ, gövde ikiye ayrılır.**

Fonksiyon içindeki tüm yazma hedefleri modül düzeyindeki `DIST_DIR` sabiti yerine bir **parametre** üzerinden gitmelidir. Yeni yapı:

- `_render_into(state, out_dir: Path)` — bugünkü `render_site()` gövdesinin tamamı, `DIST_DIR` yerine `out_dir` kullanacak şekilde. Bu, yardımcı fonksiyonlara da yayılmalıdır: `copy_static()`, `write_json_api()`, `write_rss()`, `write_sitemap()`, `write_robots_txt()` fonksiyonları bir `out_dir` parametresi almalı (varsayılan `DIST_DIR`, böylece dışarıdan çağıran varsa bozulmaz).
- `_verify_render(state, out_dir) -> list[str]` — eksik/boş çıktıları döndürür (aşağıdaki bütünlük kontrolü).
- `_promote(staging_dir, dist_dir)` — staging ağacını gezip her dosyayı `os.replace` ile `dist_dir` altındaki karşılığına taşır; hedef alt dizinleri `mkdir(parents=True, exist_ok=True)` ile açar.
- `render_site(state)` — yeni gövde: staging dizinini temizle → `_render_into(state, STAGING_DIR)` → `_verify_render` → hata varsa `RuntimeError` fırlat (staging'i **silme**, teşhis için dursun) → `_promote(STAGING_DIR, DIST_DIR)` → staging'i sil.

Yeni modül sabiti: `STAGING_DIR = APP_ROOT / ".render-staging"`.

**Bütünlük kontrolü (`_verify_render`) neyi doğrular:**
- `state["editions"]` içindeki **her** `issue` için `out_dir/sayi/{issue}.html` var ve boyutu > 0.
- Her edition'ın her `article` slug'ı için `out_dir/articles/{slug}.html` var ve boyutu > 0.
- `index.html`, `arsiv.html`, `feed.xml`, `sitemap.xml`, `robots.txt`, `api/index.json`, `api/latest.json` var ve boyutu > 0.

**b) `main()` (satır 452-453) — çağrı sırası tersine çevrilir.**

```python
    # ÖNCE (hatalı):
    save_state(state)
    render_site(state)

    # SONRA (doğru):
    render_site(state)   # başarısızsa istisna fırlatır, state'e dokunulmamıştır
    save_state(state)
```

**c) `main()` içindeki "atlandı" dalı (satır 433-444).** Burada `render_site(state)` zaten `save_state` olmadan çağrılıyor; sadece staging mekanizmasından otomatik faydalanır, ek değişiklik gerekmez.

**d) `.gitignore`.** `.render-staging/` satırı eklenir.

### Yeni dosya: `generator/healthcheck.py`
Bağımsız çalışan, hiçbir şeyi yazmayan (state/dist'e dokunmayan) bir denetleyici:

- `editions.json`'ı okur; her `issue` için `dist/sayi/{issue}.html` ve her `slug` için `dist/articles/{slug}.html` varlığını + boyutunu kontrol eder.
- `dist/index.html`, `dist/arsiv.html`, `dist/feed.xml`, `dist/sitemap.xml`, `dist/api/latest.json` varlığını kontrol eder.
- `APP_ROOT/.render-staging/` dizininin **kalmış olmasını** da bir bulgu sayar (yarım kalmış render işareti).
- Tutarsızlık yoksa: `stdout`'a `[healthcheck] tamam — N sayı, M makale doğrulandı.` yazar, exit code **0**.
- Tutarsızlık varsa: `stdout`'a `[KRİTİK] ...` satırları yazar (cron bunu `sync.log`'a yönlendirdiği için log'da aranabilir olur), `alert_mail.send_alert()` ile owner'a uyarı e-postası gönderir, exit code **1**.
- **Spam koruması:** `generator/state/healthcheck_alert.json` içinde `{"last_alert_date": "...", "last_signature": "..."}` tutulur. `signature` = tespit edilen eksik dosya listesinin sha256'sı. Aynı imza için günde **en fazla bir** e-posta gönderilir.

### Yeni dosya: `generator/alert_mail.py`
Hem `healthcheck.py` hem (Düzeltme 3'te) `notion_sync.py` tarafından kullanılacak minimal SMTP yardımcısı. Stdlib dışında bağımlılık yok.

- `_load_env()` — `/opt/credentials/kidaily-mail.env` dosyasını `KEY=VALUE` satır satır okur. Kullanılan anahtarlar: `KIDAILY_MAIL_ADDRESS`, `KIDAILY_MAIL_PASSWORD`, `KIDAILY_MAIL_SMTP`. Alıcı: ortamda `KIDAILY_ALERT_TO` varsa o, yoksa `KIDAILY_MAIL_ADDRESS`.
- `send_alert(subject: str, body: str) -> bool` — `smtplib.SMTP_SSL(host, 465)`, login, `From: "Ki Daily Nöbetçi" <KIDAILY_MAIL_ADDRESS>`, düz metin gövde. Konu öneki sabit: `[Ki Daily UYARI] `.
- **Kritik:** fonksiyonun tamamı `try/except Exception` ile sarılıdır; başarısızlıkta `False` döner ve `stderr`'e tek satır yazar. **Asla istisna fırlatmaz** — uyarı mekanizması hiçbir koşulda build'i veya sync'i çökertemez.
- Credential dosyası yoksa sessizce `False` döner (geliştirme ortamında gürültü yapmaz).

### Cron entegrasyonu
Mevcut iki `notion_sync.py` satırının **arkasına** healthcheck zincirlenir (ayrı bir cron satırı yerine zincir: sync bittikten hemen sonra, aynı log dosyasına):

```cron
0,10,20 8 * * * /usr/bin/python3 /opt/ki-ecosystem/apps/Ki_Daily/generator/notion_sync.py >> /opt/ki-ecosystem/apps/Ki_Daily/generator/state/sync.log 2>&1; /usr/bin/python3 /opt/ki-ecosystem/apps/Ki_Daily/generator/healthcheck.py >> /opt/ki-ecosystem/apps/Ki_Daily/generator/state/sync.log 2>&1
0,10,20 22 * * * /usr/bin/python3 /opt/ki-ecosystem/apps/Ki_Daily/generator/notion_sync.py >> /opt/ki-ecosystem/apps/Ki_Daily/generator/state/sync.log 2>&1; /usr/bin/python3 /opt/ki-ecosystem/apps/Ki_Daily/generator/healthcheck.py >> /opt/ki-ecosystem/apps/Ki_Daily/generator/state/sync.log 2>&1
```

Ayrıca Hermes pipeline'ından bağımsız bir güvenlik ağı olarak günde bir tam denetim:

```cron
30 9 * * * /usr/bin/python3 /opt/ki-ecosystem/apps/Ki_Daily/generator/healthcheck.py >> /opt/ki-ecosystem/apps/Ki_Daily/generator/state/sync.log 2>&1
```

### Kabul kriterleri (GERÇEK ÇALIŞTIRMA)

```bash
cd /opt/ki-ecosystem/apps/Ki_Daily

# 0) Emniyet yedeği
cp generator/state/editions.json /tmp/editions.before.json
sha256sum generator/state/editions.json

# 1) Normal koşu bozulmadı mı? (mevcut bir incoming JSON ile)
ls generator/incoming/
python3 generator/build.py generator/incoming/<en-son-dosya>.json --force
echo "exit=$?"                      # 0 olmalı
cat generator/state/last_build_result.json     # issue/date/notion_page_url/skipped alanları AYNI şemada
test ! -d .render-staging && echo "staging temizlendi: OK"

# 2) Bütünlük: state'te olup dist'te olmayan sayı YOK
python3 -c "import json,pathlib; s=json.load(open('generator/state/editions.json')); \
m=[e['issue'] for e in s['editions'] if not (pathlib.Path('dist/sayi')/f\"{e['issue']}.html\").exists()]; \
print('eksik:', m); assert not m"

# 3) KASITLI BOZMA — render başarısızsa state YAZILMAMALI
cp generator/templates/front.html /tmp/front.html.bak
printf '\n{%% BOZUK_TAG %%}\n' >> generator/templates/front.html
sha256sum generator/state/editions.json > /tmp/state.before
python3 generator/build.py generator/incoming/<en-son-dosya>.json --force
echo "exit=$?"                      # 0 OLMAMALI (istisna / non-zero)
sha256sum -c /tmp/state.before && echo "STATE DEGISMEDI: OK"   # <-- asıl kanıt
ls dist/sayi/ | tail -3             # dist'te YENİ yarım dosya oluşmamalı
cp /tmp/front.html.bak generator/templates/front.html          # şablonu geri al
python3 generator/build.py generator/incoming/<en-son-dosya>.json --force  # tekrar temiz koşu, exit 0

# 4) Healthcheck TEMİZ durumda ne diyor
python3 generator/healthcheck.py; echo "exit=$?"   # "[healthcheck] tamam" + exit 0

# 5) Healthcheck TUTARSIZLIĞI yakalıyor mu
LAST=$(python3 -c "import json;s=json.load(open('generator/state/editions.json'));print(s['editions'][-1]['issue'])")
mv dist/sayi/$LAST.html /tmp/$LAST.html.bak
python3 generator/healthcheck.py; echo "exit=$?"   # "[KRİTİK] ... sayi/$LAST.html eksik" + exit 1
mv /tmp/$LAST.html.bak dist/sayi/$LAST.html
python3 generator/healthcheck.py; echo "exit=$?"   # tekrar temiz + exit 0

# 6) Site canlıda bozulmadı
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/api/latest.json
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/feed.xml
docker ps --filter name=kidaily-website --format '{{.Status}}'   # "Up ..." (bind-mount kırılmadı)
```

### Haiku görev tanımı (kopyala-yapıştır)
> `/opt/ki-ecosystem/apps/Ki_Daily/PLAN_YAYIN_KESINTISI_DUZELTME.md` dosyasının **Düzeltme 1** bölümünü uygula. SADECE şu dosyalara dokun: `generator/build.py`, yeni `generator/healthcheck.py`, yeni `generator/alert_mail.py`, `.gitignore`. Başka hiçbir dosyayı değiştirme; `generator/notion_sync.py`'ye bu düzeltmede DOKUNMA. **`build_edition_from_haberler()` ve `build_edition()` fonksiyonlarının imzasına, gövdesine veya davranışına KESİNLİKLE dokunma** — bu düzeltme yalnızca `render_site()` ve `main()` ile ilgilidir. `render_site(state)` fonksiyonunun **imzası aynen kalsın** (tek parametre `state`), sadece gövdesi staging'e render edip doğruladıktan sonra `os.replace` ile `dist/`'e terfi etsin. `dist` dizininin kendisini ASLA `os.replace`/`shutil.move` ile takas etme — nginx bind-mount'u kırılır; terfi **dosya bazında** yapılacak. Render doğrulaması başarısızsa `RuntimeError` fırlat ve `.render-staging/` dizinini teşhis için SİLME. `main()` içinde `save_state(state)` çağrısını `render_site(state)`'ten SONRAYA al. `main()`'in stdout formatını (`[tamam] Sayı N (tarih) yayınlandı.`, `[atlandı] ...`) ve `state/last_build_result.json`'un alan şemasını (`issue`, `date`, `notion_page_url`, `skipped`) HİÇ değiştirme — Ki-Aetheris'teki `publish.py` bunlara bağlı. `alert_mail.send_alert()` hiçbir koşulda istisna fırlatmasın (tamamı try/except). Bitirince planın "Kabul kriterleri" bölümündeki **6 adımın tamamını gerçekten çalıştır** — özellikle 3. adımdaki kasıtlı şablon bozma testini atlamadan — ve çıktıları raporla. Syntax kontrolü yeterli DEĞİL.

---

## 3. Düzeltme 2 — `--force` Yerinde Güncelleme (Bulgu D)

### Kapsam
`--force` ile yeniden derleme artık **yeni sayı numarası açmaz**; mevcut sayıyı yerinde günceller. Tek dosya, tek fonksiyon: `generator/build.py:main()`. Mevcut `forced_issue` mekanizması kullanılır, iki `build_edition*` fonksiyonunun imzası ve gövdesi **hiç değişmez**.

### Değiştirilecek: `generator/build.py:main()` (satır 446-450)

**Mevcut kod:**
```python
    # Yeni format mı eski format mı?
    if "articles" in row and isinstance(row["articles"], list):
        edition = build_edition_from_haberler(row, state)
    else:
        edition = build_edition(row, state)
```

**Yeni kod:**
```python
    # --force ile yeniden derleme: YENİ sayı açma, mevcut sayıyı yerinde güncelle.
    # build_edition*() fonksiyonları girdideki "sayi" alanına bakar (forced_issue);
    # bunu doldurarak aynı issue numarasına yeniden render ettiriyoruz.
    replaced_existing = None
    if existing and force:
        row["sayi"] = existing["issue"]
        replaced_existing = existing
        # Aksi halde build_edition*() sonunda state["editions"].append(edition)
        # aynı issue'yu ikinci kez ekler ve arşivde çift satır oluşur.
        state["editions"].remove(existing)

    # Yeni format mı eski format mı?
    if "articles" in row and isinstance(row["articles"], list):
        edition = build_edition_from_haberler(row, state)
    else:
        edition = build_edition(row, state)

    # Yeni derleme başarısız olduysa (boş/işlenemez haber listesi) eski sayıyı
    # kaybetmeyelim — çıkardığımız kaydı geri koy.
    if edition is None and replaced_existing is not None:
        state["editions"].append(replaced_existing)
```

**Neden bu şekilde:**
- `row["sayi"]` yalnızca bellekteki dict'i değiştirir; `generator/incoming/*.json` dosyasına yazılmaz — `publish.py`'nin ürettiği girdi dosyası olduğu gibi kalır.
- `forced_issue` dalı (satır 124-129 / 184-189) `state["next_issue"] = max(state["next_issue"], issue + 1)` yapar ve satır 168-169 / 207-208'deki `next_issue += 1` artışını **atlar** → numara tüketilmez.
- `edition is None` geri alma adımı kritiktir: `build_edition_from_haberler()` boş/işlenemez haber listesinde `None` döner (satır 115-122); bu adım olmadan `--force` ile boş bir JSON çalıştırmak mevcut sayıyı **state'ten silerdi**.
- `state["next_page"]` yeniden derlemede tekrar artar; eski sayfa numaraları boşta kalır. Bu kozmetiktir (sayfa numarası yalnızca gazete görünümü için), kabul edilmiştir; `next_page` geri sarılmayacak.
- `dist/articles/<slug>.html` slug'ları `sayi-{issue}-{başlık}` deseniyle üretildiği ve issue aynı kaldığı için, başlık değişmediği sürece eski makale dosyaları **üzerine yazılır**. Başlık değişirse eski slug dosyası `dist/articles/` içinde artık kalır (yetim dosya). Bu kabul edilmiştir — site linkleri `editions.json`'dan üretildiği için görünmez, sadece disk üzerinde kalır.

`main()`'in başka hiçbir satırı değişmez. (Düzeltme 1 ile birlikte uygulanıyorsa `save_state`/`render_site` sırası oradaki kurala göredir; bu blok o çağrılardan **önce** yer alır.)

### Kabul kriterleri (GERÇEK ÇALIŞTIRMA)

```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
cp generator/state/editions.json /tmp/editions.before.json

# Önce durumu kaydet
python3 -c "import json; s=json.load(open('generator/state/editions.json')); \
print('next_issue=',s['next_issue']); print('sayi_sayisi=',len(s['editions'])); \
print('issues=',[e['issue'] for e in s['editions']][-5:])"

JSON=generator/incoming/<mevcut-bir-dosya>.json     # publish.py'nin ürettiği gerçek bir girdi
python3 -c "import json;d=json.load(open('$JSON'));print('tarih=',d['tarih'],'vardiya=',d.get('vardiya'),'sayi_alani=',d.get('sayi'))"
# 'sayi_alani= None' olmalı — hatanın ön koşulu bu

# 1) Aynı dosyayı --force ile İKİ kez derle
python3 generator/build.py $JSON --force; echo "exit=$?"
python3 generator/build.py $JSON --force; echo "exit=$?"

# 2) YENİ sayı AÇILMADI mı?
python3 -c "import json; a=json.load(open('/tmp/editions.before.json')); b=json.load(open('generator/state/editions.json')); \
print('next_issue', a['next_issue'],'->',b['next_issue']); \
print('edition sayisi', len(a['editions']),'->',len(b['editions'])); \
assert a['next_issue']==b['next_issue'], 'HATA: yeni sayi numarasi tuketildi'; \
assert len(a['editions'])==len(b['editions']), 'HATA: edition sayisi degisti'"

# 3) O issue state'te TEK kayıt mı? (duplicate kontrolü — tüm state için)
python3 -c "import json,collections; s=json.load(open('generator/state/editions.json')); \
c=collections.Counter(e['issue'] for e in s['editions']); \
dup=[i for i,n in c.items() if n>1]; print('duplicate issue:',dup); assert not dup"

# 4) Aynı tarih+vardiya için tek edition mı?
python3 -c "import json,collections; s=json.load(open('generator/state/editions.json')); \
c=collections.Counter((e['date'],e.get('vardiya','Sabah')) for e in s['editions']); \
dup=[k for k,n in c.items() if n>1]; print('duplicate tarih/vardiya:',dup); assert not dup"

# 5) dist dosyası GERÇEKTEN güncellendi mi? (içeriği değiştirip yeniden derle)
ISSUE=$(python3 -c "import json;print(json.load(open('generator/state/last_build_result.json'))['issue'])")
sha256sum dist/sayi/$ISSUE.html
python3 -c "import json,pathlib; p=pathlib.Path('$JSON'); d=json.loads(p.read_text('utf-8')); \
d['articles'][0]['headline']='TEST MANSET '+d['articles'][0]['headline']; \
p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')"
python3 generator/build.py $JSON --force; echo "exit=$?"
sha256sum dist/sayi/$ISSUE.html                 # hash DEĞİŞMELİ
grep -c "TEST MANSET" dist/sayi/$ISSUE.html     # >=1
python3 -c "import json;print('issue hala:',json.load(open('generator/state/last_build_result.json'))['issue'])"  # $ISSUE ile AYNI

# 6) Arşiv sayfasında çift satır yok
grep -o "sayi/$ISSUE.html" dist/arsiv.html | wc -l   # 1 olmalı

# 7) TEMİZLİK: test manşetini geri al ve yeniden derle
git checkout -- $JSON 2>/dev/null || python3 -c "import json,pathlib; p=pathlib.Path('$JSON'); d=json.loads(p.read_text('utf-8')); \
d['articles'][0]['headline']=d['articles'][0]['headline'].replace('TEST MANSET ',''); \
p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')"
python3 generator/build.py $JSON --force
grep -c "TEST MANSET" dist/sayi/$ISSUE.html     # 0 olmalı

# 8) Regresyon: --force OLMADAN davranış aynı mı?
python3 generator/build.py $JSON; echo "exit=$?"     # "[atlandı] ..." yazmalı, exit 0
python3 -c "import json;r=json.load(open('generator/state/last_build_result.json'));print(r); assert r['skipped'] is True"
```

### Haiku görev tanımı (kopyala-yapıştır)
> `/opt/ki-ecosystem/apps/Ki_Daily/PLAN_YAYIN_KESINTISI_DUZELTME.md` dosyasının **Düzeltme 2** bölümünü uygula. SADECE `generator/build.py` dosyasının `main()` fonksiyonuna dokun; başka hiçbir dosyayı, başka hiçbir fonksiyonu değiştirme. **`build_edition_from_haberler()` ve `build_edition()` fonksiyonlarının imzasına ve gövdesine KESİNLİKLE DOKUNMA** — düzeltme, bu fonksiyonların zaten desteklediği `forced_issue` (`row["sayi"]`) mekanizmasını `main()` içinden beslemekle sınırlıdır. Plandaki "Yeni kod" bloğunu **birebir** uygula; `replaced_existing` geri alma adımını (edition `None` dönerse eski kaydı `state["editions"]`'a geri koyma) ATLAMA — o olmadan boş bir girdi mevcut sayıyı siler. `state["next_page"]`'i geri sarmaya çalışma (kapsam dışı). `main()`'in stdout formatını ve `state/last_build_result.json` alan şemasını (`issue`, `date`, `notion_page_url`, `skipped`) değiştirme — Ki-Aetheris'teki `publish.py` bunlara bağlı. `--force` olmadan çalıştırma davranışı (`[atlandı]` dalı) aynen kalsın. Başlamadan önce `cp generator/state/editions.json /tmp/editions.before.json` ile yedek al. Bitirince planın "Kabul kriterleri" bölümündeki **8 adımın tamamını gerçekten çalıştır** (7. adımdaki temizliği unutma) ve çıktıları raporla.

---

## 4. Düzeltme 3 — Sessiz Kesinti Uyarısı (Bulgu E)

### 4.1 Ki_Daily tarafı (bu repo — UYGULANACAK)

#### Kapsam
`notion_sync.py` artık "haber yok" durumunu sayar ve eşiği aşınca owner'a e-posta atar. Yeni durum dosyası: `generator/state/consecutive_empty.json`.

#### Slot mantığı
Cron `notion_sync.py`'yi her vardiya için **üç kez** çalıştırır (`0,10,20 8` ve `0,10,20 22`). Sayaç bu yüzden koşu değil **slot** temellidir: bir slot = `"<tarih>|<vardiya>"` (ör. `2026-09-05|Sabah`). Aynı slot içindeki üç boş koşu sayacı **bir** artırır. Eşik **3 slot** ≈ 1,5 gün (üç ardışık vardiya).

#### Durum dosyası şeması — `generator/state/consecutive_empty.json`
```json
{
  "streak": 2,
  "slots": ["2026-09-04|Akşam", "2026-09-05|Sabah"],
  "last_alert_streak": 0,
  "last_success_slot": "2026-09-04|Sabah",
  "updated_at": "2026-09-05T08:00:12+03:00"
}
```

#### Değiştirilecek: `generator/notion_sync.py`
Yalnızca `main()` (satır 285-320) ve iki küçük yardımcı eklenir. Sorgu mantığı (`query_today_rows`, satır 55-68), `build_edition`, `render_site` ve yazma yollarına **dokunulmaz**.

- `_empty_state_load() / _empty_state_save(d)` — `state/consecutive_empty.json` oku/yaz; dosya yoksa `{"streak":0,"slots":[],"last_alert_streak":0,"last_success_slot":null}`.
- `record_empty(date_str, vardiya)`:
  - `slot = f"{date_str}|{vardiya}"`; slot zaten `slots` listesindeyse **hiçbir şey yapma** (aynı slotun 2./3. koşusu), sadece `updated_at` güncelle.
  - Değilse `slots.append(slot)` (son 10 slot tutulur), `streak += 1`.
  - `streak >= 3` **ve** `streak > last_alert_streak` ise: `alert_mail.send_alert(...)` çağır, başarılıysa `last_alert_streak = streak`. Bu kural sayesinde her yeni boş slotta bir uyarı gider (3., 4., 5. ...), aynı slotun tekrar koşusunda gitmez.
  - `stdout`'a `[KRİTİK] Ki Daily: {streak} ardışık vardiyadır Notion'da yeni haber yok (son başarılı: {last_success_slot}).` yazar.
- `record_success(date_str, vardiya)` — `streak=0`, `slots=[]`, `last_alert_streak=0`, `last_success_slot=slot`; önceki `streak >= 3` ise ek olarak `alert_mail.send_alert("Ki Daily: haber akışı normale döndü", ...)` ile **toparlanma** bildirimi gönderir.
- `main()` değişikliği (satır 296-304 civarı):

```python
    rows = query_today_rows(token, date_str, args.vardiya)
    print(f"[bilgi] {len(rows) if rows else 0} haber bulundu.")

    if not rows:
        print("[uyarı] Bugün için haber bulunamadı.")
        record_empty(date_str, args.vardiya)     # <-- YENİ
        return

    record_success(date_str, args.vardiya)       # <-- YENİ
    state = load_state()
    ...
```

- E-posta gövdesi (düz metin): kaç ardışık vardiyadır haber gelmediği, son başarılı slot, kontrol edilecek yerler (`notion_sync.py` cron'u, Notion data source `0a48d728-…`, Hermes pipeline `run_agency.py`), ve `sync.log`'un son 20 satırı.
- `alert_mail.py` (Düzeltme 1'de tanımlandı) burada **yeniden kullanılır**. Düzeltme 3 önce uygulanıyorsa aynı spesifikasyonla bu düzeltme kapsamında oluşturulur.
- `record_empty`/`record_success` içindeki her şey `try/except Exception` ile sarılır; sayaç veya e-posta hatası `notion_sync`'i **asla** çökertmez.

#### Kabul kriterleri (GERÇEK ÇALIŞTIRMA)

```bash
cd /opt/ki-ecosystem/apps/Ki_Daily

# 1) Kesin boş olan bir tarih ile üç ardışık slot simüle et
rm -f generator/state/consecutive_empty.json
python3 generator/notion_sync.py --date 2020-01-01 --vardiya Sabah; echo "exit=$?"   # exit 0
cat generator/state/consecutive_empty.json          # streak=1
python3 generator/notion_sync.py --date 2020-01-01 --vardiya Sabah                   # AYNI slot
python3 -c "import json;d=json.load(open('generator/state/consecutive_empty.json'));print('streak=',d['streak']);assert d['streak']==1, 'ayni slot iki kez sayildi'"

python3 generator/notion_sync.py --date 2020-01-01 --vardiya Akşam
python3 -c "import json;print('streak=',json.load(open('generator/state/consecutive_empty.json'))['streak'])"   # 2 — HENÜZ mail YOK
python3 -c "import json;d=json.load(open('generator/state/consecutive_empty.json'));assert d['last_alert_streak']==0"

python3 generator/notion_sync.py --date 2020-01-02 --vardiya Sabah                   # 3. slot -> EŞİK
python3 -c "import json;d=json.load(open('generator/state/consecutive_empty.json'));print(d);assert d['streak']==3 and d['last_alert_streak']==3"
# -> kidaily posta kutusunu GÖZLE kontrol et: "[Ki Daily UYARI] ... 3 ardışık vardiya" maili gelmiş olmalı

# 2) Tekrar aynı slot -> İKİNCİ mail GİTMEMELİ
python3 generator/notion_sync.py --date 2020-01-02 --vardiya Sabah
python3 -c "import json;d=json.load(open('generator/state/consecutive_empty.json'));assert d['streak']==3 and d['last_alert_streak']==3;print('spam korumasi OK')"

# 3) Başarılı koşu sayacı sıfırlıyor mu (gerçek, dolu bir tarihle)
python3 generator/notion_sync.py --date <notion-da-haber-olan-tarih> --vardiya Sabah
python3 -c "import json;d=json.load(open('generator/state/consecutive_empty.json'));print(d);assert d['streak']==0 and d['last_alert_streak']==0"
# -> "normale döndü" maili gelmiş olmalı

# 4) SMTP çökerse sync ÇÖKMEMELİ
sudo mv /opt/credentials/kidaily-mail.env /opt/credentials/kidaily-mail.env.bak
rm -f generator/state/consecutive_empty.json
for s in "2020-01-01 Sabah" "2020-01-01 Akşam" "2020-01-02 Sabah"; do \
  set -- $s; python3 generator/notion_sync.py --date $1 --vardiya $2; echo "exit=$?"; done   # HEPSİ exit 0
sudo mv /opt/credentials/kidaily-mail.env.bak /opt/credentials/kidaily-mail.env

# 5) TEMİZLİK + regresyon
rm -f generator/state/consecutive_empty.json
python3 generator/notion_sync.py --vardiya Sabah; echo "exit=$?"     # normal günlük koşu, exit 0
python3 -c "import json,pathlib; s=json.load(open('generator/state/editions.json')); \
print('eksik:',[e['issue'] for e in s['editions'] if not (pathlib.Path('dist/sayi')/f\"{e['issue']}.html\").exists()])"
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/
```

#### Haiku görev tanımı (kopyala-yapıştır)
> `/opt/ki-ecosystem/apps/Ki_Daily/PLAN_YAYIN_KESINTISI_DUZELTME.md` dosyasının **Düzeltme 3 / §4.1** bölümünü uygula. SADECE `generator/notion_sync.py` dosyasına ve (yoksa) `generator/alert_mail.py` dosyasına dokun. `generator/build.py`'ye bu düzeltmede DOKUNMA. `notion_sync.py` içinde yalnızca `main()`'e iki satır çağrı ekle (`record_empty` / `record_success`) ve yardımcı fonksiyonları modül sonuna koy; `query_today_rows()`, `build_edition()`, `render_site()`, `write_json_api()`, `write_rss()` fonksiyonlarına HİÇ dokunma, refactor etme. Sayaç **slot** temelli olsun (`"<tarih>|<vardiya>"`) — cron aynı vardiyada üç kez çalıştığı için aynı slot sayacı yalnızca BİR artırmalı. Eşik 3 slot; eşiği aştıktan sonra her YENİ slot için bir uyarı, aynı slotun tekrar koşusunda uyarı YOK (`last_alert_streak` alanı ile). `alert_mail.send_alert()` ve sayaç kodunun tamamı `try/except Exception` içinde olsun — uyarı mekanizması `notion_sync`'i ASLA çökertmemeli; SMTP credential dosyası yoksa sessizce devam etsin. `/opt/credentials/kidaily-mail.env` dosyasını OKU ama içeriğini stdout'a, log'a veya rapora YAZDIRMA. Bitirince planın "Kabul kriterleri" bölümündeki **5 adımın tamamını gerçekten çalıştır** — 1. ve 3. adımda gelen kutusunu gözle doğrula, 5. adımdaki temizliği yap — ve çıktıları raporla.

### 4.2 Ki-Aetheris tarafı — ÖNERİ (KAPSAM DIŞI, owner onayı gerekir)

> ⚠️ **Bu alt başlık farklı bir repoya (`/opt/ki-ecosystem/Ki-Aetheris/`) dokunur. Bu planın uygulama kapsamına DAHİL DEĞİLDİR ve Haiku görev tanımı YAZILMAMIŞTIR.** Owner ayrıca onay verirse ayrı bir plan/dalga olarak ele alınmalıdır.

Asıl yayın hattı Hermes pipeline'ı olduğu için, en anlamlı erken uyarı da orada durur. Öneri düzeyinde:

- `.hermes/scripts/ki_daily_pipeline/run_agency.py`'nin ürettiği `logs/run_*.json` dosyaları okunup, son N koşuda `build_ok: false` art arda geliyorsa aynı `alert_mail` mantığıyla uyarı gönderilebilir.
- `publish.py:run_build()` zaten `build_ok` bayrağını `stats`'a yazıyor ve başarısızlıkta yayını durduruyor (satır 209-213) — yani sinyal mevcut, eksik olan yalnızca **eskalasyon**.
- Ki_Daily tarafındaki `healthcheck.py` (Düzeltme 1) bu boşluğun bir kısmını zaten kapatır: pipeline sayı üretemezse `dist/` eskir, ama state de eskiyeceği için healthcheck tutarsızlık göremez. Bu yüzden healthcheck'e ileride "en son edition'ın tarihi bugünden 2 günden eskiyse uyar" (bayatlık kontrolü) eklenmesi düşünülebilir — **bu da bu planın kapsamı dışındadır**, owner'a ayrıca sorulmalıdır.

### 4.3 İlgili ama kapsam dışı — Notion mirror tip uyuşmazlığı (Bulgu A/B)

`Ki-Aetheris/.hermes/scripts/ki_daily_pipeline/publish.py:mirror_to_notion()` `Bölge` alanını `rich_text` olarak gönderiyor, oysa Notion şemasında bu alan `select` tipinde. Tip uyuşmazlığı sessizce yutuluyor (mirror best-effort olduğu için pipeline'ı fail etmiyor), sonuçta Notion aynasındaki `Bölge` kolonu boş kalıyor. **Bu Ki_Daily repo'sunun dışındadır ve bu planın kapsamına girmez**; detaylı çözüm bilerek yazılmamıştır, owner ayrıca ele alabilir. Not: `notion_sync.py:query_today_rows()` `Vardiya`yı `select` olarak, `build_edition()` da `Bölge`yi `select` olarak okuduğu için, mirror'ın yanlış tipte yazması ikincil yolun (`notion_sync.py`) bölge gruplamasını da bozar.

---

## 5. Öncelik Sırası ve Bağımlılık

| # | Düzeltme | Öncelik | Risk kapatılan |
|---|----------|---------|----------------|
| 1 | Render/state atomikliği (C) | **P0** | Aktif veri bütünlüğü kaybı — state ile dist'in ayrışması, kalıcı yayın deliği |
| 2 | `--force` yerinde güncelleme (D) | **P0** | Aktif veri bozulması — sahte sayı enflasyonu, arşivde çift kayıt |
| 3 | Sessiz kesinti uyarısı (E) | **P1** | Gözlemlenebilirlik — mevcut veriyi bozmaz, kesintinin fark edilmesini hızlandırır |

**Bağımlılık:** Üç düzeltme de **teknik olarak birbirinden bağımsızdır**; ayrı ayrı, herhangi bir sırada uygulanabilir ve her biri tek başına yayına alınabilir. İki not:

1. **Ortak dosya:** `generator/alert_mail.py` hem Düzeltme 1 (healthcheck uyarısı) hem Düzeltme 3 (boş-haber uyarısı) tarafından kullanılır. Hangisi önce uygulanırsa dosyayı §2'deki spesifikasyonla oluşturur; ikincisi mevcut dosyayı **olduğu gibi kullanır, yeniden yazmaz**.
2. **Aynı fonksiyon:** Düzeltme 1 ve Düzeltme 2 aynı fonksiyona (`build.py:main()`) dokunur ama **farklı satır bloklarına**: Düzeltme 2 blok olarak `build_edition*` çağrısının hemen öncesine/sonrasına, Düzeltme 1 ise `save_state`/`render_site` sırasına. Yine de çakışma riskini sıfırlamak için **sırayla, ayrı commit'lerle** uygulanması önerilir.

**Önerilen uygulama sırası: 2 → 1 → 3.** Gerekçe: Düzeltme 2 en küçük ve en izole değişikliktir (tek blok, ~12 satır), doğrulaması hızlıdır; önce onu yayına alıp `--force` kaynaklı sayı enflasyonunu durdurmak, ardından Düzeltme 1'in daha geniş `render_site` yeniden yapılandırmasını temiz bir state üzerinde test etmeyi sağlar. Düzeltme 3 en sona kalabilir; hiçbir yazma yoluna dokunmadığı için diğer ikisini bekletmez.

---

## 6. Riskler

### R1 — `publish.py:run_build()` sözleşmesinin bozulması (EN YÜKSEK RİSK)
`run_build()` (satır 87-98) şunları varsayar ve bu plan **hepsini korur**:
- **Komut satırı:** `python3 <BUILD_PY> <json_path> --force`, `cwd=/opt/ki-ecosystem/apps/Ki_Daily`. → Plan `main()`'in argüman ayrıştırmasına (`sys.argv`, `--force` kontrolü) **hiç dokunmuyor**.
- **Exit code:** `ok = result.returncode == 0`; `ok` değilse `publish()` yayını durdurur ve makaleleri `published` işaretlemez (satır 209-213). → Düzeltme 1 render başarısızlığında **bilerek** non-zero döndürür. **Bu bir davranış değişikliğidir ve istenen davranıştır:** bugün render yarım kalsa bile build 0 dönüp makaleleri "yayınlandı" işaretleyebiliyor; düzeltmeden sonra pipeline durur, makaleler `written` kalır ve bir sonraki koşuda temiz biçimde yeniden denenir. Owner'a bu tek davranış değişikliği açıkça bildirilmelidir.
- **Timeout:** 120 sn. → Staging render + dosya bazında `os.replace` terfisi, tek geçişli render'a kıyasla yalnızca bir dosya kopyalama/rename turu ekler (aynı dosya sisteminde rename O(1)'dir). Mevcut `dist/` boyutuyla ek maliyet saniyenin altındadır. Yine de kabul kriteri olarak `time python3 generator/build.py ... --force` ölçülmeli ve **60 sn'nin altında** kalmalıdır.
- **Çıktı yakalama:** `capture_output=True`, `(stdout + stderr)[-4000:]` loglanır. → stdout formatı (`[tamam] Sayı N (tarih) yayınlandı.`, `[atlandı] ...`, `[uyarı] ...`) **değiştirilmeyecek**. Yeni tanılama satırları eklenirse `[KRİTİK]`/`[bilgi]` önekiyle ve kısa tutulacak (son 4000 karakteri boğmamak için).
- **`LAST_RESULT_PATH` şeması:** `state/last_build_result.json` → `{"issue", "date", "notion_page_url", "skipped"}`. `publish.py` bu dosyayı doğrudan okumasa da Ki_Daily içindeki diğer araçlar okuyor; alan adları ve tipleri **aynen korunacak**.

### R2 — nginx bind-mount'un kırılması
`docker-compose.yml`: `./dist:/usr/share/nginx/html:ro`. `dist` dizininin **inode'u değişirse** konteyner eski (silinmiş) dizini servis etmeye devam eder ve site donar. Bu yüzden Düzeltme 1'de dizin seviyesinde takas **yasaklanmıştır**; terfi dosya bazında `os.replace` ile yapılır. Kabul kriteri 6'daki `docker ps` + `curl` kontrolleri bunu doğrular.

### R3 — Yarım kalan staging dizininin disk doldurması
Render başarısızsa `.render-staging/` teşhis için bilerek bırakılır. Üst üste başarısızlıklar disk şişirebilir. Azaltım: `render_site()` her koşunun **başında** varsa eski staging dizinini siler (yalnızca bir kopya birikebilir); `healthcheck.py` staging dizininin varlığını bulgu olarak raporlar; `.gitignore`'a eklenir.

### R4 — `--force` yerinde güncellemede veri kaybı
`state["editions"].remove(existing)` yapıldıktan sonra `build_edition*()` `None` dönerse sayı state'ten silinmiş olurdu. Azaltım: §3'teki `replaced_existing` geri alma bloğu **zorunludur** ve Haiku görev tanımında açıkça vurgulanmıştır. Ek olarak uygulama öncesi `cp generator/state/editions.json /tmp/editions.before.json` yedeği alınır.

### R5 — `PLAN_ABONE_SISTEMI.md` Dalga 3 ile çakışma
O plan `build.py:main()` ve `notion_sync.py:main()`'in **sonuna** `generator/notify.py` çağrısı eklemeyi öngörüyor. Bu plan da aynı iki `main()`'e dokunuyor. Çakışma yok ama sıralama önemlidir: notify çağrısı, Düzeltme 1'den sonra **`save_state()`'in de arkasına** gelmelidir — yani "render başarılı → state yazıldı → ancak o zaman abonelere haber ver". İki plandan hangisi sonra uygulanırsa, bu sıralamayı doğrulamak onun sorumluluğudur.

### R6 — Uyarı e-postalarının kendisinin gürültü olması
Yanlış yapılandırılmış bir eşik günde 6 mail üretebilir (cron 6 koşu). Azaltım: Düzeltme 3'te **slot** temelli sayaç + `last_alert_streak`, Düzeltme 1'de imza temelli **günde bir** kural. Kabul kriterleri her iki spam korumasını da açıkça test eder.

### R7 — Credential sızıntısı
`/opt/credentials/kidaily-mail.env` SMTP parolası içerir. `alert_mail.py` bu değerleri asla stdout/stderr'e veya `sync.log`'a yazmamalıdır; `sync.log` git'e girmeyen bir dosyadır ama yine de owner dışında okunabilir. Haiku görev tanımlarında bu açıkça yasaklanmıştır.
