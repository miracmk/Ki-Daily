"""
Gönderim motoru (Dalga B)
Edition yayınlandığında abonelere mail gönderir
"""
import logging
import requests
from pathlib import Path
from typing import Optional, Dict, List
from fastapi import APIRouter, HTTPException, BackgroundTasks, Header
from pydantic import BaseModel
from jinja2 import Environment, FileSystemLoader

from ..config import get_settings
from ..db import db_session
from ..mailer import send_email
from ..roles import is_member, has_at_least, normalize_role, role_label as role_label_fn
from ..tokens import create_token
from ..day_themes import resolve_theme, sort_sections_by_theme
from .public import get_weather

logger = logging.getLogger(__name__)
router = APIRouter()


def _send_webhook_notification(event: str, data: dict) -> None:
    """
    Webhook bildirim gönder (Dalga H — H2).
    Hiçbir zaman exception fırlatmaz, yalnız warning loglar.
    """
    try:
        # admin_settings'den webhook_url'yi al
        settings = get_admin_settings()
        webhook_url = settings.get('webhook_url', '').strip()

        if not webhook_url:
            # Webhook kapalı
            return

        # ISO 8601 timestamp
        from datetime import datetime, timezone
        at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        payload = {
            "event": event,
            "at": at,
            "data": data
        }

        response = requests.post(
            webhook_url,
            json=payload,
            timeout=5
        )

        if response.status_code >= 200 and response.status_code < 300:
            logger.info(f"Webhook sent: {event}")
        else:
            logger.warning(f"Webhook failed: {event} → {response.status_code}")

    except Exception as e:
        # Webhook başarısızlığı hiçbir zaman send job'u çökertmez (K6)
        logger.warning(f"Webhook error ({event}): {e}")


# 2026-09-06 — 12 bölge taksonomi göçü. generator/taxonomy.py ile AYNI
# değerler olmalı (elle senkron — kidaily-api container'ı generator/'ı
# GÖREMİYOR, bkz. docker-compose.yml mount'ları, o yüzden import edilemiyor).
BOLGE_ORDER = [
    "TR", "USA", "UK", "EU", "DE", "FR", "MNE", "RS", "RU", "ASIA", "UAE_MENA", "LATAM",
]
BOLGE_LABELS = {
    "TR": "🇹🇷 Türkiye",
    "USA": "🇺🇸 Amerika",
    "UK": "🇬🇧 İngiltere",
    "EU": "🇪🇺 Avrupa Birliği",
    "DE": "🇩🇪 Almanya",
    "FR": "🇫🇷 Fransa",
    "MNE": "🇲🇪 Karadağ",
    "RS": "🇷🇸 Sırbistan",
    "RU": "🇷🇺 Rusya",
    "ASIA": "🌏 Asya",
    "UAE_MENA": "🇦🇪 BAE / MENA",
    "LATAM": "🌎 Güney Amerika",
}


class EditionPublishedRequest(BaseModel):
    issue: int
    date: str
    date_display: str
    url: Optional[str] = None


