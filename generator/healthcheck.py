#!/usr/bin/env python3
"""Ki Daily site sağlık durumu denetleyicisi.

editions.json ile dist/ dizininin tutarlılığını kontrol eder.
Tutarsızlık bulunursa e-posta uyarısı gönderir (günde en fazla bir kez, imza temelli).
"""
import json
import hashlib
import sys
from datetime import datetime, timedelta
from pathlib import Path

from alert_mail import send_alert

ROOT = Path(__file__).resolve().parent
APP_ROOT = ROOT.parent
STATE_PATH = ROOT / "state" / "editions.json"
ALERT_HISTORY_PATH = ROOT / "state" / "healthcheck_alert.json"
DIST_DIR = APP_ROOT / "dist"
STAGING_DIR = APP_ROOT / ".render-staging"


def _load_alert_history() -> dict:
    """Önceki uyarı geçmişini yükle."""
    if not ALERT_HISTORY_PATH.exists():
        return {"last_alert_date": None, "last_signature": None}
    try:
        return json.loads(ALERT_HISTORY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"last_alert_date": None, "last_signature": None}


def _save_alert_history(history: dict):
    """Uyarı geçmişini kaydet."""
    try:
        ALERT_HISTORY_PATH.write_text(
            json.dumps(history, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def healthcheck() -> tuple[bool, list[str]]:
    """
    Sağlık durumunu kontrol et.

    Returns:
        (sağlık_ok, sorun_listesi) — sağlık_ok True ise sorun yok
    """
    problems = []

    # 1) editions.json var mı?
    if not STATE_PATH.exists():
        problems.append("editions.json dosyası bulunamadı")
        return False, problems

    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        problems.append(f"editions.json okunamadı: {e}")
        return False, problems

    # 2) dist/ dizini var mı?
    if not DIST_DIR.exists():
        problems.append("dist/ dizini bulunamadı")
        return False, problems

    # 3) Her edition için dist/sayi/{issue}.html kontrolü
    if "editions" in state:
        for edition in state["editions"]:
            issue = edition.get("issue")
            issue_file = DIST_DIR / "sayi" / f"{issue}.html"
            if not issue_file.exists():
                problems.append(f"dist/sayi/{issue}.html eksik")
            elif issue_file.stat().st_size == 0:
                problems.append(f"dist/sayi/{issue}.html boş")

            # 4) Her article slug'ı için dist/articles/{slug}.html kontrolü
            for section in edition.get("sections", []):
                for article in section.get("articles", []):
                    slug = article.get("slug")
                    if slug:
                        article_file = DIST_DIR / "articles" / f"{slug}.html"
                        if not article_file.exists():
                            problems.append(f"dist/articles/{slug}.html eksik")
                        elif article_file.stat().st_size == 0:
                            problems.append(f"dist/articles/{slug}.html boş")

    # 5) Kritik dosyalar var mı?
    critical_files = [
        "index.html",
        "arsiv.html",
        "feed.xml",
        "sitemap.xml",
        "robots.txt",
        "api/index.json",
        "api/latest.json",
    ]
    for filename in critical_files:
        file_path = DIST_DIR / filename
        if not file_path.exists():
            problems.append(f"dist/{filename} eksik")
        elif file_path.stat().st_size == 0:
            problems.append(f"dist/{filename} boş")

    # 6) .render-staging/ dizini kalmış mı? (yarım render işareti)
    if STAGING_DIR.exists():
        problems.append(f".render-staging/ dizini kalmış (yarım render?)")

    return len(problems) == 0, problems


def main():
    is_healthy, problems = healthcheck()

    if is_healthy:
        # Sağlık durumu OK
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        n_editions = len(state.get("editions", []))
        n_articles = sum(
            len(art) for ed in state.get("editions", [])
            for sec in ed.get("sections", [])
            for art in sec.get("articles", [])
        )
        print(f"[healthcheck] tamam — {n_editions} sayı, {n_articles} makale doğrulandı.")
        sys.exit(0)
    else:
        # Sorun bulundu
        issue_text = "\n".join(f"  - {p}" for p in problems)
        print(f"[KRİTİK] Sağlık durumu sorunlu:\n{issue_text}")

        # Uyarı gönder (spam koruması ile)
        history = _load_alert_history()
        today_str = datetime.now().strftime("%Y-%m-%d")

        # İmza hesapla (tespit edilen sorunlar listesi)
        signature = hashlib.sha256("\n".join(sorted(problems)).encode()).hexdigest()

        should_send = True
        last_date = history.get("last_alert_date")
        last_sig = history.get("last_signature")

        # Aynı sorun için günde en fazla bir e-posta
        if last_date == today_str and last_sig == signature:
            should_send = False

        if should_send:
            mail_body = f"""Ki Daily site sağlık durumu SORUNLU:

{issue_text}

Son kontrol: {datetime.now().isoformat()}

Kontrol için:
  cd /opt/ki-ecosystem/apps/Ki_Daily
  python3 generator/healthcheck.py
"""
            if send_alert("site sağlık durumu SORUNLU", mail_body):
                history["last_alert_date"] = today_str
                history["last_signature"] = signature
                _save_alert_history(history)

        sys.exit(1)


if __name__ == "__main__":
    main()
