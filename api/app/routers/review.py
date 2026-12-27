"""
Aylık tercih önerisi (Dalga C - Alt-bölüm 2)
"""
import logging
import json
from typing import Optional, Dict, List
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Response, Cookie, BackgroundTasks, Header
from pydantic import BaseModel

from ..config import get_settings
from ..db import db_session
from ..mailer import send_email
from ..tokens import create_token, verify_token

logger = logging.getLogger(__name__)
router = APIRouter()


# Öğrenci ağırlıkları
WEIGHT_EMAIL_CLICK = 3
WEIGHT_WEB_VIEW = 2
WEIGHT_EMAIL_OPEN = 0

# 2026-09-06 — DÜZELTME: bu liste hayaliydi (Türkiye/Rusya/Avrupa/Orta Doğu/
# Asya/Amerika/Afrika/Okyanusya/Genel), reading_events.topic_key'deki gerçek
# değerlerle HİÇ eşleşmiyordu — aylık öneri motoru bu yüzden her ay 0 "want"
# önerisi ve 9 uydurma bölge için "30 gün sıfır olay" "dont_want" önerisi
# üretiyordu. generator/taxonomy.py:BOLGE_ORDER ile AYNI (elle senkron,
# container generator/'ı göremiyor).
BOLGE_LIST = [
    "TR", "USA", "UK", "EU", "DE", "FR", "MNE", "RS", "RU", "ASIA", "UAE_MENA", "LATAM",
]


def calculate_recommendations(subscriber_id: int, conn) -> Optional[List[Dict]]:
    """
    Aylık tercih önerisi algoritması (PLAN_ABONE_SISTEMI.md §11).

    Tercihler:
    - email_click=3, web_view=2, email_open=0 ağırlık
    - toplam skor <5 → öneri yok
    - bölge payı >= %30 ve >= 3 olay → want
    - 30 gün sıfır olay → dont_want (explicit tercihle çelişmezse)
    - max 3 want + 2 dont_want
    """
    try:
        # Son 30 günün okuma olaylarını al
        thirty_days_ago = (datetime.utcnow() - timedelta(days=30)).isoformat()

        events = conn.execute(
            """
            SELECT
                topic_key,
                event_type,
                COUNT(*) as count
            FROM reading_events
            WHERE subscriber_id = ? AND occurred_at >= ? AND topic_key IS NOT NULL
            GROUP BY topic_key, event_type
            """,
            (subscriber_id, thirty_days_ago)
        ).fetchall()

        if not events:
            logger.info(f"No reading events for subscriber {subscriber_id} in last 30 days")
            return None

        # Bölge başına skor hesapla
        topic_scores = {}
        total_events = 0

        for event in events:
            topic = event['topic_key']
            event_type = event['event_type']
            count = event['count']

            if topic not in topic_scores:
                topic_scores[topic] = 0

            # Ağırlık uygula
            if event_type == 'email_click':
                topic_scores[topic] += count * WEIGHT_EMAIL_CLICK
            elif event_type == 'web_view':
                topic_scores[topic] += count * WEIGHT_WEB_VIEW
            elif event_type == 'email_open':
                topic_scores[topic] += count * WEIGHT_EMAIL_OPEN

            total_events += count

        total_score = sum(topic_scores.values())
        logger.info(f"Subscriber {subscriber_id}: total_score={total_score}, total_events={total_events}, topics={topic_scores}")

        # Toplam skor <5 ise öneri yok
        if total_score < 5:
            logger.info(f"Total score {total_score} < 5, no recommendations")
            return None

        # Mevcut explicit tercihlerini al
        explicit_prefs = conn.execute(
            "SELECT topic_key, interest_level FROM subscriber_preferences WHERE subscriber_id = ? AND source = 'explicit'",
            (subscriber_id,)
        ).fetchall()

        explicit_dict = {p['topic_key']: p['interest_level'] for p in explicit_prefs}

        # Öneriler oluştur
        recommendations = []

        # "want" önerileri (skor >= toplam_skor % 30 ve >= 3 olay)
        want_candidates = [
            (topic, score) for topic, score in topic_scores.items()
            if score >= (total_score * 0.30) and events  # % 30 eşiği
        ]

        # Kaç tane olay olması gerektiğini kontrol et
        for topic, score in want_candidates:
            # Toplam kaç olay geldi?
            topic_events = conn.execute(
                """
                SELECT COUNT(*) as count FROM reading_events
                WHERE subscriber_id = ? AND topic_key = ? AND occurred_at >= ?
                """,
                (subscriber_id, topic, thirty_days_ago)
            ).fetchone()

            if topic_events['count'] >= 3:
                # Explicit tercihle çelişip çelişmediğini kontrol et
                if topic in explicit_dict and explicit_dict[topic] == 'dont_want':
                    # Explicit tercih var ve dont_want, önerilmez
                    continue

                recommendations.append({
                    "topic_key": topic,
                    "interest_level": "want",
                    "reason": f"{topic_events['count']} olay, skor {score}"
                })

        # "dont_want" önerileri (30 gün sıfır olay)
        for topic in BOLGE_LIST:
            # Zaten want önerisi varsa atla
            if any(r['topic_key'] == topic and r['interest_level'] == 'want' for r in recommendations):
                continue

            topic_events = conn.execute(
                """
                SELECT COUNT(*) as count FROM reading_events
                WHERE subscriber_id = ? AND topic_key = ? AND occurred_at >= ?
                """,
                (subscriber_id, topic, thirty_days_ago)
            ).fetchone()

            if topic_events['count'] == 0:
                # 30 gün sıfır olay
                # Explicit tercihle çelişip çelişmediğini kontrol et
                if topic in explicit_dict:
                    # Explicit tercih var, önerilmez
                    continue

                # Zaten "dont_want" tercihimiz varsa önerilmez
                existing = conn.execute(
                    "SELECT interest_level FROM subscriber_preferences WHERE subscriber_id = ? AND topic_key = ?",
                    (subscriber_id, topic)
                ).fetchone()

                if existing and existing['interest_level'] == 'dont_want':
                    continue

                recommendations.append({
                    "topic_key": topic,
                    "interest_level": "dont_want",
                    "reason": "30 gün hiçbir olay yok"
                })

        # Max 3 want + 2 dont_want
        want_recs = [r for r in recommendations if r['interest_level'] == 'want'][:3]
        dont_want_recs = [r for r in recommendations if r['interest_level'] == 'dont_want'][:2]

        recommendations = want_recs + dont_want_recs

        if not recommendations:
            logger.info(f"No recommendations after filtering for subscriber {subscriber_id}")
            return None

        logger.info(f"Recommendations for subscriber {subscriber_id}: {recommendations}")
        return recommendations

    except Exception as e:
        logger.exception(f"Error calculating recommendations: {e}")
        return None


