#!/usr/bin/env python3
"""Ki Business Daily — Yeni 'Ki Daily Haberler' data source sync.

Yeni mimari: Her habere ayrı satır (Başlık, Özet, Detay, Kaynak, Kaynak URL, Bölge, Tarih, Vardiya, Sıra).
Bu script, yeni data source'dan bugünün haberlerini çeker ve siteyi derler.
"""
import json
import re
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

import notify

ROOT = Path(__file__).resolve().parent
CREDS_PATH = Path("/opt/credentials/notion.env")
DATA_SOURCE_ID = "0a48d728-cf0a-437d-873e-6edb1eaba2e3"  # Yeni Ki Daily Haberler
NOTION_VERSION = "2025-09-03"
INCOMING_DIR = ROOT / "incoming"
STATE_PATH = ROOT / "state" / "editions.json"
LAST_RESULT_PATH = ROOT / "state" / "last_build_result.json"
DIST_DIR = ROOT.parent / "dist"
SITE_BASE = "https://daily.kibusiness.co"
WEEKDAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MONTHS_TR = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def load_token():
    if not CREDS_PATH.exists():
        raise SystemExit(f"Bulunamadı: {CREDS_PATH}")
    for line in CREDS_PATH.read_text().splitlines():
        if line.startswith("NOTION_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("NOTION_API_KEY bulunamadı.")


def notion_request(token, method, path, body=None):
    url = f"https://api.notion.com/v1{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Notion-Version", NOTION_VERSION)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def slugify(text, maxlen=60):
    text = text.lower()
    text = text.replace("ı", "i").replace("ğ", "g").replace("ü", "u").replace("ş", "s").replace("ö", "o").replace("ç", "c")
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:maxlen].strip("-") or "haber"


def query_today_rows(token, date_str, vardiya="Sabah"):
    """Yeni data source'dan bugünün haberlerini Sıra'ya göre çeker."""
    body = {
        "filter": {
            "and": [
                {"property": "Tarih", "date": {"equals": date_str}},
                {"property": "Vardiya", "select": {"equals": vardiya}}
            ]
        },
        "sorts": [{"property": "Sıra", "direction": "ascending"}],
        "page_size": 100,
    }
    result = notion_request(token, "POST", f"/data_sources/{DATA_SOURCE_ID}/query", body)
    return result.get("results", [])


def load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"next_issue": 1, "next_page": 1, "editions": []}


def save_state(state):
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def build_edition(rows, state, vardiya="Sabah"):
    """Yeni data source'dan gelen satırlardan bir bölüm (edition) oluşturur."""
    if not rows:
        return None

    date_str = rows[0]["properties"]["Tarih"]["date"]["start"]
    dt = datetime.strptime(date_str, "%Y-%m-%d")

    # Mevcut edition kontrolü
    existing = next(
        (e for e in state["editions"] if e["date"] == date_str and e.get("vardiya") == vardiya),
        None,
    )
    if existing:
        print(f"[atlandı] {date_str} {vardiya} için edition zaten mevcut (Sayı {existing['issue']}).")
        return None

    issue = state["next_issue"]
    articles = []
    for row in rows:
        props = row["properties"]
        title = "".join(t["plain_text"] for t in (props.get("Başlık") or {}).get("title", []))
        ozet = "".join(t["plain_text"] for t in (props.get("Özet") or {}).get("rich_text", []))
        detay = "".join(t["plain_text"] for t in (props.get("Detay") or {}).get("rich_text", []))
        kaynak = "".join(t["plain_text"] for t in (props.get("Kaynak") or {}).get("rich_text", []))
        kaynak_url = (props.get("Kaynak URL") or {}).get("url")
        gorsel_url = (props.get("Görsel URL") or {}).get("url")
        bolge = ((props.get("Bölge") or {}).get("select") or {}).get("name", "")

        page = state["next_page"]
        state["next_page"] += 1
        slug = f"sayi-{issue}-{slugify(title, 40)}"

        articles.append({
            "headline": title,
            "body": detay or ozet,
            "ozet": ozet,
            "source_name": kaynak or None,
            "source_url": kaynak_url,
            "gorsel_url": gorsel_url,
            "bolge": bolge,
            "page": page,
            "slug": slug,
        })

    edition = {
        "issue": issue,
        "date": date_str,
        "vardiya": vardiya,
        "weekday_tr": WEEKDAYS_TR[dt.weekday()],
        "date_display": f"{dt.day} {MONTHS_TR[dt.month]} {dt.year}",
        "sections": [{"key": "haberler", "label": "Günün Haberleri", "articles": articles}],
    }
    state["next_issue"] += 1
    state["editions"].append(edition)
    return edition


