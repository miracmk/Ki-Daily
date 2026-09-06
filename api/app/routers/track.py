"""
Okuma/tıklama takibi (Dalga B)
/t - click tracking (redirect)
/px.gif - email open tracking (pixel)
/e - engagement tracking: scroll-depth, dwell-time (Dalga E/11)
"""
import logging
import base64
from typing import Optional
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel
import urllib.parse

from typing import Literal

from ..config import get_settings
from ..db import db_session
from ..tokens import verify_token
from ..privacy import ip_hash
from ..reactions import REACTIONS

logger = logging.getLogger(__name__)
router = APIRouter()

# 1x1 transparent GIF
GIF_DATA = base64.b64decode(
    "R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
)


def get_client_ip(request: Request) -> Optional[str]:
    """Extract client IP from request"""
    # Check X-Forwarded-For first (behind proxy)
    if "x-forwarded-for" in request.headers:
        return request.headers["x-forwarded-for"].split(",")[0].strip()
    # Fall back to direct connection
    return request.client.host if request.client else None


@router.get("/t")
async def track_click(
    request: Request,
    tk: Optional[str] = None,
    issue: Optional[int] = None,
    slug: Optional[str] = None,
    topic: Optional[str] = None,
    web: Optional[int] = None
):
    """
    Click tracking endpoint (web or email).

    Always returns 302 redirect, even if token invalid (silent failure).
    Records reading_event if token valid.

    Query params:
    - tk: tracking token (from email or web)
    - issue: edition_issue
    - slug: article_slug
    - topic: topic_key (URL-encoded)
    - web: 1 if from web (else email)
    """
    settings = get_settings()

    # Validate slug format (prevent open redirects) — token durumundan bağımsız,
    # yönlendirme hedefini belirlemeden ÖNCE yapılmalı.
    if slug and not all(c.isalnum() or c in '-_' for c in slug):
        logger.warning(f"Invalid slug format: {slug}")
        slug = None

    # Prepare redirect target: geçerli bir slug varsa makalenin kendisine,
    # yoksa anasayfaya yönlendir. (Önceden burada her zaman anasayfaya
    # gidiyordu — slug hiç kullanılmıyordu, bu yüzden e-postadaki her haber
    # linki anasayfayı açıyordu.)
    if slug:
        redirect_url = f"{settings.SITE_BASE}/articles/{slug}.html"
    else:
        redirect_url = settings.SITE_BASE + "/"

    # Try to extract and verify token
    subscriber_id = None
    if tk:
        token_result = verify_token(tk, expected_purpose='track')
        if token_result:
            subscriber_id = token_result['subscriber_id']
        else:
            # Invalid/expired/replayed token - silent fail
            logger.debug(f"Invalid track token")

    # If we have subscriber_id and issue, record the event
    if subscriber_id is not None and issue is not None:
        try:
            # URL decode topic if provided
            topic_key = None
            if topic:
                try:
                    topic_key = urllib.parse.unquote(topic)
                except Exception:
                    logger.warning(f"Failed to decode topic: {topic}")

            # Get client IP and hash it
            client_ip = get_client_ip(request)
            ip_hashed = ip_hash(client_ip)

            # Determine channel (email or web)
            channel = 'web' if web == 1 else 'email'

            # Record reading event
            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO reading_events
                    (subscriber_id, edition_issue, article_slug, topic_key, event_type, channel, ip_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (subscriber_id, issue, slug, topic_key, 'email_click', channel, ip_hashed)
                )

            logger.debug(f"Recorded click for subscriber {subscriber_id}, issue {issue}, slug {slug}")

        except Exception as e:
            # Log but don't crash
            logger.exception(f"Error recording click: {e}")

    # Always return 302 (even on error)
    return RedirectResponse(url=redirect_url, status_code=302)


@router.get("/px.gif")
async def track_open(
    request: Request,
    tk: Optional[str] = None,
    issue: Optional[int] = None
):
    """
    Email open tracking pixel.

    Always returns 1x1 transparent GIF.
    Records email_open event if token valid.
    """
    settings = get_settings()

    # Try to extract and verify token
    subscriber_id = None
    if tk:
        token_result = verify_token(tk, expected_purpose='track')
        if token_result:
            subscriber_id = token_result['subscriber_id']
        else:
            logger.debug(f"Invalid pixel track token")

    # Record email_open event if we have subscriber_id
    if subscriber_id is not None and issue is not None:
        try:
            # Get client IP and hash it
            client_ip = get_client_ip(request)
            ip_hashed = ip_hash(client_ip)

            # Record reading event
            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO reading_events
                    (subscriber_id, edition_issue, event_type, channel, ip_hash)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (subscriber_id, issue, 'email_open', 'email', ip_hashed)
                )

            logger.debug(f"Recorded open for subscriber {subscriber_id}, issue {issue}")

        except Exception as e:
            logger.exception(f"Error recording open: {e}")

    # Always return GIF (even on error)
    return Response(content=GIF_DATA, media_type="image/gif")


