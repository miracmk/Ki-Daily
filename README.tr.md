# Ki Business Daily (Türkçe)

[![License: MIT](https://img.shields.io/badge/License-MIT-7a1f1f.svg)](./LICENSE)
[![Non-Profit](https://img.shields.io/badge/Yap%C4%B1-K%C3%A2r%20Amac%C4%B1%20G%C3%BCtmeyen%20A%C3%A7%C4%B1k%20Kaynak-1f7a4c.svg)](./GOVERNANCE.md)

*English documentation: [README.md](./README.md)*

**Ki Business Daily**, **kâr amacı gütmeyen (non-profit), MIT lisanslı açık kaynaklı, özelleştirilebilir bir haber derleme ve filtreleme motorudur**.

* **Ne Yapar?** 12 coğrafi bölge ve 25 ilgi alanındaki 160 doğrulanmış RSS kaynağını periyodik olarak tarar, açık ağırlıklı (open-weight) yapay zekâ modelleriyle Türkçe özetler, kategorize eder ve her haberde **doğrudan orijinal kaynağa bağlantı** verir.
* **Ne Yapmaz?** Orijinal gazetecilik veya bağımsız haber odası yayını yapmaz; haberlerin tüm telif ve editoryal sorumluluğu orijinal kaynak yayıncılara aittir.

---

## Kâr Amacı Gütmeyen Finansman Modeli

Temel kullanım, 30 dk canlı akış, Sabah/Akşam bültenleri ve tekil filtreleme **sonsuza dek %100 ücretsizdir**.
[GOVERNANCE.md](./GOVERNANCE.md) uyarınca **Pro Destekçi (100 ₺/ay)** katkıları ve hibe fonları **yalnızca** operasyonel altyapı giderleri (AI kotaları, sunucu/veritabanı, e-posta dağıtımı) ve aktif geliştirici/bakım emeği için ölçülü maaş karşılığı kullanılır; kâr dağıtımı veya veri satışı yoktur.

## Hızlı Kurulum (Self-Host)

```bash
git clone https://github.com/miracmk/Ki-Daily.git
cd Ki-Daily
cp .env.example .env
docker compose -f docker-compose.selfhost.yml up -d --build
```

## Bağlantılar
* **Canlı Site:** [daily.kibusiness.co](https://daily.kibusiness.co) · [/hakkinda](https://daily.kibusiness.co/hakkinda) · [/pro](https://daily.kibusiness.co/pro)
* **Doküman & Embed Merkezi:** [files.kibusiness.co](https://files.kibusiness.co)
* **Yönetişim & Güvenlik:** [GOVERNANCE.md](./GOVERNANCE.md) · [SECURITY.md](./SECURITY.md) · [CONTRIBUTING.md](./CONTRIBUTING.md)
* **Hibe & Kredi Rehberi:** [OPEN_SOURCE_AI_GRANTS.md](./OPEN_SOURCE_AI_GRANTS.md)
