from __future__ import annotations

from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, BackgroundTasks, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func

from ..core.config import settings
from ..core.database import get_db
from ..models.db_models import User, Video, Clip
from ..schemas.schemas import UserOut, VideoOut, ClipOut, UploadResponse, PlanUpdateRequest, DashboardStats, YouTubeUploadRequest
from ..services.storage import validate_upload, save_upload, delete_video_files, safe_filename
from ..services.cleanup import ACTIVE_STATUSES, free_space_gb, run_cleanup
from ..services.processor import process_video_job
from ..services.subtitles import available_styles
from ..services.youtube import validate_youtube_url

router = APIRouter()


def get_or_create_default_user(db: Session) -> User:
    user = db.query(User).filter(User.email == "local@clipforge.ai").first()
    if not user:
        user = User(email="local@clipforge.ai", name="Local User", plan="free")
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def video_to_out(v: Video, request_base: str = "") -> VideoOut:
    clips = []
    for c in sorted(v.clips, key=lambda x: x.start):
        co = ClipOut.model_validate(c)
        co.download_url = f"/api/clips/{c.id}/download" if c.status == "ready" and c.output_path else None
        co.preview_url = f"/api/clips/{c.id}/preview" if c.status == "ready" and c.output_path else None
        clips.append(co)
    vo = VideoOut.model_validate(v)
    vo.clips = clips
    return vo


@router.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name}


@router.get("/me", response_model=UserOut)
def me(db: Session = Depends(get_db)):
    return get_or_create_default_user(db)


@router.post("/me/plan", response_model=UserOut)
def update_plan(payload: PlanUpdateRequest, db: Session = Depends(get_db)):
    plan = payload.plan.lower().strip()
    if plan not in {"free", "pro"}:
        raise HTTPException(status_code=400, detail="Plan must be 'free' or 'pro'.")
    user = get_or_create_default_user(db)
    user.plan = plan
    db.commit()
    db.refresh(user)
    return user


@router.get("/subtitle-styles")
def subtitle_styles(plan: str = Query("free")):
    plan = plan.lower().strip()
    if plan not in {"free", "pro"}:
        plan = "free"
    return {
        "plan": plan,
        "available": available_styles(plan),
        "all": [
            {"id": "bold_yellow", "label": "Bold Yellow", "pro_only": False},
            {"id": "clean_white", "label": "Clean White", "pro_only": False},
            {"id": "neon_cyan", "label": "Neon Cyan", "pro_only": True},
        ],
    }


@router.get("/dashboard", response_model=DashboardStats)
def dashboard(db: Session = Depends(get_db)):
    user = get_or_create_default_user(db)
    total_videos = db.query(func.count(Video.id)).filter(Video.user_id == user.id).scalar() or 0
    total_clips = db.query(func.count(Clip.id)).join(Video, Clip.video_id == Video.id).filter(Video.user_id == user.id).scalar() or 0
    processing_videos = db.query(func.count(Video.id)).filter(Video.user_id == user.id, Video.status.in_(["queued","validating","transcribing","analyzing","rendering"])).scalar() or 0
    completed_videos = db.query(func.count(Video.id)).filter(Video.user_id == user.id, Video.status == "completed").scalar() or 0
    failed_videos = db.query(func.count(Video.id)).filter(Video.user_id == user.id, Video.status == "failed").scalar() or 0
    uploads_limit = settings.free_max_uploads if user.plan == "free" else None
    clips_limit = settings.free_max_clips_total if user.plan == "free" else None
    return DashboardStats(
        total_videos=total_videos,
        total_clips=total_clips,
        processing_videos=processing_videos,
        completed_videos=completed_videos,
        failed_videos=failed_videos,
        plan=user.plan,
        uploads_used=total_videos,
        uploads_limit=uploads_limit,
        clips_used=total_clips,
        clips_limit=clips_limit,
        pro_monthly_price_inr=settings.pro_monthly_price_inr,
    )


@router.get("/videos", response_model=list[VideoOut])
def list_videos(db: Session = Depends(get_db)):
    user = get_or_create_default_user(db)
    videos = db.query(Video).filter(Video.user_id == user.id).order_by(Video.created_at.desc()).all()
    return [video_to_out(v) for v in videos]


