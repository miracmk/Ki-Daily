"""
D4 (madde 20) — Anonim/herkese açık uç noktalar.
Oturum GEREKTİRMEZ, subscriber_id filtrelemez. /me/reading-stats'ın (kişiye özel,
oturum gerektiren) global karşılığı.
"""
import logging
import time
import requests
import os
from fastapi import APIRouter

from ..db import db_session

logger = logging.getLogger(__name__)
router = APIRouter()

# Basit in-process TTL cache — Celery/Redis yok kuralına uygun, yeni bağımlılık yok.
# cache_key -> {"data": ..., "expires_at": ...}
_TRENDING_CACHE: dict = {}
_TRENDING_TTL_SECONDS = 60

# Dalga 2 — Canlı döviz barı.
# frankfurter.dev: anahtarsız, ücretsiz, rate-limit'siz, ECB referans kurları.
# NOT: RUB ve AED, ECB referans listesinde YOK (frankfurter bunları desteklemiyor,
# doğrulandı: /v1/currencies) — bu yüzden sadece ECB'nin kapsadığı para birimleri
# kullanılıyor. Upstream base=USD ile çekilip TRY bazlı çapraz kur burada hesaplanıyor
# (frankfurter'ın kendisi TRY bazlı sorguda "1 TRY = X USD" — yani TERSİNİ döndürüyor,
# "1 USD = X TRY" değil; bu ilk denemede bulunup düzeltildi).
_FX_CACHE: dict = {}
_FX_TTL_SECONDS = 1800  # 30 dk — günde ~48 upstream isteği
_FX_UPSTREAM_BASE = "USD"
_FX_SYMBOLS = ["TRY", "EUR", "GBP", "CNY"]
_FX_BASE = "TRY"  # dışa verilen (frontend'in gördüğü) taban — her zaman "1 X = ? TRY"

# Ek talep 1 — Canlı hava durumu widget.
# OpenWeather 5-günlük/3-saatlik tahmin (ücretsiz katman).
# 30 dakikalık in-process TTL cache — günde max ~24 upstream isteği hedefleniyor.
# Kural tabanlı Türkçe yorum (gerçek AI çağrısı YAPILMIYOR — maliyet/karmaşıklık
# riski; basit sıcaklık+durum şablonları yeterli ve daha hızlı).
_WEATHER_CACHE: dict = {}
_WEATHER_TTL_SECONDS = 1800  # 30 dk
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "")

def _generate_weather_comment(temp: float, feels_like: float, description: str) -> str:
    """
    Hava durumu tahmini verisinden basit kural tabanlı Türkçe yorum cümlesi üretir.
    description lowercase olması bekleniyor (ör. "clear sky", "light rain").
    """
    desc_lower = description.lower()

    # Sıcaklık eşikleri ve durum kelimeleri bazında basit şablon seçimi
    if temp > 28:
        if "rain" in desc_lower or "drizzle" in desc_lower:
            return "Bugün sıcak ama yağışlı — şemsiyeni yanına al! ☔"
        elif "cloud" in desc_lower:
            return "Sıcak ve bulutlu bir gün, gece ferahlatıcı olabilir."
        else:
            return "Çok sıcak ve güneşli, hafif giyinmeyi unutma! ☀️"
    elif temp > 18:
        if "rain" in desc_lower or "drizzle" in desc_lower:
            return "Orta sıcaklıkta yağışlı, çevirici bir kat yanına al."
        elif "cloud" in desc_lower:
            return "Bulutlu ama ılık bir gün, dış mekanlar için uygun."
        else:
            return "Güneşli ve hoş bir gün, dış aktivitelere ideal! 🌤"
    elif temp > 5:
        if "rain" in desc_lower or "sleet" in desc_lower:
            return "Soğuk ve yağışlı, sıcak kıyafetlerle dış çık."
        elif "snow" in desc_lower:
            return "Kar yağışı bekleniyor, yoğun dış çıkıştan kaçın! ❄️"
        else:
            return "Soğuk ama kuru, hava alanına uygun giyini seç."
    else:  # <= 5°C
        if "snow" in desc_lower:
            return "Çok soğuk ve kar yağışı, evde kalman daha iyi! ❄️"
        elif "rain" in desc_lower or "ice" in desc_lower:
            return "Çok soğuk ve ıslak, dışarıda çok dikkatli ol!"
        else:
            return "Çok soğuk, kalın kıyafet ve eldiven şart! 🧥"


