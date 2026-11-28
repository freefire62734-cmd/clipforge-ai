from __future__ import annotations

import logging
import traceback
from pathlib import Path
from threading import Thread
from sqlalchemy.orm import Session
from ..core.config import settings
from ..core.database import SessionLocal
from ..models.db_models import Video, Clip, TranscriptSegment, User
from .transcription import transcribe_video
from .highlights import detect_highlights
from .subtitles import write_ass_for_clip, available_styles
from .video import ffprobe_info, render_vertical_clip, FFmpegError
from .storage import ensure_processed_dir
from .youtube import download_youtube_video
from .cleanup import free_space_gb, run_cleanup

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {"queued", "downloading", "validating", "transcribing", "analyzing", "rendering"}


def _set_progress(db: Session, video: Video, status: str, progress: int, error: str | None = None):
    video.status = status
    video.progress = max(0, min(100, progress))
    video.error_message = error
    db.add(video)
    db.commit()
    db.refresh(video)


def recover_interrupted_jobs() -> None:
    """Re-queue jobs left active by a previous backend process (crash/restart).

    FastAPI BackgroundTasks live only in memory, so a killed/restarted backend
    leaves rows stuck forever at e.g. "transcribing" with no error message.
    Startup recovery turns those into fresh jobs and runs them in daemon threads.
    """
    db = SessionLocal()
    try:
        stuck = db.query(Video).filter(Video.status.in_(ACTIVE_STATUSES)).all()
        if not stuck:
            return
        ids = [v.id for v in stuck]
        logger.info("Recovering %d interrupted job(s): %s", len(ids), ", ".join(ids))
        for v in stuck:
            v.status = "queued"
            v.progress = 0
            v.error_message = None
            db.add(v)
        db.commit()
        for vid in ids:
            Thread(target=process_video_job, args=(vid,), daemon=True).start()
    except Exception:
        logger.exception("Failed to recover interrupted jobs")
    finally:
        db.close()


