"""Play Store screenshot upload endpoint for user-provided device captures."""
import os
import re
from pathlib import Path
from typing import List

from fastapi import APIRouter, File, HTTPException, UploadFile

router = APIRouter()

UPLOAD_DIR = Path(os.getenv("STORE_UPLOAD_DIR", "/app/store_uploads"))
ALLOWED_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_BYTES = 15 * 1024 * 1024


def _safe_name(name: str) -> str:
    base = Path(name or "screenshot.png").name
    clean = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return clean[:120] or "screenshot.png"


@router.get("/store-assets/uploads")
async def list_store_uploads():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    for p in sorted(UPLOAD_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() in ALLOWED_EXTS:
            files.append({"name": p.name, "size": p.stat().st_size})
    return {"files": files}


@router.post("/store-assets/upload")
async def upload_store_screenshots(files: List[UploadFile] = File(...)):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    saved = []
    for f in files:
        fname = _safe_name(f.filename or "screenshot.png")
        ext = Path(fname).suffix.lower()
        if ext not in ALLOWED_EXTS:
            raise HTTPException(status_code=400, detail=f"Desteklenmeyen dosya türü: {fname}")
        data = await f.read()
        if len(data) > MAX_BYTES:
            raise HTTPException(status_code=413, detail=f"Dosya çok büyük (>15MB): {fname}")
        dest = UPLOAD_DIR / fname
        dest.write_bytes(data)
        saved.append({"name": fname, "size": len(data)})
    return {"ok": True, "saved": saved}


@router.delete("/store-assets/uploads/{filename}")
async def delete_store_upload(filename: str):
    fname = _safe_name(filename)
    target = UPLOAD_DIR / fname
    if target.exists() and target.is_file():
        target.unlink()
    return {"ok": True}
