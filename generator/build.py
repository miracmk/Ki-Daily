#!/usr/bin/env python3
"""Ki Business Daily statik site derleyicisi.

Yeni kullanım (Ki Daily Haberler DB):
  build_from_haberler.py --date 2026-09-02 --vardiya Sabah

Eski kullanım (Sabah Bülteni Arşivi — backward compat):
  build.py <notion_row.json yolu> [--force]

Yeni format incoming JSON:
  {"tarih": "...", "gun": "...", "vardiya": "Sabah",
   "articles": [{"headline","ozet","detay","image_url",
                 "source_name","source_url","bolge","sira"}, ...]}

Çıktı: state/last_build_result.json'a {"issue": N, "date": ...} yazılır.
"""
import hashlib
import html
import json
import re
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

import parser as brief_parser
import notify
import taxonomy

ROOT = Path(__file__).resolve().parent
APP_ROOT = ROOT.parent
STATE_PATH = ROOT / "state" / "editions.json"
LAST_RESULT_PATH = ROOT / "state" / "last_build_result.json"
TEMPLATES_DIR = ROOT / "templates"
STATIC_DIR = ROOT / "static"
DIST_DIR = APP_ROOT / "dist"
STAGING_DIR = APP_ROOT / ".render-staging"
SITE_BASE = "https://daily.kibusiness.co"

# Owner talebi (2026-09-05, Fable haber-editörü analizinin öncelikli önerisi) —
# anasayfa 300+ haberi tek sayfada gösteriyordu ("kalabalık" şikayeti). Bölüm
# başına görünen haber sayısı sınırlanır, fazlası /sayi-bolge/ tam listesine gider.
FRONT_PAGE_SECTION_LIMIT = 7


# Rich Share (2026-09-06, owner talebi) — makalenin kendi görseli yoksa
# sosyal paylaşımda görüntü tamamen boş kalmasın diye markalı bir og:image
# üretilir. Build-zamanında (per-slug, bir kez) çalışır, sunucu isteği
# başına maliyet YOK. DejaVu Serif sistemde zaten kurulu (font aramaya/yeni
# bağımlılığa gerek yok).
OG_IMAGE_DIR = None  # render_site() içinde out_dir'e göre ayarlanır
# NOT: DejaVu Serif'in italik varyantı bu sistemde YOK (sadece Bold/Regular
# kurulu, `fc-list` ile doğrulandı) — tagline için düz Regular kullanılıyor.
_OG_FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
_OG_FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"


def _wrap_text(draw, text, font, max_width):
    words = text.split()
    lines, current = [], ""
    for word in words:
        trial = (current + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def generate_og_image(headline: str, slug: str, out_dir: Path) -> str | None:
    """1200×630 markalı paylaşım görseli üretir, zaten varsa YENİDEN
    ÜRETMEZ (build-zamanı maliyeti sabit tutmak için — başlık sonradan
    değişirse görsel bayat kalabilir, kabul edilen bir sınır). Pillow
    yoksa/başarısız olursa None döner, build ASLA kesilmez."""
    dest = out_dir / "static" / "og" / f"{slug}.png"
    if dest.exists():
        return f"{SITE_BASE}/static/og/{slug}.png"
    try:
        from PIL import Image, ImageDraw, ImageFont

        W, H = 1200, 630
        img = Image.new("RGB", (W, H), "#f7f3e9")
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, W, 14], fill="#7a1f1f")
        draw.rectangle([0, H - 14, W, H], fill="#7a1f1f")

        brand_font = ImageFont.truetype(_OG_FONT_BOLD, 34)
        tagline_font = ImageFont.truetype(_OG_FONT_REGULAR, 26)

        draw.text((70, 60), "KI BUSINESS DAILY", font=brand_font, fill="#1a1a1a")
        draw.line([70, 110, W - 70, 110], fill="#1a1a1a", width=3)

        # Fable5'in bulduğu gerçek hata: sabit 58pt font + sabit 5 satır
        # sınırı, uzun başlıklarda metni SESSİZCE kesiyordu (kalan kelimeler
        # hiç görünmüyordu). Artık uzun başlıklar için font küçültülüp daha
        # fazla satıra izin veriliyor — veri kaybı yerine daha küçük ama
        # TAM metin.
        available_h = (H - 70) - 200  # alt tagline'a kadar kalan dikey alan
        for font_size, line_height in ((58, 70), (46, 56), (36, 44)):
            headline_font = ImageFont.truetype(_OG_FONT_BOLD, font_size)
            lines = _wrap_text(draw, headline, headline_font, W - 140)
            max_lines = available_h // line_height
            if len(lines) <= max_lines:
                break
        else:
            lines = lines[:max_lines]  # son çare: en küçük fontta bile sığmazsa kes

        y = 200
        for line in lines:
            draw.text((70, y), line, font=headline_font, fill="#1a1a1a")
            y += line_height

        draw.text((70, H - 70), "daily.kibusiness.co", font=tagline_font, fill="#5a5347")

        dest.parent.mkdir(parents=True, exist_ok=True)
        img.save(dest, "PNG")
        return f"{SITE_BASE}/static/og/{slug}.png"
    except Exception as e:  # noqa: BLE001 - og:image best-effort, build asla kesilmez
        print(f"[uyarı] og:image üretilemedi ({slug}): {e}")
        return None