async def send_digest_to_subscribers(job_id: int, edition_issue: int):
    """
    Background task: Abonelere digest gönder
    """
    settings = get_settings()
    logger.info(f"Starting send task for job {job_id}, issue {edition_issue}")

    try:
        # Fetch edition JSON
        json_url = f"{settings.SITE_BASE}/api/{edition_issue}.json"
        response = requests.get(json_url, timeout=10)
        response.raise_for_status()
        edition_data = response.json()

        logger.info(f"Fetched edition {edition_issue} JSON, {len(edition_data.get('sections', []))} sections")

        # Hava durumu — owner talebi (2026-09-06): dijeste kısa, tek satırlık
        # bir bölüm. Tüm abonelere TEK sefer çekilir (aboneye özel değil,
        # /public/weather zaten kendi 30 dk cache'ine sahip). Başarısız
        # olursa digest boş kalmaz, sadece o bölüm gösterilmez.
        weather_data = None
        try:
            weather_data = await get_weather()
        except Exception as e:
            logger.warning(f"Digest için hava durumu alınamadı: {e}")

        # Get active subscribers (excluding bounced — defense in depth)
        with db_session() as conn:
            subscribers = conn.execute(
                "SELECT id, email FROM subscribers WHERE status = 'active' ORDER BY id"
            ).fetchall()
            logger.info(f"Found {len(subscribers)} active subscribers for job {job_id}")

        # Send to each subscriber
        total = len(subscribers)
        sent = 0
        failed = 0

        for sub in subscribers:
            sub_id = sub['id']
            email = sub['email']

            try:
                # Render email HTML
                html_body = render_digest_html(edition_data, sub_id, edition_issue, weather=weather_data)

                # Send email
                if send_email(
                    recipient=email,
                    subject=f"Ki Business Daily — Sayı {edition_issue} · {edition_data.get('date_display', '')}",
                    html_body=html_body
                ):
                    # Update send_log
                    with db_session() as conn:
                        conn.execute(
                            "UPDATE send_log SET status = ?, sent_at = datetime('now') WHERE job_id = ? AND subscriber_id = ?",
                            ('sent', job_id, sub_id)
                        )
                    sent += 1
                    logger.info(f"Sent to {email} (subscriber {sub_id})")
                else:
                    # Mail failed
                    with db_session() as conn:
                        conn.execute(
                            "UPDATE send_log SET status = ?, error_detail = ? WHERE job_id = ? AND subscriber_id = ?",
                            ('failed', 'Mail send failed', job_id, sub_id)
                        )
                    failed += 1
                    logger.warning(f"Mail send failed for {email}")

            except Exception as e:
                logger.exception(f"Error sending to {email}: {e}")
                with db_session() as conn:
                    conn.execute(
                        "UPDATE send_log SET status = ?, error_detail = ? WHERE job_id = ? AND subscriber_id = ?",
                        ('failed', str(e)[:100], job_id, sub_id)
                    )
                failed += 1

        # Update job status
        with db_session() as conn:
            conn.execute(
                "UPDATE send_jobs SET status = ?, sent = ?, failed = ?, updated_at = datetime('now') WHERE id = ?",
                ('completed', sent, failed, job_id)
            )

        logger.info(f"Send job {job_id} completed: {sent} sent, {failed} failed")

        # Webhook bildirimi (Dalga H — H2)
        _send_webhook_notification("send.completed", {
            "job_id": job_id,
            "edition_issue": edition_issue,
            "sent": sent,
            "failed": failed
        })

    except Exception as e:
        logger.exception(f"Send job {job_id} failed: {e}")
        with db_session() as conn:
            conn.execute(
                "UPDATE send_jobs SET status = ?, failed = ?, updated_at = datetime('now') WHERE id = ?",
                ('completed', -1, job_id)
            )


def get_admin_settings() -> Dict[str, str]:
    """
    Admin ayarlarını DB'den al, default'larla dön.
    """
    defaults = {
        'subject_template': 'Ki Business Daily — Sayı {issue} · {date_display}',
        'logo_url': 'https://daily.kibusiness.co/assets/logo.png',
        'header_text': 'Ki Business Daily',
        'footer_note': 'Bu bülteni Ki Business Daily aboneliğiniz nedeniyle alıyorsunuz.',
        # Dalga H — Entegrasyon ayarları
        'webhook_url': '',
        'notion_database_id': '',
        'gsheets_spreadsheet_id': ''
    }

    try:
        with db_session() as conn:
            rows = conn.execute(
                "SELECT key, value FROM admin_settings"
            ).fetchall()
            for row in rows:
                if row['key'] in defaults:
                    defaults[row['key']] = row['value']
    except Exception as e:
        logger.warning(f"Error loading admin settings: {e}")

    return defaults


