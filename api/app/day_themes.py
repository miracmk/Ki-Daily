"""
Günlük tematik digest — hafta gününe göre e-posta içeriğini yeniden sıralar.

KRİTİK TASARIM KARARI: Bu modül SADECE render-zamanında (send.py) çalışır.
ingest.py/writer.py/sources.py'deki canlı (dakikada bir tetiklenen) AI
sınıflandırma zincirine HİÇ dokunmaz — makalelerin `bolge` etiketi zaten
build.py tarafından üretilmiş veri olarak kullanılır. Tema, mevcut makaleleri
ELEMEZ, sadece skora göre YENİDEN SIRALAR — bu yüzden en kötü senaryoda
"sıralama ilginç değil" olur, "digest boş" olmaz.

Skor = bölge ağırlığı (yapısal, güvenilir) + anahtar kelime skoru (metinsel).
`ilgi_alani` alanı ileride makalelere eklenirse (bkz. proje hafızası,
TOPIC_FEEDS), score_article onu otomatik olarak bonus sinyal olarak okur.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Dict, List, Optional

_TR_FOLD = str.maketrans({
    "İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g",
    "Ü": "u", "ü": "u", "Ö": "o", "ö": "o", "Ç": "c", "ç": "c",
})


def normalize_tr(text) -> str:
    """Türkçe büyük/küçük harf ve aksan farklarını sadeleştirip lowercase yapar.
    Beklenmedik tipte (int/list vb.) veri gelirse çökmemek için str()'e çevirir."""
    if not text:
        return ""
    if not isinstance(text, str):
        text = str(text)
    return text.translate(_TR_FOLD).lower()


# weekday(): 0=Pazartesi ... 6=Pazar
DAY_THEMES: Dict[int, dict] = {
    0: {
        "key": "haftaya_bakis",
        "title": "Haftaya Bakış",
        "tagline": "Türkiye gündemi, ekonomi ve haftanın önemli gelişmeleri",
        "emoji": "🗓️",
        "bolge_boost": {"Türkiye": 3.0, "E-Ticaret": 1.0},
        "keywords": {
            "türkiye": 2, "ekonomi": 2, "enflasyon": 2, "merkez bankası": 2,
            "borsa istanbul": 2, "hükümet": 1.5, "meclis": 1.5, "bakanlık": 1,
            "gündem": 1.5, "zam": 1, "faiz": 1.5,
        },
    },
    1: {
        "key": "is_girisim",
        "title": "İş & Girişim",
        "tagline": "Girişimcilik, şirketler, startup ve e-ticaret",
        "emoji": "🚀",
        "bolge_boost": {"E-Ticaret": 3.0},
        "keywords": {
            "girisim": 3, "girişim": 3, "startup": 3, "start-up": 3,
            "yatirim": 2, "yatırım": 2, "sirket": 2, "şirket": 2,
            "e-ticaret": 2.5, "e ticaret": 2.5, "satın alma": 2, "birleşme": 2,
            "halka arz": 2, "girişimci": 2.5, "fon turu": 2, "fon turu": 2,
        },
    },
    2: {
        "key": "teknoloji_ai",
        "title": "Teknoloji & AI",
        "tagline": "Yapay zekâ, teknoloji ve dijital dünya",
        "emoji": "🤖",
        "bolge_boost": {},
        "keywords": {
            "yapay zeka": 3, "yapay zekâ": 3, "ai ": 2, " ai": 2, "openai": 3,
            "chatgpt": 2.5, "model": 1, "cip": 1.5, "chip": 1.5, "yazilim": 2,
            "yazılım": 2, "teknoloji": 2, "dijital": 1.5, "robot": 1.5,
            "algoritma": 1.5, "veri merkezi": 1.5, "nvidia": 2, "microsoft": 1.5,
            "google": 1.5, "apple": 1.5,
        },
    },
    3: {
        "key": "para_ekonomi",
        "title": "Para & Ekonomi",
        "tagline": "Ekonomi, finans, piyasalar ve e-ticaret",
        "emoji": "💰",
        "bolge_boost": {"E-Ticaret": 1.5},
        "keywords": {
            "ekonomi": 2.5, "finans": 2.5, "piyasa": 2, "dolar": 2, "euro": 1.5,
            "borsa": 2.5, "faiz": 2, "enflasyon": 2, "tahvil": 1.5, "kur": 2,
            "yatirim fonu": 1.5, "kripto": 1.5, "bitcoin": 1.5,
        },
    },
    4: {
        "key": "haftanin_ozeti",
        "title": "Haftanın Özeti",
        "tagline": "Haftanın en önemli gelişmeleri ve öne çıkan haberler",
        "emoji": "📌",
        "bolge_boost": {},
        "keywords": {
            "onemli": 1.5, "önemli": 1.5, "kritik": 1.5, "tarihi": 1.5,
            "rekor": 1.5, "ilk kez": 1.5, "flas": 1.5, "flaş": 1.5,
            "son dakika": 1.5, "manset": 1, "manşet": 1,
        },
    },
    5: {
        "key": "hafta_sonu_kesif",
        "title": "Hafta Sonu Keşif",
        "tagline": "Daha hafif içerik, teknoloji, girişim ve kültür/yaşam",
        "emoji": "🌤️",
        "bolge_boost": {},
        "keywords": {
            "kultur": 1.5, "kültür": 1.5, "yasam": 1.5, "yaşam": 1.5,
            "seyahat": 2, "tatil": 1.5, "sanat": 1.5, "muzik": 1.5, "müzik": 1.5,
            "film": 1.5, "moda": 1.5, "spor": 1.5, "teknoloji": 1, "girisim": 1,
            "girişim": 1, "keşif": 1.5, "kesif": 1.5,
        },
    },
    6: {
        "key": "yeni_haftaya_hazirlik",
        "title": "Yeni Haftaya Hazırlık",
        "tagline": "Gelecek hafta, önemli gelişmeler, analiz ve fırsatlar",
        "emoji": "🧭",
        "bolge_boost": {"Türkiye": 1.5},
        "keywords": {
            "gelecek hafta": 2.5, "onumuzdeki hafta": 2.5, "önümüzdeki hafta": 2.5,
            "analiz": 2, "beklenti": 2, "firsat": 2, "fırsat": 2, "plan": 1.5,
            "strateji": 1.5, "takvim": 1.5, "gundem": 1, "gündem": 1,
        },
    },
}

