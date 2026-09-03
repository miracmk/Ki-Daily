# Ki Daily — Resources

## Sistem Kaynakları

| Kaynak | Kullanım | Limit | Yüzde |
|--------|----------|-------|-------|
| RAM | ~8-16 MiB | 15.62 GiB | 0.05-0.1% |
| CPU | ~0.01% | 4 core | 0.0025% |
| Disk | ~1.6 MB | 193 GB | 0.001% |

## Container Bilgileri

| Container | Image | Port | RAM | CPU | Açıklama |
|-----------|-------|------|-----|-----|----------|
| kidaily-website | nginx:alpine | 80 | ~8-16 MiB | ~0.01% | Statik site |

## Bağımlılıklar

### Generator
- Python 3.12
- Jinja2 (template engine)
- Notion API (opsiyonel)

### Server
- Nginx (Alpine)
- Docker

## Harici Servisler

| Servis | Provider | Amaç |
|--------|----------|------|
| Notion | notion.so | İçerik kaynağı (sabah bültenleri) |
| Nginx Proxy Manager | Docker | Reverse proxy |
| Cloudflare | Cloudflare | DNS, SSL, CDN |

## Ağ Topolojisi

```
daily.kibusiness.co
    ↓
Cloudflare (DNS-only)
    ↓
Nginx Proxy Manager (:443)
    ↓
kidaily-website:80 (nginx:alpine)
    ↓
dist/ (statik HTML dosyaları)
```

## Güvenlik

| Alan | Durum |
|------|-------|
| SSL | Let's Encrypt + Cloudflare |
| Dosya izni | Statik dosyalar, yazma yok |
| CORS | Nginx config |

## Endpoint'ler

| Endpoint | Açıklama |
|----------|----------|
| `GET /` | Son sayı (index.html) |
| `GET /sayi/1.html` | Sayı 1 |
| `GET /sayi/2.html` | Sayı 2 |
| `GET /sayi/3.html` | Sayı 3 |
| `GET /sayi/4.html` | Sayı 4 |
| `GET /articles/*.html` | Makale sayfaları |
| `GET /arsiv.html` | Arşiv |
| `GET /api/index.json` | Tüm sayılar listesi |
| `GET /api/latest.json` | Son sayı detayı |
| `GET /api/1.json` | Sayı 1 detayı |
| `GET /feed.xml` | RSS 2.0 feed |
