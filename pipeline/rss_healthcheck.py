#!/usr/bin/env python3
"""Weekly & on-demand RSS feed healthcheck for Ki Business Daily."""
from __future__ import annotations

import concurrent.futures
import json
import sys
from pathlib import Path

import feedparser
import requests
import sources

REPORT_PATH = Path(__file__).resolve().parent / "logs" / "rss_health.json"
USER_AGENT = "KiDailyBot/1.0 (+https://daily.kibusiness.co)"


def _iter_all_feeds() -> list[tuple[str, str, str, str]]:
    items: list[tuple[str, str, str, str]] = []
    for region, flist in getattr(sources, "FEEDS", {}).items():
        for name, url in flist:
            items.append(("REGION", region, name, url))
    for topic, flist in getattr(sources, "TOPIC_FEEDS", {}).items():
        for name, url in flist:
            items.append(("TOPIC", topic, name, url))
    return items


def _check_one(item: tuple[str, str, str, str], timeout: int) -> tuple[bool, dict]:
    kind, group, name, url = item
    try:
        r = requests.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )
        if r.status_code >= 400:
            return False, {"kind": kind, "group": group, "name": name, "url": url, "status": r.status_code}
        parsed = feedparser.parse(r.content)
        entries = len(parsed.entries or [])
        if entries == 0:
            return False, {"kind": kind, "group": group, "name": name, "url": url, "error": "empty_0_entries"}
        return True, {"kind": kind, "group": group, "name": name, "url": url, "entries": entries}
    except Exception as exc:  # noqa: BLE001
        return False, {"kind": kind, "group": group, "name": name, "url": url, "error": str(exc)[:140]}


def check_all_feeds(timeout: int = 12, max_workers: int = 20) -> dict:
    items = _iter_all_feeds()
    healthy = 0
    broken: list[dict] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        for ok, info in pool.map(lambda it: _check_one(it, timeout), items):
            if ok:
                healthy += 1
            else:
                broken.append(info)

    report = {
        "total": len(items),
        "healthy": healthy,
        "broken_count": len(broken),
        "broken": broken,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    res = check_all_feeds()
    print(
        json.dumps(
            {"total": res["total"], "healthy": res["healthy"], "broken_count": res["broken_count"]},
            ensure_ascii=False,
        )
    )
    sys.exit(0)
