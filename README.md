# Ki Daily

> **Ki Business Daily** — Türkiye gündemi, e-ticaret hukuku ve girişim ekosistemi üzerine günlük yapay zekâ bülteni.
> Notion'dan alınan sabah bültenlerini statik HTML sitesine dönüştürür.

## 📍 Kimlik

| Alan | Değer |
|------|-------|
| **Ürün adı** | Ki Daily (Ki Business Daily) |
| **Sahibi** | Miraç Murat KILINÇ |
| **GitHub** | ❌ yok — lokal (oluşturulup push edilecek) |
| **Lokal** | `/opt/ki-ecosystem/apps/Ki_Daily/` |
| **Disk** | ~1.6 MB |
| **Durum** | 🟢 ÇALIŞIYOR (sınırlı içerik) |
| **URL** | `https://daily.kibusiness.co` |

## 🌐 Domain Şeması

| Rol | Domain | Durum |
|-----|--------|-------|
| Uygulama websitesi (vitrin) | `daily.kibusiness.co` | ✅ HTTP 200 |
| Uygulama girişi / app | — | Statik site, app yok |
| Superadmin | — | — |

## 🏗️ Mimari

### Statik Site Generator + Nginx

```
Ki_Daily/
├── generator/
│   ├── build.py             ← Statik site derleyicisi (Python)
│   ├── parser.py            ← Özet parser'ı (özeti haberlere ayırır)
│   ├── notion_sync.py       ← Notion senkronizasyonu
│   ├── templates/
│   │   ├── base.html        ← Temel şablon
│   │   ├── front.html       ← Ön sayfa
│   │   ├── article.html     ← Makale sayfası
│   │   └── archive.html     ← Arşiv sayfası
│   ├── state/
│   │   ├── editions.json    ← Sayı durumu
│   │   └── last_build_result.json
│   └── incoming/            ← Notion'dan gelen JSON'lar
├── dist/                    ← Derlenmiş statik site
│   ├── index.html           ← Son sayı
│   ├── sayi/1.html          ← Sayı 1
│   ├── sayi/2.html          ← Sayı 2
│   ├── sayi/3.html          ← Sayı 3
│   ├── sayi/4.html          ← Sayı 4
│   ├── articles/            ← Makaleler
│   ├── api/                 ← JSON API
│   │   ├── index.json
│   │   ├── latest.json
│   │   ├── 1.json
│   │   ├── 2.json
│   │   ├── 3.json
│   │   └── 4.json
│   ├── arsiv.html           ← Arşiv
│   └── feed.xml             ← RSS 2.0
├── n8n/                     ← n8n otomasyonları (kaldırılacak)
├── watcher/                 ← Dosya izleyici
├── docker-compose.yml       ← Nginx container
└── nginx.conf               ← Nginx config
```

### Teknoloji Stack

| Katman | Teknoloji |
|--------|----------|
| Generator | Python 3.12 + Jinja2 |
| Parser | Özel özet parser'ı (regex + string manipulation) |
| Template | Jinja2 (HTML autoescape) |
| Server | Nginx (Alpine) |
| Container | Docker |
| Feed | RSS 2.0 |
| API | JSON (salt-okunur) |

### Derleme Akışı

```
Notion Row (JSON)
    ↓
build.py <notion_row.json>
    ↓
parser.parse_ozet(ozet) → clippings[]
    ↓
build_edition(row, state) → edition
    ↓
render_site(state)
    ├── front.html → index.html, sayi/N.html
    ├── article.html → articles/slug.html
    ├── archive.html → arsiv.html
    ├── write_json_api() → api/*.json
    └── write_rss() → feed.xml
```

### İçerik Kaynağı

- **Notion:** "Sabah Bülteni Arşivi" veritabanı
- **Alanlar:** tarih, gun, baslik, ozet, notion_page_url
- **Parser:** "ozet" alanını tekil haberlere ayırır (başlık + kaynak + içerik)
- **Sayı başına ~30-35 haber**

### API Çıktıları

| Dosya | Açıklama |
|-------|----------|
| `api/index.json` | Tüm sayıların listesi |
| `api/latest.json` | Son sayının detayı |
| `api/1.json` | Sayı 1 detayı |
| `api/2.json` | Sayı 2 detayı |
| `api/3.json` | Sayı 3 detayı |
| `api/4.json` | Sayı 4 detayı |
| `feed.xml` | RSS 2.0 (son 60 haber) |

