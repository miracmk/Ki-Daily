#!/usr/bin/env python3
"""Ki Business Daily — Quality Gate, Source Diversity, Image HEAD Check & TR Relative Timestamps."""
from __future__ import annotations

import time
import urllib.request
from typing import Any


def validate_article(headline: str, ozet: str, detay: str) -> tuple[bool, str]:
    """Check editorial quality thresholds before persisting an article."""
    h = (headline or "").strip()
    o = (ozet or "").strip()
    d = (detay or "").strip()

    if len(h) < 18 or len(h) > 125:
        return False, f"headline_length_out_of_bounds:{len(h)}"
    if h.isupper():
        return False, "headline_all_caps"
    if len(d) < 120:
        return False, f"detay_too_short:{len(d)}"
    if len(o) < 30:
        return False, f"ozet_too_short:{len(o)}"
    if "..." in h and len(h) < 25:
        return False, "headline_truncated"
    return True, "ok"


def apply_source_diversity_cap(items: list[dict[str, Any]], max_per_source: int = 3) -> list[dict[str, Any]]:
    """Ensure no single RSS source dominates a single batch (max N per source)."""
    counts: dict[str, int] = {}
    selected: list[dict[str, Any]] = []
    for item in items:
        src = (item.get("source_name") or "unknown").strip().lower()
        c = counts.get(src, 0)
        if c < max_per_source:
            counts[src] = c + 1
            selected.append(item)
    return selected


def check_image_url(url: str | None, timeout: float = 3.0) -> str | None:
    """Return url if it looks valid and responds <400 on HEAD, else None."""
    if not url or not isinstance(url, str):
        return None
    u = url.strip()
    if not u.startswith(("http://", "https://")):
        return None
    try:
        req = urllib.request.Request(
            u,
            method="HEAD",
            headers={"User-Agent": "KiDailyBot/1.0 (+https://daily.kibusiness.co)"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 400:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if not ctype or "image" in ctype:
                    return u
        return None
    except Exception:
        return None


def format_relative_tr(ts: int | float | None, now: float | None = None) -> str:
    """Format a UNIX timestamp as natural Turkish relative time ('Az önce', '12 dk önce', '3 sa önce')."""
    if not ts:
        return "Az önce"
    ref = time.time() if now is None else now
    diff = max(0, int(ref - float(ts)))
    if diff < 60:
        return "Az önce"
    if diff < 3600:
        return f"{diff // 60} dk önce"
    if diff < 86400:
        return f"{diff // 3600} sa önce"
    return f"{diff // 86400} gün önce"
