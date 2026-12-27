"""RSS kaynaklarını tarar, yeni item'ları dedup edip ilgililik/bölge
sınıflandırmasından geçirir ve news_archive.db::raw_items'a yazar.

Dayanıklılık: her feed ve her item kendi try/except'i içinde çalışır.
Bir feed'in çökmesi (timeout, bozuk XML, DNS hatası) diğer feed'lerin
işlenmesini ASLA durdurmaz. Sınıflandırma modeli erişilemezse item
'new' durumunda DB'de bırakılır ve bir sonraki koşuda tekrar denenir.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import feedparser
import requests

import db
from env_loader import load_env
from sources import FEEDS, ILGI_ALANLARI

# 2026-09-06 — 12 bölge göçü. Model'e kod (TR/USA/...) yerine sadece kod
# göstermek daha az doğal geliyor, o yüzden prompt'ta parantez içinde
# Türkçe açıklama da veriliyor (bkz. RELEVANCE_PROMPT / _bolge_label).
BOLGE_CODE_LABELS: dict[str, str] = {
    "TR": "Türkiye", "USA": "Amerika", "UK": "İngiltere", "EU": "Avrupa Birliği",
    "DE": "Almanya", "FR": "Fransa", "MNE": "Karadağ", "RS": "Sırbistan",
    "RU": "Rusya", "ASIA": "Asya (Çin, Tayland, Singapur, Hong Kong, Japonya vb.)",
    "UAE_MENA": "BAE / Orta Doğu", "LATAM": "Güney Amerika",
}

# Modelin eski Türkçe isimleri veya yaygın ülke/şehir adlarını döndürmesi
# ihtimaline karşı savunma derinliği — hepsi yeni koda normalize edilir.
# Hiçbiri tutmazsa bolge_hint (feed'in geldiği FEEDS anahtarı, zaten yeni
# kod) kullanılır, ASLA uydurma/boş bir değer DB'ye yazılmaz.
_BOLGE_ALIASES: dict[str, str] = {
    "türkiye": "TR", "turkiye": "TR", "turkey": "TR",
    "amerika": "USA", "abd": "USA", "usa": "USA", "united states": "USA", "america": "USA",
    "i̇ngiltere": "UK", "ingiltere": "UK", "uk": "UK",
    "united kingdom": "UK", "britain": "UK",
    "avrupa birliği": "EU", "avrupa birligi": "EU", "european union": "EU", "eu": "EU",
    "almanya": "DE", "germany": "DE", "de": "DE",
    "fransa": "FR", "france": "FR", "fr": "FR",
    "karadağ": "MNE", "karadag": "MNE", "montenegro": "MNE", "mne": "MNE", "me": "MNE",
    "sırbistan": "RS", "sirbistan": "RS", "serbia": "RS", "rs": "RS", "sr": "RS",
    "rusya": "RU", "russia": "RU", "ru": "RU",
    "çin": "ASIA", "cin": "ASIA", "china": "ASIA",
    "tayland": "ASIA", "thailand": "ASIA",
    "asya": "ASIA", "asia": "ASIA",
    "japonya": "ASIA", "japan": "ASIA", "vietnam": "ASIA", "singapur": "ASIA",
    "singapore": "ASIA", "hong kong": "ASIA", "filipinler": "ASIA", "philippines": "ASIA",
    "nepal": "ASIA",
    "bae": "UAE_MENA", "bae/mena": "UAE_MENA", "mena": "UAE_MENA", "uae": "UAE_MENA",
    "uae_mena": "UAE_MENA", "orta doğu": "UAE_MENA", "orta dogu": "UAE_MENA",
    "middle east": "UAE_MENA",
    "güney amerika": "LATAM", "guney amerika": "LATAM", "south america": "LATAM",
    "latam": "LATAM", "arjantin": "LATAM", "argentina": "LATAM", "brezilya": "LATAM",
    "brazil": "LATAM",
}


def _normalize_bolge(value, hint: str) -> str:
    """Model'in döndürdüğü bolge değerini 12 koddan birine sabitler.
    2026-09-06 taksonomi göçü — bkz. modül üstü not. Asla None/uydurma
    değer dönmez, en kötü ihtimalle `hint` (feed'in bolge_hint'i, zaten
    geçerli bir kod) döner."""
    if isinstance(value, str):
        v = value.strip()
        if v in FEEDS:  # zaten geçerli bir kod
            return v
        alias = _BOLGE_ALIASES.get(v.lower())
        if alias:
            return alias
    return hint

REQUEST_TIMEOUT = 15
# 2026-09-06 — 20sn'den 40sn'ye çıkarıldı: Ollama Cloud (gpt-oss:20b) reasoning
# yaptığı için (thinking bloğu) 20sn'de sık sık "Read timed out" veriyordu,
# diğer sağlayıcılar kota tükendiğinde bu zincirin TEK ayağı kalıyor.
CLASSIFY_TIMEOUT = 40

_KEY_LEAK_RE = re.compile(r"(key=|Bearer\s+|x-goog-api-key[:=]\s*)([A-Za-z0-9._-]{10,})", re.IGNORECASE)


def safe_err(exc: Exception) -> str:
    """Hata mesajını API key/token sızıntısına karşı temizler (URL query
    param'ları ve Authorization header değerleri dahil)."""
    return _KEY_LEAK_RE.sub(lambda m: f"{m.group(1)}[REDACTED]", str(exc))

RELEVANCE_PROMPT = """Sen Ki Business Daily (iş dünyası, ekonomi, e-ticaret hukuku, teknoloji ve jeopolitik bülteni) editörüsün.
Aşağıdaki haberin B2B/ekonomi/iş dünyası/hukuk/teknoloji/jeopolitik odaklı günlük bültende yer almaya değer olup olmadığına karar ver.

KABUL ET: Ekonomi, finans, merkez bankaları, ticaret/gümrük, e-ticaret, pazar yerleri (Amazon/Shopify/Trendyol vb.), şirket/girişim/yatırım, yapay zekâ/teknoloji, yasal/regülasyon değişiklikleri, enerji, jeopolitik.
REDDET (relevant: false): Spor/maç sonuçları, magazin/ünlüler, yerel cinayet/trafik kazası/adli olaylar, astroloji, hava durumu.

Haberde geçen olay hangi bölgeye aitse "bolge" kodunu ona göre düzelt (ör. Yemen haberi TR değil UAE_MENA'dır).
"ilgi_alani" alanını şu listeden seç (uymuyorsa null): {ilgi_alanlari}

Başlık: {title}
Özet: {summary}

Sadece şu JSON ile cevap ver:
{{"relevant": true|false, "bolge": "<TR|USA|UK|EU|DE|FR|MNE|RS|RU|ASIA|UAE_MENA|LATAM>", "ilgi_alani": "<listeden değer veya null>", "reason": "<kısa gerekçe>"}}
"""

LIGHT_RELEVANCE_PROMPT = """Ki Business Daily (ekonomi, iş dünyası, e-ticaret hukuku, teknoloji, jeopolitik) filtresi:
Kaynak: {source_name} | Varsayılan Bölge: {bolge_hint}
Başlık: {title}
Özet: {summary}

KABUL: Ekonomi, finans, e-ticaret, hukuk/regülasyon, teknoloji/AI, şirket/yatırım, enerji, jeopolitik.
RED (relevant: false): Spor/maç, magazin, yerel cinayet/kaza/adli vaka.

Bölgeyi haberin içeriğine göre doğrula (örn. Yemen -> UAE_MENA).
İlgi alanı listesi: {ilgi_alanlari}

Sadece şu JSON ile cevap ver:
{{"relevant": true|false, "bolge": "<TR|USA|UK|EU|DE|FR|MNE|RS|RU|ASIA|UAE_MENA|LATAM>", "ilgi_alani": "<listeden değer veya null>"}}
"""

BATCH_CLASSIFY_PROMPT = """Sen Ki Business Daily (ekonomi, iş dünyası, e-ticaret hukuku, teknoloji, jeopolitik) baş editörüsün.
Aşağıdaki {count} haberi değerlendir.

KABUL ET (relevant: true): Ekonomi, finans, merkez bankaları, ticaret/gümrük, e-ticaret, pazar yerleri, şirket/girişim/yatırım, teknoloji/AI, hukuk/regülasyon, enerji, jeopolitik.
REDDET (relevant: false): Spor/maç/futbol, magazin/ünlüler, yerel cinayet/adli vaka/trafik kazası, dedikodu, astroloji.

Her haber için:
- "id": listedeki tam integer id
- "relevant": true veya false
- "bolge": olayın gerçek bölgesi (<TR|USA|UK|EU|DE|FR|MNE|RS|RU|ASIA|UAE_MENA|LATAM>; örn. Yemen -> UAE_MENA, İsviçre/AB -> EU)
- "ilgi_alani": şu listeden en uygun olanı veya null: {ilgi_alanlari}

Haberler:
{items_text}

Sadece geçerli bir JSON dizisi döndür (başka metin ekleme):
[{{"id": 123, "relevant": true, "bolge": "TR", "ilgi_alani": "Ekonomi"}}]
"""


@dataclass
class ClassifyResult:
    relevant: bool
    bolge: str
    reason: str
    ilgi_alani: str | None = None


def _normalize_ilgi_alani(value) -> str | None:
    """AI'nin uydurma bir değer döndürmesine karşı whitelist kontrolü —
    Dalga 3a: listede olmayan bir şey gelirse sessizce None'a düşürülür."""
    if isinstance(value, str) and value in ILGI_ALANLARI:
        return value
    return None


def guid_for(entry, feed_url: str) -> str:
    raw = entry.get("id") or entry.get("link") or (entry.get("title", "") + feed_url)
    return hashlib.sha256(raw.encode("utf-8", "ignore")).hexdigest()


_FEED_CACHE_PATH = Path(__file__).resolve().parent / ".feed_cache.json"
_FEED_CACHE: dict[str, dict[str, str]] | None = None


def _load_feed_cache() -> dict[str, dict[str, str]]:
    global _FEED_CACHE
    if _FEED_CACHE is None:
        try:
            _FEED_CACHE = json.loads(_FEED_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            _FEED_CACHE = {}
    return _FEED_CACHE


def _save_feed_cache() -> None:
    if _FEED_CACHE is not None:
        try:
            _FEED_CACHE_PATH.write_text(json.dumps(_FEED_CACHE, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass


def fetch_feed_with_status(feed_url: str) -> tuple[list, str]:
    """Tek bir feed'i ETag/If-Modified-Since ile çeker.
    Döner: (entries, status) -> status in ('ok', 'not_modified', 'error').
    """
    cache = _load_feed_cache()
    headers = {"User-Agent": "KiDailyBot/1.0 (+https://daily.kibusiness.co)"}
    meta = cache.get(feed_url) or {}
    if meta.get("etag"):
        headers["If-None-Match"] = meta["etag"]
    if meta.get("modified"):
        headers["If-Modified-Since"] = meta["modified"]

    try:
        resp = requests.get(feed_url, timeout=REQUEST_TIMEOUT, headers=headers)
        if resp.status_code == 304:
            return [], "not_modified"
        resp.raise_for_status()
        etag = resp.headers.get("ETag")
        modified = resp.headers.get("Last-Modified")
        if etag or modified:
            cache[feed_url] = {"etag": etag or "", "modified": modified or ""}
            _save_feed_cache()
        parsed = feedparser.parse(resp.content)
        entries = parsed.entries or []
        if not entries:
            return [], "error"
        return entries, "ok"
    except Exception as exc:  # noqa: BLE001 - kasıtlı: hiçbir feed hatası pipeline'ı durdurmasın
        print(f"[ingest] feed HATASI ({feed_url}): {safe_err(exc)}", file=sys.stderr)
        return [], "error"


def fetch_feed(feed_url: str) -> list:
    """Geriye dönük uyumluluk: sadece entry listesini döndürür."""
    entries, _ = fetch_feed_with_status(feed_url)
    return entries


def _result_from_json_text(content: str, bolge_hint: str, ask_bolge: bool = False) -> ClassifyResult:
    data = content if isinstance(content, dict) else json.loads(
        content[content.find("{"): content.rfind("}") + 1]
    )
    # ask_bolge=False: bölge AI'dan gelmez, bolge_hint direkt kullanılır, normalize gerekmez.
    # ask_bolge=True: bölge AI'dan gelir, _normalize_bolge ile normalize edilir.
    bolge_value = bolge_hint if not ask_bolge else _normalize_bolge(data.get("bolge"), bolge_hint)
    reason_value = data.get("reason", "") if ask_bolge else ""
    return ClassifyResult(
        bool(data.get("relevant")), bolge_value, reason_value,
        _normalize_ilgi_alani(data.get("ilgi_alani")),
    )


def classify_with_model(title: str, summary: str, bolge_hint: str, source_name: str = "", *, ask_bolge: bool = False) -> ClassifyResult | None:
    """Tekil sınıflandırma: 100% ücretsiz open-source AI router (Groq/Cloudflare/OpenRouter)."""
    import llm_router

    if not llm_router.has_any_provider():
        return None

    if ask_bolge:
        prompt = RELEVANCE_PROMPT.format(
            bolge=bolge_hint, bolge_label=BOLGE_CODE_LABELS.get(bolge_hint, bolge_hint),
            title=title, summary=summary[:1500],
            ilgi_alanlari=", ".join(ILGI_ALANLARI),
        )
    else:
        prompt = LIGHT_RELEVANCE_PROMPT.format(
            source_name=source_name, bolge_hint=bolge_hint, title=title, summary=summary[:300],
            ilgi_alanlari=", ".join(ILGI_ALANLARI),
        )

    try:
        data = llm_router.call_json(prompt, mode="fast", expect="dict", max_tokens=220, temperature=0.0, timeout_s=CLASSIFY_TIMEOUT)
        return _result_from_json_text(json.dumps(data, ensure_ascii=False), bolge_hint, ask_bolge=True)
    except Exception as exc:  # noqa: BLE001
        print(f"[ingest] oss_llm sınıflandırma hatası: {safe_err(exc)}", file=sys.stderr)
        return None


def classify_batch_agy(rows: list, batch_size: int = 20) -> dict[int, ClassifyResult]:
    """Classify up to `batch_size` rows per call via free open-source LLM router."""
    import llm_router

    results: dict[int, ClassifyResult] = {}
    if not rows or not llm_router.has_any_provider():
        return results

    for i in range(0, len(rows), batch_size):
        chunk = rows[i : i + batch_size]
        lines = []
        hints = {}
        for r in chunk:
            rid = r["id"]
            hints[rid] = r["bolge"] or "TR"
            title = (r["title_raw"] or "").replace("\n", " ").strip()[:160]
            summary = re.sub(r"<[^>]+>", " ", r["content_raw"] or "")
            summary = re.sub(r"\s+", " ", summary).strip()[:220]
            lines.append(f"- id={rid} | bolge_hint={hints[rid]} | kaynak={r['source_name']} | baslik={title} | ozet={summary}")

        prompt = BATCH_CLASSIFY_PROMPT.format(
            count=len(chunk),
            ilgi_alanlari=", ".join(ILGI_ALANLARI),
            items_text="\n".join(lines),
        )
        try:
            parsed = llm_router.call_json(prompt, mode="fast", expect="list", max_tokens=2048, temperature=0.0, timeout_s=45)
            for item in parsed:
                if not isinstance(item, dict) or "id" not in item:
                    continue
                try:
                    rid = int(item["id"])
                except (TypeError, ValueError):
                    continue
                if rid not in hints:
                    continue
                results[rid] = ClassifyResult(
                    relevant=bool(item.get("relevant")),
                    bolge=_normalize_bolge(item.get("bolge"), hints[rid]),
                    reason="batch_oss_llm",
                    ilgi_alani=_normalize_ilgi_alani(item.get("ilgi_alani")),
                )
        except Exception as exc:  # noqa: BLE001
            print(f"[ingest] batch oss_llm hatası: {safe_err(exc)}", file=sys.stderr)

    return results


MAX_CLASSIFY_PER_RUN = 40  # 2 batch calls × 20 items = ultra-low quota


def run() -> dict:
    load_env()
    db.init_db()

    stats = {
        "feeds_ok": 0,
        "feeds_cached": 0,
        "feeds_failed": 0,
        "items_new": 0,
        "items_relevant": 0,
        "items_irrelevant": 0,
        "items_pending": 0,
    }

    conn = db.connect()
    try:
        # 1) Fetch RSS feeds and store unseen items as 'new' (zero LLM cost)
        for bolge, feed_list in FEEDS.items():
            for source_name, feed_url in feed_list:
                entries, feed_status = fetch_feed_with_status(feed_url)
                if feed_status == "not_modified":
                    stats["feeds_cached"] += 1
                    continue
                if feed_status != "ok" or not entries:
                    stats["feeds_failed"] += 1
                    continue
                stats["feeds_ok"] += 1

                for entry in entries:
                    try:
                        guid = guid_for(entry, feed_url)
                        existing = conn.execute(
                            "SELECT id FROM raw_items WHERE guid=?", (guid,)
                        ).fetchone()
                        if existing:
                            continue

                        title = (entry.get("title") or "").strip()
                        summary = (entry.get("summary") or entry.get("description") or "").strip()
                        link = entry.get("link")
                        published = entry.get("published") or entry.get("updated")
                        if not title:
                            continue

                        conn.execute(
                            """INSERT INTO raw_items
                               (guid, link, source_feed, source_name, bolge, title_raw, content_raw, published_at, fetched_at, status)
                               VALUES (?,?,?,?,?,?,?,?,?,'new')""",
                            (guid, link, feed_url, source_name, bolge, title, summary, published, int(time.time())),
                        )
                        stats["items_new"] += 1
                    except Exception as exc:  # noqa: BLE001
                        print(f"[ingest] item ekleme hatası: {safe_err(exc)}", file=sys.stderr)
                conn.commit()

        # 2) Expire stale 'new' backlog older than 7 days so old items don't clog the queue
        cutoff = int(time.time()) - 7 * 86400
        conn.execute(
            "UPDATE raw_items SET status='irrelevant', relevance_reason='stale_backlog' WHERE status='new' AND fetched_at < ?",
            (cutoff,),
        )
        conn.commit()

        # 3) Classify newest 'new' items in batches of 20 via agy (max 40 items/run)
        pending_rows = conn.execute(
            "SELECT id, source_name, bolge, title_raw, content_raw FROM raw_items WHERE status='new' ORDER BY fetched_at DESC LIMIT ?",
            (MAX_CLASSIFY_PER_RUN,),
        ).fetchall()

        if pending_rows:
            batch_results = classify_batch_agy(pending_rows, batch_size=20)
            for r in pending_rows:
                rid = r["id"]
                res = batch_results.get(rid)
                if res is None:
                    # Single-item fallback only if batch didn't return this id
                    res = classify_with_model(
                        r["title_raw"] or "", r["content_raw"] or "", r["bolge"] or "TR", r["source_name"] or ""
                    )
                if res is None:
                    stats["items_pending"] += 1
                    continue
                new_status = "relevant" if res.relevant else "irrelevant"
                conn.execute(
                    "UPDATE raw_items SET status=?, bolge=?, ilgi_alani=?, relevance_reason=? WHERE id=?",
                    (new_status, res.bolge, res.ilgi_alani, res.reason, rid),
                )
                stats["items_relevant" if res.relevant else "items_irrelevant"] += 1
            conn.commit()
    finally:
        conn.close()

    return stats


if __name__ == "__main__":
    result_stats = run()
    print(json.dumps(result_stats, ensure_ascii=False))
    db.log_run(None, "ingest", True, json.dumps(result_stats, ensure_ascii=False))
