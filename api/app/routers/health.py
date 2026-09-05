from fastapi import APIRouter
from ..db import db_session

router = APIRouter()


@router.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        with db_session() as conn:
            conn.execute("SELECT 1")
        return {
            "status": "ok",
            "db": "ok",
            "version": "1.0.0"
        }
    except Exception as e:
        return {
            "status": "error",
            "db": "error",
            "error": str(e)
        }