# ============================================================================
# POST /e — Engagement Events (Dalga E/11 — Scroll/Dwell)
# ============================================================================

class EngagementEvent(BaseModel):
    metric: str  # scroll_depth, dwell_time (enum kontrol ile)
    value: int  # 0-100 (scroll) veya milisaniye (dwell)
    issue: Optional[int] = None
    slug: Optional[str] = None
    topic: Optional[str] = None  # URL-encoded topic_key


@router.post("/e")
async def record_engagement(
    request: Request,
    event: EngagementEvent
):
    """
    Engagement events: scroll depth, dwell time (web tarafı).

    Her zaman 204 döner (error'da bile).
    Geçersiz metric'ler silent olarak ignore edilir.
    """

    # Metric validasyon
    if event.metric not in ('scroll_depth', 'dwell_time'):
        return Response(status_code=204)  # Silent ignore

    # Session'dan subscriber_id al (opsiyonel)
    subscriber_id = None
    try:
        kid_sess = request.cookies.get('kid_sess', '')
        if kid_sess:
            with db_session() as conn:
                session = conn.execute(
                    "SELECT subscriber_id FROM sessions WHERE id = ? AND expires_at > datetime('now')",
                    (kid_sess,)
                ).fetchone()
                if session:
                    subscriber_id = session['subscriber_id']
    except Exception as e:
        logger.debug(f"Error extracting subscriber from session: {e}")

    # Slug validasyon (open redirect engeli)
    slug = None
    if event.slug and all(c.isalnum() or c in '-_' for c in event.slug):
        slug = event.slug

    # Topic decode (URL-encoded)
    topic_key = None
    if event.topic:
        try:
            topic_key = urllib.parse.unquote(event.topic)
        except Exception:
            logger.debug(f"Failed to decode topic: {event.topic}")

    # Client IP hash
    client_ip = get_client_ip(request)
    ip_hashed = ip_hash(client_ip)

    # User-Agent
    user_agent = request.headers.get('user-agent', '')[:200]

    # Value validasyon
    value = min(max(int(event.value), 0), 100000)  # 0-100000 aralığı

    try:
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO engagement_events
                (subscriber_id, edition_issue, article_slug, topic_key, metric, value_num,
                 channel, ip_hash, user_agent, occurred_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                """,
                (subscriber_id, event.issue, slug, topic_key, event.metric, value,
                 'web', ip_hashed, user_agent)
            )

        logger.debug(f"Recorded engagement: subscriber={subscriber_id}, metric={event.metric}, value={value}")

    except Exception as e:
        logger.exception(f"Error recording engagement event: {e}")
        # Silent fail, still return 204

    # Her zaman 204 (No Content) döner
    return Response(status_code=204)


class ReactionRequest(BaseModel):
    article_slug: str
    edition_issue: Optional[int] = None
    reaction: Literal["onemli", "ilginc", "katilmiyorum", "tesekkur"]


@router.post("/reactions")
async def post_reaction(req: ReactionRequest, request: Request):
    """
    D6 (madde 15) — Tepki butonu. Mevcut reading_events/engagement_events CHECK
    constraint'lerine dokunmadan ayrı bir tabloya yazar. Aynı ziyaretçi (ip_hash)
    aynı slug+reaction'ı tekrar gönderirse sessizce yutulur (UNIQUE + INSERT OR IGNORE).
    Oturumlu kullanıcı için subscriber_id de kaydedilir ama unique anahtara girmez.
    """
    subscriber_id = None
    try:
        kid_sess = request.cookies.get('kid_sess', '')
        if kid_sess:
            with db_session() as conn:
                session = conn.execute(
                    "SELECT subscriber_id FROM sessions WHERE id = ? AND expires_at > datetime('now')",
                    (kid_sess,)
                ).fetchone()
                if session:
                    subscriber_id = session['subscriber_id']
    except Exception:
        pass

    if not all(c.isalnum() or c in '-_' for c in req.article_slug):
        return Response(status_code=204)  # geçersiz slug, sessizce yut

    ip_hashed = ip_hash(get_client_ip(request))

    try:
        with db_session() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO article_reactions
                       (article_slug, edition_issue, reaction, subscriber_id, ip_hash)
                   VALUES (?, ?, ?, ?, ?)""",
                (req.article_slug, req.edition_issue, req.reaction, subscriber_id, ip_hashed)
            )
    except Exception as e:
        logger.exception(f"Error recording reaction: {e}")

    return {"ok": True}


@router.get("/reactions")
async def get_reactions(article_slug: str):
    """D6 — Bir makale için tepki sayıları."""
    if not all(c.isalnum() or c in '-_' for c in article_slug):
        return {"counts": {}}
    try:
        with db_session() as conn:
            rows = conn.execute(
                "SELECT reaction, COUNT(*) as cnt FROM article_reactions WHERE article_slug = ? GROUP BY reaction",
                (article_slug,)
            ).fetchall()
        return {"counts": {r["reaction"]: r["cnt"] for r in rows}}
    except Exception as e:
        logger.exception(f"Error fetching reactions: {e}")
        return {"counts": {}}