## 📦 Özellikler

### Tamamlanan

1. **Statik Site Generator:**
   - Notion row'u HTML sayfalarına dönüştürür
   - Jinja2 template'leri (front, article, archive)
   - Otomatik sayı numaralandırma
   - Idempotent (aynı tarih için tekrar derlemez)

2. **JSON API:**
   - MCP server'ın okuduğu salt-okunur API
   - Son sayı, tüm sayılar, detay

3. **RSS 2.0 Feed:**
   - Standart RSS formatı
   - Son 60 haber
   - Sabah (08:00) ve Akşam (22:00) yayın saatleri

4. **Nginx Sunucu:**
   - Docker container (nginx:alpine)
   - Statik dosya sunumu
   - HTTP/2 desteği

5. **Notion Senkronizasyonu:**
   - notion_sync.py ile Notion verilerini çeker
   - Otomatik sayı atama

### Planlanan (Owner Talimatı)

1. **n8n'den Bağımsızlaştırma:**
   - Subscribe/unsubscribe otomasyonları
   - Kendi içinde çalışır durumda olmalı
   - n8n bağımlılığı kaldırılacak

2. **İçerik Zenginleştirme:**
   - Daha fazla haber kaynağı
   - Kategoriler (ekonomi, spor, teknoloji, siyaset)
   - Görsel desteği

3. **App'leştirme:**
   - Mobil uygulama (React Native / Flutter)
   - Push bildirim
   - Offline okuma

4. **Monetizasyon:**
   - Abonelik modeli
   - Premium içerik
   - Reklam entegrasyonu

## 🔄 Deployment

### Mevcut Durum

- **Container:** `kidaily-website` (nginx:alpine)
- **Port:** 80 (Nginx Proxy Manager üzerinden 443)
- **Proxy:** `daily.kibusiness.co` → kidaily-website:80

### Yeni Sayı Yayınlama

```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
python3 generator/build.py generator/incoming/2026-08-30.json
```

### Otomatik Yayın (n8n → Kendi içine dönüştürülecek)

```bash
# Şu an n8n ile tetikleniyor
# İleride kendi cron job ile:
0 8 * * * cd /opt/ki-ecosystem/apps/Ki_Daily && python3 generator/build.py ...
```

## 📋 Kritik Dosya Yolları

```
/opt/ki-ecosystem/apps/Ki_Daily/
├── generator/
│   ├── build.py             ← Ana derleyici
│   ├── parser.py            ← Özet parser'ı
│   ├── notion_sync.py       ← Notion sync
│   ├── templates/           ← Jinja2 template'leri
│   ├── state/               ← Durum dosyaları
│   └── incoming/            ← Gelen JSON'lar
├── dist/                    ← Derlenmiş site
│   ├── index.html
│   ├── sayi/*.html
│   ├── articles/*.html
│   ├── api/*.json
│   ├── arsiv.html
│   └── feed.xml
├── n8n/                     ← n8n otomasyonları (kaldırılacak)
├── watcher/                 ← Dosya izleyici
├── docker-compose.yml       ← Nginx container
└── nginx.conf               ← Nginx config
```

## 🎯 Owner Talimatı

> "Proje güzel içerik kısıtlı şu anda ama genel olarak çalışıyor. İçerikleri zenginleştirip subscribe-unsubscribe gibi otomasyonlar n8n'den bağımsızlaştırılması tamamen kendi içinde çalışır durumda olmalı, sonra app'leştirip satışını yapabiliriz belki."

**Durum:** 🟢 ÇALIŞIYOR — 4 sayı yayınlandı, RSS feed aktif, JSON API hazır.

## ✅ Next Actions

1. [x] Analiz tamamlandı — proje dosyaları yazıldı
2. [ ] n8n bağımlılığını kaldır (kendi cron job)
3. [ ] Subscribe/unsubscribe motoru yaz
4. [ ] İçerik zenginleştirme (kategoriler, görseller)
5. [ ] GitHub repo oluştur (`ki-daily`) + push
6. [ ] App'leştirme planı (React Native / Flutter)
