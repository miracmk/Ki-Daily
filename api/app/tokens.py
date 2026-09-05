import json
import hmac
import hashlib
import base64
import os
import time
import logging
from typing import Optional, Dict
from .config import get_settings
from .db import db_session

logger = logging.getLogger(__name__)


def base64url_encode(data: bytes) -> str:
    """Encode bytes to base64url (no padding)"""
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def base64url_decode(data: str) -> bytes:
    """Decode base64url to bytes (handles missing padding)"""
    # Add padding if needed
    padding = 4 - (len(data) % 4)
    if padding != 4:
        data += '=' * padding
    return base64.urlsafe_b64decode(data)


def generate_nonce() -> str:
    """Generate 8-character hex nonce"""
    return os.urandom(4).hex()


def create_token(purpose: str, subscriber_id: int, ttl_seconds: Optional[int] = None, nonce: Optional[str] = None, extra: Optional[Dict] = None) -> str:
    """
    Create HMAC-signed token.

    Format: <base64url(payload_json)>.<base64url(hmac)>

    Payload:
    {
      "p": "confirm|login|unsubscribe|review|track|referral",
      "s": <subscriber_id>,
      "e": <unix_exp>,
      "n": "<8 hex nonce>",
      ...extra (optional, for Dalga G referral)
    }

    Args:
      purpose: Token purpose
      subscriber_id: Subscriber ID
      ttl_seconds: Optional TTL in seconds (None = no expiration)
      nonce: Optional nonce override (for Dalga G — usually auto-generated)
      extra: Optional dict to merge into payload (for Dalga G)
    """
    settings = get_settings()

    if not settings.HMAC_KEY:
        raise ValueError("KIDAILY_HMAC_KEY not set")

    nonce = nonce or generate_nonce()
    exp_time = int(time.time()) + (ttl_seconds or 0) if ttl_seconds else None

    payload = {
        "p": purpose,  # purpose: confirm, login, unsubscribe, review, track, referral
        "s": subscriber_id,
        "e": exp_time,
        "n": nonce
    }

    # Merge extra fields if provided (Dalga G: {"pl": platform})
    if extra:
        payload.update(extra)

    payload_json = json.dumps(payload, separators=(',', ':'))
    payload_bytes = payload_json.encode('utf-8')

    # Create HMAC-SHA256
    hmac_obj = hmac.new(
        settings.HMAC_KEY.encode('utf-8'),
        payload_bytes,
        hashlib.sha256
    )
    hmac_bytes = hmac_obj.digest()

    # Encode both parts
    payload_encoded = base64url_encode(payload_bytes)
    hmac_encoded = base64url_encode(hmac_bytes)

    token = f"{payload_encoded}.{hmac_encoded}"

    # Note: Nonce is NOT recorded here. It's only recorded on first verification
    # to prevent "already used" on initial use.

    return token


def verify_token(token: str, expected_purpose: str) -> Optional[Dict]:
    """
    Verify and decode token.

    Returns: {"subscriber_id": int, "purpose": str} or None if invalid/expired/replayed
    """
    settings = get_settings()

    if not settings.HMAC_KEY:
        raise ValueError("KIDAILY_HMAC_KEY not set")

    try:
        parts = token.split('.')
        if len(parts) != 2:
            return None

        payload_encoded, hmac_encoded = parts

        # Decode
        payload_bytes = base64url_decode(payload_encoded)
        hmac_bytes = base64url_decode(hmac_encoded)

        # Verify HMAC
        hmac_obj = hmac.new(
            settings.HMAC_KEY.encode('utf-8'),
            payload_bytes,
            hashlib.sha256
        )

        if not hmac.compare_digest(hmac_obj.digest(), hmac_bytes):
            return None

        # Parse payload
        payload = json.loads(payload_bytes.decode('utf-8'))

        # Check purpose
        if payload.get('p') != expected_purpose:
            return None

        # Check expiration
        if payload.get('e') is not None and payload['e'] < int(time.time()):
            return None

        subscriber_id = payload.get('s')
        nonce = payload.get('n')

        # Check replay (for single-use tokens)
        if expected_purpose in ['confirm', 'login', 'review']:
            with db_session() as conn:
                result = conn.execute(
                    "SELECT id FROM used_tokens WHERE token_nonce = ? AND purpose = ?",
                    (nonce, expected_purpose)
                ).fetchone()

                if result:
                    # Already used
                    return None

                # Mark as used
                conn.execute(
                    "INSERT INTO used_tokens (token_nonce, purpose, subscriber_id) VALUES (?, ?, ?)",
                    (nonce, expected_purpose, subscriber_id)
                )

        result = {
            "subscriber_id": subscriber_id,
            "purpose": expected_purpose,
            "nonce": nonce
        }

        # Include extra fields from payload (e.g., "pl" platform for Dalga G referral)
        # KRİTİK DÜZELTME: "extra" burada bir fonksiyon parametresi DEĞİL — payload'daki
        # p/s/e/n dışındaki ek alanları (create_token'ın extra=... ile eklediklerini)
        # işaret ediyor. Önceki kod tanımsız bir "extra" adına referans veriyordu,
        # bu her çağrıda NameError'a düşüp except'te yutuluyordu — verify_token HER
        # zaman None dönüyordu (confirm/login/unsubscribe/review/track DAHİL).
        extra_fields = {k: v for k, v in payload.items() if k not in ('p', 's', 'e', 'n')}
        if extra_fields:
            result.update(extra_fields)

        return result

    except Exception as e:
        # Fable denetiminde bulundu: bu except daha önce hatayı tamamen yutuyordu —
        # bugünkü "extra" NameError'ı ayları bulan bir süre bu yüzden fark edilmedi.
        # Artık loglanıyor, ama davranış aynı kalıyor (token geçersiz sayılır).
        logger.warning(f"verify_token failed (purpose={expected_purpose}): {e}")
        return None