async def send_review_email_task(review_id: int, subscriber_id: int, token: str):
    """
    Arkaplan görev: Öneri maili gönder.
    """
    settings = get_settings()

    try:
        with db_session() as conn:
            review = conn.execute(
                "SELECT proposed_preferences FROM digest_optin_reviews WHERE id = ?",
                (review_id,)
            ).fetchone()

            subscriber = conn.execute(
                "SELECT email FROM subscribers WHERE id = ?",
                (subscriber_id,)
            ).fetchone()

            if not review or not subscriber:
                return

            proposed = json.loads(review['proposed_preferences'] or '[]')

            # Mail HTML oluştur
            callback_url = f"{settings.SITE_BASE}/app-api/oneri/{token}"

            html_body = f"""
            <html>
            <head>
                <meta charset="UTF-8">
                <title>Ki Business Daily - Tercih Önerisi</title>
            </head>
            <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;">
                <h2>Ki Business Daily - Tercih Önerisi</h2>
                <p>Geçen ay okuma alışkanlıklarınıza göre aşağıdaki tercih değişikliklerini öneriyoruz:</p>
            """

            for pref in proposed:
                level_text = "ilgi" if pref['interest_level'] == 'want' else "ilgi yok"
                html_body += f"<p>• <strong>{pref['topic_key']}</strong>: {level_text}</p>"

            html_body += f"""
                <p style="margin-top: 30px;">
                    <a href="{callback_url}" style="background-color: #0066cc; color: white; padding: 10px 20px; text-decoration: none; border-radius: 4px; display: inline-block;">Önerileri Kabul Et</a>
                </p>
                <p>Bu linke 7 gün içinde tıklamanız gerekir. Hiçbir şey yapmazsa bu e-posta otomatik olarak reddedilecektir.</p>
                <hr style="border: 0; border-top: 1px solid #ddd; margin: 20px 0;">
                <p style="font-size: 12px; color: #999;">Bu tercihler tamamen önerisidir ve istediğiniz zaman değiştirebilirsiniz.</p>
            </body>
            </html>
            """

            send_email(
                recipient=subscriber['email'],
                subject="Ki Business Daily — Tercih Önerisi",
                html_body=html_body
            )

            logger.info(f"Review email sent for review {review_id}")

    except Exception as e:
        logger.exception(f"Error sending review email: {e}")