def copy_static(out_dir=None):
    """Logo/favicon/audio gibi değişmeyen dosyaları <out_dir>/static/'e kopyalar."""
    if out_dir is None:
        out_dir = DIST_DIR
    if not STATIC_DIR.exists():
        return
    dest = out_dir / "static"
    dest.mkdir(parents=True, exist_ok=True)
    for src in STATIC_DIR.iterdir():
        if src.is_file():
            shutil.copy2(src, dest / src.name)
        elif src.is_dir():
            # Bayrak SVG'leri gibi alt dizinler için (2026-09-06) — önceden
            # sadece düz dosyalar kopyalanıyordu, alt dizinler SESSİZCE atlanıyordu.
            shutil.copytree(src, dest / src.name, dirs_exist_ok=True)
    for name in ("favicon.ico", "favicon.png", "apple-touch-icon.png", "manifest.webmanifest", "sw.js"):
        src = STATIC_DIR / name
        if src.exists():
            shutil.copy2(src, out_dir / name)

WEEKDAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MONTHS_TR = [
    "", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
]

# 2026-09-06 — 12 bölge taksonomi göçü. Kanonik kaynak artık taxonomy.py
# (bu modülün üstündeki import). Eski 9'lu sözlükler burada dursun diye
# BIRAKILMADI — geriye dönük hiçbir kod bu isimlerle bölge aramıyor (bölge
# değerleri artık DB'de zaten yeni kodlar). Eski sayılardaki section'lar
# (state/editions.json içine derleme anında gömülü label/flag ile)
# değişiklikten ETKİLENMEZ, tarihi kalır.
BOLGE_ORDER = taxonomy.BOLGE_ORDER
BOLGE_LABELS = taxonomy.BOLGE_LABELS
BOLGE_LABELS_PLAIN = taxonomy.BOLGE_LABELS_PLAIN
BOLGE_FLAGS = taxonomy.BOLGE_FLAGS


def load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"next_issue": 1, "next_page": 1, "editions": []}


def save_state(state):
    STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def slugify(text, maxlen=60):
    text = text.lower()
    text = (
        text.replace("ı", "i").replace("ğ", "g").replace("ü", "u")
        .replace("ş", "s").replace("ö", "o").replace("ç", "c")
    )
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:maxlen].strip("-") or "haber"


def _bolge_sort_key(bolge):
    try:
        return BOLGE_ORDER.index(bolge)
    except ValueError:
        return len(BOLGE_ORDER)


def build_edition_from_haberler(data: dict, state: dict):
    """Yeni 'Ki Daily Haberler' formatından sayı üret."""
    date_str = data["tarih"]
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    vardiya = data.get("vardiya") or "Sabah"

    raw_articles = data.get("articles") or []
    if not raw_articles:
        print(f"[uyarı] {date_str}: Haber listesi boş, atlanıyor.")
        return None

    # Parser ile normalize et (parse_haberler zaten sıralama yapar)
    articles = brief_parser.parse_haberler(raw_articles)
    if not articles:
        print(f"[uyarı] {date_str}: İşlenebilir haber yok, atlanıyor.")
        return None

    forced_issue = data.get("sayi")
    if forced_issue:
        issue = int(forced_issue)
        state["next_issue"] = max(state["next_issue"], issue + 1)
    else:
        issue = state["next_issue"]

    # Bölgeye grupla
    bolge_groups = defaultdict(list)
    for art in articles:
        bolge = art.get("bolge") or "Diğer"
        bolge_groups[bolge].append(art)

    sections = []
    page_counter = state["next_page"]
    for bolge in sorted(bolge_groups.keys(), key=_bolge_sort_key):
        group_articles = bolge_groups[bolge]
        # Site genelinde (sidebar + bölüm başlıkları) DÜZ etiket kullanılıyor —
        # emoji bayrak yerine `flag` alanındaki SVG ikon şablonlarda ayrıca
        # basılıyor (bkz. BOLGE_LABELS_PLAIN/BOLGE_FLAGS yorumu).
        section_label = BOLGE_LABELS_PLAIN.get(bolge, bolge)
        section_flag = BOLGE_FLAGS.get(bolge)
        section_articles = []
        for art in group_articles:
            slug = f"sayi-{issue}-{slugify(art['headline'], 40)}"
            words = len((art.get("detay") or art.get("ozet") or art.get("headline") or "").split())
            # Rich Share — SADECE sosyal paylaşım (og:image/twitter:image) için
            # ayrı bir alan. `image_url`'e KASITLI OLARAK dokunulmuyor — o
            # sitenin kendi görüntülemesinde (lead/brief kartları) kullanılıyor,
            # markalı fallback kartı orada tekrar tekrar görünüp "spam" hissi
            # vermesin diye ayrıştırıldı. Kendi görseli olan makalede
            # og_image_url = image_url (ekstra dosya üretilmez).
            og_image_url = art.get("image_url") or generate_og_image(art["headline"], slug, DIST_DIR)
            section_articles.append({
                **art,
                "page": page_counter,
                "slug": slug,
                "read_minutes": max(1, round(words / 200)),
                "og_image_url": og_image_url,
            })
            page_counter += 1
        sections.append({
            "key": bolge.lower().replace(" ", "-"),
            "label": section_label,
            "flag": section_flag,
            "articles": section_articles,
        })

    state["next_page"] = page_counter

    edition = {
        "issue": issue,
        "date": date_str,
        "vardiya": vardiya,
        "weekday_tr": data.get("gun") or WEEKDAYS_TR[dt.weekday()],
        "date_display": f"{dt.day} {MONTHS_TR[dt.month]} {dt.year}",
        "notion_page_url": data.get("notion_page_url"),
        "sections": sections,
    }
    if not forced_issue:
        state["next_issue"] += 1
    state["editions"].append(edition)
    return edition


