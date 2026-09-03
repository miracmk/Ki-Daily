# Ki Daily — Development

## Geliştirme Ortamı

### Lokal Kurulum

```bash
# 1. Repoyu klonla
git clone https://github.com/miracmk/Ki-Daily.git
cd Ki-Daily

# 2. Python bağımlılıkları
pip install jinja2

# 3. Docker ile başlat
docker compose up -d

# 4. Manuel derleme
python3 generator/build.py generator/incoming/2026-08-30.json
```

### Production Build

```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
docker compose up -d
```

## Geliştirme Akışı

### Branch Stratejisi

- `main` — Production
- `develop` — Geliştirme
- `feature/*` — Yeni özellikler
- `hotfix/` — Acil düzeltmeler

### Commit Kuralları

- Türkçe commit mesajı serbest
- Değişken/fonksiyon adları İngilizce

## Faz Geliştirme Geçmişi

### Faz 1 — Statik Site Generator (✅ Tamamlandı)

**Amaç:** Notion row'u HTML sayfalarına dönüştürme

**Teknik Detaylar:**
- Python 3.12 + Jinja2
- Özet parser'ı (regex + string manipulation)
- Otomatik sayı numaralandırma
- Idempotent derleme

**Definition of Done:** Notion row'u derleyip HTML sayfaları üretiyor.

### Faz 2 — JSON API + RSS (✅ Tamamlandı)

**Amaç:** Makine okunabilir API çıktıları

**Teknik Detaylar:**
- JSON API (index, latest, per-issue)
- RSS 2.0 feed (son 60 haber)
- MCP server uyumlu

**Definition of Done:** JSON API ve RSS feed aktif.

### Faz 3 — n8n'den Bağımsızlaştırma (🔲 Planlanmış)

**Amaç:** Kendi içinde çalışır durumda olma

**Teknik Detaylar:**
- n8n bağımlılığını kaldır
- Kendi cron job yaz
- Subscribe/unsubscribe motoru
- Email bildirim sistemi

**Definition of Done:** n8n olmadan çalışıyor, abonelik sistemi aktif.

### Faz 4 — İçerik Zenginleştirme (🔲 Planlanmış)

**Amaç:** Daha fazla haber kaynağı, kategoriler

**Teknik Detaylar:**
- Çoklu haber kaynağı
- Kategori sistemi (ekonomi, spor, teknoloji, siyaset)
- Görsel desteği
- Arama özelliği

### Faz 5 — App'leştirme (🔲 Planlanmış)

**Amaç:** Mobil uygulama

**Teknik Detaylar:**
- React Native veya Flutter
- Push bildirim
- Offline okuma
- Abonelik yönetimi

## Test Stratejiesi

### Mevcut Durum
- Manuel test

### Önerilen Test Piramidi

```
        /  E2E (Playwright)  \
       /    Integration      \
      /   Unit (pytest)      \
     /  Static (flake8)      \
```

### Kritik Test Senaryoları
1. Derleme (build.py) — JSON girdisi → HTML çıktısı
2. Parser (parser.py) — Özet → haberlere ayırma
3. RSS feed — Geçerli XML çıktısı
4. JSON API — Doğru JSON formatı
5. Nginx — Statik dosya sunumu

## Hata Ayıklama

### Log Yönetimi

```bash
# Nginx logları
docker logs kidaily-website -f

# Generator logları
python3 generator/build.py generator/incoming/test.json
```

### Yaygın Sorunlar

| Sorun | Çözüm |
|-------|-------|
| Parser hatası | Özet formatını kontrol et |
| Nginx 404 | dist/ dizini var mı? |
| RSS boş | Haber sayısı yeterli mi? |
| JSON API boş | Derleme yapıldı mı? |

## Deployment

### Manuel Deploy

```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
git pull origin main
docker compose up -d --build
```

### Yeni Sayı Yayınlama

```bash
python3 generator/build.py generator/incoming/2026-08-30.json
```

## Katkıda Bulunma

1. `feature/*` branch'i oluştur
2. Geliştirmeyi yap, test et
3. Commit + push
4. PR aç (review için)
5. Review sonrası merge
