#!/usr/bin/env python3
"""Ki Business Daily — 'Ki Daily Haberler' DB parser.

Converts rows from the new per-article Notion DB into the article dicts
that build.py consumes. Each row in the DB is one article with its own
Başlık, Özet, Detay, Görsel URL, Kaynak, Kaynak URL, Bölge, Sıra.

Also keeps parse_ozet() for backward compatibility with the old
'Sabah Bülteni Arşivi' DB (do not remove).
"""


def parse_haberler(rows: list) -> list:
    """rows: list of dicts with keys headline, ozet, detay, image_url,
    source_name, source_url, bolge, sira (build.py'nin belgelediği
    "Yeni format incoming JSON" şeması — bkz. build.py docstring).

    Geriye dönük uyumluluk: Notion'un ham property adlarıyla (baslik,
    gorusal_url, kaynak, kaynak_url) gelen satırları da kabul eder.

    Returns articles sorted by sira, each with keys:
    headline, ozet, detay, image_url, source_name, source_url, bolge, sira.
    """
    articles = []
    for row in rows:
        if not row:
            continue
        baslik = (row.get("headline") or row.get("baslik") or "").strip()
        if not baslik:
            continue
        detay = (row.get("detay") or "").strip()
        ozet = (row.get("ozet") or "").strip()
        if not ozet:
            ozet = detay
        image_url = (row.get("image_url") or row.get("gorusal_url") or "").strip() or None
        source_name = (row.get("source_name") or row.get("kaynak") or "").strip() or None
        source_url = (row.get("source_url") or row.get("kaynak_url") or "").strip() or None
        bolge = (row.get("bolge") or "").strip() or None
        ilgi_alani = (row.get("ilgi_alani") or "").strip() or None
        extra_sources = row.get("extra_sources")
        sira = row.get("sira")
        try:
            sira = int(sira) if sira is not None else 999
        except (TypeError, ValueError):
            sira = 999
        articles.append({
            "headline": baslik,
            "ozet": ozet,
            "detay": detay,
            "image_url": image_url,
            "source_name": source_name,
            "source_url": source_url,
            "bolge": bolge,
            "ilgi_alani": ilgi_alani,
            "sira": sira,
            # SEO/GEO: JSON-LD NewsArticle için datePublished/dateModified.
            "published_at": row.get("published_at"),
            "updated_at": row.get("updated_at"),
            # Dalga 3 — Son Dakika önem skoru için çapraz kaynak sinyali.
            "extra_sources": extra_sources,
        })
    articles.sort(key=lambda a: a["sira"])
    return articles


# ---------------------------------------------------------------------------
# Legacy parser — kept for backward compat with old 'Sabah Bülteni Arşivi' DB.
# ---------------------------------------------------------------------------

import re

SECTION_PATTERNS = [
    ("turkiye", re.compile(r"^🇹🇷\s*(.+)$")),
    ("hukuk", re.compile(r"^⚖️\s*(.+)$")),
    ("ekosistem", re.compile(r"^🚀\s*(.+)$")),
]

SECTION_LABELS = {
    "turkiye": "Türkiye Gündemi",
    "hukuk": "E-Ticaret Hukuku & Regülasyon",
    "ekosistem": "Ki Business & Ekosistem",
}

STOP_PATTERNS = re.compile(
    r"^(📌|📅|✅|💡|☕|🌙|—|\*\*Not:|Not:|Takvim notu)"
)

URL_RE = re.compile(r"https?://\S+")
TRAILING_PAREN_RE = re.compile(r"\(([^()]{2,40})\)\s*$")


def _flush_bullet(section_key, lines):
    if not lines:
        return None
    urls = []
    clean_lines = []
    for ln in lines:
        found = URL_RE.findall(ln)
        if found:
            urls.extend(found)
            ln = URL_RE.sub("", ln).strip()
        if ln:
            clean_lines.append(ln)
    if not clean_lines:
        return None
    full_text = " ".join(clean_lines).strip()
    source_name = None
    m = TRAILING_PAREN_RE.search(full_text)
    if m:
        candidate = m.group(1).strip()
        if len(candidate.split()) <= 4:
            source_name = candidate
            full_text = full_text[: m.start()].strip()
    headline = full_text
    sentence_end = re.search(r"[.!?]\s", full_text)
    if sentence_end and sentence_end.end() < len(full_text) - 5:
        headline = full_text[: sentence_end.end()].strip()
    return {
        "section": section_key,
        "headline": headline,
        "body": full_text,
        "source_name": source_name,
        "source_url": urls[0] if urls else None,
    }