@router.get("/videos/{video_id}", response_model=VideoOut)
def get_video(video_id: str, db: Session = Depends(get_db)):
    user = get_or_create_default_user(db)
    video = db.query(Video).filter(Video.id == video_id, Video.user_id == user.id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found.")
    return video_to_out(video)


def _enforce_plan_limits(db: Session, user: User):
    existing_uploads = db.query(func.count(Video.id)).filter(Video.user_id == user.id).scalar() or 0
    existing_clips = db.query(func.count(Clip.id)).join(Video, Clip.video_id == Video.id).filter(Video.user_id == user.id).scalar() or 0
    if user.plan == "free":
        if existing_uploads >= settings.free_max_uploads:
            raise HTTPException(status_code=403, detail=f"Free plan limit reached: {settings.free_max_uploads} uploads.")
        if existing_clips >= settings.free_max_clips_total:
            raise HTTPException(status_code=403, detail=f"Free plan limit reached: {settings.free_max_clips_total} clips total.")


def _guard_processing_capacity(db: Session) -> None:
    active = db.query(func.count(Video.id)).filter(Video.status.in_(ACTIVE_STATUSES)).scalar() or 0
    if active >= settings.max_concurrent_jobs:
        raise HTTPException(
            status_code=429,
            detail=f"Server busy: {active} job(s) already processing. Please try again shortly.",
        )


def _guard_storage() -> None:
    if free_space_gb() >= settings.retention_min_free_gb:
        return
    # Try automatic cleanup once before rejecting the request.
    run_cleanup()
    if free_space_gb() < settings.retention_min_free_gb:
        raise HTTPException(
            status_code=503,
            detail="Storage is full. Delete old videos or increase RETENTION_MIN_FREE_GB.",
        )


@router.post("/videos/upload", response_model=UploadResponse)
async def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    subtitle_style: str = Form("bold_yellow"),
    subtitle_language: str = Form("auto"),
    db: Session = Depends(get_db),
):
    user = get_or_create_default_user(db)
    _enforce_plan_limits(db, user)
    _guard_processing_capacity(db)
    _guard_storage()

    subtitle_language = (subtitle_language or "auto").lower().strip()
    if subtitle_language not in {"auto", "ur", "hi", "en"}:
        raise HTTPException(status_code=400, detail="subtitle_language must be auto, ur, hi, or en.")

    if subtitle_style not in available_styles(user.plan):
        raise HTTPException(status_code=403, detail="Selected subtitle style is not available for your plan.")

    validate_upload(file, size_bytes=1)  # preliminary type check
    stored_path, size_bytes = save_upload(file, user.id)
    try:
        validate_upload(file, size_bytes=size_bytes)
    except Exception:
        stored_path.unlink(missing_ok=True)
        raise

    watermark = (user.plan == "free")
    video = Video(
        user_id=user.id,
        original_filename=safe_filename(file.filename or stored_path.name)[:255],
        stored_path=str(stored_path),
        mime_type=file.content_type or "video/mp4",
        size_bytes=size_bytes,
        status="queued",
        progress=0,
        subtitle_style=subtitle_style,
        subtitle_language=subtitle_language,
        watermark=watermark,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    background_tasks.add_task(process_video_job, video.id)
    return UploadResponse(video=video_to_out(video), message="Upload received. Processing started.")


@router.post("/videos/youtube", response_model=UploadResponse)
async def upload_youtube(
    payload: YouTubeUploadRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    user = get_or_create_default_user(db)
    _enforce_plan_limits(db, user)
    _guard_processing_capacity(db)
    _guard_storage()

    subtitle_style = (payload.subtitle_style or "bold_yellow").strip()
    subtitle_language = (payload.subtitle_language or "auto").lower().strip()
    if subtitle_language not in {"auto", "ur", "hi", "en"}:
        raise HTTPException(status_code=400, detail="subtitle_language must be auto, ur, hi, or en.")
    if subtitle_style not in available_styles(user.plan):
        raise HTTPException(status_code=403, detail="Selected subtitle style is not available for your plan.")

    url = validate_youtube_url(payload.youtube_url)

    watermark = (user.plan == "free")
    video = Video(
        user_id=user.id,
        original_filename="YouTube video (downloading...)",
        stored_path="",
        source_url=url,
        mime_type="video/mp4",
        size_bytes=0,
        status="queued",
        progress=0,
        subtitle_style=subtitle_style,
        subtitle_language=subtitle_language,
        watermark=watermark,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    background_tasks.add_task(process_video_job, video.id)
    return UploadResponse(video=video_to_out(video), message="YouTube URL received. Download and processing started.")


@router.get("/clips/{clip_id}/download")
def download_clip(clip_id: str, db: Session = Depends(get_db)):
    user = get_or_create_default_user(db)
    clip = db.query(Clip).join(Video, Clip.video_id == Video.id).filter(Clip.id == clip_id, Video.user_id == user.id).first()
    if not clip or not clip.output_path:
        raise HTTPException(status_code=404, detail="Clip not found.")
    path = Path(clip.output_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Clip file missing.")
    return FileResponse(str(path), media_type="video/mp4", filename=path.name)


@router.get("/clips/{clip_id}/preview")
def preview_clip(clip_id: str, db: Session = Depends(get_db)):
    # Same as download for local MVP; browser video tag can stream via range requests from FileResponse? Starlette supports it.
    user = get_or_create_default_user(db)
    clip = db.query(Clip).join(Video, Clip.video_id == Video.id).filter(Clip.id == clip_id, Video.user_id == user.id).first()
    if not clip or not clip.output_path:
        raise HTTPException(status_code=404, detail="Clip not found.")
    path = Path(clip.output_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Clip file missing.")
    return FileResponse(str(path), media_type="video/mp4", filename=path.name, content_disposition_type="inline")


@router.delete("/videos/{video_id}")
def delete_video(video_id: str, db: Session = Depends(get_db)):
    user = get_or_create_default_user(db)
    video = db.query(Video).filter(Video.id == video_id, Video.user_id == user.id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found.")
    delete_video_files(video.stored_path, video.id)
    db.delete(video)
    db.commit()
    return {"ok": True}