def build_edition(row: dict, state: dict):
    """Eski 'Sabah Bülteni Arşivi' formatı (backward compat)."""
    date_str = row["tarih"]
    dt = datetime.strptime(date_str, "%Y-%m-%d")

    clippings = brief_parser.parse_ozet(row.get("ozet", ""))
    if not clippings:
        print(f"[uyarı] {date_str}: Özet'ten yayınlanabilir haber çıkarılamadı, atlanıyor.")
        return None

    forced_issue = row.get("sayi")
    if forced_issue:
        issue = int(forced_issue)
        state["next_issue"] = max(state["next_issue"], issue + 1)
    else:
        issue = state["next_issue"]
    articles = []
    for art in clippings:
        page = state["next_page"]
        state["next_page"] += 1
        slug = f"sayi-{issue}-{slugify(art['headline'], 40)}"
        words = len((art.get("detay") or art.get("ozet") or art.get("headline") or "").split())
        articles.append({
            **art, "page": page, "slug": slug,
            "read_minutes": max(1, round(words / 200)),
        })

    edition = {
        "issue": issue,
        "date": date_str,
        "vardiya": row.get("vardiya") or "Sabah",
        "weekday_tr": row.get("gun") or WEEKDAYS_TR[dt.weekday()],
        "date_display": f"{dt.day} {MONTHS_TR[dt.month]} {dt.year}",
        "notion_page_url": row.get("notion_page_url"),
        "sections": [{"key": "ozet", "label": "Günün Özeti", "articles": articles}],
    }
    if not forced_issue:
        state["next_issue"] += 1
    state["editions"].append(edition)
    return edition


EDITORIAL_OVERRIDES_PATH = APP_ROOT / "api" / "data" / "editorial_overrides.json"