def render_site(state):
    from jinja2 import Environment, FileSystemLoader

    TEMPLATES_DIR = ROOT / "templates"
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    editions = state["editions"]
    editions_sorted = sorted(editions, key=lambda e: e["issue"])

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    (DIST_DIR / "articles").mkdir(parents=True, exist_ok=True)
    (DIST_DIR / "sayi").mkdir(parents=True, exist_ok=True)

    front_tpl = env.get_template("front.html")
    article_tpl = env.get_template("article.html")
    archive_tpl = env.get_template("archive.html")

    for i, edition in enumerate(editions_sorted):
        prev_ed = editions_sorted[i - 1] if i > 0 else None
        next_ed = editions_sorted[i + 1] if i < len(editions_sorted) - 1 else None
        is_latest = i == len(editions_sorted) - 1

        html = front_tpl.render(
            edition=edition, prev_ed=prev_ed, next_ed=next_ed, is_latest=is_latest
        )
        (DIST_DIR / "sayi" / f"{edition['issue']}.html").write_text(html, encoding="utf-8")
        if is_latest:
            (DIST_DIR / "index.html").write_text(html, encoding="utf-8")

        for section in edition["sections"]:
            for art in section["articles"]:
                art_html = article_tpl.render(
                    edition=edition, section=section, article=art,
                    prev_ed=prev_ed, next_ed=next_ed,
                )
                (DIST_DIR / "articles" / f"{art['slug']}.html").write_text(
                    art_html, encoding="utf-8"
                )

    archive_html = archive_tpl.render(editions=list(reversed(editions_sorted)))
    (DIST_DIR / "arsiv.html").write_text(archive_html, encoding="utf-8")

    write_json_api(editions_sorted)
    write_rss(editions_sorted)


def _edition_api_dict(edition):
    articles = []
    for section in edition["sections"]:
        for art in section["articles"]:
            articles.append({
                "headline": art["headline"],
                "body": art["body"],
                "source_name": art.get("source_name"),
                "source_url": art.get("source_url"),
                "gorsel_url": art.get("gorsel_url"),
                "bolge": art.get("bolge"),
                "section": section["label"],
                "page": art["page"],
                "url": f"{SITE_BASE}/articles/{art['slug']}.html",
            })
    return {
        "issue": edition["issue"],
        "date": edition["date"],
        "weekday_tr": edition["weekday_tr"],
        "date_display": edition["date_display"],
        "url": f"{SITE_BASE}/sayi/{edition['issue']}.html",
        "articles": articles,
    }