def render_digest_html(edition_data: Dict, subscriber_id: int, edition_issue: int, role_override: Optional[str] = None, weather: Optional[Dict] = None) -> str:
    """
    Render digest email HTML from edition JSON
    Personalize: subscriber'ın personalize flag'ı varsa, dont_want tercihlerini çıkar.
    Admin ayarlarını uygula (subject, logo, footer).

    D5 (madde 9) — role_override verilirse DB'den rol OKUNMAZ, doğrudan bu rol
    simüle edilir. Sadece admin/email-preview'daki "abone gözünden gör" için.
    """
    settings = get_settings()
    admin_settings = get_admin_settings()

    # Subscriber tercihlerini al (F3: digest_mode dahil)
    dont_want_topics = set()
    is_ki_business_daily_member = False
    digest_mode = 'full'  # Default
    subscriber_role = 'newsletter'  # D5 — role-aware bloklar için
    if role_override:
        subscriber_role = normalize_role(role_override)
        is_ki_business_daily_member = is_member(subscriber_role)
    try:
        with db_session() as conn:
            # D1: Üyelik durumu artık role'den okunur (personalize sadece KVKK
            # kişiselleştirme rızası anlamına daralttı, bkz. roles.py).
            sub = conn.execute(
                "SELECT personalize, digest_mode, role FROM subscribers WHERE id = ?",
                (subscriber_id,)
            ).fetchone()

            if sub:
                if not role_override:
                    subscriber_role = normalize_role(sub['role'])
                    is_ki_business_daily_member = is_member(sub['role'])
                if sub['personalize']:
                    # dont_want tercihlerini al
                    prefs = conn.execute(
                        "SELECT topic_key FROM subscriber_preferences WHERE subscriber_id = ? AND interest_level = 'dont_want'",
                        (subscriber_id,)
                    ).fetchall()
                    dont_want_topics = {p['topic_key'] for p in prefs}
                # F3: Get digest_mode, default to 'full'
                # sqlite3.Row .get() DESTEKLEMEZ — dict'e çevirmeden index'le eriş.
                digest_mode = sub['digest_mode'] or 'full'
    except Exception as e:
        logger.warning(f"Error loading preferences for subscriber {subscriber_id}: {e}")

    # ÖNEMLİ: /api/{issue}.json (build.py:_edition_api_dict) düz bir "articles"
    # listesi döndürür, "sections" DEĞİL — burada o düz listeden bölge bazlı
    # section'lar biz kuruyoruz. (Önceki kod "sections" anahtarını okumaya
    # çalışıyordu, hep boş dönüyordu; digest e-postaları haber içermiyordu.)
    flat_articles = edition_data.get("articles", [])
    articles_by_bolge: Dict[str, List[dict]] = {}
    for art in flat_articles:
        bolge = art.get("bolge") or "Diğer"
        articles_by_bolge.setdefault(bolge, []).append(art)

    sections_sorted = []
    seen_bolge = set()

    for bolge in BOLGE_ORDER:
        if bolge in articles_by_bolge and bolge not in dont_want_topics:
            sections_sorted.append({
                "key": bolge,
                "label": BOLGE_LABELS.get(bolge, bolge),
                "articles": articles_by_bolge[bolge],
            })
        seen_bolge.add(bolge)

    # BOLGE_ORDER'da olmayan bölgeler (dont_want'ı çıkar) — düşürülmesinler
    for bolge, arts in articles_by_bolge.items():
        if bolge not in seen_bolge and bolge not in dont_want_topics:
            sections_sorted.append({
                "key": bolge,
                "label": BOLGE_LABELS.get(bolge, bolge),
                "articles": arts,
            })

    # Günlük tema: edition'ın YAYINLANDIĞI güne göre section/makale sırasını
    # yeniden düzenler (asla eleme yapmaz). Tema bulunamazsa (None) sıralama
    # değişmeden kalır — bkz. day_themes.py.
    theme = resolve_theme(edition_data)
    sections_sorted = sort_sections_by_theme(sections_sorted, theme)

    # F3: Summary mode — her bölümden yalnız öne çıkan 2 haber
    if digest_mode == 'ozet':
        for section in sections_sorted:
            arts = section.get("articles", []) or []
            # sira yoksa (eski JSON) mevcut dizi sırası korunur
            arts = sorted(arts, key=lambda a: (a.get("sira") is None, a.get("sira") or 0))
            section["articles"] = arts[:2]

    # Create tracking token (multi-use token for tracking clicks and opens)
    track_token = None
    try:
        track_token = create_token(
            purpose='track',
            subscriber_id=subscriber_id
        )
    except Exception as e:
        logger.exception(f"Error creating track token: {e}")

    # Create unsubscribe token (multi-use token)
    unsub_token = None
    try:
        unsub_token = create_token(
            purpose='unsubscribe',
            subscriber_id=subscriber_id
        )
    except Exception as e:
        logger.exception(f"Error creating unsubscribe token: {e}")

    # Şablon için section/article verisini hazırla (tracking linki dahil)
    template_sections = []
    total_article_count = 0
    for section in sections_sorted:
        section_label = section.get("label", section.get("key", ""))
        tpl_articles = []
        for article in section.get("articles", []):
            headline = article.get("headline", "")
            ozet = article.get("summary", "") or article.get("ozet", "")
            source_name = article.get("source", "") or article.get("source_name", "")
            slug = article.get("slug", "")
            bolge = article.get("bolge") or section.get("key", "")

            if slug and track_token:
                article_url = f"{settings.SITE_BASE}/app-api/t?tk={track_token}&issue={edition_issue}&slug={slug}&topic={bolge}"
            elif slug:
                article_url = f"{settings.SITE_BASE}/articles/{slug}.html"
            else:
                article_url = settings.SITE_BASE

            tpl_articles.append({
                "headline": headline,
                "ozet": ozet,
                "source_name": source_name,
                "url": article_url,
                "image_url": article.get("image_url") or "",
            })
        if tpl_articles:
            template_sections.append({"label": section_label, "articles": tpl_articles})
            total_article_count += len(tpl_articles)

    # Lead story: bölge sıralamasında en öndeki ilk haber, ayrı bir "manşet" bloğu
    # olarak öne çıkarılır (WSJ/Reuters/Axios "top story" deseni) — kendi bölümünden
    # çıkarılır ki iki kez görünmesin.
    lead_article = None
    lead_section_label = None
    if template_sections and template_sections[0]["articles"]:
        lead_section_label = template_sections[0]["label"]
        lead_article = template_sections[0]["articles"].pop(0)
        if not template_sections[0]["articles"]:
            template_sections.pop(0)

    logo_url = admin_settings.get('logo_url', '')
    header_text = admin_settings.get('header_text', 'Ki Business Daily')
    footer_note = admin_settings.get('footer_note', 'Bu bülteni Ki Business Daily Newsletter aboneliğiniz nedeniyle alıyorsunuz.')
    unsubscribe_url = f"{settings.SITE_BASE}/app-api/unsubscribe/{unsub_token}" if unsub_token else ""
    hesap_url = f"{settings.SITE_BASE}/hesap"

    bolge_count = len(template_sections)
    if digest_mode == 'ozet':
        greeting = f"İyi günler. Bugün {bolge_count} bölgeden öne çıkan {total_article_count} haberi senin için seçtik."
    else:
        greeting = f"İyi günler. Bugün {bolge_count} bölgeden {total_article_count} haber var."
    if theme:
        greeting = f"{theme.get('emoji', '')} {theme.get('title', '')} — {greeting}"

    theme_title = theme.get("title") if theme else None
    theme_tagline = theme.get("tagline") if theme else None
    theme_emoji = theme.get("emoji") if theme else None

    if theme_title:
        preview_text = f"{theme_title} · {lead_article['headline']}" if lead_article else f"{theme_title} · {header_text}"
    else:
        preview_text = lead_article["headline"] if lead_article else header_text

    env = Environment(
        loader=FileSystemLoader(str(Path(__file__).resolve().parent.parent.parent / "templates")),
        autoescape=True,
    )
    # Hava durumu — dijestte tek satırlık kısa özet (owner talebi 2026-09-06).
    # weather.today boşsa (upstream düştüyse) satır hiç gösterilmez.
    weather_line = None
    if weather and weather.get("today"):
        today_w = weather["today"]
        weather_line = f"{weather.get('city', '')}: {today_w.get('temp')}°C, {today_w.get('description', '')}"
        if weather.get("comment"):
            weather_line += f" — {weather['comment']}"

    template = env.get_template("email_digest.html")
    return template.render(
        header_text=header_text,
        logo_url=logo_url,
        date_display=edition_data.get('date_display', ''),
        edition_issue=edition_issue,
        greeting=greeting,
        preview_text=preview_text,
        lead_article=lead_article,
        lead_section_label=lead_section_label,
        sections=template_sections,
        membership_cta=not is_ki_business_daily_member,
        # D5 — role-aware bloklar (madde 7): editör/admin'e küçük bir araç şeridi.
        show_editor_bar=has_at_least(subscriber_role, 'editor'),
        role_label=role_label_fn(subscriber_role),
        hesap_url=hesap_url,
        footer_note=footer_note,
        unsubscribe_url=unsubscribe_url,
        theme_title=theme_title,
        theme_tagline=theme_tagline,
        theme_emoji=theme_emoji,
        weather_line=weather_line,
    )