def parse_brief(raw_text: str):
    """raw_text -> {section_key: {"label": str, "articles": [...]}} (sıralı)"""
    if "## Response" in raw_text:
        raw_text = raw_text.split("## Response", 1)[1]

    sections = {}
    order = []
    current_key = None
    bullet_lines = []

    def flush():
        nonlocal bullet_lines
        if current_key is not None:
            art = _flush_bullet(current_key, bullet_lines)
            if art:
                sections[current_key]["articles"].append(art)
        bullet_lines = []

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        matched_section = None
        for key, pattern in SECTION_PATTERNS:
            if pattern.match(line):
                matched_section = key
                break

        if matched_section:
            flush()
            current_key = matched_section
            if current_key not in sections:
                sections[current_key] = {
                    "label": SECTION_LABELS[current_key],
                    "articles": [],
                }
                order.append(current_key)
            continue

        if STOP_PATTERNS.match(line):
            flush()
            current_key = None
            continue

        if current_key is None:
            continue

        if line.startswith("•"):
            flush()
            bullet_lines = [line.lstrip("•").strip()]
        else:
            bullet_lines.append(line)

    flush()
    return {key: sections[key] for key in order}


# Ki Business'ın kendi iç operasyon metriklerini yakalayan desen.
PRIVATE_METRIC_RE = re.compile(
    r"ki business.{0,40}?\d|"
    r"\d[.,\d]*\s*(görev|gecikmiş|sahipsiz|tamamlanmış|yerinde|panosunda)",
    re.IGNORECASE,
)
KI_BUSINESS_MENTION_RE = re.compile(r"ki business", re.IGNORECASE)

GENERIC_KI_BUSINESS_CLIPPING = "Ki Business'ta bugün aktif proje çalışmaları sürdürüldü."

PRIVATE_PAREN_RE = re.compile(r"\([^()]*\d[^()]*\)")
PRIVATE_DASH_RE = re.compile(r"\s*[—–-]\s*[^.!?]*\d[^.!?]*")
META_NOTE_RE = re.compile(r"^\(?not\s*:", re.IGNORECASE)


def _strip_private_asides(text):
    redacted = False

    def _sub_if_private(m):
        nonlocal redacted
        if PRIVATE_METRIC_RE.search(m.group(0)):
            redacted = True
            return ""
        return m.group(0)

    text = PRIVATE_PAREN_RE.sub(_sub_if_private, text)
    text = PRIVATE_DASH_RE.sub(_sub_if_private, text)
    text = re.sub(r"\s+([.,!?])", r"\1", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text, redacted


def parse_ozet(ozet_text: str):
    """Notion 'Özet' paragrafı -> gazete kupürü listesi (privacy-filtreli).

    Dönüş: [{"headline","body","source_name":None,"source_url":None}, ...]
    """
    if not ozet_text or not ozet_text.strip():
        return []

    ozet_text, paren_redacted = _strip_private_asides(ozet_text)

    raw_clauses = []
    for chunk in ozet_text.split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        if len(chunk) > 140:
            raw_clauses.extend(
                p.strip() for p in re.split(r"(?<=[.!?])\s+", chunk) if p.strip()
            )
        else:
            raw_clauses.append(chunk)

    clippings = []
    ki_business_redacted = paren_redacted

    for clause in raw_clauses:
        clause = clause.strip().rstrip(",").strip()
        if not clause:
            continue
        if META_NOTE_RE.match(clause):
            continue
        if PRIVATE_METRIC_RE.search(clause):
            if KI_BUSINESS_MENTION_RE.search(clause):
                ki_business_redacted = True
            continue
        if not clause.endswith((".", "!", "?")):
            clause += "."
        clause = clause[0].upper() + clause[1:]
        clippings.append({
            "headline": clause,
            "body": clause,
            "source_name": None,
            "source_url": None,
        })

    if ki_business_redacted:
        clippings.append({
            "headline": GENERIC_KI_BUSINESS_CLIPPING,
            "body": GENERIC_KI_BUSINESS_CLIPPING,
            "source_name": None,
            "source_url": None,
        })

    return clippings
