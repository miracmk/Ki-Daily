"""'written' makaleleri Ki_Daily'nin beklediği JSON'a çevirir, build.py'yi
tetikler, ardından best-effort olarak Notion'a ve WhatsApp/Calendar'a
yansıtır.

Kritik yol: DB → incoming JSON → generator/build.py (site + RSS + JSON API).
Bunun dışındaki her şey (Notion mirror, WhatsApp, Calendar) best-effort'tur;
başarısız olsalar da site yayınından SONRA denenirler ve hataları sadece
loglanır, pipeline'ı fail etmezler.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import db
from env_loader import load_env

KI_DAILY = Path(__file__).resolve().parent.parent
INCOMING_DIR = KI_DAILY / "generator" / "incoming"
BUILD_PY = KI_DAILY / "generator" / "build.py"

WEEKDAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

WHATSAPP_CHAT_ID = os.environ.get("KI_DAILY_WHATSAPP_CHAT_ID", "3749657469166@lid")
WHATSAPP_BRIDGE_URL = os.environ.get("WHATSAPP_BRIDGE_URL", "http://localhost:3000")

NOTION_CREDS_PATH = Path("/opt/credentials/notion.env")
NOTION_DATA_SOURCE_ID = "0a48d728-cf0a-437d-873e-6edb1eaba2e3"  # Ki Daily Haberler
NOTION_VERSION = "2025-09-03"


def _iso(ts: int | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().isoformat()


def build_incoming_payload(vardiya: str, articles: list[dict]) -> dict:
    today = datetime.now(timezone.utc).astimezone().date()
    return {
        "tarih": today.isoformat(),
        "gun": WEEKDAYS_TR[today.weekday()],
        "vardiya": vardiya,
        "articles": [
            {
                "headline": a["headline"],
                "ozet": a["ozet"],
                "detay": a["detay"],
                "image_url": a["image_url"],
                "source_name": a["source_name"],
                "source_url": a["source_url"],
                "bolge": a["bolge"],
                "ilgi_alani": a.get("ilgi_alani"),
                "sira": a["sira"],
                # SEO/GEO: JSON-LD NewsArticle datePublished/dateModified için.
                "published_at": _iso(a.get("created_at")),
                "updated_at": _iso(a.get("updated_at")),
                # Dalga 3 — Son Dakika önem skoru için çapraz kaynak sinyali.
                "extra_sources": a.get("extra_sources"),
            }
            for a in articles
        ],
    }


def write_incoming_json(payload: dict) -> Path:
    INCOMING_DIR.mkdir(parents=True, exist_ok=True)
    out_path = INCOMING_DIR / f"{payload['tarih']}-{payload['vardiya'].lower()}.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def run_build(json_path: Path) -> tuple[bool, str]:
    """KRİTİK YOL — build.py başarısızlığı publish() tarafından fatal sayılır.

    Bizim izole venv'imizde jinja2 yok (Ki_Daily'nin kendi bağımlılığı) —
    bu yüzden sys.executable (venv python'ı) DEĞİL, sistem python3'ü
    kullanıyoruz; build.py orada zaten çalışır durumda kurulu.
    """
    try:
        result = subprocess.run(
            [shutil.which("python3") or "/usr/bin/python3", str(BUILD_PY), str(json_path), "--force"],
            cwd=str(KI_DAILY),
            capture_output=True,
            text=True,
            timeout=120,
        )
        ok = result.returncode == 0
        return ok, (result.stdout + result.stderr)[-4000:]
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def mirror_to_notion(articles: list[dict], vardiya: str, tarih: str) -> None:
    """Best-effort: hata olursa sadece loglar, exception fırlatmaz."""
    if not NOTION_CREDS_PATH.exists():
        print("[publish] notion creds yok, mirror atlandı", file=sys.stderr)
        return
    try:
        token = None
        for line in NOTION_CREDS_PATH.read_text().splitlines():
            if line.startswith("NOTION_API_KEY="):
                token = line.split("=", 1)[1].strip()
        if not token:
            print("[publish] NOTION_API_KEY bulunamadı, mirror atlandı", file=sys.stderr)
            return

        for art in articles:
            body = {
                "parent": {"data_source_id": NOTION_DATA_SOURCE_ID},
                "properties": {
                    "Başlık": {"title": [{"text": {"content": art["headline"] or ""}}]},
                    "Özet": {"rich_text": [{"text": {"content": (art["ozet"] or "")[:2000]}}]},
                    "Detay": {"rich_text": [{"text": {"content": (art["detay"] or "")[:2000]}}]},
                    "Kaynak": {"rich_text": [{"text": {"content": art["source_name"] or ""}}]},
                    "Kaynak URL": {"url": art["source_url"] or None},
                    "Bölge": {"rich_text": [{"text": {"content": art["bolge"] or ""}}]},
                    "Tarih": {"date": {"start": tarih}},
                    "Vardiya": {"select": {"name": vardiya}},
                    "Sıra": {"number": art["sira"]},
                },
            }
            req = urllib.request.Request(
                "https://api.notion.com/v1/pages",
                data=json.dumps(body).encode("utf-8"),
                method="POST",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Notion-Version": NOTION_VERSION,
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=15):
                pass
    except Exception as exc:  # noqa: BLE001 - best-effort, pipeline'ı asla düşürmez
        print(f"[publish] notion mirror hatası (yok sayıldı): {exc}", file=sys.stderr)


def send_whatsapp_summary(articles: list[dict], vardiya: str) -> None:
    """Best-effort: WhatsApp bridge erişilebilirse HTTP POST /send."""
    if os.environ.get("WHATSAPP_ENABLED", "true").lower() in ("0", "false", "no"):
        return
    try:
        lines = [f"📰 *Ki Daily — {vardiya} Ajansı* ({len(articles)} haber)\n"]
        for a in articles[:15]:
            lines.append(f"• {a['headline']} ({a['bolge']})")
        lines.append("\nTam bülten: https://daily.kibusiness.co")
        text = "\n".join(lines)

        req = urllib.request.Request(
            f"{WHATSAPP_BRIDGE_URL}/send",
            data=json.dumps({"chatId": WHATSAPP_CHAT_ID, "message": text}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=4):
            pass
    except Exception as exc:  # noqa: BLE001
        print(f"[publish] whatsapp köprüsü çevrimdışı (atlandı): {exc}", file=sys.stderr)


def create_calendar_event(vardiya: str, article_count: int, tarih: str) -> None:
    """Best-effort: mevcut google_api.py CLI'sini reuse eder."""
    try:
        start_hour = "09:30" if vardiya == "Sabah" else "23:00"
        start = f"{tarih}T{start_hour}:00+03:00"
        end_dt = (datetime.fromisoformat(start) + timedelta(minutes=30))
        subprocess.run(
            [
                sys.executable, str(GOOGLE_API_PY), "calendar", "create",
                "--summary", f"📰 Ki Daily {vardiya} Ajansı Yayınlandı ({article_count} haber)",
                "--start", start,
                "--end", end_dt.isoformat(),
                "--description", "RSS→AI yazım pipeline'ı tarafından otomatik yayınlandı.",
            ],
            timeout=30,
            capture_output=True,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[publish] calendar event hatası (yok sayıldı): {exc}", file=sys.stderr)


def run(vardiya: str) -> dict:
    load_env()
    db.init_db()

    stats = {"published": 0, "build_ok": False}

    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT * FROM articles WHERE status='written' AND vardiya=? ORDER BY sira ASC",
            (vardiya,),
        ).fetchall()
        articles = [dict(r) for r in rows]

        if not articles:
            print(f"[publish] {vardiya} için 'written' makale yok, yayın atlandı.")
            return stats

        payload = build_incoming_payload(vardiya, articles)
        json_path = write_incoming_json(payload)

        build_ok, build_log = run_build(json_path)
        stats["build_ok"] = build_ok
        if not build_ok:
            print(f"[publish] build.py BAŞARISIZ, yayın durduruldu:\n{build_log}", file=sys.stderr)
            return stats

        ids = [a["id"] for a in articles]
        conn.execute(
            f"UPDATE articles SET status='published', published_at=? WHERE id IN ({','.join('?' * len(ids))})",
            [int(time.time()), *ids],
        )
        conn.commit()
        stats["published"] = len(articles)

        # Best-effort yan etkiler (Hermes'ten bağımsız):
        if os.environ.get("KI_DAILY_ENABLE_NOTION") == "1":
            mirror_to_notion(articles, vardiya, payload["tarih"])
        send_whatsapp_summary(articles, vardiya)
        try:
            api_key = os.environ.get("API_KEY", "")
            if api_key and articles:
                top = articles[0]
                push_body = {
                    "title": f"Ki Daily {vardiya}: {top['headline'][:90]}",
                    "body": (top.get("ozet") or top["headline"])[:180],
                    "url": "https://daily.kibusiness.co/",
                    "bolge": top.get("bolge"),
                    "ilgi_alani": top.get("ilgi_alani"),
                }
                req = urllib.request.Request(
                    "https://daily.kibusiness.co/app-api/push/broadcast",
                    data=json.dumps(push_body).encode("utf-8"),
                    method="POST",
                    headers={"Content-Type": "application/json", "X-API-Key": api_key},
                )
                with urllib.request.urlopen(req, timeout=10):
                    pass
        except Exception as exc:  # noqa: BLE001
            print(f"[publish] push broadcast hatası (yok sayıldı): {exc}", file=sys.stderr)

    finally:
        conn.close()

    return stats


if __name__ == "__main__":
    vardiya_arg = sys.argv[1] if len(sys.argv) > 1 else "Sabah"
    result_stats = run(vardiya_arg)
    print(json.dumps(result_stats, ensure_ascii=False))
    db.log_run(vardiya_arg, "publish", result_stats.get("build_ok", False), json.dumps(result_stats, ensure_ascii=False))
