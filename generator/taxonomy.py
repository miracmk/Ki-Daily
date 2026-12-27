"""Ki Business Daily — kanonik taksonomi kaynağı (2026-09-06 göçü).

12 bölge + 25 ilgi alanı. Bu dosya TEK doğruluk kaynağıdır — build.py,
api/app/routers/{send,admin_dashboard,review}.py ve dist/hesap.html BUNA
göre senkron tutulmalı (hesap.html statik/elle yönetildiği için JS
tarafında AYNI listeler elle kopyalanmış durumda — build.py'den otomatik
üretilmiyor, bkz. o dosyadaki yorum).

Bölge kodları `ki_daily_pipeline/sources.py:FEEDS` ile BİREBİR eşleşmeli
(pipeline git DIŞI, ayrı bir dosya sistemi konumunda — elle senkron).
"""

BOLGE_ORDER: list[str] = [
    "TR", "USA", "UK", "EU", "DE", "FR", "MNE", "RS", "RU", "ASIA", "UAE_MENA", "LATAM",
]

# Emoji bayraklı (e-posta dijesti için — send.py kendi kopyasını kullanır,
# <img> güvenilirliği e-posta istemcilerinde düşük olduğundan emoji kalır).
BOLGE_LABELS: dict[str, str] = {
    "TR": "🇹🇷 Türkiye",
    "USA": "🇺🇸 Amerika",
    "UK": "🇬🇧 İngiltere",
    "EU": "🇪🇺 Avrupa Birliği",
    "DE": "🇩🇪 Almanya",
    "FR": "🇫🇷 Fransa",
    "MNE": "🇲🇪 Karadağ",
    "RS": "🇷🇸 Sırbistan",
    "RU": "🇷🇺 Rusya",
    "ASIA": "🌏 Asya",
    "UAE_MENA": "🇦🇪 BAE / MENA",
    "LATAM": "🌎 Güney Amerika",
}

# Düz metin (site, bayrak SVG ile birlikte kullanılıyor — emoji rendering
# sorunu için bkz. proje hafızası).
BOLGE_LABELS_PLAIN: dict[str, str] = {
    "TR": "Türkiye", "USA": "Amerika", "UK": "İngiltere", "EU": "Avrupa Birliği",
    "DE": "Almanya", "FR": "Fransa", "MNE": "Karadağ", "RS": "Sırbistan",
    "RU": "Rusya", "ASIA": "Asya", "UAE_MENA": "BAE / MENA", "LATAM": "Güney Amerika",
}

BOLGE_FLAGS: dict[str, str] = {
    "TR": "tr.svg", "USA": "us.svg", "UK": "gb.svg", "EU": "eu.svg",
    "DE": "de.svg", "FR": "fr.svg", "MNE": "mne.svg", "RS": "rs.svg",
    "RU": "ru.svg", "ASIA": "asia.svg", "UAE_MENA": "ae.svg", "LATAM": "latam.svg",
}

# 25 ilgi alanı (owner'ın kanonik 24'lük listesi + E-Ticaret 25. kalem
# olarak, owner talebiyle 2026-09-06). Kaynak: ki_daily_pipeline/sources.py
# ILGI_ALANLARI ile birebir aynı sırada tutulmalı.
ILGI_ALANLARI: list[str] = [
    "Gündem/Son Dakika", "Siyaset/Politika", "Dünya/Dış Haberler", "Ekonomi/Finans",
    "Teknoloji", "Bilim/Uzay", "Spor", "Otomotiv", "Seyahat/Turizm", "Yemek/Gastronomi",
    "Emlak/Gayrimenkul", "Yaşam/Sosyal Yaşam", "Kültür/Sanat", "Magazin/Cemiyet",
    "Sağlık/Beslenme", "Eğitim/Kariyer", "Çevre/İklim", "Hava Durumu/Meteoroloji",
    "Hukuk/Adliye", "Medya/Televizyon", "Kadın/Aile", "Finans/Kripto Para/Borsa",
    "Savunma Sanayi/Askeri", "Startup/Girişimcilik", "E-Ticaret",
]