def process_video_job(video_id: str) -> None:
    db = SessionLocal()
    try:
        video = db.get(Video, video_id)
        if not video:
            return
        user = db.get(User, video.user_id)
        if not user:
            _set_progress(db, video, "failed", 0, "User not found.")
            return

        # Validate style for plan
        if video.subtitle_style not in available_styles(user.plan):
            video.subtitle_style = "bold_yellow"
            db.commit()

        logger.info("Job %s: starting", video_id)
        _set_progress(db, video, "downloading" if video.source_url else "validating", 2 if video.source_url else 5)
        src = Path(video.stored_path) if video.stored_path else None

        # If this is a YouTube job, download first unless a completed file is already present.
        if video.source_url:
            need_download = True
            if src and src.exists() and src.stat().st_size > 0:
                need_download = False
                logger.info("Job %s: reusing existing download %s", video_id, src)
            if need_download:
                try:
                    src, title = download_youtube_video(video.source_url, video.user_id, video.id)
                    video.stored_path = str(src)
                    video.original_filename = f"{title}.mp4"
                    video.mime_type = "video/mp4"
                    video.size_bytes = src.stat().st_size if src.exists() else 0
                    db.add(video)
                    db.commit()
                    db.refresh(video)
                except Exception as e:
                    _set_progress(db, video, "failed", video.progress, f"YouTube download failed: {e}")
                    return

        _set_progress(db, video, "validating", 5)
        if not src or not src.exists():
            _set_progress(db, video, "failed", 5, "Video file missing from storage.")
            return

        try:
            info = ffprobe_info(src)
        except Exception as e:
            _set_progress(db, video, "failed", 5, f"Invalid video or FFprobe error: {e}")
            return

        if info.duration <= 1.0:
            _set_progress(db, video, "failed", 5, "Video is too short to process.")
            return
        if info.duration > settings.max_video_seconds:
            _set_progress(db, video, "failed", 5, f"Video too long. Max {settings.max_video_seconds}s.")
            return

        video.duration_seconds = info.duration
        db.commit()

        logger.info("Job %s: transcribing %.1fs of audio", video_id, info.duration)
        _set_progress(db, video, "transcribing", 10)

        def t_progress(pct: int):
            # map 0-100 transcription to 10-55 overall
            overall = 10 + int(pct * 0.45)
            video.status = "transcribing"
            video.progress = min(55, overall)
            db.add(video)
            db.commit()

        try:
            segments = transcribe_video(str(src), progress_cb=t_progress, language=video.subtitle_language)
        except Exception as e:
            _set_progress(db, video, "failed", video.progress, f"Transcription failed: {e}")
            return

        logger.info("Job %s: transcription finished with %d segments", video_id, len(segments))
        if not segments:
            _set_progress(db, video, "failed", 55, "No speech/transcript detected.")
            return

        # Persist transcript
        db.query(TranscriptSegment).filter(TranscriptSegment.video_id == video.id).delete()
        for seg in segments:
            db.add(TranscriptSegment(
                video_id=video.id,
                start=seg.start,
                end=seg.end,
                text=seg.text,
                words_json=[{"start": w.start, "end": w.end, "word": w.word} for w in seg.words],
            ))
        db.commit()

        _set_progress(db, video, "analyzing", 60)
        # Clip count based on plan; Free has total clip cap enforced at upload/API too, but be safe.
        max_clips = 5 if user.plan == "pro" else 3
        highlights = detect_highlights(segments, max_clips=max_clips, min_len=15.0, max_len=40.0)
        if not highlights:
            _set_progress(db, video, "failed", 60, "Could not detect interesting moments.")
            return

        # Replace old clips
        for c in db.query(Clip).filter(Clip.video_id == video.id).all():
            db.delete(c)
        db.commit()

        clip_rows: list[Clip] = []
        for h in highlights:
            clip_rows.append(Clip(
                video_id=video.id,
                title=h.title,
                start=h.start,
                end=h.end,
                score=h.score,
                reason=h.reason,
                status="pending",
            ))
        db.add_all(clip_rows)
        db.commit()
        for c in clip_rows:
            db.refresh(c)

        out_dir = ensure_processed_dir(video.id)
        if free_space_gb() < settings.retention_min_free_gb:
            run_cleanup()
            if free_space_gb() < settings.retention_min_free_gb:
                _set_progress(db, video, "failed", 60, "Not enough disk space to render clips.")
                return

        total = len(clip_rows)
        for idx, clip in enumerate(clip_rows, 1):
            logger.info("Job %s: rendering clip %d/%d", video_id, idx, total)
            _set_progress(db, video, "rendering", 60 + int((idx - 1) / max(1, total) * 35))
            clip_out = out_dir / f"{clip.id}.mp4"
            sub_out = out_dir / f"{clip.id}.ass"
            try:
                # Clip-local subtitle file from transcript. Persist the path before
                # rendering so subtitle issues can be debugged even if FFmpeg fails.
                write_ass_for_clip(segments, clip.start, clip.end, sub_out, style_name=video.subtitle_style)
                clip.subtitle_path = str(sub_out)
                db.add(clip)
                db.commit()
                logger.info(
                    "Job %s: subtitles ready for clip %s (style=%s, file=%s)",
                    video_id,
                    clip.id,
                    video.subtitle_style,
                    sub_out,
                )

                render_vertical_clip(
                    source=src,
                    output=clip_out,
                    start=clip.start,
                    end=clip.end,
                    subtitle_ass=sub_out,
                    watermark_text="ClipForge AI" if video.watermark else None,
                    hd=(user.plan == "pro"),
                )
                if not clip_out.exists() or clip_out.stat().st_size == 0:
                    raise FFmpegError("Render produced an empty output file.")
                clip.status = "ready"
                clip.output_path = str(clip_out)
                clip.subtitle_path = str(sub_out)
                clip.error_message = None
            except FFmpegError as e:
                clip.status = "failed"
                clip.error_message = f"FFmpeg error: {str(e)[:500]}"
            except Exception as e:
                clip.status = "failed"
                clip.error_message = f"Render error: {str(e)[:500]}"
            db.add(clip)
            db.commit()

        ready_count = db.query(Clip).filter(Clip.video_id == video.id, Clip.status == "ready").count()
        if ready_count == 0:
            logger.error("Job %s: all %d clips failed to render", video_id, total)
            _set_progress(db, video, "failed", 100, "All clips failed to render.")
        else:
            logger.info("Job %s: completed with %d/%d ready clips", video_id, ready_count, total)
            _set_progress(db, video, "completed", 100, None)

    except Exception as e:
        traceback.print_exc()
        try:
            video = db.get(Video, video_id)
            if video:
                _set_progress(db, video, "failed", video.progress or 0, f"Processing error: {e}")
        except Exception:
            pass
    finally:
        db.close()
        try:
            run_cleanup()
        except Exception:
            logger.exception("Post-job cleanup failed")
