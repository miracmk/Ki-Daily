"""
Admin dashboard (Dalga D — Alt-bölüm 2)
Requires is_admin=1 session flag.
Dalga E'de e-posta ayarı paneli + scroll/dwell özeti eklendi.
"""
import logging
import requests
import csv
import io
import json
import os
from typing import Optional
from fastapi import APIRouter, HTTPException, Cookie, Response, Request, BackgroundTasks, UploadFile, File
from fastapi.responses import HTMLResponse, StreamingResponse
from datetime import datetime, timedelta
from urllib.parse import urlencode
from pydantic import BaseModel
from typing import Literal

from ..config import get_settings
from ..db import db_session
from .send import get_admin_settings, render_digest_html
from ..exports import get_subscribers_for_export, escape_csv_cell, EXPORT_COLUMNS
from ..roles import ROLES, normalize_role, role_label, has_at_least
from .subs import CONSENT_TEXT_VERSION

IMPORT_MAX_ROWS = 5000

logger = logging.getLogger(__name__)
router = APIRouter()


def _require_role(kid_sess: Optional[str], minimum: str) -> dict:
    """
    Ortak oturum+yetki doğrulama. KARAR HER ZAMAN `subscribers.role`'den verilir
    (session.role/is_admin sadece login anının bir kopyasıdır ve bir admin
    D2'de birinin rolünü sonradan değiştirirse — kullanıcı yeniden login olana
    kadar — stale kalabilir; bu yüzden yetki kontrolünde asla kullanılmaz).
    """
    if not kid_sess:
        raise HTTPException(status_code=403, detail="Unauthorized")
    with db_session() as conn:
        session = conn.execute(
            "SELECT subscriber_id FROM sessions WHERE id = ? AND expires_at > datetime('now')",
            (kid_sess,)
        ).fetchone()
        if not session:
            raise HTTPException(status_code=403, detail="Unauthorized")
        subscriber = conn.execute(
            "SELECT id, email, role FROM subscribers WHERE id = ?", (session['subscriber_id'],)
        ).fetchone()
        if not subscriber or not has_at_least(subscriber['role'], minimum):
            raise HTTPException(status_code=403, detail="Unauthorized")
        return {
            'subscriber_id': subscriber['id'], 'email': subscriber['email'],
            'role': normalize_role(subscriber['role']), 'is_admin': 1 if subscriber['role'] == 'admin' else 0,
        }


def get_admin_user(kid_sess: Optional[str] = None) -> dict:
    """Verify session and return admin user info. Raises 403 if not authenticated or not admin."""
    try:
        return _require_role(kid_sess, 'admin')
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error verifying admin session: {e}")
        raise HTTPException(status_code=403, detail="Unauthorized")


def get_editor_user(kid_sess: Optional[str] = None) -> dict:
    """D6 — Editör VEYA admin oturumu doğrular (subscribers.role >= 'editor')."""
    try:
        return _require_role(kid_sess, 'editor')
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error verifying editor session: {e}")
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
        "TR", "USA", "UK", "EU", "DE", "FR", "MNE", "RS", "RU", "ASIA", "UAE_MENA", "LATAM",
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
                    <a href="/app-api/admin/subscribers" style="padding:8px 14px;background:#7a1f1f;color:#fff;border-radius:4px;text-decoration:none;font-size:13px;">Aboneler / Rol Yönetimi</a>
                    <a href="/app-api/admin/demographics" style="padding:8px 14px;background:#7a1f1f;color:#fff;border-radius:4px;text-decoration:none;font-size:13px;">Demografik Analiz</a>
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
async def preview_email(view_as_role: str = "", kid_sess: Optional[str] = Cookie(None)):
    """
    E-posta önizlemesi.
    Son yayınlanan edition'ı kullanarak önizleme oluştur.
    send_log'a YAZMAZ.

    D5 (madde 9) — ?view_as_role=newsletter|kbd|editor|admin ile "abone gözünden gör"
    simülasyonu: hangi role_label/CTA/editör şeridinin gittiğini admin görebilir.
    """
    admin = get_admin_user(kid_sess)
    simulated_role = view_as_role if view_as_role in ROLES else None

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

        # GERÇEK digest şablonunu, GERÇEK içerikle render et (send_log'a yazmadan,
        # mail göndermeden). subscriber_id=None → personalize/digest_mode kapalı,
        # tam ("full") içerik gösterilir — admin ne gittiğini tam görsün.
        html = render_digest_html(edition_data, subscriber_id=None, edition_issue=issue, role_override=simulated_role)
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
        writer = csv.DictWriter(output, fieldnames=EXPORT_COLUMNS)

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
        headers = list(EXPORT_COLUMNS)
        ws.append(headers)

        # İlk satırı kalın yap (write_only modunda freeze_panes yapılamaz, ama stili uygula)
        # write_only modunda stil uygulanması sınırlı olduğundan, en azından headers'ı ekledik

        # Satırlar
        for sub in subscribers:
            ws.append([sub.get(col) for col in EXPORT_COLUMNS])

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