@router.get("/public/fx")
async def get_fx():
    """
    Döviz barı için TRY bazlı kurlar. 30 dk in-process cache; upstream
    (frankfurter.dev) düşerse DB'deki son başarılı snapshot servis edilir —
    bar hiçbir zaman tamamen boş kalmaz.
    """
    now = time.time()
    cached = _FX_CACHE.get("rates")
    if cached and cached["expires_at"] > now:
        return cached["data"]

    try:
        resp = requests.get(
            "https://api.frankfurter.dev/v1/latest",
            params={"base": _FX_UPSTREAM_BASE, "symbols": ",".join(_FX_SYMBOLS)},
            timeout=5,
        )
        resp.raise_for_status()
        payload = resp.json()
        upstream_rates = payload.get("rates") or {}
        try_per_usd = upstream_rates.get("TRY")
        if not try_per_usd:
            raise ValueError("TRY kuru yanıtta yok")

        # "1 CODE = ? TRY" hesapla: USD için doğrudan, diğerleri için çapraz kur.
        rates = {"USD": try_per_usd}
        for code in _FX_SYMBOLS:
            if code in ("TRY", "USD"):
                continue
            if upstream_rates.get(code):
                rates[code] = try_per_usd / upstream_rates[code]

        fetched_at = payload.get("date") or time.strftime("%Y-%m-%d")
        with db_session() as conn:
            for quote, rate in rates.items():
                conn.execute(
                    """
                    INSERT INTO fx_rates (base, quote, rate, fetched_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(base, quote) DO UPDATE SET rate=excluded.rate, fetched_at=excluded.fetched_at
                    """,
                    (_FX_BASE, quote, rate, fetched_at),
                )

        data = {"base": _FX_BASE, "rates": rates, "fetched_at": fetched_at, "stale": False}
    except Exception as e:
        logger.warning(f"fx: upstream başarısız ({e}), DB snapshot'a düşülüyor")
        try:
            with db_session() as conn:
                rows = conn.execute(
                    "SELECT quote, rate, fetched_at FROM fx_rates WHERE base = ?",
                    (_FX_BASE,),
                ).fetchall()
            if rows:
                data = {
                    "base": _FX_BASE,
                    "rates": {r["quote"]: r["rate"] for r in rows},
                    "fetched_at": rows[0]["fetched_at"],
                    "stale": True,
                }
            else:
                data = {"base": _FX_BASE, "rates": {}, "fetched_at": None, "stale": True}
        except Exception as e2:
            logger.exception(f"fx: DB snapshot da okunamadı: {e2}")
            data = {"base": _FX_BASE, "rates": {}, "fetched_at": None, "stale": True}

    # Başarısız/boş sonucu kısa (60sn) cache'le ki upstream sürekli çökükken
    # her istek tekrar denemesin; başarılıyı tam TTL ile.
    ttl = _FX_TTL_SECONDS if data.get("rates") and not data.get("stale") else 60
    _FX_CACHE["rates"] = {"data": data, "expires_at": now + ttl}
    return data


@router.get("/public/trending")
async def get_trending(limit: int = 5, hours: int = 24):
    """
    D4 (madde 20) — 'Bugün En Çok Okunanlar': son N saatteki en çok tıklanan/görüntülenen
    makaleler (email_click=3, web_view=2 ağırlıklı — /me/reading-stats ile aynı mantık,
    ama global ve anonim). 60 saniyelik in-process cache ile korunur.
    """
    limit = max(1, min(limit, 20))
    hours = max(1, min(hours, 168))

    now = time.time()
    cache_key = f"{limit}:{hours}"
    cached = _TRENDING_CACHE.get(cache_key)
    if cached and cached["expires_at"] > now:
        return cached["data"]

    try:
        with db_session() as conn:
            rows = conn.execute(
                f"""
                SELECT article_slug,
                       MAX(edition_issue) as edition_issue,
                       SUM(CASE WHEN event_type = 'email_click' THEN 3
                                WHEN event_type = 'web_view' THEN 2
                                ELSE 0 END) as score,
                       COUNT(*) as event_count
                  FROM reading_events
                 WHERE article_slug IS NOT NULL
                   AND occurred_at >= datetime('now', '-{hours} hours')
                 GROUP BY article_slug
                HAVING score > 0
                 ORDER BY score DESC
                 LIMIT ?
                """,
                (limit,)
            ).fetchall()

        data = {
            "items": [
                {
                    "article_slug": r["article_slug"],
                    "edition_issue": r["edition_issue"],
                    "url": f"https://daily.kibusiness.co/articles/{r['article_slug']}.html",
                    "score": r["score"],
                    "event_count": r["event_count"],
                }
                for r in rows
            ]
        }
    except Exception as e:
        logger.exception(f"Error computing trending: {e}")
        data = {"items": []}

    _TRENDING_CACHE[cache_key] = {"data": data, "expires_at": now + _TRENDING_TTL_SECONDS}
    return data