def load_editorial_overrides() -> dict:
    """
    D6 (madde 4, hafifletilmiş) — "Yayın sonrası editöryel gizleme" overlay.
    API container'ı (`/app/data`) ve generator (host) aynı dizini paylaşıyor
    (docker-compose `./api/data:/app/data` mount'u) — bu yüzden dosya okuma
    best-effort ama gerçekten çalışan tek paylaşım kanalı. Hata durumunda
    build ASLA kesilmez, boş sözlük döner.
    """
    try:
        if EDITORIAL_OVERRIDES_PATH.exists():
            return json.loads(EDITORIAL_OVERRIDES_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[uyarı] editorial_overrides.json okunamadı: {e}")
    return {}


def _filtered_sections(sections, overrides):
    """Gizlenen (action='hide') makaleleri bölüm listesinden çıkarır (boş kalan bölümler de düşer)."""
    out = []
    for sec in sections:
        arts = [a for a in sec["articles"] if overrides.get(a["slug"], {}).get("action") != "hide"]
        if arts:
            out.append({**sec, "articles": arts})
    return out


def _render_into(state: dict, out_dir: Path):
    """İnternal: state'i out_dir dizinine render et. out_dir zaten silinmiş olmalıdır."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters['slugify'] = slugify  # D7 — kaynak rozetini kaynak sayfasına bağlamak için
    env.globals['FRONT_PAGE_SECTION_LIMIT'] = FRONT_PAGE_SECTION_LIMIT
    # 2026-09-06 — cache-busting: ki-daily.css/.js Cache-Control:max-age=14400
    # (4 saat) ile sunuluyor. Dosya içeriği her değiştiğinde İÇERİK HASH'İ de
    # değişir, bu da URL'yi (?v=hash) değiştirip tarayıcının 4 saat beklemeden
    # yeni dosyayı çekmesini sağlar — aksi halde ziyaretçiler (ve bu oturumdaki
    # test tarayıcısı) CSS/JS güncellemesini saatlerce göremez (owner'ın
    # "görsel bok gibi" şikayetinin gerçek nedeni buydu, tasarım değil önbellek).
    def _asset_version(filename: str) -> str:
        path = STATIC_DIR / filename
        try:
            return hashlib.sha256(path.read_bytes()).hexdigest()[:10]
        except FileNotFoundError:
            return "0"
    env.globals['ASSET_V_CSS'] = _asset_version("ki-daily.css")
    env.globals['ASSET_V_JS'] = _asset_version("ki-daily.js")
    import os as _os
    _tags_env = Path("/opt/credentials/kidaily-google-tags.env")
    if _tags_env.exists():
        for _line in _tags_env.read_text(encoding="utf-8", errors="ignore").splitlines():
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _, _v = _line.partition("=")
                _k, _v = _k.strip(), _v.strip().strip('"').strip("'")
                if _k and _v and _k not in _os.environ:
                    _os.environ[_k] = _v
    env.globals['GSC_VERIFICATION_TOKEN'] = _os.environ.get("KI_DAILY_GSC_TOKEN", "")
    env.globals['GA4_MEASUREMENT_ID'] = _os.environ.get("KI_DAILY_GA4_ID", "")
    env.globals['GTM_CONTAINER_ID'] = _os.environ.get("KI_DAILY_GTM_ID", "")
    editions = state["editions"]
    editions_sorted = sorted(editions, key=lambda e: e["issue"])
    overrides = load_editorial_overrides()
    # Ön sayfa/arşiv/JSON/RSS/sitemap için gizlenmiş makaleler çıkarılmış görünüm.
    # Makale HTML dosyaları YİNE DE üretilir (aşağıda orijinal `editions_sorted`
    # ile) — silinmiş gibi 404 değil, "yayından kaldırıldı" gövdesiyle.
    visible_editions_sorted = [
        {**ed, "sections": _filtered_sections(ed["sections"], overrides)}
        for ed in editions_sorted
    ]

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "articles").mkdir(parents=True, exist_ok=True)
    (out_dir / "sayi").mkdir(parents=True, exist_ok=True)
    copy_static(out_dir)

    front_tpl = env.get_template("front.html")
    article_tpl = env.get_template("article.html")
    archive_tpl = env.get_template("archive.html")

    son_dakika = compute_son_dakika(visible_editions_sorted)

    # D0 — "Bunu da oku": bölge bazlı ilişkili makale havuzu (en yeni sayı önce,
    # gizlenmiş makaleler önerilmesin diye visible_editions_sorted kullanılır)
    related_pool = defaultdict(list)
    for _ed in reversed(visible_editions_sorted):
        for _sec in _ed.get("sections", []):
            for _a in _sec.get("articles", []):
                related_pool[_a.get("bolge") or "Genel"].append({
                    "slug": _a["slug"],
                    "headline": _a["headline"],
                    "issue": _ed["issue"],
                    "read_minutes": _a.get("read_minutes", 1),
                })

    for i, edition in enumerate(visible_editions_sorted):
        prev_ed = visible_editions_sorted[i - 1] if i > 0 else None
        next_ed = visible_editions_sorted[i + 1] if i < len(visible_editions_sorted) - 1 else None
        is_latest = i == len(visible_editions_sorted) - 1

        _topic_counts = topic_counts_for_edition(edition)
        html_out = front_tpl.render(
            edition=edition, prev_ed=prev_ed, next_ed=next_ed, is_latest=is_latest,
            son_dakika=son_dakika if is_latest else [],
            topic_counts=_topic_counts,
            topic_counts_dict=dict(_topic_counts),
            ALL_BOLGELER=[(code, BOLGE_LABELS_PLAIN.get(code, code), BOLGE_FLAGS.get(code, "eu.svg"))
                          for code in BOLGE_ORDER],
            ALL_ILGI_ALANLARI=taxonomy.ILGI_ALANLARI,
        )
        (out_dir / "sayi" / f"{edition['issue']}.html").write_text(html_out, encoding="utf-8")
        if is_latest:
            (out_dir / "index.html").write_text(html_out, encoding="utf-8")

    # Makale HTML dosyaları: ORİJİNAL (filtresiz) editions_sorted ile üretilir —
    # gizlenen bir makale 404 olmaz, "yayından kaldırıldı" gövdesiyle render edilir.
    # Performans: CSS/JS/şablon hash'i değişmediyse ve dosya dist/articles/'da zaten
    # varsa tekrar render edilmez (~10.000 gereksiz Jinja2 render'ı önlenir).
    asset_sig = f"{env.globals['ASSET_V_CSS']}:{env.globals['ASSET_V_JS']}:{len(overrides)}"
    sig_file = DIST_DIR / ".build_sig"
    force_all_articles = not sig_file.exists() or sig_file.read_text(encoding="utf-8").strip() != asset_sig

    for i, edition in enumerate(editions_sorted):
        prev_ed = editions_sorted[i - 1] if i > 0 else None
        next_ed = editions_sorted[i + 1] if i < len(editions_sorted) - 1 else None
        for section in edition["sections"]:
            for art in section["articles"]:
                override = overrides.get(art["slug"])
                dist_art = DIST_DIR / "articles" / f"{art['slug']}.html"
                if not force_all_articles and not override and dist_art.exists() and dist_art.stat().st_size > 0:
                    continue
                related = [] if override else [
                    r for r in related_pool.get(art.get("bolge") or "Genel", [])
                    if r["slug"] != art["slug"]
                ][:4]
                art_html = article_tpl.render(
                    edition=edition, section=section, article=art,
                    prev_ed=prev_ed, next_ed=next_ed, related=related, override=override,
                )
                (out_dir / "articles" / f"{art['slug']}.html").write_text(
                    art_html, encoding="utf-8"
                )
    (out_dir / ".build_sig").write_text(asset_sig, encoding="utf-8")

    archive_html = archive_tpl.render(editions=list(reversed(visible_editions_sorted)))
    (out_dir / "arsiv.html").write_text(archive_html, encoding="utf-8")

    for _legal in ("privacy.html", "terms.html", "about.html", "pro.html"):
        if (TEMPLATES_DIR / _legal).exists():
            rendered_legal = env.get_template(_legal).render()
            (out_dir / _legal).write_text(rendered_legal, encoding="utf-8")
            if _legal == "about.html":
                (out_dir / "hakkinda.html").write_text(rendered_legal, encoding="utf-8")

    # D7 (madde 16b) — Kaynak arşiv sayfaları
    write_source_pages(visible_editions_sorted, env, out_dir)

    # Dalga 3b — İlgi alanı/konu arşiv sayfaları (source.html paterninin tekrarı)
    write_topic_pages(visible_editions_sorted, env, out_dir)

    # Owner talebi (2026-09-05) — bölüm anasayfada FRONT_PAGE_SECTION_LIMIT ile
    # kesildiğinde, tam listeye erişim için ayrı sayfa.
    write_section_pages(visible_editions_sorted, env, out_dir)

    write_json_api(visible_editions_sorted, out_dir)
    write_rss(visible_editions_sorted, out_dir=out_dir)
    write_sitemap(visible_editions_sorted, out_dir)
    write_robots_txt(out_dir)
    write_llms_txt(visible_editions_sorted, out_dir)

    # Dalga G — Embed sayfası (referral paylaşımı için)
    if visible_editions_sorted:
        embed_tpl = env.get_template("embed.html")
        latest = visible_editions_sorted[-1]
        # Seçili makaleleri al (ilk 2-3)
        sections = []
        for section in latest.get("sections", []):
            sections.append({
                "bolge": section.get("label", section.get("bolge", "")),
                "articles": section.get("articles", [])[:3]  # İlk 3 makaleler
            })
        embed_html = embed_tpl.render(edition=latest, sections=sections, ref="")
        (out_dir / "embed.html").write_text(embed_html, encoding="utf-8")


def _verify_render(state: dict, out_dir: Path) -> list[str]:
    """Render bütünlüğünü kontrol et. Eksik dosyaları liste olarak döner."""
    problems = []

    # Her edition için sayi HTML'i var mı?
    for edition in state.get("editions", []):
        issue_file = out_dir / "sayi" / f"{edition['issue']}.html"
        if not issue_file.exists():
            problems.append(f"sayi/{edition['issue']}.html eksik")
        elif issue_file.stat().st_size == 0:
            problems.append(f"sayi/{edition['issue']}.html boş")

        # Her article slug'ı için HTML var mı? (staging veya mevcut dist)
        for section in edition.get("sections", []):
            for article in section.get("articles", []):
                slug = article.get("slug")
                if slug:
                    staged_art = out_dir / "articles" / f"{slug}.html"
                    dist_art = DIST_DIR / "articles" / f"{slug}.html"
                    target = staged_art if staged_art.exists() else dist_art
                    if not target.exists():
                        problems.append(f"articles/{slug}.html eksik")
                    elif target.stat().st_size == 0:
                        problems.append(f"articles/{slug}.html boş")

    # Kritik dosyalar var mı?
    for filename in ["index.html", "arsiv.html", "feed.xml", "sitemap.xml", "robots.txt", "api/index.json", "api/latest.json"]:
        file_path = out_dir / filename
        if not file_path.exists():
            problems.append(f"{filename} eksik")
        elif file_path.stat().st_size == 0:
            problems.append(f"{filename} boş")

    return problems


def _promote(staging_dir: Path, dist_dir: Path):
    """Staging ağacını dist_dir içine terfi et. Dosya bazında os.replace ile."""
    if not staging_dir.exists():
        return

    for staged_file in staging_dir.rglob("*"):
        if staged_file.is_file():
            # Staging içindeki dosya yolu
            rel_path = staged_file.relative_to(staging_dir)
            dest_file = dist_dir / rel_path
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            # os.replace() dosya bazında atomiktir
            import os
            os.replace(str(staged_file), str(dest_file))


def render_site(state: dict):
    """Render staging'e yapıp doğrulayıp dist/'e terfi et."""
    # 1. Staging dizinini temizle (varsa)
    if STAGING_DIR.exists():
        shutil.rmtree(STAGING_DIR)

    try:
        # 2. Staging'e render et
        _render_into(state, STAGING_DIR)

        # 3. Bütünlüğü doğrula
        problems = _verify_render(state, STAGING_DIR)
        if problems:
            raise RuntimeError(f"Render doğrulaması başarısız: {problems}")

        # 4. Staging'i dist/'e terfi et
        _promote(STAGING_DIR, DIST_DIR)

        # 5. Terfi başarılıysa staging'i temizle
        if STAGING_DIR.exists():
            try:
                shutil.rmtree(STAGING_DIR)
            except Exception:
                pass
    except Exception:
        # Hata varsa staging'i teşhis için BIRAK, silme — istisnayı fırlat
        raise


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
                "ilgi_alani": art.get("ilgi_alani"),
                "section": section["label"],
                "page": art["page"],
                "sira": art.get("sira"),
                "slug": art["slug"],
                "url": f"{SITE_BASE}/articles/{art['slug']}.html",
            })
    return {
        "issue": edition["issue"],
        "date": edition["date"],
        "weekday_tr": edition["weekday_tr"],
        "date_display": edition["date_display"],
        "url": f"{SITE_BASE}/sayi/{edition['issue']}.html",
        "articles": articles,
    }


def write_json_api(editions_sorted, out_dir=None):
    if out_dir is None:
        out_dir = DIST_DIR
    api_dir = out_dir / "api"
    api_dir.mkdir(parents=True, exist_ok=True)

    for edition in editions_sorted:
        data = _edition_api_dict(edition)
        (api_dir / f"{edition['issue']}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    if editions_sorted:
        latest = _edition_api_dict(editions_sorted[-1])
        (api_dir / "latest.json").write_text(
            json.dumps(latest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    index = [
        {
            "issue": e["issue"], "date": e["date"], "weekday_tr": e["weekday_tr"],
            "date_display": e["date_display"],
            "url": f"{SITE_BASE}/sayi/{e['issue']}.html",
            "article_count": sum(len(s["articles"]) for s in e["sections"]),
        }
        for e in reversed(editions_sorted)
    ]
    (api_dir / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def write_rss(editions_sorted, max_items=60, out_dir=None):
    if out_dir is None:
        out_dir = DIST_DIR
    items_xml = []
    for edition in reversed(editions_sorted):
        pub_dt = datetime.strptime(edition["date"], "%Y-%m-%d")
        pub_hour = "22:00:00" if edition.get("vardiya") == "Akşam" else "08:00:00"
        pub_date = pub_dt.strftime(f"%a, %d %b %Y {pub_hour} +0300")
        for section in edition["sections"]:
            for art in section["articles"]:
                url = f"{SITE_BASE}/articles/{art['slug']}.html"
                title = html.escape(art["headline"])
                desc = html.escape(art.get("detay") or art.get("ozet") or art["headline"])
                items_xml.append(f"""  <item>
    <title>{title}</title>
    <link>{url}</link>
    <guid isPermaLink="true">{url}</guid>
    <pubDate>{pub_date}</pubDate>
    <category>{html.escape(section['label'])}</category>
    <description>{desc}</description>
  </item>""")
                if len(items_xml) >= max_items:
                    break
            if len(items_xml) >= max_items:
                break
        if len(items_xml) >= max_items:
            break

    rss = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
  <title>Ki Business Daily</title>
  <link>{SITE_BASE}/</link>
  <description>Türkiye gündemi, e-ticaret hukuku ve girişim ekosistemi üzerine günlük yapay zekâ bülteni.</description>
  <language>tr</language>
{chr(10).join(items_xml)}
</channel>
</rss>
"""
    (out_dir / "feed.xml").write_text(rss, encoding="utf-8")


# Dalga 3b — Son Dakika "GÜNCELLENDİ" rozeti eşiği (owner talebi: "sadece
# önem skoru 80 üzerinde olan haberlerde güncelle[me göster], diğerleri
# zaten içerik olarak kalacak"). day_themes.score_article() (api/ tarafında)
# gün-temalı ve sınırsız bir skor — burada EVRENSEL, tema-bağımsız 0-100
# aralığında ayrı bir skor gerekiyor.
SON_DAKIKA_UPDATE_ESIGI = 80

_ACIL_KELIMELER = {
    "son dakika": 12, "resmen": 8, "açıkladı": 6, "karar": 6, "yasak": 8,
    "zam": 8, "istifa": 10, "deprem": 15, "faiz kararı": 10, "savaş": 12,
    "saldırı": 10, "ölü": 8, "kriz": 8, "iflas": 8, "rekor": 6,
}
_TR_FOLD_IMP = str.maketrans({
    "İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g",
    "Ü": "u", "ü": "u", "Ö": "o", "ö": "o", "Ç": "c", "ç": "c",
})
_KAYNAK_OTORITE = {
    "aa": 20, "anadolu ajansı": 20, "bbc": 20, "reuters": 20, "the guardian": 18,
    "bloomberg": 18, "cnbc": 16, "trt haber": 16, "hürriyet": 14, "milliyet": 14,
}


def _fold_tr(text: str) -> str:
    return (text or "").translate(_TR_FOLD_IMP).lower()


def importance_score(art: dict, overrides: dict) -> int:
    """0-100 aralığında, tema-bağımsız 'evrensel önem' skoru. Editör override'ı
    (`editorial_overrides.json`'da `{"<slug>": {"importance": 95}}`) varsa
    hesaplananı EZER. Hiçbir AI çağrısı yapmaz, build zamanında elde mevcut
    verilerden hesaplanır."""
    override = overrides.get(art.get("slug"), {})
    if isinstance(override, dict) and override.get("importance") is not None:
        try:
            return max(0, min(100, int(override["importance"])))
        except (TypeError, ValueError):
            pass

    score = 0
    # Çapraz doğrulama — en güçlü sinyal (ikinci bir kaynak yazıyorsa gerçekten önemli).
    extra_sources = art.get("extra_sources")
    if extra_sources:
        try:
            n = len(json.loads(extra_sources)) if isinstance(extra_sources, str) else len(extra_sources)
        except (TypeError, ValueError, json.JSONDecodeError):
            n = 1
        score += 40 if n >= 2 else 25

    # Kaynak otoritesi
    source_key = _fold_tr(art.get("source_name") or "")
    for name, weight in _KAYNAK_OTORITE.items():
        if name in source_key:
            score += weight
            break

    # Aciliyet anahtar kelimeleri (başlıkta)
    headline_key = _fold_tr(art.get("headline") or "")
    for kw, weight in _ACIL_KELIMELER.items():
        if _fold_tr(kw) in headline_key:
            score += weight

    return max(0, min(100, score))


def compute_son_dakika(editions_sorted, limit=5):
    """Tüm sayılardaki makaleleri en son eklenen/güncellenen sırayla
    (published_at/updated_at) sıralayıp ilk `limit` tanesini döner —
    ana sayfadaki "🔴 Son Dakika" bandı için.

    Dalga 3b: "GÜNCELLENDİ" rozeti artık HER güncellemede değil, sadece
    importance_score() SON_DAKIKA_UPDATE_ESIGI'yi (80) aşan makalelerde
    gösteriliyor — düşük önemli haberler Son Dakika'da KALIYOR (listeden
    düşmüyor), sadece rozet almıyor."""
    overrides = load_editorial_overrides()
    flat = []
    for edition in editions_sorted:
        for section in edition["sections"]:
            for art in section["articles"]:
                stamp = art.get("updated_at") or art.get("published_at") or edition["date"]
                score = importance_score(art, overrides)
                is_actually_updated = bool(art.get("updated_at") and art.get("updated_at") != art.get("published_at"))
                flat.append({
                    "headline": art["headline"],
                    "slug": art["slug"],
                    "stamp": stamp,
                    "score": score,
                    "is_update": is_actually_updated and score > SON_DAKIKA_UPDATE_ESIGI,
                })
    flat.sort(key=lambda a: a["stamp"] or "", reverse=True)
    return flat[:limit]


def write_sitemap(editions_sorted, out_dir=None):
    """SEO/GEO: arama motorlarının ve AI crawler'ların tüm sayı ve makale
    URL'lerini keşfetmesi için sitemap.xml üretir."""
    if out_dir is None:
        out_dir = DIST_DIR
    latest_date = editions_sorted[-1]["date"] if editions_sorted else datetime.now().strftime("%Y-%m-%d")
    urls = [
        (f"{SITE_BASE}/", latest_date),
        (f"{SITE_BASE}/arsiv.html", latest_date),
        (f"{SITE_BASE}/hakkinda", latest_date),
        (f"{SITE_BASE}/pro", latest_date),
    ]
    for edition in editions_sorted[-30:]:
        edition_lastmod = edition["date"]
        urls.append((f"{SITE_BASE}/sayi/{edition['issue']}.html", edition_lastmod))
        for section in edition["sections"]:
            for art in section["articles"]:
                lastmod = (art.get("updated_at") or art.get("published_at") or edition_lastmod)
                lastmod = lastmod[:10] if lastmod else edition_lastmod
                urls.append((f"{SITE_BASE}/articles/{art['slug']}.html", lastmod))

    entries = "\n".join(
        f"  <url><loc>{html.escape(u)}</loc><lastmod>{lm}</lastmod></url>" for u, lm in urls
    )
    sitemap = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
"""
    (out_dir / "sitemap.xml").write_text(sitemap, encoding="utf-8")


def write_section_pages(editions_sorted, env, out_dir):
    """Owner talebi (2026-09-05) — FRONT_PAGE_SECTION_LIMIT'i aşan bölümler için
    tam liste sayfası: dist/sayi-bolge/<issue>-<section-key>.html."""
    any_written = False
    section_tpl = env.get_template("section.html")
    for edition in editions_sorted:
        for section in edition["sections"]:
            if len(section["articles"]) <= FRONT_PAGE_SECTION_LIMIT:
                continue
            if not any_written:
                (out_dir / "sayi-bolge").mkdir(parents=True, exist_ok=True)
                any_written = True
            html_out = section_tpl.render(edition=edition, section=section)
            # section['key'] "bae/mena" gibi bir '/' içerebilir (BAE/MENA bölgesi) —
            # dosya yolu için slugify ile ayıklanmalı.
            file_key = slugify(section['key'])
            (out_dir / "sayi-bolge" / f"{edition['issue']}-{file_key}.html").write_text(
                html_out, encoding="utf-8"
            )


def write_source_pages(editions_sorted, env, out_dir):
    """D7 (madde 16b) — Kaynak bazlı arşiv sayfaları: dist/kaynak/<slug>.html.
    bolge_groups paterninin source_name için tekrarı."""
    by_source = defaultdict(list)
    for edition in editions_sorted:
        for section in edition["sections"]:
            for art in section["articles"]:
                if art.get("source_name"):
                    by_source[art["source_name"]].append({
                        "slug": art["slug"], "headline": art["headline"], "issue": edition["issue"],
                    })
    if not by_source:
        return
    (out_dir / "kaynak").mkdir(parents=True, exist_ok=True)
    source_tpl = env.get_template("source.html")
    for source_name, articles in by_source.items():
        slug = slugify(source_name, 60)
        html_out = source_tpl.render(source_name=source_name, articles=list(reversed(articles)), source_slug=slug)
        (out_dir / "kaynak" / f"{slug}.html").write_text(html_out, encoding="utf-8")


def write_topic_pages(editions_sorted, env, out_dir):
    """Dalga 3b — İlgi alanı/konu bazlı arşiv sayfaları: dist/konu/<slug>.html.
    write_source_pages'in konu (ilgi_alani) için tekrarı — bölge ÇAPRAZ KESİT
    olduğu için (bir bölümdeki makaleler farklı konularda olabilir) anchor
    yeterli değil, ayrı sayfa gerekiyor."""
    by_topic = defaultdict(list)
    for edition in editions_sorted:
        for section in edition["sections"]:
            for art in section["articles"]:
                if art.get("ilgi_alani"):
                    by_topic[art["ilgi_alani"]].append({
                        "slug": art["slug"], "headline": art["headline"], "issue": edition["issue"],
                    })
    if not by_topic:
        return
    (out_dir / "konu").mkdir(parents=True, exist_ok=True)
    topic_tpl = env.get_template("topic.html")
    for topic_name, articles in by_topic.items():
        slug = slugify(topic_name, 60)
        html_out = topic_tpl.render(topic_name=topic_name, articles=list(reversed(articles)), topic_slug=slug)
        (out_dir / "konu" / f"{slug}.html").write_text(html_out, encoding="utf-8")


def topic_counts_for_edition(edition) -> list[tuple[str, int]]:
    """Dalga 3b — sol sidebar 'İlgi Alanları' bölümü için, bu sayıdaki
    makalelerin konu bazlı sayımı (henüz ilgi_alani boşsa [] döner —
    3a/3b arası geçiş döneminde ön sayfa bozulmasın diye)."""
    counts: dict[str, int] = defaultdict(int)
    for section in edition.get("sections", []):
        for art in section.get("articles", []):
            topic = art.get("ilgi_alani")
            if topic:
                counts[topic] += 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def write_robots_txt(out_dir=None):
    """SEO/GEO: arama motoru ve AI crawler'lara (GPTBot, ClaudeBot,
    PerplexityBot, Google-Extended dahil) siteyi taramaları için açık izin verir."""
    if out_dir is None:
        out_dir = DIST_DIR
    robots = f"""User-agent: *
