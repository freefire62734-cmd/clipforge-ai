from __future__ import annotations

import re
import shutil
from pathlib import Path
from uuid import uuid4
from fastapi import UploadFile, HTTPException
from ..core.config import settings

ALLOWED_EXTS = {".mp4", ".mov"}
ALLOWED_MIME = {"video/mp4", "video/quicktime", "application/octet-stream"}


def safe_filename(name: str) -> str:
    name = Path(name).name
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return name or f"upload_{uuid4().hex}"


def validate_upload(file: UploadFile, size_bytes: int) -> None:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail="Invalid file type. Only MP4 and MOV are allowed.")
    if file.content_type and file.content_type.lower() not in ALLOWED_MIME:
        # Some browsers send octet-stream; ext check above protects us.
        raise HTTPException(status_code=400, detail="Invalid MIME type for video upload.")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if size_bytes <= 0:
        raise HTTPException(status_code=400, detail="Empty file.")
    if size_bytes > max_bytes:
        raise HTTPException(status_code=400, detail=f"File too large. Max size is {settings.max_upload_mb}MB.")


def save_upload(file: UploadFile, user_id: str) -> tuple[Path, int]:
    ext = Path(file.filename or "").suffix.lower()
    user_dir = settings.upload_dir / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    dest = user_dir / f"{uuid4().hex}{ext}"
    size = 0
    max_bytes = settings.max_upload_mb * 1024 * 1024
    try:
        with dest.open("wb") as f:
            while True:
                chunk = file.file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=400,
                        detail=f"File too large. Max size is {settings.max_upload_mb}MB.",
                    )
                f.write(chunk)
        if size == 0:
            raise HTTPException(status_code=400, detail="Empty file.")
    except Exception:
        # Never leave a partial/zero-byte upload behind on failure.
        dest.unlink(missing_ok=True)
        raise
    return dest, size


def ensure_processed_dir(video_id: str) -> Path:
    d = settings.processed_dir / video_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def delete_video_files(stored_path: str | None, video_id: str) -> None:
    if stored_path:
        p = Path(stored_path)
        if p.exists():
            p.unlink(missing_ok=True)
    proc = settings.processed_dir / video_id
    if proc.exists():
        shutil.rmtree(proc, ignore_errors=True)
