"""
Referral/Paylaşım Sistemi (Dalga G)
- POST /referral/create — imzalı paylaşım linki üretme
- GET /r/{token} — tıklama kaydı ve yönlendirme
- GET /referral/stats — agregatif istatistikler
"""

import logging
from fastapi import APIRouter, HTTPException, Request, Cookie
from fastapi.responses import RedirectResponse
from typing import Optional
from pydantic import BaseModel

from ..config import get_settings
from ..db import db_session
from ..privacy import ip_hash
from ..tokens import create_token, verify_token, generate_nonce

logger = logging.getLogger(__name__)

router = APIRouter(prefix="", tags=["referral"])

VALID_PLATFORMS = {'x', 'instagram', 'facebook', 'linkedin', 'bluesky', 'embed', 'rss', 'api'}


class ReferralCreateRequest(BaseModel):
    platform: str


def get_subscriber_from_session(kid_sess: Optional[str]) -> Optional[int]:
    """Helper: session'dan subscriber_id'yi al, yoksa None."""
    if not kid_sess:
        return None
    try:
        with db_session() as conn:
            session = conn.execute(
                "SELECT subscriber_id FROM sessions WHERE id = ? AND expires_at > datetime('now')",
                (kid_sess,)
            ).fetchone()
            if session:
                return session['subscriber_id']
    except Exception as e:
        logger.warning(f"Error checking session: {e}")
    return None


@router.post("/referral/create")
async def create_referral_link(
    req: ReferralCreateRequest,
    kid_sess: Optional[str] = Cookie(None)
):
    """
    Create a referral sharing link for a platform.
    Authenticated (kid_sess required — returns 401 if not).
    """
    subscriber_id = get_subscriber_from_session(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    platform = req.platform
    if platform not in VALID_PLATFORMS:
        raise HTTPException(status_code=400, detail=f"Geçersiz platform: {platform}")

    settings = get_settings()

    with db_session() as conn:
        # Check if link already exists for this subscriber+platform
        existing = conn.execute(
            "SELECT token_nonce FROM referral_links WHERE referrer_subscriber_id = ? AND platform = ?",
            (subscriber_id, platform)
        ).fetchone()

        if existing:
            nonce = existing[0]
        else:
            # Generate nonce separately and create token
            nonce = generate_nonce()

            # Create token with nonce and platform info
            token = create_token(
                "referral",
                subscriber_id,
                ttl_seconds=None,  # No expiration
                nonce=nonce,
                extra={"pl": platform}
            )

            # Insert link into DB
            conn.execute(
                "INSERT INTO referral_links (referrer_subscriber_id, platform, token_nonce) VALUES (?, ?, ?)",
                (subscriber_id, platform, nonce)
            )
            conn.commit()

    # Generate share URL with new token
    share_token = create_token('referral', subscriber_id, ttl_seconds=None, nonce=nonce, extra={'pl': platform})
    share_url = f"{settings.SITE_BASE}/r/{share_token}"

    return {
        "share_url": share_url,
        "platform": platform
    }


@router.get("/r/{token}")
async def referral_redirect(token: str, request: Request):
    """
    Referral click tracking and redirect.
    Always returns 302 redirect, never 4xx/5xx.
    Broken tokens don't record clicks.
    """
    settings = get_settings()

    # Verify token
    verified = verify_token(token, "referral")

    nonce = None
    if verified:
        nonce = verified.get("nonce")
        subscriber_id = verified.get("subscriber_id")

        # Get referral link to confirm it exists
        with db_session() as conn:
            link = conn.execute(
                "SELECT id FROM referral_links WHERE token_nonce = ? AND referrer_subscriber_id = ?",
                (nonce, subscriber_id)
            ).fetchone()

            if link:
                link_id = link[0]
                # Record click
                ip_hash_val = ip_hash(request.client.host if request.client else "")
                user_agent = request.headers.get("user-agent", "")[:255] if request.headers.get("user-agent") else ""
                referer_header = request.headers.get("referer", "")[:255] if request.headers.get("referer") else ""

                try:
                    conn.execute(
                        "INSERT INTO referral_clicks (referral_link_id, ip_hash, user_agent, referer_header) VALUES (?, ?, ?, ?)",
                        (link_id, ip_hash_val, user_agent or None, referer_header or None)
                    )
                    conn.commit()
                except Exception as e:
                    logger.warning(f"Failed to record referral click: {e}")

    # Always redirect to home with ref parameter if valid
    redirect_url = f"{settings.SITE_BASE}/"
    if nonce:
        redirect_url += f"?ref={nonce}"

    return RedirectResponse(url=redirect_url, status_code=302)


@router.get("/referral/stats")
async def get_referral_stats(kid_sess: Optional[str] = Cookie(None)):
    """
    Get referral statistics for current user.
    Returns aggregated stats (no ham IP/UA/nonce).
    """
    subscriber_id = get_subscriber_from_session(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    with db_session() as conn:
        stats = conn.execute("""
            SELECT rl.id,
                   rl.platform,
                   rl.label,
                   rl.created_at,
                   COUNT(rc.id) AS click_count,
                   COUNT(rc.converted_subscriber_id) AS conversion_count
              FROM referral_links rl
              LEFT JOIN referral_clicks rc ON rc.referral_link_id = rl.id
             WHERE rl.referrer_subscriber_id = ?
             GROUP BY rl.id
             ORDER BY rl.created_at DESC
        """, (subscriber_id,)).fetchall()

    return {
        "referral_links": [
            {
                "id": row[0],
                "platform": row[1],
                "label": row[2],
                "created_at": row[3],
                "click_count": row[4],
                "conversion_count": row[5]
            }
            for row in stats
        ]
    }