@router.post("/internal/run-monthly-review")
async def run_monthly_review(
    background_tasks: BackgroundTasks,
    x_internal_token: Optional[str] = Header(None)
):
    """
    Aylık tercih önerisi işini çalıştır.
    Internal endpoint, X-Internal-Token zorunlu.
    """
    settings = get_settings()

    # Token kontrolü
    if not x_internal_token or x_internal_token != settings.INTERNAL_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")

    try:
        created = 0
        skipped = 0

        with db_session() as conn:
            # Tüm aktif aboneleri al
            subscribers = conn.execute(
                "SELECT id FROM subscribers WHERE status = 'active'"
            ).fetchall()

            for sub in subscribers:
                subscriber_id = sub['id']

                # Bu ay için zaten review var mı?
                now = datetime.utcnow()
                month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                month_end = month_start + timedelta(days=32)

                existing = conn.execute(
                    "SELECT id FROM digest_optin_reviews WHERE subscriber_id = ? AND created_at >= ? AND created_at < ?",
                    (subscriber_id, month_start.isoformat(), month_end.isoformat())
                ).fetchone()

                if existing:
                    skipped += 1
                    continue

                # Öneriler hesapla
                recommendations = calculate_recommendations(subscriber_id, conn)

                if not recommendations:
                    skipped += 1
                    continue

                # Review kaydı oluştur
                proposed_json = json.dumps(recommendations)
                token = create_token(
                    purpose='review',
                    subscriber_id=subscriber_id,
                    ttl_seconds=7 * 24 * 60 * 60  # 7 gün
                )

                cursor = conn.execute(
                    "INSERT INTO digest_optin_reviews (subscriber_id, status, proposed_preferences) VALUES (?, ?, ?)",
                    (subscriber_id, 'pending', proposed_json)
                )
                review_id = cursor.lastrowid

                # Arkaplan görevde maili gönder
                background_tasks.add_task(send_review_email_task, review_id, subscriber_id, token)

                created += 1
                logger.info(f"Review created for subscriber {subscriber_id}, review_id={review_id}")

        return {
            "ok": True,
            "created": created,
            "skipped": skipped
        }

    except Exception as e:
        logger.exception(f"Error running monthly review: {e}")
        raise HTTPException(status_code=500, detail="Error running review")


