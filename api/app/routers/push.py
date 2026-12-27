"""PWA Web Push notifications router (region & topic customizable)."""
import json
import logging
import os
from typing import List, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from pywebpush import webpush, WebPushException

from ..config import get_settings
from ..db import db_session

logger = logging.getLogger(__name__)
router = APIRouter()


class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscribeRequest(BaseModel):
    endpoint: str
    keys: PushKeys
    bolgeler: List[str] = []
    konular: List[str] = []


class PushUnsubscribeRequest(BaseModel):
    endpoint: str


class PushBroadcastRequest(BaseModel):
    title: str
    body: str
    url: str = "https://daily.kibusiness.co/"
    bolge: Optional[str] = None
    ilgi_alani: Optional[str] = None


@router.get("/push/vapid-public-key")
async def get_vapid_public_key():
    key = os.getenv("VAPID_PUBLIC_KEY", "")
    if not key:
        raise HTTPException(status_code=503, detail="VAPID yapılandırılmamış")
    return {"public_key": key}


@router.post("/push/subscribe")
async def subscribe_push(req: PushSubscribeRequest):
    bolgeler_json = json.dumps(sorted({b.strip().upper() for b in req.bolgeler if b.strip()}), ensure_ascii=False)
    konular_json = json.dumps(sorted({k.strip() for k in req.konular if k.strip()}), ensure_ascii=False)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO push_subscriptions (endpoint, p256dh, auth, bolgeler, konular, active, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, datetime('now'))
            ON CONFLICT(endpoint) DO UPDATE SET
              p256dh=excluded.p256dh,
              auth=excluded.auth,
              bolgeler=excluded.bolgeler,
              konular=excluded.konular,
              active=1,
              updated_at=datetime('now')
            """,
            (req.endpoint, req.keys.p256dh, req.keys.auth, bolgeler_json, konular_json),
        )
    return {"ok": True}


@router.post("/push/unsubscribe")
async def unsubscribe_push(req: PushUnsubscribeRequest):
    with db_session() as conn:
        conn.execute(
            "UPDATE push_subscriptions SET active=0, updated_at=datetime('now') WHERE endpoint=?",
            (req.endpoint,),
        )
    return {"ok": True}


def _matches_filter(sub_list_json: str, target: Optional[str], upper: bool = False) -> bool:
    if not target:
        return True
    try:
        items = json.loads(sub_list_json or "[]")
    except Exception:
        items = []
    if not items:
        return True  # Empty list = user wants all regions/topics
    val = target.strip().upper() if upper else target.strip()
    return val in items


@router.post("/push/broadcast")
async def broadcast_push(req: PushBroadcastRequest, x_api_key: Optional[str] = Header(default=None)):
    settings = get_settings()
    expected = getattr(settings, "API_KEY", None) or os.getenv("API_KEY", "")
    if not expected or x_api_key != expected:
        raise HTTPException(status_code=401, detail="Unauthorized")

    priv_key = os.getenv("VAPID_PRIVATE_KEY", "")
    claim = os.getenv("VAPID_CLAIM_EMAIL", "mailto:daily@kibusiness.co")
    if not priv_key:
        raise HTTPException(status_code=503, detail="VAPID_PRIVATE_KEY eksik")

    payload = json.dumps({
        "title": req.title[:120],
        "body": req.body[:220],
        "url": req.url,
        "bolge": req.bolge,
        "ilgi_alani": req.ilgi_alani,
    }, ensure_ascii=False)

    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, endpoint, p256dh, auth, bolgeler, konular FROM push_subscriptions WHERE active=1"
        ).fetchall()

    sent = 0
    failed = 0
    deactivated = []
    for r in rows:
        if not _matches_filter(r["bolgeler"], req.bolge, upper=True):
            continue
        if not _matches_filter(r["konular"], req.ilgi_alani, upper=False):
            continue
        try:
            webpush(
                subscription_info={
                    "endpoint": r["endpoint"],
                    "keys": {"p256dh": r["p256dh"], "auth": r["auth"]},
                },
                data=payload,
                vapid_private_key=priv_key,
                vapid_claims={"sub": claim},
            )
            sent += 1
        except WebPushException as exc:
            failed += 1
            if exc.response is not None and exc.response.status_code in (404, 410):
                deactivated.append(r["id"])
            logger.warning(f"push error id={r['id']}: {exc}")
        except Exception as exc:
            failed += 1
            logger.warning(f"push unexpected error id={r['id']}: {exc}")

    if deactivated:
        with db_session() as conn:
            conn.execute(
                f"UPDATE push_subscriptions SET active=0 WHERE id IN ({','.join('?' * len(deactivated))})",
                deactivated,
            )

    return {"ok": True, "sent": sent, "failed": failed, "deactivated": len(deactivated)}