@router.post("/internal/edition-published")
async def edition_published(
    req: EditionPublishedRequest,
    background_tasks: BackgroundTasks,
    x_internal_token: Optional[str] = Header(None)
):
    """
    Edition yayınlandığında gönderim işini oluştur.

    X-Internal-Token header zorunlu.
    UNIQUE(edition_issue) sayesinde duplicate gönderim engellenir.
    """
    settings = get_settings()

    # Token kontrolü
    if not x_internal_token or x_internal_token != settings.INTERNAL_TOKEN:
        logger.warning(f"Invalid internal token for edition {req.issue}")
        raise HTTPException(status_code=401, detail="Unauthorized")

    if not req.issue:
        raise HTTPException(status_code=400, detail="issue required")

    try:
        # Check if already exists
        with db_session() as conn:
            existing_job = conn.execute(
                "SELECT id FROM send_jobs WHERE edition_issue = ?",
                (req.issue,)
            ).fetchone()

            if existing_job:
                # Already queued/sent
                logger.info(f"Edition {req.issue} already queued")
                return {"ok": True, "already_queued": True}

            # Create send_job
            cursor = conn.execute(
                "INSERT INTO send_jobs (edition_issue, status) VALUES (?, ?)",
                (req.issue, 'pending')
            )
            job_id = cursor.lastrowid

            # Create send_log entries for all active subscribers
            subscribers = conn.execute(
                "SELECT id FROM subscribers WHERE status = 'active'"
            ).fetchall()

            for sub in subscribers:
                conn.execute(
                    "INSERT INTO send_log (job_id, subscriber_id, edition_issue, status) VALUES (?, ?, ?, ?)",
                    (job_id, sub['id'], req.issue, 'pending')
                )

            logger.info(f"Created send job {job_id} for edition {req.issue} with {len(subscribers)} subscribers")

        # Enqueue background task
        background_tasks.add_task(send_digest_to_subscribers, job_id, req.issue)

        return {"ok": True, "job_id": job_id}

    except Exception as e:
        logger.exception(f"Error creating send job for edition {req.issue}: {e}")
        raise HTTPException(status_code=500, detail="Error creating send job")