@router.get("/oneri/{token}")
async def review_page(token: str):
    """
    Öneri onay/red sayfası.
    Token doğrula, mevcut tercihlerle karşılaştırılan HTML döndür.
    """
    # Token doğrula
    token_data = verify_token(token, 'review')
    if not token_data:
        return HTTPException(status_code=400, detail="Geçersiz veya süresi dolmuş linki")

    subscriber_id = token_data['subscriber_id']

    try:
        with db_session() as conn:
            review = conn.execute(
                "SELECT id, status, proposed_preferences FROM digest_optin_reviews WHERE subscriber_id = ? ORDER BY created_at DESC LIMIT 1",
                (subscriber_id,)
            ).fetchone()

            if not review or review['status'] != 'pending':
                raise HTTPException(status_code=404, detail="Öneri bulunamadı veya zaten işlenmiş")

            proposed = json.loads(review['proposed_preferences'] or '[]')

            # HTML oluştur
            html = """
            <html>
            <head>
                <meta charset="UTF-8">
                <title>Ki Business Daily - Tercih Önerisi</title>
                <style>
                    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; }
                    h1 { color: #0066cc; }
                    .preference { margin: 15px 0; padding: 10px; border: 1px solid #ddd; border-radius: 4px; }
                    .want { background-color: #f0f8ff; border-left: 4px solid #28a745; }
                    .dont-want { background-color: #fff5f5; border-left: 4px solid #dc3545; }
                    button { padding: 10px 20px; margin: 5px; border: none; border-radius: 4px; cursor: pointer; font-size: 14px; }
                    .btn-accept { background-color: #28a745; color: white; }
                    .btn-reject { background-color: #dc3545; color: white; }
                </style>
            </head>
            <body>
                <h1>Ki Business Daily - Tercih Önerisi</h1>
                <p>Aşağıdaki tercih değişikliklerini kabul ediyor musunuz?</p>
                <form id="review-form" style="display: none;">
            """

            for pref in proposed:
                pref_class = 'want' if pref['interest_level'] == 'want' else 'dont-want'
                level_text = 'Evet, ilgili' if pref['interest_level'] == 'want' else 'Hayır, ilgili değil'

                html += f"""
                    <div class="preference {pref_class}">
                        <label>
                            <input type="checkbox" name="preferences" value="{pref['topic_key']}" checked>
                            <strong>{pref['topic_key']}</strong>: {level_text}
                        </label>
                    </div>
                """

            html += """
                    <div style="margin-top: 30px;">
                        <button class="btn-accept" type="submit">Önerileri Kabul Et</button>
                        <button class="btn-reject" type="button" onclick="rejectReview()">Reddet</button>
                    </div>
                </form>

                <script>
                    document.getElementById('review-form').style.display = 'block';

                    document.getElementById('review-form').onsubmit = async (e) => {
                        e.preventDefault();
                        const selected = Array.from(document.querySelectorAll('input[name="preferences"]:checked')).map(c => c.value);
                        const response = await fetch(window.location.href, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ accepted: true, preferences: selected })
                        });
                        if (response.ok) {
                            alert('Tercihler güncellenmiştir.');
                            window.location.href = '/';
                        } else {
                            alert('Hata: Tercihler güncellenemedi.');
                        }
                    };

                    function rejectReview() {
                        fetch(window.location.href, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ accepted: false })
                        }).then(response => {
                            if (response.ok) {
                                alert('Yorum reddedildi.');
                                window.location.href = '/';
                            }
                        });
                    }
                </script>
            </body>
            </html>
            """

            return html

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error loading review page: {e}")
        raise HTTPException(status_code=500, detail="Hata")


class ReviewAcceptRequest(BaseModel):
    accepted: bool = False
    preferences: Optional[List[str]] = None


@router.post("/oneri/{token}")
async def accept_review(
    token: str,
    req: ReviewAcceptRequest
):
    """
    Kullanıcı önerileri kabul veya reddet.
    """
    # Token doğrula
    token_data = verify_token(token, 'review')
    if not token_data:
        raise HTTPException(status_code=400, detail="Geçersiz veya süresi dolmuş linki")

    subscriber_id = token_data['subscriber_id']

    try:
        from ..privacy import ip_hash
        import os

        user_agent = os.environ.get('HTTP_USER_AGENT', '')
        ip_addr = os.environ.get('REMOTE_ADDR', '')

        accepted = req.get('accepted', False)
        selected_preferences = req.get('preferences', [])

        with db_session() as conn:
            review = conn.execute(
                "SELECT id, proposed_preferences FROM digest_optin_reviews WHERE subscriber_id = ? AND status = 'pending' ORDER BY created_at DESC LIMIT 1",
                (subscriber_id,)
            ).fetchone()

            if not review:
                raise HTTPException(status_code=404, detail="Öneri bulunamadı")

            # Review durumunu güncelle
            if accepted:
                proposed = json.loads(review['proposed_preferences'] or '[]')
                # Seçilenleri uygula
                accepted_prefs = [p for p in proposed if p['topic_key'] in selected_preferences]

                # Tercihler tablosuna ekle/güncelle
                for pref in accepted_prefs:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO subscriber_preferences
                        (subscriber_id, topic_type, topic_key, interest_level, source)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (subscriber_id, 'bolge', pref['topic_key'], pref['interest_level'], 'inferred')
                    )

                conn.execute(
                    "UPDATE digest_optin_reviews SET status = ?, accepted_preferences = ?, responded_at = datetime('now'), response_ip_hash = ?, response_user_agent = ? WHERE id = ?",
                    ('accepted', json.dumps(accepted_prefs), ip_hash(ip_addr), user_agent[:255], review['id'])
                )
            else:
                conn.execute(
                    "UPDATE digest_optin_reviews SET status = ?, responded_at = datetime('now'), response_ip_hash = ?, response_user_agent = ? WHERE id = ?",
                    ('rejected', ip_hash(ip_addr), user_agent[:255], review['id'])
                )

        return {"ok": True}

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error accepting review: {e}")
        raise HTTPException(status_code=500, detail="Hata")