def write_json_api(editions_sorted):
    api_dir = DIST_DIR / "api"
    api_dir.mkdir(parents=True, exist_ok=True)

    for edition in editions_sorted:
        data = _edition_api_dict(edition)
        (api_dir / f"{edition['issue']}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    if editions_sorted:
        latest = _edition_api_dict(editions_sorted[-1])
        (api_dir / "latest.json").write_text(
            json.dumps(latest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    index = [
        {
            "issue": e["issue"], "date": e["date"], "weekday_tr": e["weekday_tr"],
            "date_display": e["date_display"],
            "url": f"{SITE_BASE}/sayi/{e['issue']}.html",
            "article_count": sum(len(s["articles"]) for s in e["sections"]),
        }
        for e in reversed(editions_sorted)
    ]
    (api_dir / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def write_rss(editions_sorted, max_items=60):
    import html
    items_xml = []
    for edition in reversed(editions_sorted):
        pub_dt = datetime.strptime(edition["date"], "%Y-%m-%d")
        pub_hour = "22:00:00" if edition.get("vardiya") == "Akşam" else "08:00:00"
        pub_date = pub_dt.strftime(f"%a, %d %b %Y {pub_hour} +0300")
        for section in edition["sections"]:
            for art in section["articles"]:
                url = f"{SITE_BASE}/articles/{art['slug']}.html"
                title = html.escape(art["headline"])
                desc = html.escape(art["body"])
                items_xml.append(f"""  <item>
    <title>{title}</title>
    <link>{url}</link>
    <guid isPermaLink="true">{url}</guid>
    <pubDate>{pub_date}</pubDate>
    <category>{html.escape(art.get('bolge', ''))}</category>
    <description>{desc}</description>
  </item>""")
                if len(items_xml) >= max_items:
                    break
            if len(items_xml) >= max_items:
                break
        if len(items_xml) >= max_items:
            break

    rss = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
  <title>Ki Business Daily</title>
  <link>{SITE_BASE}/</link>
  <description>Türkiye gündemi, e-ticaret hukuku ve girişim ekosistemi üzerine günlük yapay zekâ bülteni.</description>
  <language>tr</language>
{chr(10).join(items_xml)}
</channel>
</rss>
"""
    (DIST_DIR / "feed.xml").write_text(rss, encoding="utf-8")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Ki Daily Notion sync + site build")
    parser.add_argument("--vardiya", choices=["Sabah", "Akşam"], default="Sabah")
    parser.add_argument("--date", default=None, help="YYYY-MM-DD (varsayılan: bugün)")
    args = parser.parse_args()

    token = load_token()
    date_str = args.date or datetime.now().strftime("%Y-%m-%d")

    print(f"[bilgi] {date_str} {args.vardiya} için haberler çekiliyor...")
    rows = query_today_rows(token, date_str, args.vardiya)
    print(f"[bilgi] {len(rows) if rows else 0} haber bulundu.")

    if not rows:
        print("[uyarı] Bugün için haber bulunamadı.")
        record_empty(date_str, args.vardiya)     # <-- Düzeltme 3: Sayacı artır
        return

    record_success(date_str, args.vardiya)       # <-- Düzeltme 3: Başarılı koşu sayacını sıfırla
    state = load_state()
    edition = build_edition(rows, state, args.vardiya)

    if edition:
        save_state(state)
        render_site(state)
        LAST_RESULT_PATH.write_text(
            json.dumps(
                {"issue": edition["issue"], "date": edition["date"], "skipped": False},
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )
        print(f"[tamam] Sayı {edition['issue']} ({edition['date']}) yayınlandı — {len(edition['sections'][0]['articles'])} haber.")
        # Notify API about edition publication (Dalga B)
        notify.notify_edition_published(edition)
    else:
        render_site(state)
        print("[bilgi] Edition zaten mevcut, site yeniden derlendi.")


# === Düzeltme 3: Sessiz kesinti uyarısı ===

def _empty_state_load() -> dict:
    """consecutive_empty.json oku."""
    empty_state_path = ROOT / "state" / "consecutive_empty.json"
    if not empty_state_path.exists():
        return {"streak": 0, "slots": [], "last_alert_streak": 0, "last_success_slot": None, "updated_at": None}
    try:
        return json.loads(empty_state_path.read_text(encoding="utf-8"))
    except Exception:
        return {"streak": 0, "slots": [], "last_alert_streak": 0, "last_success_slot": None, "updated_at": None}


def _empty_state_save(state: dict):
    """consecutive_empty.json yaz."""
    empty_state_path = ROOT / "state" / "consecutive_empty.json"
    try:
        empty_state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def record_empty(date_str: str, vardiya: str):
    """Boş koşu kayıt et. Slot temelli sayaç."""
    try:
        from alert_mail import send_alert

        empty = _empty_state_load()
        slot = f"{date_str}|{vardiya}"

        # Aynı slot zaten sayıldı mı?
        if slot in empty["slots"]:
            # İkinci/üçüncü koşu, sayacı artırma
            empty["updated_at"] = datetime.now().isoformat()
        else:
            # Yeni slot
            empty["slots"].append(slot)
            empty["slots"] = empty["slots"][-10:]  # Son 10 slot tut
            empty["streak"] += 1
            empty["updated_at"] = datetime.now().isoformat()

        # Eşik aşıldı mı? (3 slot)
        if empty["streak"] >= 3 and empty["streak"] > empty["last_alert_streak"]:
            subject = f"haber akışı kesildi — {empty['streak']} ardışık vardiya"
            body = f"""Ki Daily haber akışı kesintiye uğradı.

Ardışık boş vardiya: {empty['streak']}
Son başarılı: {empty.get('last_success_slot', 'Hiçbiri')}
Kontrol noktaları:
  - notion_sync.py cron'u çalışıyor mu?
  - Notion data source erişilebilir mi? (0a48d728-...)
  - Hermes pipeline çalışıyor mu? (/opt/ki-ecosystem/Ki-Aetheris)

Son koşu: {datetime.now().isoformat()}
"""
            if send_alert(subject, body):
                empty["last_alert_streak"] = empty["streak"]
            print(f"[KRİTİK] Ki Daily: {empty['streak']} ardışık vardiyadır Notion'da yeni haber yok (son başarılı: {empty.get('last_success_slot', 'Hiçbiri')}).")
        else:
            print(f"[bilgi] Boş vardiya {empty['streak']}/{3} (eşik).")

        _empty_state_save(empty)
    except Exception:
        # Sayaç hatası sync'i çökertemez
        pass


def record_success(date_str: str, vardiya: str):
    """Başarılı koşu kayıt et. Sayacı sıfırla."""
    try:
        from alert_mail import send_alert

        empty = _empty_state_load()
        slot = f"{date_str}|{vardiya}"

        was_failing = empty["streak"] >= 3

        # Sayacı sıfırla
        empty["streak"] = 0
        empty["slots"] = []
        empty["last_alert_streak"] = 0
        empty["last_success_slot"] = slot
        empty["updated_at"] = datetime.now().isoformat()

        # Çıkıştan başarılıya dönüş
        if was_failing:
            subject = "haber akışı normale döndü"
            body = f"""Ki Daily haber akışı normale döndü.

Son başarılı koşu: {slot}
Zaman: {datetime.now().isoformat()}
"""
            send_alert(subject, body)
            print(f"[bilgi] Haber akışı normale döndü ({slot}).")

        _empty_state_save(empty)
    except Exception:
        # Sayaç hatası sync'i çökertemez
        pass


if __name__ == "__main__":
    main()
