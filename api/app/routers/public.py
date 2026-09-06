"""
D4 (madde 20) — Anonim/herkese açık uç noktalar.
Oturum GEREKTİRMEZ, subscriber_id filtrelemez. /me/reading-stats'ın (kişiye özel,
oturum gerektiren) global karşılığı.
"""
import logging
import time
from fastapi import APIRouter

from ..db import db_session

logger = logging.getLogger(__name__)
router = APIRouter()

# Basit in-process TTL cache — Celery/Redis yok kuralına uygun, yeni bağımlılık yok.
# cache_key -> {"data": ..., "expires_at": ...}
_TRENDING_CACHE: dict = {}
_TRENDING_TTL_SECONDS = 60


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
