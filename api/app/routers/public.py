"""
D4 (madde 20) — Anonim/herkese açık uç noktalar.
Oturum GEREKTİRMEZ, subscriber_id filtrelemez. /me/reading-stats'ın (kişiye özel,
oturum gerektiren) global karşılığı.
"""
import logging
import time
import requests
from fastapi import APIRouter

from ..db import db_session

logger = logging.getLogger(__name__)
router = APIRouter()

# Basit in-process TTL cache — Celery/Redis yok kuralına uygun, yeni bağımlılık yok.
# cache_key -> {"data": ..., "expires_at": ...}
_TRENDING_CACHE: dict = {}
_TRENDING_TTL_SECONDS = 60

# Dalga 2 — Canlı döviz barı.
# frankfurter.dev: anahtarsız, ücretsiz, rate-limit'siz, ECB referans kurları.
# NOT: RUB ve AED, ECB referans listesinde YOK (frankfurter bunları desteklemiyor,
# doğrulandı: /v1/currencies) — bu yüzden sadece ECB'nin kapsadığı para birimleri
# kullanılıyor. Upstream base=USD ile çekilip TRY bazlı çapraz kur burada hesaplanıyor
# (frankfurter'ın kendisi TRY bazlı sorguda "1 TRY = X USD" — yani TERSİNİ döndürüyor,
# "1 USD = X TRY" değil; bu ilk denemede bulunup düzeltildi).
_FX_CACHE: dict = {}
_FX_TTL_SECONDS = 1800  # 30 dk — günde ~48 upstream isteği
_FX_UPSTREAM_BASE = "USD"
_FX_SYMBOLS = ["TRY", "EUR", "GBP", "CNY"]
_FX_BASE = "TRY"  # dışa verilen (frontend'in gördüğü) taban — her zaman "1 X = ? TRY"


@router.get("/public/fx")
async def get_fx():
    """
    Döviz barı için TRY bazlı kurlar. 30 dk in-process cache; upstream
    (frankfurter.dev) düşerse DB'deki son başarılı snapshot servis edilir —
    bar hiçbir zaman tamamen boş kalmaz.
    """
    now = time.time()
    cached = _FX_CACHE.get("rates")
    if cached and cached["expires_at"] > now:
        return cached["data"]

    try:
        resp = requests.get(
            "https://api.frankfurter.dev/v1/latest",
            params={"base": _FX_UPSTREAM_BASE, "symbols": ",".join(_FX_SYMBOLS)},
            timeout=5,
        )
        resp.raise_for_status()
        payload = resp.json()
        upstream_rates = payload.get("rates") or {}
        try_per_usd = upstream_rates.get("TRY")
        if not try_per_usd:
            raise ValueError("TRY kuru yanıtta yok")

        # "1 CODE = ? TRY" hesapla: USD için doğrudan, diğerleri için çapraz kur.
        rates = {"USD": try_per_usd}
        for code in _FX_SYMBOLS:
            if code in ("TRY", "USD"):
                continue
            if upstream_rates.get(code):
                rates[code] = try_per_usd / upstream_rates[code]

        fetched_at = payload.get("date") or time.strftime("%Y-%m-%d")
        with db_session() as conn:
            for quote, rate in rates.items():
                conn.execute(
                    """
                    INSERT INTO fx_rates (base, quote, rate, fetched_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(base, quote) DO UPDATE SET rate=excluded.rate, fetched_at=excluded.fetched_at
                    """,
                    (_FX_BASE, quote, rate, fetched_at),
                )

        data = {"base": _FX_BASE, "rates": rates, "fetched_at": fetched_at, "stale": False}
    except Exception as e:
        logger.warning(f"fx: upstream başarısız ({e}), DB snapshot'a düşülüyor")
        try:
            with db_session() as conn:
                rows = conn.execute(
                    "SELECT quote, rate, fetched_at FROM fx_rates WHERE base = ?",
                    (_FX_BASE,),
                ).fetchall()
            if rows:
                data = {
                    "base": _FX_BASE,
                    "rates": {r["quote"]: r["rate"] for r in rows},
                    "fetched_at": rows[0]["fetched_at"],
                    "stale": True,
                }
            else:
                data = {"base": _FX_BASE, "rates": {}, "fetched_at": None, "stale": True}
        except Exception as e2:
            logger.exception(f"fx: DB snapshot da okunamadı: {e2}")
            data = {"base": _FX_BASE, "rates": {}, "fetched_at": None, "stale": True}

    # Başarısız/boş sonucu kısa (60sn) cache'le ki upstream sürekli çökükken
    # her istek tekrar denemesin; başarılıyı tam TTL ile.
    ttl = _FX_TTL_SECONDS if data.get("rates") and not data.get("stale") else 60
    _FX_CACHE["rates"] = {"data": data, "expires_at": now + ttl}
    return data


@router.get("/public/trending")
async def get_trending(limit: int = 5, hours: int = 24):
    """
    D4 (madde 20) — 'Bugün En Çok Okunanlar': son N saatteki en çok tıklanan/görüntülenen
    makaleler (email_click=3, web_view=2 ağırlıklı — /me/reading-stats ile aynı mantık,
    ama global ve anonim). 60 saniyelik in-process cache ile korunur.
    """
    limit = max(1, min(limit, 20))
    hours = max(1, min(hours, 168))

    now = time.time()
    cache_key = f"{limit}:{hours}"
    cached = _TRENDING_CACHE.get(cache_key)
    if cached and cached["expires_at"] > now:
        return cached["data"]

    try:
        with db_session() as conn:
            rows = conn.execute(
                f"""
                SELECT article_slug,
                       MAX(edition_issue) as edition_issue,
                       SUM(CASE WHEN event_type = 'email_click' THEN 3
                                WHEN event_type = 'web_view' THEN 2
                                ELSE 0 END) as score,
                       COUNT(*) as event_count
                  FROM reading_events
                 WHERE article_slug IS NOT NULL
                   AND occurred_at >= datetime('now', '-{hours} hours')
                 GROUP BY article_slug
                HAVING score > 0
                 ORDER BY score DESC
                 LIMIT ?
                """,
                (limit,)
            ).fetchall()

        data = {
            "items": [
                {
                    "article_slug": r["article_slug"],
                    "edition_issue": r["edition_issue"],
                    "url": f"https://daily.kibusiness.co/articles/{r['article_slug']}.html",
                    "score": r["score"],
                    "event_count": r["event_count"],
                }
                for r in rows
            ]
        }
    except Exception as e:
        logger.exception(f"Error computing trending: {e}")
        data = {"items": []}

    _TRENDING_CACHE[cache_key] = {"data": data, "expires_at": now + _TRENDING_TTL_SECONDS}
    return data
