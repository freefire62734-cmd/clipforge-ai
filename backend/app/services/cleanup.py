from __future__ import annotations

import logging
import shutil
import time
from datetime import datetime
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import SessionLocal
from ..models.db_models import Video
from .storage import delete_video_files

logger = logging.getLogger(__name__)

# Jobs still owned by an in-memory task must never be deleted by retention.
ACTIVE_STATUSES = {"queued", "downloading", "validating", "transcribing", "analyzing", "rendering"}
TEMP_SUFFIXES = {".part", ".ytdl", ".temp", ".tmp"}


def free_space_gb() -> float:
    try:
        return shutil.disk_usage(settings.storage_dir).free / (1024 ** 3)
    except OSError:
        return 0.0


def has_disk_space(mb: int) -> bool:
    """True if an upload of `mb` megabytes fits while keeping the reserved headroom."""
    return free_space_gb() * 1024 >= (mb + settings.retention_min_free_gb * 1024)


def cleanup_stale_temp_files() -> int:
    """Remove old yt-dlp/partial/zero-byte files left behind by failed downloads."""
    if not settings.retention_enabled:
        return 0
    cutoff = time.time() - settings.temp_max_age_hours * 3600
    removed = 0
    for root in (settings.upload_dir, settings.processed_dir):
        if not root.exists():
            continue
        for path in root.rglob("*"):
            try:
                if not path.is_file():
                    continue
                is_temp = path.suffix.lower() in TEMP_SUFFIXES or path.stat().st_size == 0
                if is_temp and path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError as exc:
                logger.warning("Could not remove temp file %s: %s", path, exc)
    if removed:
        logger.info("Removed %d stale temp file(s)", removed)
    return removed


def _delete_videos(db: Session, videos: list[Video]) -> int:
    for video in videos:
        delete_video_files(video.stored_path, video.id)
        db.delete(video)
    if videos:
        db.commit()
    return len(videos)


def enforce_retention(db: Session) -> int:
    """Delete old completed/failed jobs, keeping the most recent completed ones."""
    if not settings.retention_enabled:
        return 0
    now = datetime.utcnow()
    candidates = db.query(Video).filter(Video.status.notin_(ACTIVE_STATUSES)).all()
    completed = sorted(
        [v for v in candidates if v.status == "completed"],
        key=lambda v: v.created_at or now,
        reverse=True,
    )
    keep_ids = {v.id for v in completed[: settings.retention_keep_recent]}

    to_delete: list[Video] = []
    for video in candidates:
        if video.id in keep_ids:
            continue
        age_days = (now - (video.created_at or now)).total_seconds() / 86400
        if video.status == "failed" and age_days >= settings.retention_failed_days:
            to_delete.append(video)
        elif video.status == "completed" and age_days >= settings.retention_keep_days:
            to_delete.append(video)

    count = _delete_videos(db, to_delete)
    if count:
        logger.info("Retention removed %d old video(s)", count)
    return count


def enforce_disk_budget(db: Session) -> int:
    """If disk space is low, drop the oldest completed jobs until headroom returns."""
    if not settings.retention_enabled or free_space_gb() >= settings.retention_min_free_gb:
        return 0
    candidates = (
        db.query(Video)
        .filter(Video.status == "completed")
        .order_by(Video.created_at.asc())
        .all()
    )
    removed = 0
    for video in candidates:
        _delete_videos(db, [video])
        removed += 1
        if free_space_gb() >= settings.retention_min_free_gb:
            break
    if removed:
        logger.warning("Low disk space: removed %d oldest completed video(s)", removed)
    return removed


def run_cleanup(db: Session | None = None) -> dict[str, int]:
    """Safe to call at startup and after each job. Returns counts of what was removed."""
    own = db is None
    db = db or SessionLocal()
    try:
        return {
            "temp_files": cleanup_stale_temp_files(),
            "retired_videos": enforce_retention(db),
            "disk_budget_videos": enforce_disk_budget(db),
        }
    except Exception:
        logger.exception("Cleanup failed")
        return {"temp_files": 0, "retired_videos": 0, "disk_budget_videos": 0}
    finally:
        if own:
            db.close()
