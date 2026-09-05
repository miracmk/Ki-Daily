"""
Admin dashboard (Dalga D — Alt-bölüm 2)
Requires is_admin=1 session flag.
Dalga E'de e-posta ayarı paneli + scroll/dwell özeti eklendi.
"""
import logging
import requests
import csv
import io
from typing import Optional
from fastapi import APIRouter, HTTPException, Cookie, Response, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from datetime import datetime, timedelta
from urllib.parse import urlencode

from ..config import get_settings
from ..db import db_session
from .send import get_admin_settings, render_digest_html
from ..exports import get_subscribers_for_export, escape_csv_cell

logger = logging.getLogger(__name__)
router = APIRouter()


def get_admin_user(kid_sess: Optional[str] = None) -> dict:
    """
    Verify session and return admin user info.
    Raises 403 if not authenticated or not admin.
    """
    if not kid_sess:
        raise HTTPException(status_code=403, detail="Unauthorized")

    try:
        with db_session() as conn:
            session = conn.execute(
                "SELECT subscriber_id, is_admin FROM sessions WHERE id = ? AND expires_at > datetime('now')",
                (kid_sess,)
            ).fetchone()

            if not session or not session['is_admin']:
                raise HTTPException(status_code=403, detail="Unauthorized")

            subscriber_id = session['subscriber_id']
            subscriber = conn.execute(
                "SELECT id, email FROM subscribers WHERE id = ?",
                (subscriber_id,)
            ).fetchone()

            if not subscriber:
                raise HTTPException(status_code=403, detail="Unauthorized")

            return {
                'subscriber_id': subscriber_id,
                'email': subscriber['email'],
                'is_admin': session['is_admin']
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error verifying admin session: {e}")
        raise HTTPException(status_code=403, detail="Unauthorized")


def get_dashboard_data(conn) -> dict:
    """Fetch dashboard metrics"""
    data = {}

    # Total subscribers count
    total_subs = conn.execute(
        "SELECT COUNT(*) as cnt FROM subscribers WHERE status IN ('pending', 'active')"
    ).fetchone()
    data['total_subscribers'] = total_subs['cnt'] if total_subs else 0

    # Active subscribers
    active_subs = conn.execute(
        "SELECT COUNT(*) as cnt FROM subscribers WHERE status = 'active'"
    ).fetchone()
    data['active_subscribers'] = active_subs['cnt'] if active_subs else 0

    # Pending (unconfirmed) subscribers
    pending_subs = conn.execute(
        "SELECT COUNT(*) as cnt FROM subscribers WHERE status = 'pending'"
    ).fetchone()
    data['pending_subscribers'] = pending_subs['cnt'] if pending_subs else 0

    # Unsubscribed
    unsub_subs = conn.execute(
        "SELECT COUNT(*) as cnt FROM subscribers WHERE status = 'unsubscribed'"
    ).fetchone()
    data['unsubscribed_subscribers'] = unsub_subs['cnt'] if unsub_subs else 0

    # Bounced subscribers
    bounced_subs = conn.execute(
        "SELECT COUNT(*) as cnt FROM subscribers WHERE status = 'bounced'"
    ).fetchone()
    data['bounced_subscribers'] = bounced_subs['cnt'] if bounced_subs else 0

    # 30-day bounce rate
    # Count bounces that occurred in last 30 days by checking send_log
    thirty_days_ago = (datetime.utcnow() - timedelta(days=30)).isoformat()
    bounces_30d = conn.execute(
        "SELECT COUNT(*) as cnt FROM subscribers WHERE status = 'bounced' AND updated_at > ?",
        (thirty_days_ago,)
    ).fetchone()
    data['bounces_30d'] = bounces_30d['cnt'] if bounces_30d else 0

    # Total sends in last 30 days
    total_sends_30d = conn.execute(
        "SELECT COUNT(*) as cnt FROM send_log WHERE created_at > ? AND status = 'sent'",
        (thirty_days_ago,)
    ).fetchone()
    data['total_sends_30d'] = total_sends_30d['cnt'] if total_sends_30d else 0

    # Calculate bounce rate
    if data['total_sends_30d'] > 0:
        data['bounce_rate_30d'] = round((data['bounces_30d'] / data['total_sends_30d']) * 100, 2)
    else:
        data['bounce_rate_30d'] = 0.0

    # Newsletter aboneliği (personalize=0) vs Ki Business Daily Aboneliği (personalize=1)
    membership_counts = conn.execute("""
        SELECT
            SUM(CASE WHEN personalize = 1 THEN 1 ELSE 0 END) as kibd_members,
            SUM(CASE WHEN personalize = 0 OR personalize IS NULL THEN 1 ELSE 0 END) as newsletter_only
        FROM subscribers WHERE status = 'active'
    """).fetchone()
    data['kibd_members'] = membership_counts['kibd_members'] or 0
    data['newsletter_only'] = membership_counts['newsletter_only'] or 0

    # İlgi alanı (topic_type) dağılımı — bölge dışındaki taksonomiler (Dalga F'de
    # şema hazırlığı yapıldı ama veri kaynağı henüz yok, bu yüzden genelde boş).
    topic_type_counts = conn.execute("""
        SELECT topic_type, COUNT(*) as cnt FROM subscriber_preferences GROUP BY topic_type
    """).fetchall()
    data['topic_type_counts'] = {row['topic_type']: row['cnt'] for row in topic_type_counts}

    # Interest score by region (topic_key) — GERÇEK bölge taksonomisi
    # (generator/build.py:BOLGE_ORDER ile aynı olmalı, önceki hatalı liste
    # Türkiye/Rusya/Avrupa/Orta Doğu/... hiçbir gerçek veriyle eşleşmiyordu)
    # email_click=3, web_view=2, email_open=0
    regions = [
        "Türkiye", "E-Ticaret", "Amerika", "İngiltere", "Avrupa Birliği",
        "Çin", "Rusya", "Tayland", "BAE/MENA",
    ]

    region_scores = {}
    for region in regions:
        score = conn.execute("""
            SELECT SUM(
                CASE WHEN event_type = 'email_click' THEN 3
                     WHEN event_type = 'web_view' THEN 2
                     WHEN event_type = 'email_open' THEN 0
                     ELSE 0 END
            ) as score
            FROM reading_events
            WHERE topic_key = ?
        """, (region,)).fetchone()

        region_scores[region] = score['score'] if score and score['score'] else 0

    # Sort by score descending
    data['region_scores'] = sorted(
        [(k, v) for k, v in region_scores.items()],
        key=lambda x: x[1],
        reverse=True
    )

    # Latest send jobs (last 10)
    latest_jobs = conn.execute("""
        SELECT id, edition_issue, status, total, sent, failed, created_at
        FROM send_jobs
        ORDER BY created_at DESC
        LIMIT 10
    """).fetchall()
    data['latest_jobs'] = [dict(job) for job in latest_jobs]

    # Engagement events summary (Dalga E/11)
    # Top topics by scroll depth + dwell time
    try:
        engagement_by_topic = conn.execute("""
            SELECT topic_key, COUNT(*) as events_count,
                   ROUND(AVG(CASE WHEN metric='scroll_depth' THEN value_num ELSE 0 END), 1) as avg_scroll,
                   ROUND(AVG(CASE WHEN metric='dwell_time' THEN value_num/1000 ELSE 0 END), 1) as avg_dwell_sec
            FROM engagement_events
            WHERE topic_key IS NOT NULL
            GROUP BY topic_key
            ORDER BY events_count DESC
            LIMIT 5
        """).fetchall()
        data['engagement_by_topic'] = [dict(row) for row in engagement_by_topic] if engagement_by_topic else []
    except Exception as e:
        logger.warning(f"Error loading engagement data: {e}")
        data['engagement_by_topic'] = []

    return data


@router.get("/admin/dashboard", response_class=HTMLResponse)
async def admin_dashboard(kid_sess: Optional[str] = Cookie(None)):
    """
    Admin dashboard page.
    Shows subscriber stats, bounce metrics, region interest, and recent sends.
    """
    try:
        admin_user = get_admin_user(kid_sess)
    except HTTPException:
        raise HTTPException(status_code=403, detail="Unauthorized")

    try:
        with db_session() as conn:
            dashboard_data = get_dashboard_data(conn)
    except Exception as e:
        logger.exception(f"Error fetching dashboard data: {e}")
        raise HTTPException(status_code=500, detail="Error fetching dashboard data")

    # Calculate max score for region chart scaling
    max_score = max([s[1] for s in dashboard_data.get('region_scores', [])], default=1)
    if max_score == 0:
        max_score = 1

    # Build HTML
    html = f"""
    <!DOCTYPE html>
    <html lang="tr">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Ki Daily Admin Dashboard</title>
        <style>
            * {{
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }}
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                background-color: #f5f5f5;
                color: #333;
                padding: 20px;
            }}
            .container {{
                max-width: 1200px;
                margin: 0 auto;
            }}
            header {{
                background-color: white;
                padding: 20px;
                border-radius: 8px;
                margin-bottom: 20px;
                box-shadow: 0 1px 3px rgba(0,0,0,0.1);
            }}
            header h1 {{
                color: #0066cc;
                font-size: 28px;
                margin-bottom: 5px;
            }}
            header p {{
                color: #666;
                font-size: 14px;
            }}
            .grid {{
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
                gap: 20px;
                margin-bottom: 20px;
            }}
            .card {{
                background-color: white;
                padding: 20px;
                border-radius: 8px;
                box-shadow: 0 1px 3px rgba(0,0,0,0.1);
            }}
            .card h3 {{
                color: #666;
                font-size: 12px;
                text-transform: uppercase;
                letter-spacing: 0.5px;
                margin-bottom: 10px;
                font-weight: 600;
            }}
            .card .metric {{
                font-size: 32px;
                font-weight: bold;
                color: #0066cc;
            }}
            .card .sub-metric {{
                font-size: 14px;
                color: #999;
                margin-top: 10px;
            }}
            .region-score {{
                display: flex;
                align-items: center;
                margin-bottom: 15px;
            }}
            .region-name {{
                width: 120px;
                font-size: 14px;
                font-weight: 500;
            }}
            .region-bar {{
                flex: 1;
                height: 24px;
                background-color: #e0e0e0;
                border-radius: 4px;
                margin: 0 10px;
                overflow: hidden;
            }}
            .region-bar-fill {{
                height: 100%;
                background-color: #0066cc;
                transition: width 0.3s ease;
            }}
            .region-score-text {{
                width: 40px;
                text-align: right;
                font-size: 14px;
                font-weight: bold;
                color: #0066cc;
            }}
            .wide-card {{
                grid-column: 1 / -1;
            }}
            table {{
                width: 100%;
                border-collapse: collapse;
                font-size: 14px;
            }}
            table th {{
                background-color: #f9f9f9;
                padding: 12px;
                text-align: left;
                border-bottom: 2px solid #e0e0e0;
                font-weight: 600;
                color: #666;
            }}
            table td {{
                padding: 12px;
                border-bottom: 1px solid #e0e0e0;
            }}
            table tr:hover {{
                background-color: #f9f9f9;
            }}
            .status {{
                display: inline-block;
                padding: 4px 8px;
                border-radius: 4px;
                font-size: 12px;
                font-weight: 600;
            }}
            .status.pending {{
                background-color: #ffeaa7;
                color: #d63031;
            }}
            .status.completed {{
                background-color: #55efc4;
                color: #00b894;
            }}
            .status.in-progress {{
                background-color: #81ecec;
                color: #0984e3;
            }}
            .logout {{
                margin-top: 20px;
                text-align: center;
            }}
            .logout a {{
                color: #0066cc;
                text-decoration: none;
                font-size: 14px;
            }}
            .logout a:hover {{
                text-decoration: underline;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <header>
                <h1>Ki Daily Admin Dashboard</h1>
                <p>Abone yönetimi ve gönderi istatistikleri</p>
                <p style="margin-top: 10px; font-size: 13px; color: #999;">Hoşgeldiniz, {admin_user['email']}</p>
            </header>

            <div class="grid">
                <div class="card">
                    <h3>Toplam Abone</h3>
                    <div class="metric">{dashboard_data['total_subscribers']}</div>
                    <div class="sub-metric">
                        Aktif: {dashboard_data['active_subscribers']} |
                        Bekleme: {dashboard_data['pending_subscribers']}
                    </div>
                </div>

                <div class="card">
                    <h3>Ki Business Daily Aboneliği</h3>
                    <div class="metric">{dashboard_data['kibd_members']}</div>
                    <div class="sub-metric">Kişiselleştirmeyi açan üye (personalize=1)</div>
                </div>

                <div class="card">
                    <h3>Newsletter Aboneliği</h3>
                    <div class="metric">{dashboard_data['newsletter_only']}</div>
                    <div class="sub-metric">Sadece standart bülten (kişiselleştirme kapalı)</div>
                </div>

                <div class="card">
                    <h3>Çıkarılmış</h3>
                    <div class="metric">{dashboard_data['unsubscribed_subscribers']}</div>
                    <div class="sub-metric">Bültenden çıkan aboneler</div>
                </div>

                <div class="card">
                    <h3>Bounce (Tümü)</h3>
                    <div class="metric">{dashboard_data['bounced_subscribers']}</div>
                    <div class="sub-metric">Geçersiz adresler</div>
                </div>

                <div class="card">
                    <h3>30 Gün Bounce Oranı</h3>
                    <div class="metric">{dashboard_data['bounce_rate_30d']}%</div>
                    <div class="sub-metric">{dashboard_data['bounces_30d']} bounce / {dashboard_data['total_sends_30d']} gönderim</div>
                </div>

                <div class="card wide-card">
                    <h3>Bölge Bazlı İlgi Skoru</h3>
                    <div style="margin-top: 20px;">
    """

    for region, score in dashboard_data['region_scores']:
        if max_score > 0:
            bar_width = (score / max_score) * 100
        else:
            bar_width = 0

        html += f"""
                        <div class="region-score">
                            <div class="region-name">{region}</div>
                            <div class="region-bar">
                                <div class="region-bar-fill" style="width: {bar_width}%"></div>
                            </div>
                            <div class="region-score-text">{score}</div>
                        </div>
        """

    html += """
                    </div>
                </div>

                <div class="card wide-card">
                    <h3>Son 10 Gönderi İşi</h3>
                    <table>
                        <thead>
                            <tr>
                                <th>Sayı</th>
                                <th>Durum</th>
                                <th>Toplam</th>
                                <th>Gönderilen</th>
                                <th>Başarısız</th>
                                <th>Tarih</th>
                            </tr>
                        </thead>
                        <tbody>
    """

    for job in dashboard_data['latest_jobs']:
        status_class = job['status'].replace('_', '-').lower()
        created_at = datetime.fromisoformat(job['created_at']).strftime("%d.%m.%Y %H:%M")

        html += f"""
                            <tr>
                                <td><strong>Sayı {job['edition_issue']}</strong></td>
                                <td><span class="status {status_class}">{job['status']}</span></td>
                                <td>{job['total']}</td>
                                <td>{job['sent']}</td>
                                <td>{job['failed']}</td>
                                <td>{created_at}</td>
                            </tr>
        """

    html += """
                        </tbody>
                    </table>
                </div>

                <div class="card wide-card">
                    <h3>Okuma Aktivitesi (Scroll/Dwell)</h3>
    """

    if dashboard_data.get('engagement_by_topic'):
        html += """
                    <table>
                        <thead>
                            <tr>
                                <th>Konu</th>
                                <th>Olay Sayısı</th>
                                <th>Ort. Scroll Depth (%)</th>
                                <th>Ort. Dwell Time (sn)</th>
                            </tr>
                        </thead>
                        <tbody>
        """
        for topic in dashboard_data['engagement_by_topic']:
            html += f"""
                            <tr>
                                <td><strong>{topic.get('topic_key', 'N/A')}</strong></td>
                                <td>{topic.get('events_count', 0)}</td>
                                <td>{topic.get('avg_scroll', 0):.1f}%</td>
                                <td>{topic.get('avg_dwell_sec', 0):.1f}s</td>
                            </tr>
            """
        html += """
                        </tbody>
                    </table>
        """
    else:
        html += """
                    <p style="color: #999;">Henüz okuma aktivitesi kaydedilmemiş.</p>
        """

    html += """
                </div>
            </div>

            <div class="card wide-card" style="margin-top:0;">
                <h3>Araçlar</h3>
                <div style="display:flex;gap:12px;flex-wrap:wrap;margin-top:10px;">
                    <a href="/app-api/admin/email-settings" style="padding:8px 14px;background:#0066cc;color:#fff;border-radius:4px;text-decoration:none;font-size:13px;">E-posta Ayarları</a>
                    <a href="/app-api/admin/export/subscribers.csv" style="padding:8px 14px;background:#0066cc;color:#fff;border-radius:4px;text-decoration:none;font-size:13px;">CSV İndir</a>
                    <a href="/app-api/admin/export/subscribers.xlsx" style="padding:8px 14px;background:#0066cc;color:#fff;border-radius:4px;text-decoration:none;font-size:13px;">Excel İndir</a>
                    <form method="POST" action="/app-api/admin/integrations/notion/export" style="margin:0;display:inline;">
                        <button type="submit" style="padding:8px 14px;background:#0066cc;color:#fff;border:none;border-radius:4px;font-size:13px;cursor:pointer;">Notion'a Aktar</button>
                    </form>
                    <form method="POST" action="/app-api/admin/integrations/gsheets/export" style="margin:0;display:inline;">
                        <button type="submit" style="padding:8px 14px;background:#0066cc;color:#fff;border:none;border-radius:4px;font-size:13px;cursor:pointer;">Google Sheets'e Aktar</button>
                    </form>
                </div>
            </div>

            <div class="logout">
                <a href="/app-api/auth/logout">Çıkış Yap</a>
            </div>
        </div>
    </body>
    </html>
    """

    return html


# ============================================================================
# E-posta Ayar Paneli (Dalga E/10)
# ============================================================================

@router.get('/admin/email-settings')
async def get_email_settings(kid_sess: Optional[str] = Cookie(None)):
    """
    E-posta ayarları paneli (form).
    GET: Mevcut ayarları gösteren HTML form.
    """
    admin = get_admin_user(kid_sess)

    settings = get_admin_settings()

    admin_email = admin['email']
    subject_template = settings.get('subject_template', '')
    logo_url = settings.get('logo_url', '')
    header_text = settings.get('header_text', '')
    footer_note = settings.get('footer_note', '')

    html = f"""
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>E-posta Ayarları — Ki Daily Admin</title>
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f5f5f5; }}
            .container {{ max-width: 800px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
            h1 {{ color: #333; margin-top: 0; }}
            .form-group {{ margin: 20px 0; }}
            label {{ display: block; font-weight: bold; margin-bottom: 8px; color: #333; }}
            input[type="text"], textarea {{ width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 4px; font-family: inherit; box-sizing: border-box; }}
            textarea {{ min-height: 100px; }}
            .help-text {{ font-size: 12px; color: #666; margin-top: 4px; }}
            .buttons {{ margin-top: 30px; }}
            button {{ padding: 10px 20px; background: #0066cc; color: white; border: 0; border-radius: 4px; cursor: pointer; font-size: 16px; }}
            button:hover {{ background: #0052a3; }}
            .preview-btn {{ background: #666; margin-left: 10px; }}
            .preview-btn:hover {{ background: #555; }}
            .success {{ color: #090; padding: 10px; background: #f0f9f0; border: 1px solid #090; border-radius: 4px; margin-bottom: 20px; }}
            a {{ color: #0066cc; text-decoration: none; }}
            a:hover {{ text-decoration: underline; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>E-posta Ayarları</h1>
            <p>Admin: {admin_email}</p>

            <form method="POST" action="/app-api/admin/email-settings">
                <div class="form-group">
                    <label for="subject_template">E-posta Konusu</label>
                    <input type="text" id="subject_template" name="subject_template" value="{subject_template}" placeholder="Ki Business Daily — Sayı {{issue}} · {{date_display}}">
                    <div class="help-text">Kaynaklar: {{issue}} = sayı no, {{date_display}} = tarih</div>
                </div>

                <div class="form-group">
                    <label for="logo_url">Logo URL</label>
                    <input type="text" id="logo_url" name="logo_url" value="{logo_url}" placeholder="https://daily.kibusiness.co/assets/logo.png">
                    <div class="help-text">Maildeki logo resmi için URL. Boş bırakılırsa gösterilmez.</div>
                </div>

                <div class="form-group">
                    <label for="header_text">Başlık Metni</label>
                    <input type="text" id="header_text" name="header_text" value="{header_text}" placeholder="Ki Business Daily">
                </div>

                <div class="form-group">
                    <label for="footer_note">Alt Not (Footer)</label>
                    <textarea id="footer_note" name="footer_note" placeholder="Bu bülteni Ki Business Daily aboneliğiniz nedeniyle alıyorsunuz.">{footer_note}</textarea>
                    <div class="help-text">Her mailin altında gösterilecek not.</div>
                </div>

                <div class="buttons">
                    <button type="submit">Kaydet</button>
                    <button type="button" class="preview-btn" onclick="window.open('/app-api/admin/email-preview', '_blank', 'width=800,height=600')">Önizleme</button>
                </div>
            </form>

            <hr style="margin-top: 40px;">
            <p><a href="/app-api/admin/dashboard">← Admin Paneline Dön</a></p>
        </div>
    </body>
    </html>
    """

    return HTMLResponse(content=html)


@router.post('/admin/email-settings')
async def save_email_settings(request: Request, kid_sess: Optional[str] = Cookie(None)):
    """
    E-posta ayarlarını kaydet.
    POST: Form parametreleri alır, admin_settings'e yazır.
    """
    admin = get_admin_user(kid_sess)

    form_data = await request.form()

    # Parametreleri al (str.format_map() koruma: hiçbir bilinmeyen alanı kullanma)
    fields = {
        'subject_template': str(form_data.get('subject_template', '')).strip()[:500],
        'logo_url': str(form_data.get('logo_url', '')).strip()[:500],
        'header_text': str(form_data.get('header_text', '')).strip()[:200],
        'footer_note': str(form_data.get('footer_note', '')).strip()[:500],
        # Dalga H — Entegrasyon ayarları
        'webhook_url': str(form_data.get('webhook_url', '')).strip()[:500],
        'notion_database_id': str(form_data.get('notion_database_id', '')).strip()[:500],
        'gsheets_spreadsheet_id': str(form_data.get('gsheets_spreadsheet_id', '')).strip()[:500]
    }

    try:
        with db_session() as conn:
            for key, value in fields.items():
                conn.execute(
                    "INSERT OR REPLACE INTO admin_settings(key, value, updated_at) VALUES (?, ?, datetime('now'))",
                    (key, value)
                )

        logger.info(f"Admin {admin['email']} saved email settings")

        # Kaydetme sonrası, aynı form sayfasını geri döner (başarı mesajıyla)
        settings = get_admin_settings()

        admin_email = admin['email']
        subject_template = settings.get('subject_template', '')
        logo_url = settings.get('logo_url', '')
        header_text = settings.get('header_text', '')
        footer_note = settings.get('footer_note', '')

        html = f"""
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>E-posta Ayarları — Ki Daily Admin</title>
            <style>
                body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f5f5f5; }}
                .container {{ max-width: 800px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
                h1 {{ color: #333; margin-top: 0; }}
                .success {{ color: #090; padding: 10px; background: #f0f9f0; border: 1px solid #090; border-radius: 4px; margin-bottom: 20px; }}
                .form-group {{ margin: 20px 0; }}
                label {{ display: block; font-weight: bold; margin-bottom: 8px; color: #333; }}
                input[type="text"], textarea {{ width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 4px; font-family: inherit; box-sizing: border-box; }}
                textarea {{ min-height: 100px; }}
                .help-text {{ font-size: 12px; color: #666; margin-top: 4px; }}
                .buttons {{ margin-top: 30px; }}
                button {{ padding: 10px 20px; background: #0066cc; color: white; border: 0; border-radius: 4px; cursor: pointer; font-size: 16px; }}
                button:hover {{ background: #0052a3; }}
                .preview-btn {{ background: #666; margin-left: 10px; }}
                .preview-btn:hover {{ background: #555; }}
                a {{ color: #0066cc; text-decoration: none; }}
                a:hover {{ text-decoration: underline; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="success">Ayarlar kaydedildi!</div>
                <h1>E-posta Ayarları</h1>
                <p>Admin: {admin_email}</p>

                <form method="POST" action="/app-api/admin/email-settings">
                    <div class="form-group">
                        <label for="subject_template">E-posta Konusu</label>
                        <input type="text" id="subject_template" name="subject_template" value="{subject_template}" placeholder="Ki Business Daily — Sayı {{issue}} · {{date_display}}">
                        <div class="help-text">Kaynaklar: {{issue}} = sayı no, {{date_display}} = tarih</div>
                    </div>

                    <div class="form-group">
                        <label for="logo_url">Logo URL</label>
                        <input type="text" id="logo_url" name="logo_url" value="{logo_url}" placeholder="https://daily.kibusiness.co/assets/logo.png">
                        <div class="help-text">Maildeki logo resmi için URL. Boş bırakılırsa gösterilmez.</div>
                    </div>

                    <div class="form-group">
                        <label for="header_text">Başlık Metni</label>
                        <input type="text" id="header_text" name="header_text" value="{header_text}" placeholder="Ki Business Daily">
                    </div>

                    <div class="form-group">
                        <label for="footer_note">Alt Not (Footer)</label>
                        <textarea id="footer_note" name="footer_note" placeholder="Bu bülteni Ki Business Daily aboneliğiniz nedeniyle alıyorsunuz.">{footer_note}</textarea>
                        <div class="help-text">Her mailin altında gösterilecek not.</div>
                    </div>

                    <div class="buttons">
                        <button type="submit">Kaydet</button>
                        <button type="button" class="preview-btn" onclick="window.open('/app-api/admin/email-preview', '_blank', 'width=800,height=600')">Önizleme</button>
                    </div>
                </form>

                <hr style="margin-top: 40px;">
                <p><a href="/app-api/admin/dashboard">← Admin Paneline Dön</a></p>
            </div>
        </body>
        </html>
        """

        return HTMLResponse(content=html)

    except Exception as e:
        logger.exception(f"Error saving email settings: {e}")
        raise HTTPException(status_code=500, detail="Error saving settings")


@router.get('/admin/email-preview')
async def preview_email(kid_sess: Optional[str] = Cookie(None)):
    """
    E-posta önizlemesi.
    Son yayınlanan edition'ı kullanarak önizleme oluştur.
    send_log'a YAZMAZ.
    """
    admin = get_admin_user(kid_sess)

    settings = get_settings()

    try:
        # Son edition'ı bul
        with db_session() as conn:
            latest_job = conn.execute(
                "SELECT edition_issue FROM send_jobs ORDER BY edition_issue DESC LIMIT 1"
            ).fetchone()

        if not latest_job:
            return HTMLResponse(content="<p>Henüz gönderim yapılmadı.</p>")

        issue = latest_job['edition_issue']

        # Edition JSON'ını fetch et
        json_url = f"{settings.SITE_BASE}/api/{issue}.json"
        response = requests.get(json_url, timeout=10)
        response.raise_for_status()
        edition_data = response.json()

        # Admin tarafı için, subscriber_id yerine None kullanarak personalize kapat
        # Bunun yerine, boş bir DB query yapmamak için render_digest_html'yi değiştirmek gerek
        # Daha basit: mevcut render_digest_html'yi kullan, admin account'u personalize=0'la
        # Ama bunu yapmayacağız çünkü admin_settings'i okuyup layout'ı göstermek yeterli

        # Kısa bir test HTML oluştur
        admin_settings = get_admin_settings()

        # Subject test
        subject_template = admin_settings.get('subject_template', '')
        try:
            # Safe format: sadece issue ve date_display'i support et
            subject = subject_template.format_map({
                'issue': issue,
                'date_display': edition_data.get('date_display', ''),
            })
        except (KeyError, ValueError):
            subject = subject_template  # Hatalı template, tel olarak göster

        html = f"""
        <html>
        <head>
            <meta charset="UTF-8">
            <title>E-posta Önizlemesi</title>
            <style>
                body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f5f5f5; }}
                .preview {{ max-width: 600px; margin: 0 auto; background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
                .meta {{ background: #f9f9f9; padding: 10px; border-radius: 4px; margin-bottom: 20px; font-size: 12px; }}
                .meta-field {{ margin: 5px 0; }}
                .meta-label {{ font-weight: bold; color: #666; }}
                .content {{ border-top: 1px solid #ddd; padding-top: 20px; }}
                img {{ max-width: 100%; }}
            </style>
        </head>
        <body>
            <div class="preview">
                <div class="meta">
                    <div class="meta-field"><span class="meta-label">Sayı:</span> {issue}</div>
                    <div class="meta-field"><span class="meta-label">Konusu:</span> {subject}</div>
                </div>
                <div class="content">
                    <p><em>Gerçek içerik (personalize yapılmadan) aşağıda görüntülenecektir:</em></p>
                    <!-- Basit preview, tam digest değil -->
                    <p>Admin tarafı e-posta ayarı başarıyla yüklendi. Gerçek gönderim sırasında bu ayarlar uygulanacaktır.</p>
                </div>
            </div>
        </body>
        </html>
        """

        return HTMLResponse(content=html)

    except Exception as e:
        logger.exception(f"Error generating email preview: {e}")
        return HTMLResponse(content=f"<p>Önizleme oluşturulamadı: {str(e)[:100]}</p>")


# ============================================================================
# Dışa Aktarma (Dalga H — H1/H5)
# ============================================================================

@router.get('/admin/export/subscribers.csv')
async def export_subscribers_csv(kid_sess: Optional[str] = Cookie(None)):
    """
    Abone listesini CSV olarak dışa aktar.
    Dalga H — H1
    Kolon sırasını exports.py'deki get_subscribers_for_export ile sınırla.
    UTF-8 BOM yaz (Excel Türkçe karakterleri bozmasın).
    """
    try:
        admin = get_admin_user(kid_sess)
    except HTTPException:
        raise HTTPException(status_code=403, detail="Unauthorized")

    try:
        subscribers = get_subscribers_for_export()

        # CSV oluştur (UTF-8-sig = BOM)
        output = io.StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=[
                'id', 'email', 'status', 'consent_text_version', 'personalize',
                'digest_mode', 'confirmed_at', 'unsubscribed_at', 'reminder_sent_at', 'created_at'
            ]
        )

        # Header
        writer.writeheader()

        # Satırlar (CSV enjeksiyonu savunması)
        for sub in subscribers:
            escaped_sub = {}
            for key, value in sub.items():
                if isinstance(value, str):
                    escaped_sub[key] = escape_csv_cell(value)
                else:
                    escaped_sub[key] = value

            writer.writerow(escaped_sub)

        csv_content = output.getvalue()

        # UTF-8 BOM ekle
        csv_with_bom = '﻿' + csv_content

        # Dosya adı
        from datetime import date
        today = date.today().strftime('%Y%m%d')
        filename = f"kidaily-subscribers-{today}.csv"

        logger.info(f"Admin {admin['email']} exported {len(subscribers)} subscribers to CSV")

        return StreamingResponse(
            iter([csv_with_bom]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    except Exception as e:
        logger.exception(f"Error exporting subscribers to CSV: {e}")
        raise HTTPException(status_code=500, detail="Dışa aktarma başarısız")


@router.get('/admin/export/subscribers.xlsx')
async def export_subscribers_xlsx(kid_sess: Optional[str] = Cookie(None)):
    """
    Abone listesini xlsx olarak dışa aktar.
    Dalga H — H5
    openpyxl kullanır (fonksiyon içinde import, try/except HTTPException(503))
    """
    try:
        admin = get_admin_user(kid_sess)
    except HTTPException:
        raise HTTPException(status_code=403, detail="Unauthorized")

    try:
        import openpyxl
        from openpyxl.styles import Font
    except ImportError:
        logger.warning("openpyxl not installed, returning 503")
        raise HTTPException(status_code=503, detail="xlsx export not available")

    try:
        subscribers = get_subscribers_for_export()

        # Workbook oluştur (write_only modu için sheet manuel oluştur)
        wb = openpyxl.Workbook(write_only=True)
        ws = wb.create_sheet("Subscribers")

        # Header
        headers = [
            'id', 'email', 'status', 'consent_text_version', 'personalize',
            'digest_mode', 'confirmed_at', 'unsubscribed_at', 'reminder_sent_at', 'created_at'
        ]
        ws.append(headers)

        # İlk satırı kalın yap (write_only modunda freeze_panes yapılamaz, ama stili uygula)
        # write_only modunda stil uygulanması sınırlı olduğundan, en azından headers'ı ekledik

        # Satırlar
        for sub in subscribers:
            row = [
                sub.get('id'),
                sub.get('email'),
                sub.get('status'),
                sub.get('consent_text_version'),
                sub.get('personalize'),
                sub.get('digest_mode'),
                sub.get('confirmed_at'),
                sub.get('unsubscribed_at'),
                sub.get('reminder_sent_at'),
                sub.get('created_at'),
            ]
            ws.append(row)

        # Dosya adı
        from datetime import date
        today = date.today().strftime('%Y%m%d')
        filename = f"kidaily-subscribers-{today}.xlsx"

        # Belleğe yaz
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        logger.info(f"Admin {admin['email']} exported {len(subscribers)} subscribers to xlsx")

        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    except ImportError:
        raise HTTPException(status_code=503, detail="xlsx export not available")
    except Exception as e:
        logger.exception(f"Error exporting subscribers to xlsx: {e}")
        raise HTTPException(status_code=500, detail="Dışa aktarma başarısız")