# ============================================================================
# D2 — Abone listesi + satır bazlı rol yönetimi + denetim kaydı
# ============================================================================

class RoleChangeRequest(BaseModel):
    role: Literal["newsletter", "kbd", "editor", "admin"]
    reason: Optional[str] = None


def _query_subscribers(conn, page: int, per_page: int, q: str, role_filter: str):
    where = []
    params: list = []
    if q:
        where.append("(email LIKE ? OR first_name LIKE ? OR last_name LIKE ?)")
        like = f"%{q}%"
        params += [like, like, like]
    if role_filter and role_filter in ROLES:
        where.append("role = ?")
        params.append(role_filter)
    where_sql = f"WHERE {' AND '.join(where)}" if where else ""

    total = conn.execute(
        f"SELECT COUNT(*) as cnt FROM subscribers {where_sql}", params
    ).fetchone()['cnt']

    rows = conn.execute(
        f"""SELECT id, email, first_name, last_name, status, role, created_at
              FROM subscribers {where_sql}
             ORDER BY id DESC LIMIT ? OFFSET ?""",
        params + [per_page, max(0, (page - 1) * per_page)]
    ).fetchall()

    return total, rows


@router.get('/admin/subscribers.json')
async def list_subscribers_json(
    page: int = 1, per_page: int = 50, q: str = "", role: str = "",
    kid_sess: Optional[str] = Cookie(None)
):
    """D2 — Abone listesi, JSON (tablo JS'i için)."""
    get_admin_user(kid_sess)
    per_page = max(1, min(per_page, 200))
    page = max(1, page)

    with db_session() as conn:
        total, rows = _query_subscribers(conn, page, per_page, q.strip(), role.strip())

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "items": [
            {
                "id": r["id"], "email": r["email"],
                "first_name": r["first_name"] or "", "last_name": r["last_name"] or "",
                "status": r["status"], "role": normalize_role(r["role"]),
                "role_label": role_label(r["role"]), "created_at": r["created_at"],
            }
            for r in rows
        ],
    }


