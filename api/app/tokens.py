import json
import hmac
import hashlib
import base64
import os
import time
from typing import Optional, Dict
from .config import get_settings
from .db import db_session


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


def create_token(purpose: str, subscriber_id: int, ttl_seconds: Optional[int] = None) -> str:
    """
    Create HMAC-signed token.

    Format: <base64url(payload_json)>.<base64url(hmac)>

    Payload:
    {
      "p": "confirm|login|unsubscribe|review|track",
      "s": <subscriber_id>,
      "e": <unix_exp>,
      "n": "<8 hex nonce>"
    }
    """
    settings = get_settings()

    if not settings.HMAC_KEY:
        raise ValueError("KIDAILY_HMAC_KEY not set")

    nonce = generate_nonce()
    exp_time = int(time.time()) + (ttl_seconds or 0) if ttl_seconds else None

    payload = {
        "p": purpose,  # purpose: confirm, login, unsubscribe, review, track
        "s": subscriber_id,
        "e": exp_time,
        "n": nonce
    }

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

        return {
            "subscriber_id": subscriber_id,
            "purpose": expected_purpose,
            "nonce": nonce
        }

    except Exception as e:
        return None