Allow: /

User-agent: GPTBot
Allow: /

User-agent: Google-Extended
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: Applebot-Extended
Allow: /

Sitemap: {SITE_BASE}/sitemap.xml
# LLM-readable summary: {SITE_BASE}/llms.txt
"""
    (out_dir / "robots.txt").write_text(robots, encoding="utf-8")


def write_llms_txt(editions_sorted, out_dir=None):
    """GEO (Generative Engine Optimization): /llms.txt ve /llms-full.txt üretir."""
    if out_dir is None:
        out_dir = DIST_DIR
    latest = editions_sorted[-1] if editions_sorted else None
    lines = [
        "# Ki Business Daily",
        "",
        "> MIT lisanslı açık kaynaklı, özelleştirilebilir haber derleme ve filtreleme motoru. Orijinal habercilik yapmaz; her haberde doğrudan kaynağa yönlendirir.",
        "",
        "## Temel Bağlantılar",
        f"- [Ön Sayfa]({SITE_BASE}/): En güncel sayı ve bölgesel manşetler",
        f"- [Hakkında]({SITE_BASE}/hakkinda): Açık kaynak (MIT) proje ve mimari şeffaflığı",
        f"- [Pro Destekçi (100 ₺/ay)]({SITE_BASE}/pro): Temel kullanım ücretsiz; gelişmiş filtreler AI ve altyapı giderlerini finanse eder",
        f"- [Arşiv]({SITE_BASE}/arsiv.html): Geçmiş tüm sayılar",
        f"- [RSS Akışı]({SITE_BASE}/feed.xml): Son 60 haber (RSS 2.0)",
        f"- [JSON API (Son Sayı)]({SITE_BASE}/api/latest.json): Yapılandırılmış JSON",
        f"- [Canlı Akış (30 dk)]({SITE_BASE}/api/live.json): Son 50 canlı haber",
        f"- [Sitemap]({SITE_BASE}/sitemap.xml): XML Site Haritası",
        "",
    ]
    full_lines = list(lines)
    if latest:
        lines.append(f"## Son Sayı: Sayı {latest['issue']} ({latest['date']} - {latest.get('vardiya', 'Sabah')})")
        full_lines.append(f"## Son Sayı: Sayı {latest['issue']} ({latest['date']} - {latest.get('vardiya', 'Sabah')})")
        for sec in latest.get("sections", []):
            lines.append(f"- {sec['label']}: {len(sec['articles'])} haber")
            full_lines.append(f"\n### {sec['label']}")
            for art in sec.get("articles", []):
                url = f"{SITE_BASE}/articles/{art['slug']}.html"
                lines.append(f"  - [{art['headline']}]({url})")
                full_lines.append(f"- **{art['headline']}** ([Kaynak: {art.get('source_name', 'Ki Daily')}]({url}))")
                if art.get("ozet"):
                    full_lines.append(f"  {art['ozet']}")
    (out_dir / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "llms-full.txt").write_text("\n".join(full_lines) + "\n", encoding="utf-8")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    force = "--force" in sys.argv
    row_path = Path(sys.argv[1]).resolve()
    if not row_path.exists():
        raise SystemExit(f"Dosya bulunamadı: {row_path}")

    row = json.loads(row_path.read_text(encoding="utf-8"))
    date_str = row["tarih"]
    vardiya = row.get("vardiya") or "Sabah"

    state = load_state()
    existing = next(
        (e for e in state["editions"] if e["date"] == date_str and e.get("vardiya", "Sabah") == vardiya),
        None,
    )
    if existing and not force:
        print(f"[atlandı] {date_str} için sayı zaten mevcut (Sayı {existing['issue']}, --force ile yeniden derle).")
        LAST_RESULT_PATH.write_text(
            json.dumps(
                {"issue": existing["issue"], "date": date_str,
                 "notion_page_url": row.get("notion_page_url"), "skipped": True},
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )
        if not (DIST_DIR / "index.html").exists():
            render_site(state)
        return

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

    render_site(state)   # ← Render başarılı olmalı; başarısız olursa RuntimeError fırlat
    save_state(state)    # ← Render başarılıysa sonra state yazma
    if edition:
        LAST_RESULT_PATH.write_text(
            json.dumps(
                {"issue": edition["issue"], "date": edition["date"],
                 "notion_page_url": edition.get("notion_page_url"), "skipped": False},
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )
        print(f"[tamam] Sayı {edition['issue']} ({edition['date']}) yayınlandı.")
        # Notify API about edition publication (Dalga B)
        notify.notify_edition_published(edition)
        # D6 — Konu bazlı uyarı e-postası (best-effort, build'i asla kesmez)
        notify.notify_topic_alert(edition)


if __name__ == "__main__":
    main()