@router.get('/admin/subscribers')
async def list_subscribers_page(
    page: int = 1, per_page: int = 50, q: str = "", role: str = "",
    kid_sess: Optional[str] = Cookie(None)
):
    """D2 — Abone listesi + satır bazlı rol dropdown'u (sunucu-render HTML)."""
    admin = get_admin_user(kid_sess)
    per_page = max(1, min(per_page, 200))
    page = max(1, page)

    with db_session() as conn:
        total, rows = _query_subscribers(conn, page, per_page, q.strip(), role.strip())

    total_pages = max(1, (total + per_page - 1) // per_page)
    role_options = "".join(f'<option value="{r}">{role_label(r)}</option>' for r in ROLES)

    rows_html = ""
    for r in rows:
        name = f"{r['first_name'] or ''} {r['last_name'] or ''}".strip() or "—"
        current_role = normalize_role(r['role'])
        opts = "".join(
            f'<option value="{rl}"{" selected" if rl == current_role else ""}>{role_label(rl)}</option>'
            for rl in ROLES
        )
        rows_html += f"""
            <tr data-sub-id="{r['id']}">
                <td>{r['id']}</td>
                <td>{r['email']}</td>
                <td>{name}</td>
                <td>{r['status']}</td>
                <td>
                    <select class="role-select" data-sub-id="{r['id']}" data-current="{current_role}">
                        {opts}
                    </select>
                </td>
                <td><span class="role-save-msg" id="msg-{r['id']}"></span></td>
            </tr>
        """

    html = f"""
    <!DOCTYPE html>
    <html lang="tr">
    <head>
        <meta charset="UTF-8">
        <title>Aboneler / Rol Yönetimi — Ki Daily Admin</title>
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background:#f5f5f5; margin:0; padding:20px; }}
            .card {{ background:#fff; border-radius:8px; padding:20px; max-width:1100px; margin:0 auto 20px; box-shadow:0 1px 3px rgba(0,0,0,.1); }}
            h1 {{ font-size:20px; margin:0 0 4px; }}
            .back {{ font-size:13px; color:#0066cc; text-decoration:none; }}
            table {{ width:100%; border-collapse:collapse; margin-top:14px; font-size:13px; }}
            th, td {{ text-align:left; padding:8px 10px; border-bottom:1px solid #eee; }}
            th {{ color:#666; text-transform:uppercase; font-size:11px; letter-spacing:.04em; }}
            select.role-select {{ padding:4px 6px; border-radius:4px; border:1px solid #ccc; font-size:13px; }}
            .role-save-msg {{ font-size:12px; color:#0a0; }}
            .role-save-msg.err {{ color:#a00; }}
            .filters {{ display:flex; gap:10px; margin-top:10px; }}
            .filters input, .filters select {{ padding:6px 8px; border:1px solid #ccc; border-radius:4px; font-size:13px; }}
            .pager {{ margin-top:14px; font-size:13px; display:flex; gap:10px; align-items:center; }}
            .pager a {{ color:#0066cc; text-decoration:none; }}
        </style>
    </head>
    <body>
        <div class="card">
            <a href="/app-api/admin/dashboard" class="back">&larr; Dashboard'a dön</a>
            <h1>Aboneler / Rol Yönetimi</h1>
            <p style="color:#666;font-size:13px;">Toplam {total} abone. Rol değişiklikleri denetim kaydına ({total} kayıt değil, ayrı bir günlük) yazılır.</p>
        </div>

        <div class="card" id="import-card">
            <h1 style="font-size:16px">⬆ Abone İçe Aktarma (CSV)</h1>
            <p style="color:#666;font-size:13px;margin-top:0">
                Zaten onay vermiş bilinen bir abone listesini toplu ekle. Zorunlu kolon: <code>email</code>.
                İsteğe bağlı: <code>first_name, last_name, phone, address, role</code>. Var olan e-postalar
                güncellenir, yeni olanlar doğrudan <strong>aktif</strong> abone olarak eklenir (çift onay YOK).
            </p>
            <form id="import-form">
                <input type="file" id="import-file" name="file" accept=".csv" required>
                <button type="submit">İçe Aktar</button>
            </form>
            <div id="import-result" style="margin-top:12px;font-size:13px"></div>
        </div>

        <div class="card">
            <form class="filters" method="get">
                <input type="text" name="q" placeholder="E-posta / isim ara" value="{q}">
                <select name="role">
                    <option value="">Tüm roller</option>
                    {role_options}
                </select>
                <button type="submit">Filtrele</button>
            </form>
            <table>
                <thead>
                    <tr><th>ID</th><th>E-posta</th><th>Ad Soyad</th><th>Durum</th><th>Rol</th><th></th></tr>
                </thead>
                <tbody>
                    {rows_html}
                </tbody>
            </table>
            <div class="pager">
                <span>Sayfa {page} / {total_pages}</span>
                {f'<a href="?page={page-1}&per_page={per_page}&q={q}&role={role}">&larr; Önceki</a>' if page > 1 else ''}
                {f'<a href="?page={page+1}&per_page={per_page}&q={q}&role={role}">Sonraki &rarr;</a>' if page < total_pages else ''}
            </div>
        </div>
        <script>
        document.querySelectorAll('.role-select').forEach(function(sel){{
            sel.addEventListener('change', function(){{
                var subId = sel.getAttribute('data-sub-id');
                var newRole = sel.value;
                var msg = document.getElementById('msg-' + subId);
                msg.textContent = 'Kaydediliyor…';
                msg.classList.remove('err');
                fetch('/app-api/admin/subscribers/' + subId + '/role', {{
                    method: 'PUT',
                    headers: {{'Content-Type': 'application/json'}},
                    credentials: 'include',
                    body: JSON.stringify({{role: newRole}})
                }}).then(function(r){{
                    if (!r.ok) return r.json().then(function(e){{ throw new Error(e.detail || 'Hata'); }});
                    return r.json();
                }}).then(function(data){{
                    msg.textContent = 'Kaydedildi ✓';
                    sel.setAttribute('data-current', newRole);
                    setTimeout(function(){{ msg.textContent = ''; }}, 2500);
                }}).catch(function(e){{
                    msg.textContent = e.message || 'Hata';
                    msg.classList.add('err');
                    sel.value = sel.getAttribute('data-current');
                }});
            }});
        }});

        document.getElementById('import-form').addEventListener('submit', function(e){{
            e.preventDefault();
            var fileInput = document.getElementById('import-file');
            var resultEl = document.getElementById('import-result');
            if (!fileInput.files.length) return;
            var fd = new FormData();
            fd.append('file', fileInput.files[0]);
            resultEl.textContent = 'Yükleniyor…';
            resultEl.style.color = '#666';
            fetch('/app-api/admin/subscribers/import', {{
                method: 'POST', credentials: 'include', body: fd
            }}).then(function(r){{
                return r.json().then(function(data){{ return {{ ok: r.ok, data: data }}; }});
            }}).then(function(res){{
                if (!res.ok) throw new Error(res.data.detail || 'İçe aktarma başarısız');
                var d = res.data;
                resultEl.style.color = '#0a0';
                var msg = d.created + ' yeni, ' + d.updated + ' güncellendi, ' + d.skipped + ' atlandı.';
                if (d.errors && d.errors.length) {{
                    msg += ' Notlar: ' + d.errors.join(' · ');
                }}
                resultEl.textContent = msg;
                setTimeout(function(){{ location.reload(); }}, 1800);
            }}).catch(function(e){{
                resultEl.style.color = '#a00';
                resultEl.textContent = e.message || 'Hata';
            }});
        }});
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html)


@router.put('/admin/subscribers/{subscriber_id}/role')
async def update_subscriber_role(
    subscriber_id: int, req: RoleChangeRequest,
    kid_sess: Optional[str] = Cookie(None)
):
    """D2 — Bir abonenin rolünü değiştir. Admin kendi rolünü düşüremez (self-lockout koruması)."""
    admin = get_admin_user(kid_sess)

    if subscriber_id == admin['subscriber_id'] and req.role != 'admin':
        raise HTTPException(status_code=403, detail="Kendi admin rolünüzü düşüremezsiniz")

    try:
        with db_session() as conn:
            current = conn.execute(
                "SELECT role FROM subscribers WHERE id = ?", (subscriber_id,)
            ).fetchone()
            if not current:
                raise HTTPException(status_code=404, detail="Abone bulunamadı")

            old_role = normalize_role(current['role'])
            new_role = req.role
            if old_role == new_role:
                return {"ok": True, "old_role": old_role, "new_role": new_role, "unchanged": True}

            conn.execute(
                "UPDATE subscribers SET role = ?, updated_at = datetime('now') WHERE id = ?",
                (new_role, subscriber_id)
            )
            conn.execute(
                """INSERT INTO role_changes
                       (subscriber_id, old_role, new_role, changed_by, reason, source)
                   VALUES (?, ?, ?, ?, ?, 'admin_ui')""",
                (subscriber_id, old_role, new_role, admin['subscriber_id'], req.reason)
            )

        logger.info(
            f"Admin {admin['email']} changed role of subscriber {subscriber_id}: "
            f"{old_role} -> {new_role}"
        )
        return {"ok": True, "old_role": old_role, "new_role": new_role}

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error updating role for subscriber {subscriber_id}: {e}")
        raise HTTPException(status_code=500, detail="Rol güncelleme hatası")


@router.post('/admin/subscribers/import')
async def import_subscribers_csv(
    file: UploadFile = File(...),
    kid_sess: Optional[str] = Cookie(None),
):
    """
    Toplu abone içe aktarma (CSV) — owner talebi (2026-09-06), "upgrade" bölümü.
    Beklenen başlıklar EXPORT_COLUMNS'un bir alt kümesi olabilir; TEK ZORUNLU
    kolon 'email'. Var olan e-posta güncellenir (boş olmayan alanlar), yoksa
    doğrudan status='active' ile eklenir — bu ZATEN onay vermiş bilinen bir
    listenin toplu aktarımı olduğu varsayılır, çift-onay akışı ATLANIR.
    """
    admin = get_admin_user(kid_sess)

    if not file.filename or not file.filename.lower().endswith('.csv'):
        raise HTTPException(status_code=400, detail="Sadece .csv dosyası kabul edilir")

    raw = await file.read()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Dosya UTF-8 formatında değil")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or 'email' not in [f.strip().lower() for f in reader.fieldnames]:
        raise HTTPException(status_code=400, detail="CSV başlığında 'email' kolonu zorunlu")

    # Başlıkları normalize et (büyük/küçük harf ve boşluk toleransı)
    field_map = {f.strip().lower(): f for f in reader.fieldnames}

    def _get(row: dict, key: str) -> Optional[str]:
        src = field_map.get(key)
        if not src:
            return None
        val = (row.get(src) or "").strip()
        return val or None

    created = updated = skipped = 0
    errors: list[str] = []
    valid_roles = set(ROLES)

    with db_session() as conn:
        for i, row in enumerate(reader, start=2):  # satır 1 = header
            if i - 1 > IMPORT_MAX_ROWS:
                errors.append(f"Satır {i}: {IMPORT_MAX_ROWS} satır sınırı aşıldı, kalan satırlar atlandı")
                break
            email = _get(row, 'email')
            if not email or '@' not in email:
                skipped += 1
                errors.append(f"Satır {i}: geçersiz/boş e-posta, atlandı")
                continue
            email = email.lower()

            first_name = _get(row, 'first_name')
            last_name = _get(row, 'last_name')
            phone = _get(row, 'phone')
            address = _get(row, 'address')
            role = _get(row, 'role')
            if role and role not in valid_roles:
                errors.append(f"Satır {i}: bilinmeyen rol '{role}', 'newsletter' olarak bırakıldı")
                role = None

            try:
                existing = conn.execute(
                    "SELECT id FROM subscribers WHERE email = ?", (email,)
                ).fetchone()
                if existing:
                    conn.execute(
                        """UPDATE subscribers SET
                               first_name = COALESCE(?, first_name),
                               last_name = COALESCE(?, last_name),
                               phone = COALESCE(?, phone),
                               address = COALESCE(?, address),
                               role = COALESCE(?, role),
                               updated_at = datetime('now')
                             WHERE id = ?""",
                        (first_name, last_name, phone, address, role, existing['id'])
                    )
                    updated += 1
                else:
                    conn.execute(
                        """INSERT INTO subscribers
                               (email, status, consent_text_version,
                                first_name, last_name, phone, address, role, confirmed_at)
                           VALUES (?, 'active', ?, ?, ?, ?, ?, ?, datetime('now'))""",
                        (email, CONSENT_TEXT_VERSION, first_name, last_name, phone, address,
                         role or 'newsletter')
                    )
                    created += 1
            except Exception as e:
                skipped += 1
                errors.append(f"Satır {i}: {e}")

    logger.info(
        f"Admin {admin['email']} CSV içe aktarımı: {created} yeni, {updated} güncellendi, {skipped} atlandı"
    )
    return {
        "ok": True, "created": created, "updated": updated, "skipped": skipped,
        "errors": errors[:50],  # yanıtı şişirmesin
    }


@router.get('/admin/role-changes')
async def list_role_changes(
    subscriber_id: Optional[int] = None, limit: int = 100,
    kid_sess: Optional[str] = Cookie(None)
):
    """D2 — Rol değişikliği denetim kaydı."""
    get_admin_user(kid_sess)
    limit = max(1, min(limit, 500))

    where = "WHERE rc.subscriber_id = ?" if subscriber_id else ""
    params = [subscriber_id] if subscriber_id else []

    with db_session() as conn:
        rows = conn.execute(
            f"""SELECT rc.id, rc.subscriber_id, s.email as subscriber_email,
                       rc.old_role, rc.new_role, rc.reason, rc.source, rc.created_at,
                       a.email as changed_by_email
                  FROM role_changes rc
                  LEFT JOIN subscribers s ON s.id = rc.subscriber_id
                  LEFT JOIN subscribers a ON a.id = rc.changed_by
                 {where}
                 ORDER BY rc.created_at DESC LIMIT ?""",
            params + [limit]
        ).fetchall()

    return {"items": [dict(r) for r in rows]}


# ============================================================================
# D6 (madde 4, hafifletilmiş) — Editöryel "yayından kaldır/düzelt" overlay
#
# Yayın ÖNCESİ onay kuyruğu YERİNE, yayın SONRASI editöryel kontrol: build.py'nin
# "üret→anında yayınla" ana akışına (Hermes pipeline ile sıkı entegre) dokunmadan,
# editör bir sonraki build'de (veya istemci-tarafı kontrol ile anında) makaleyi
# gizleyebilir/not düşebilir. Overrides hem DB'de hem `api/data/editorial_overrides.json`
# dosyasında tutulur — generator (host'ta çalışır) o dosyayı best-effort okur.
# ============================================================================

def _overrides_json_path() -> str:
    settings = get_settings()
    return os.path.join(os.path.dirname(settings.DB_PATH), 'editorial_overrides.json')


def _rewrite_overrides_json(conn) -> None:
    rows = conn.execute(
        "SELECT article_slug, action, note FROM editorial_overrides"
    ).fetchall()
    data = {r['article_slug']: {'action': r['action'], 'note': r['note']} for r in rows}
    try:
        with open(_overrides_json_path(), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"editorial_overrides.json yazılamadı: {e}")


class EditorOverrideRequest(BaseModel):
    article_slug: str
    action: Literal["hide", "correct"] = "hide"
    note: Optional[str] = None


@router.get('/editor/overrides')
async def list_editor_overrides(kid_sess: Optional[str] = Cookie(None)):
    """D6 — Mevcut editöryel gizleme/düzeltme kayıtları (editör+)."""
    get_editor_user(kid_sess)
    with db_session() as conn:
        rows = conn.execute(
            "SELECT article_slug, action, note, created_at FROM editorial_overrides ORDER BY created_at DESC"
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post('/editor/overrides')
async def create_editor_override(req: EditorOverrideRequest, kid_sess: Optional[str] = Cookie(None)):
    """D6 — Bir makaleyi yayından gizle veya düzeltme notu ekle (editör+)."""
    editor = get_editor_user(kid_sess)
    if not all(c.isalnum() or c in '-_' for c in req.article_slug):
        raise HTTPException(status_code=400, detail="Geçersiz slug")

    with db_session() as conn:
        conn.execute(
            """INSERT INTO editorial_overrides (article_slug, action, note, created_by)
               VALUES (?, ?, ?, ?)
               ON CONFLICT (article_slug) DO UPDATE SET
                   action=excluded.action, note=excluded.note,
                   created_by=excluded.created_by, updated_at=datetime('now')""",
            (req.article_slug, req.action, req.note, editor['subscriber_id'])
        )
        _rewrite_overrides_json(conn)

    logger.info(f"Editor {editor['email']} set override on {req.article_slug}: {req.action}")
    return {"ok": True}


@router.delete('/editor/overrides/{article_slug}')
async def delete_editor_override(article_slug: str, kid_sess: Optional[str] = Cookie(None)):
    """D6 — Gizleme/düzeltme kaydını kaldır (editör+)."""
    get_editor_user(kid_sess)
    with db_session() as conn:
        conn.execute("DELETE FROM editorial_overrides WHERE article_slug = ?", (article_slug,))
        _rewrite_overrides_json(conn)
    return {"ok": True}


@router.get('/internal/editorial-overrides.json')
async def public_editorial_overrides():
    """
    D6 — Herkese açık, salt-okunur. `base.html`'in istemci tarafında gizlenen
    makaleleri anında (bir sonraki build'i beklemeden) fark etmesi için.
    """
    try:
        with db_session() as conn:
            rows = conn.execute(
                "SELECT article_slug, action, note FROM editorial_overrides"
            ).fetchall()
        return {r['article_slug']: {'action': r['action'], 'note': r['note']} for r in rows}
    except Exception as e:
        logger.exception(f"Error fetching editorial overrides: {e}")
        return {}


# ============================================================================
# D6 (madde 13, hafifletilmiş) — E-posta tabanlı konu uyarısı
# Gerçek push/WebSocket YOK (Celery/Redis yasak) — generator, build sonrası bu
# endpoint'i çağırır, BackgroundTasks ile abone başına en fazla 3 makalelik
# tek bir e-posta gönderilir (20 saatte bir aynı konuda tekrar gönderilmez).
# ============================================================================

class TopicAlertArticle(BaseModel):
    slug: str
    headline: str
    bolge: Optional[str] = None
    url: str


class TopicAlertRequest(BaseModel):
    edition_issue: int
    articles: list[TopicAlertArticle]


def _send_topic_alerts(edition_issue: int, articles: list):
    from ..mailer import send_email

    by_bolge: dict = {}
    for a in articles:
        by_bolge.setdefault(a.bolge or 'Genel', []).append(a)

    with db_session() as conn:
        subscribers = conn.execute("""
            SELECT DISTINCT s.id, s.email, s.first_name
              FROM subscribers s
              JOIN subscriber_preferences sp ON sp.subscriber_id = s.id
             WHERE s.status = 'active' AND s.topic_alerts_enabled = 1
               AND sp.interest_level = 'want' AND sp.topic_key IN ({})
        """.format(','.join('?' * len(by_bolge))), list(by_bolge.keys())).fetchall()

        for sub in subscribers:
            recent = conn.execute(
                "SELECT 1 FROM topic_alert_log WHERE subscriber_id = ? AND sent_at > datetime('now', '-20 hours') LIMIT 1",
                (sub['id'],)
            ).fetchone()
            if recent:
                continue

            prefs = conn.execute(
                "SELECT topic_key FROM subscriber_preferences WHERE subscriber_id = ? AND interest_level = 'want'",
                (sub['id'],)
            ).fetchall()
            wanted = {p['topic_key'] for p in prefs}
            matched = []
            for bolge, arts in by_bolge.items():
                if bolge in wanted:
                    matched.extend(arts)
            matched = matched[:3]
            if not matched:
                continue

            items_html = "".join(
                f'<li><a href="{a.url}">{a.headline}</a></li>' for a in matched
            )
            html_body = f"""
            <h2>Takip Ettiğin Konularda Yeni Haberler</h2>
            <p>{sub['first_name'] or ''} merhaba, ilgilendiğin bölgelerde yeni haberler yayınlandı:</p>
            <ul>{items_html}</ul>
            <p><a href="https://daily.kibusiness.co/sayi/{edition_issue}.html">Sayı {edition_issue}'ı gör →</a></p>
            """
            try:
                if send_email(recipient=sub['email'], subject="Ki Business Daily — Takip Ettiğin Konularda Yeni Haberler", html_body=html_body):
                    conn.execute(
                        "INSERT INTO topic_alert_log (subscriber_id, topic_key, edition_issue) VALUES (?, ?, ?)",
                        (sub['id'], list(wanted & set(by_bolge.keys()))[0], edition_issue)
                    )
            except Exception as e:
                logger.warning(f"Topic alert gönderilemedi ({sub['email']}): {e}")


@router.post('/internal/topic-alert')
async def topic_alert(req: TopicAlertRequest, background_tasks: BackgroundTasks, request: Request):
    """D6 — generator, her build sonrası bu endpoint'i çağırır (X-Internal-Token header korumalı,
    /internal/edition-published ile aynı konvansiyon)."""
    settings = get_settings()
    if request.headers.get("X-Internal-Token") != settings.INTERNAL_TOKEN:
        raise HTTPException(status_code=403, detail="Unauthorized")

    background_tasks.add_task(_send_topic_alerts, req.edition_issue, req.articles)
    return {"ok": True}


# ============================================================================
# Demografik analiz (2026-09-05, owner talebi) — "hangi kitle neyle ilgileniyor"
# ============================================================================

GENDER_LABELS_TR = {'kadin': 'Kadın', 'erkek': 'Erkek', 'diger': 'Diğer',
                     'belirtmek_istemiyorum': 'Belirtmek istemiyorum', None: 'Belirtilmemiş', '': 'Belirtilmemiş'}


def _age_bucket(birth_date: Optional[str]) -> str:
    if not birth_date:
        return 'Belirtilmemiş'
    try:
        year = int(birth_date[:4])
        age = datetime.now().year - year
        if age < 18: return '<18'
        if age <= 24: return '18-24'
        if age <= 34: return '25-34'
        if age <= 44: return '35-44'
        if age <= 54: return '45-54'
        if age <= 64: return '55-64'
        return '65+'
    except Exception:
        return 'Belirtilmemiş'


@router.get('/admin/demographics')
async def demographics_page(kid_sess: Optional[str] = Cookie(None)):
    """
    Demografik dağılım + ilgi alanı çapraz tablosu. Sadece cinsiyet/doğum tarihi
    VERMİŞ ve en az bir 'want' tercihi olan aboneler tabloya girer (KVKK: veri
    vermeyenler zorla sınıflandırılmaz, 'Belirtilmemiş' grubunda toplanır).
    """
    admin = get_admin_user(kid_sess)

    with db_session() as conn:
        subs = conn.execute(
            "SELECT id, gender, birth_date FROM subscribers WHERE status IN ('active','pending')"
        ).fetchall()
        prefs = conn.execute(
            """SELECT subscriber_id, topic_type, topic_key FROM subscriber_preferences
                WHERE interest_level = 'want'"""
        ).fetchall()

    sub_meta = {}
    for s in subs:
        sub_meta[s['id']] = {
            'gender_label': GENDER_LABELS_TR.get(s['gender'], 'Belirtilmemiş'),
            'age_bucket': _age_bucket(s['birth_date']),
        }

    gender_counts: dict = {}
    age_counts: dict = {}
    for meta in sub_meta.values():
        gender_counts[meta['gender_label']] = gender_counts.get(meta['gender_label'], 0) + 1
        age_counts[meta['age_bucket']] = age_counts.get(meta['age_bucket'], 0) + 1

    # topic_key -> {gender_label: count}, topic_key -> {age_bucket: count}
    topic_gender: dict = {}
    topic_age: dict = {}
    topic_total: dict = {}
    for p in prefs:
        meta = sub_meta.get(p['subscriber_id'])
        if not meta:
            continue
        key = f"{p['topic_type']}:{p['topic_key']}"
        topic_total[key] = topic_total.get(key, 0) + 1
        topic_gender.setdefault(key, {})
        topic_gender[key][meta['gender_label']] = topic_gender[key].get(meta['gender_label'], 0) + 1
        topic_age.setdefault(key, {})
        topic_age[key][meta['age_bucket']] = topic_age[key].get(meta['age_bucket'], 0) + 1

    sorted_topics = sorted(topic_total.items(), key=lambda kv: kv[1], reverse=True)

    def _dist_html(d: dict) -> str:
        parts = sorted(d.items(), key=lambda kv: kv[1], reverse=True)
        return ", ".join(f"{k}: {v}" for k, v in parts)

    rows_html = "".join(
        f"""<tr>
            <td>{key.split(':', 1)[1]}</td>
            <td>{key.split(':', 1)[0]}</td>
            <td>{total}</td>
            <td style="font-size:12px">{_dist_html(topic_gender.get(key, {}))}</td>
            <td style="font-size:12px">{_dist_html(topic_age.get(key, {}))}</td>
        </tr>"""
        for key, total in sorted_topics
    )

    gender_summary = "".join(f"<li>{k}: <strong>{v}</strong></li>" for k, v in sorted(gender_counts.items(), key=lambda kv: -kv[1]))
    age_summary = "".join(f"<li>{k}: <strong>{v}</strong></li>" for k, v in sorted(age_counts.items(), key=lambda kv: -kv[1]))

    html = f"""
    <!DOCTYPE html>
    <html lang="tr">
    <head>
        <meta charset="UTF-8">
        <title>Demografik Analiz — Ki Daily Admin</title>
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background:#f5f5f5; margin:0; padding:20px; }}
            .card {{ background:#fff; border-radius:8px; padding:20px; max-width:1100px; margin:0 auto 20px; box-shadow:0 1px 3px rgba(0,0,0,.1); }}
            h1 {{ font-size:20px; margin:0 0 4px; }}
            .back {{ font-size:13px; color:#0066cc; text-decoration:none; }}
            table {{ width:100%; border-collapse:collapse; margin-top:14px; font-size:13px; }}
            th, td {{ text-align:left; padding:8px 10px; border-bottom:1px solid #eee; vertical-align:top; }}
            th {{ color:#666; text-transform:uppercase; font-size:11px; letter-spacing:.04em; }}
            ul {{ margin:8px 0 0; padding-left:18px; }}
            .two-col {{ display:flex; gap:20px; flex-wrap:wrap; }}
            .two-col > div {{ flex:1; min-width:200px; }}
        </style>
    </head>
    <body>
        <div class="card">
            <a href="/app-api/admin/dashboard" class="back">&larr; Dashboard'a dön</a>
            <h1>Demografik Analiz — Hangi Kitle Neyle İlgileniyor</h1>
            <p style="color:#666;font-size:13px;">Sadece cinsiyet/doğum tarihi belirtmiş ve en az bir "ilgileniyorum" tercihi olan aboneler ilgi alanı tablosuna dahildir.</p>
            <div class="two-col">
                <div><h3>Cinsiyet Dağılımı</h3><ul>{gender_summary or '<li>Veri yok</li>'}</ul></div>
                <div><h3>Yaş Grubu Dağılımı</h3><ul>{age_summary or '<li>Veri yok</li>'}</ul></div>
            </div>
        </div>
        <div class="card">
            <h2>İlgi Alanı × Demografi</h2>
            <table>
                <thead><tr><th>Konu</th><th>Tip</th><th>Toplam İlgi</th><th>Cinsiyet Dağılımı</th><th>Yaş Dağılımı</th></tr></thead>
                <tbody>{rows_html or '<tr><td colspan="5">Henüz yeterli veri yok.</td></tr>'}</tbody>
            </table>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html)