@router.get("/public/weather")
async def get_weather(city: str = "Istanbul", lat: float = None, lon: float = None):
    """
    Ek talep 1 — Hava durumu widget. OpenWeather 5-günlük/3-saatlik tahmin.
    - city (opsiyonel, varsayılan "Istanbul"): şehir adı
    - lat/lon (opsiyonel): coğrafi koordinat (varsa city yerine bu kullanılır)

    30 dk in-process TTL cache; upstream düşerse sessiz başarısızlık (zararsız JSON dön).

    Dönen JSON: {"city": "...", "today": {...}, "tomorrow": {...}, "fetched_at": "...", "comment": "..."}
    Hata/upstream düşerse: {"city": ..., "today": null, "tomorrow": null, "comment": null}
    """
    now = time.time()

    # Cache key: şehir adı veya lat,lon koordinatları
    cache_key = f"{lat},{lon}" if lat is not None and lon is not None else city.lower().strip()
    cached = _WEATHER_CACHE.get(cache_key)
    if cached and cached["expires_at"] > now:
        return cached["data"]

    # Upstream API çağrısı try/except içinde — /public/fx deseni gibi,
    # başarısız olursa zararsız sonuç dön, ASLA 500 fırlatma.
    try:
        if OPENWEATHER_API_KEY:
            params = {
                "appid": OPENWEATHER_API_KEY,
                "units": "metric",  # Celsius
                "lang": "tr"
            }
            if lat is not None and lon is not None:
                params["lat"] = lat
                params["lon"] = lon
            else:
                params["q"] = city

            resp = requests.get(
                "https://api.openweathermap.org/data/2.5/forecast",
                params=params,
                timeout=5,
            )
            resp.raise_for_status()
            payload = resp.json()

            city_name = payload.get("city", {}).get("name", city)
            forecast_list = payload.get("list", [])

            # Bugün ve yarın tahmini: dt_txt'den 12:00-15:00 aralığındaki ilk eşleşmeyi al
            today_forecast = None
            tomorrow_forecast = None

            from datetime import datetime, timedelta
            today = datetime.now().date()
            tomorrow = today + timedelta(days=1)

            for item in forecast_list:
                dt_txt = item.get("dt_txt", "")  # ör. "2026-09-06 12:00:00"
                try:
                    item_date = datetime.strptime(dt_txt, "%Y-%m-%d %H:%M:%S").date()
                    item_hour = int(dt_txt.split()[1].split(":")[0])

                    # Saat 12-15 aralığında arayız
                    if 12 <= item_hour <= 15:
                        if item_date == today and not today_forecast:
                            today_forecast = item
                        elif item_date == tomorrow and not tomorrow_forecast:
                            tomorrow_forecast = item
                except (ValueError, IndexError):
                    pass

            # Tahmin verilerini çıkar
            def extract_weather_info(forecast_item):
                if not forecast_item:
                    return None
                main = forecast_item.get("main", {})
                weather = forecast_item.get("weather", [{}])[0]
                return {
                    "temp": round(main.get("temp", 0), 1),
                    "feels_like": round(main.get("feels_like", 0), 1),
                    "humidity": main.get("humidity", 0),
                    # KULLANICIYA GÖSTERİLEN alan: "description" — `lang=tr`
                    # sayesinde Türkçe geliyor (ör. "açık", "hafif yağmurlu").
                    # Önceki halinde `main` (ör. "Clear", "Rain") kullanılıyordu
                    # — Türkçe siteye İngilizce metin sızıyordu, düzeltildi.
                    "description": weather.get("description", "").capitalize() or "Bilinmiyor",
                    # SADECE dahili yorum-üretimi için: OpenWeather'ın SABİT,
                    # HER ZAMAN İngilizce kategori kodu (lang parametresinden
                    # etkilenmez) — _generate_weather_comment buradaki
                    # "rain"/"cloud"/"snow" gibi anahtar kelimeleri arıyor.
                    "_condition_code": weather.get("main", ""),
                    "icon": weather.get("icon", "01d")
                }

            today_info = extract_weather_info(today_forecast)
            tomorrow_info = extract_weather_info(tomorrow_forecast)

            # Türkçe yorum cümlesi oluştur (bugünün verilerinden)
            comment = None
            if today_info:
                comment = _generate_weather_comment(
                    today_info["temp"],
                    today_info["feels_like"],
                    today_info["_condition_code"]
                )
            # Dahili alanı dışa vermeden temizle (public API sözleşmesi sade kalsın).
            for info in (today_info, tomorrow_info):
                if info:
                    info.pop("_condition_code", None)

            data = {
                "city": city_name,
                "today": today_info,
                "tomorrow": tomorrow_info,
                "fetched_at": datetime.now().isoformat(),
                "comment": comment
            }
        else:
            logger.warning("OPENWEATHER_API_KEY env var not set")
            data = {"city": city, "today": None, "tomorrow": None, "fetched_at": None, "comment": None}

    except Exception as e:
        logger.warning(f"weather: upstream başarısız ({e})")
        # Upstream düştü, zararsız sonuç dön
        data = {"city": city, "today": None, "tomorrow": None, "fetched_at": None, "comment": None}

    # Cache'le — başarılı verileri tam TTL ile, başarısız olanları kısa TTL ile
    ttl = _WEATHER_TTL_SECONDS if data.get("today") else 60
    _WEATHER_CACHE[cache_key] = {"data": data, "expires_at": now + ttl}
    return data
