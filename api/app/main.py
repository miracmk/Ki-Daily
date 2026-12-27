import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from .config import get_settings
from .db import init_db
from .routers import health, subs, send, track, auth, me, review, admin_dashboard, admin, referral, integrations, public, push, store_upload, pro

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize app
app = FastAPI(
    title="Ki Daily API",
    description="Newsletter subscription and tracking API",
    version="1.0.0"
)

# Add CORS middleware
# NOT: allow_origins=["*"] + allow_credentials=True birlikte spec-dışı bir
# kombinasyondu (Fable denetiminde bulundu) — credentials:'include' kullanan
# /me, /me/profile, /me/preferences, /referral/create gibi endpoint'ler için
# origin artık explicit olarak sabitlendi.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://daily.kibusiness.co"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def no_cache_middleware(request, call_next):
    """
    Bu API'nin TÜM yanıtları dinamik/oturum-bağımlıdır — hiçbiri CDN/tarayıcı
    tarafından önbelleklenmemeli. Cloudflare, Cookie header'ını görmezden gelip
    GET yanıtlarını URL bazlı önbelleğe alıyordu (CSV export'ta ve
    /me/reading-stats'ta bulundu — farklı oturumlar aynı eski/boş yanıtı
    görüyordu). Cloudflare zone ayarına bağımlı olmayan, garantili bir çözüm:
    her yanıta no-store header'ı ekle.
    """
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store, private"
    return response

# Initialize database on startup
@app.on_event("startup")
async def startup():
    settings = get_settings()
    logger.info(f"Starting Ki Daily API")
    logger.info(f"Database: {settings.DB_PATH}")
    logger.info(f"Site base: {settings.SITE_BASE}")

    try:
        init_db()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise


# Include routers
app.include_router(health.router)
app.include_router(subs.router)
app.include_router(send.router)
app.include_router(track.router)
app.include_router(auth.router)
app.include_router(me.router)
app.include_router(review.router)
app.include_router(admin_dashboard.router)
app.include_router(admin.router)
app.include_router(referral.router)
app.include_router(integrations.router)
app.include_router(public.router)
app.include_router(push.router)
app.include_router(store_upload.router)
app.include_router(pro.router)

# Root endpoint
@app.get("/")
async def root():
    """API root"""
    return {"message": "Ki Daily API v1.0.0"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
