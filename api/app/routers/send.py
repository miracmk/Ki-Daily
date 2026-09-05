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
from ..tokens import create_token

logger = logging.getLogger(__name__)
router = APIRouter()

BOLGE_ORDER = [
    "Türkiye", "E-Ticaret", "Amerika", "İngiltere", "Avrupa Birliği",
    "Çin", "Rusya", "Tayland", "BAE/MENA",
]
BOLGE_LABELS = {
    "Türkiye": "🇹🇷 Türkiye",
    "E-Ticaret": "🛒 E-Ticaret",
    "Amerika": "🇺🇸 Amerika",
    "İngiltere": "🇬🇧 İngiltere",
    "Avrupa Birliği": "🇪🇺 Avrupa Birliği",
    "Çin": "🇨🇳 Çin",
    "Rusya": "🇷🇺 Rusya",
    "Tayland": "🇹🇭 Tayland",
    "BAE/MENA": "🇦🇪 BAE / MENA",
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
                html_body = render_digest_html(edition_data, sub_id, edition_issue)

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
        'footer_note': 'Bu bülteni Ki Business Daily aboneliğiniz nedeniyle alıyorsunuz.'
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


def render_digest_html(edition_data: Dict, subscriber_id: int, edition_issue: int) -> str:
    """
    Render digest email HTML from edition JSON
    Personalize: subscriber'ın personalize flag'ı varsa, dont_want tercihlerini çıkar.
    Admin ayarlarını uygula (subject, logo, footer).
    """
    settings = get_settings()
    admin_settings = get_admin_settings()

    # Subscriber tercihlerini al (F3: digest_mode dahil)
    dont_want_topics = set()
    is_ki_business_daily_member = False
    digest_mode = 'full'  # Default
    try:
        with db_session() as conn:
            # Personalize flag'ı kontrol et (= Ki Business Daily Aboneliği'ne kayıtlı mı) + digest_mode (F3)
            sub = conn.execute(
                "SELECT personalize, digest_mode FROM subscribers WHERE id = ?",
                (subscriber_id,)
            ).fetchone()

            if sub:
                if sub['personalize']:
                    is_ki_business_daily_member = True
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

    # Build HTML manually (simple version, no template file)
    html_parts = []
    html_parts.append("""
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Ki Business Daily</title>
        <style>
            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                line-height: 1.6;
                color: #333;
                max-width: 600px;
                margin: 0 auto;
                padding: 20px;
            }
            h1 { color: #0066cc; border-bottom: 3px solid #0066cc; padding-bottom: 10px; }
            h2 { color: #0066cc; font-size: 18px; margin-top: 25px; border-left: 4px solid #0066cc; padding-left: 10px; }
            h3 { color: #222; font-size: 16px; margin-bottom: 8px; }
            p { color: #555; }
            a { color: #0066cc; text-decoration: none; }
            .source { font-size: 12px; color: #999; }
            hr { border: 0; border-top: 1px solid #ddd; margin: 30px 0; }
        </style>
    </head>
    <body>
    """)

    # Logo (if configured)
    logo_url = admin_settings.get('logo_url', '')
    if logo_url:
        html_parts.append(f'<img src="{logo_url}" alt="Logo" style="max-width: 200px; margin-bottom: 20px;"><br>')

    # Header text
    header_text = admin_settings.get('header_text', 'Ki Business Daily')
    html_parts.append(f"<h1>{header_text}</h1>")

    html_parts.append(f"<h2>{edition_data.get('date_display', '')}</h2>")
    html_parts.append(f"<p>Sayı {edition_issue}</p>")

    for section in sections_sorted:
        section_label = section.get("label", section.get("key", ""))
        html_parts.append(f"<h2>{section_label}</h2>")

        articles = section.get("articles", [])
        for article in articles:
            headline = article.get("headline", "")
            summary = article.get("summary", "") or article.get("ozet", "")
            source = article.get("source", "") or article.get("source_name", "")
            slug = article.get("slug", "")
            bolge = article.get("bolge") or section.get("key", "")

            html_parts.append(f"<h3>{headline}</h3>")
            if summary:
                html_parts.append(f"<p>{summary}</p>")

            # Article link with tracking token
            if slug and track_token:
                article_url = f"{settings.SITE_BASE}/app-api/t?tk={track_token}&issue={edition_issue}&slug={slug}&topic={bolge}"
                html_parts.append(f"<p><a href=\"{article_url}\">Devamını Oku</a></p>")
            elif slug:
                article_url = f"{settings.SITE_BASE}/articles/{slug}.html"
                html_parts.append(f"<p><a href=\"{article_url}\">Devamını Oku</a></p>")

            if source:
                html_parts.append(f"<p class=\"source\">Kaynak: {source}</p>")

    # Ki Business Daily Aboneliği CTA — sadece henüz kişiselleştirmeyi açmamış
    # (personalize=0) Newsletter abonelerine gösterilir; zaten üye olanlara gösterilmez.
    membership_cta = ""
    if not is_ki_business_daily_member:
        hesap_url = f"{settings.SITE_BASE}/hesap"
        membership_cta = f"""
    <div style="background:#f0f6ff;border:1px solid #cfe0ff;border-radius:8px;padding:16px;margin:24px 0;">
        <p style="margin:0 0 8px 0;color:#222;"><strong>Ki Business Daily Aboneliği'ne geç</strong> — sadece ilgilendiğin bölge ve konulardaki haberleri gör, daha temiz ve hedef odaklı bir deneyim yaşa. Şu an tamamen ücretsiz.</p>
        <p style="margin:0;"><a href="{hesap_url}" style="background:#0066cc;color:#fff;padding:8px 16px;border-radius:4px;text-decoration:none;display:inline-block;">Kayıt Ol / Özelleştir</a></p>
    </div>
    """

    # Footer note (admin ayarlarından)
    footer_note = admin_settings.get('footer_note', 'Bu bülteni Ki Business Daily Newsletter aboneliğiniz nedeniyle alıyorsunuz.')
    unsubscribe_url = f"{settings.SITE_BASE}/app-api/unsubscribe/{unsub_token}" if unsub_token else ""
    html_parts.append(f"""
    {membership_cta}
    <hr>
    <p><small>
        {footer_note}<br>
        <a href="{unsubscribe_url}">{unsubscribe_url}</a>
    </small></p>
    </body>
    </html>
    """)

    return "".join(html_parts)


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