WEEKDAYS_TR = [
    "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar",
]


def resolve_theme(edition_data: dict) -> Optional[dict]:
    """
    Edition'ın YAYINLANDIĞI günün temasını döndürür. `datetime.now()` KULLANMAZ —
    geç/yeniden gönderimlerde tema kaymasın diye edition'ın kendi tarihinden
    hesaplanır.
    """
    try:
        raw_date = edition_data.get("date")
        if raw_date:
            weekday = date.fromisoformat(raw_date).weekday()
            return DAY_THEMES.get(weekday)
    except Exception:
        pass

    try:
        weekday_tr = edition_data.get("weekday_tr")
        if weekday_tr and weekday_tr in WEEKDAYS_TR:
            return DAY_THEMES.get(WEEKDAYS_TR.index(weekday_tr))
    except Exception:
        pass

    return None


_WORD_BOUNDARY_CACHE: Dict[str, "re.Pattern"] = {}


def _keyword_count(haystack: str, keyword: str) -> int:
    """Basit alt-dize sayımı — anahtar kelimeler zaten çok kelimeli/özgün
    olduğu için tam kelime sınırı aramak fazladan risk (Türkçe ek durumları)
    taşımadan yeterli sinyali veriyor."""
    if not keyword:
        return 0
    return haystack.count(keyword)


def score_article(article: dict, theme: Optional[dict]) -> float:
    """Tema yoksa 0 döner (sıralama etkilenmez, mevcut davranış korunur)."""
    if not theme:
        return 0.0

    headline = normalize_tr(article.get("headline", ""))
    ozet = normalize_tr(article.get("summary", "") or article.get("ozet", ""))
    detay = normalize_tr(article.get("detay", ""))
    bolge = article.get("bolge") or ""

    score = 0.0
    for kw, weight in theme.get("keywords", {}).items():
        kw_norm = normalize_tr(kw)
        score += _keyword_count(headline, kw_norm) * weight * 2  # başlıkta ×2
        score += _keyword_count(ozet, kw_norm) * weight
        score += _keyword_count(detay, kw_norm) * weight * 0.5

    score += theme.get("bolge_boost", {}).get(bolge, 0.0)

    # Geleceğe hazırlık: makalede ilgi_alani etiketi varsa (bugün yok, ama
    # TOPIC_FEEDS bağlanırsa olacak) ve tema başlığıyla eşleşirse bonus.
    ilgi_alani = normalize_tr(article.get("ilgi_alani", "") or "")
    if ilgi_alani and ilgi_alani in normalize_tr(theme.get("title", "")):
        score += 5.0

    return score


def sort_sections_by_theme(sections: List[dict], theme: Optional[dict]) -> List[dict]:
    """Section içi makaleleri ve section sırasını günün temasına göre yeniden
    sıralar. Tema yoksa (None) girdi DEĞİŞMEDEN döner — mevcut davranış."""
    if not theme:
        return sections

    for section in sections:
        arts = section.get("articles", []) or []
        for art in arts:
            art["_theme_score"] = score_article(art, theme)
        # Python sort'u stable — eşit skorlarda mevcut sıra korunur.
        arts.sort(key=lambda a: a.get("_theme_score", 0.0), reverse=True)
        section["articles"] = arts

    def _section_score(section: dict) -> float:
        arts = section.get("articles", []) or []
        return max((a.get("_theme_score", 0.0) for a in arts), default=0.0)

    sections.sort(key=_section_score, reverse=True)

    # Geçici skor alanını temizle — paylaşılan article dict'lerinde kalıcı
    # olarak sızmasın (send.py zaten şablona sadece belirli alanları kopyalıyor,
    # ama bu fonksiyon başka bir çağıran tarafından da kullanılabilir).
    for section in sections:
        for art in section.get("articles", []) or []:
            art.pop("_theme_score", None)

    return sections
