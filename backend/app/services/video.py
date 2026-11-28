from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class VideoInfo:
    duration: float
    width: int
    height: int
    fps: float


class FFmpegError(RuntimeError):
    pass


def _run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout)
    if p.returncode != 0:
        detail = ((p.stderr or p.stdout) or "").strip()[-2000:]
        if not detail:
            detail = f"FFmpeg/FFprobe exited with code {p.returncode}"
        raise FFmpegError(detail)
    return p


def ffprobe_info(path: str | Path) -> VideoInfo:
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ]
    p = _run(cmd, timeout=60)
    data = json.loads(p.stdout or "{}")
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v:
        raise FFmpegError("No video stream found.")
    fmt = data.get("format", {})
    duration = float(fmt.get("duration") or v.get("duration") or 0.0)
    width = int(v.get("width") or 0)
    height = int(v.get("height") or 0)
    fps_raw = v.get("avg_frame_rate") or "30/1"
    try:
        num, den = fps_raw.split("/")
        fps = float(num) / float(den) if float(den) != 0 else 30.0
    except Exception:
        fps = 30.0
    return VideoInfo(duration=duration, width=width, height=height, fps=fps)


def _ffmpeg_escape(path: Path) -> str:
    # For ffmpeg filter args (subtitles/ass). Use forward slashes and escape colon/backslash.
    s = path.resolve().as_posix()
    s = s.replace("\\", "/")
    s = s.replace(":", r"\:")
    s = s.replace("'", r"\'")
    return s


def _drawtext_font_path() -> Path | None:
    """Find a real font file so FFmpeg drawtext does not need fontconfig.

    Gyan FFmpeg builds on Windows can crash with:
    "Fontconfig error: Cannot load default config file: File not found"
    when drawtext is used without an explicit fontfile.
    """
    configured = os.getenv("CLIPFORGE_WATERMARK_FONT", "").strip()
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured))
    candidates.extend([
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeuib.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ])
    for p in candidates:
        try:
            if p.is_file():
                return p
        except OSError:
            continue
    return None


def _escape_drawtext_font(path: Path) -> str:
    # drawtext fontfile needs the Windows drive colon escaped twice for filtergraph parsing.
    s = path.resolve().as_posix()
    s = s.replace(":", r"\\:")
    s = s.replace("'", r"\'")
    return s


def render_vertical_clip(
    source: str | Path,
    output: str | Path,
    start: float,
    end: float,
    subtitle_ass: str | Path | None = None,
    watermark_text: str | None = None,
    hd: bool = False,
) -> Path:
    src = Path(source)
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.1, end - start)

    target_w, target_h = (1080, 1920) if hd else (720, 1280)
    # Build filter: blurred background + foreground fit shifted slightly up, then subtitles and watermark.
    # Foreground preserves aspect ratio and fits within 9:16 canvas; the small upward shift leaves a
    # cleaner safe zone for captions above the short-form bottom UI.
    fg = f"[0:v]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,setsar=1[fg]"
    bg = f"[0:v]scale={target_w}:{target_h}:force_original_aspect_ratio=increase,crop={target_w}:{target_h},boxblur=20:1[bg]"
    comp = "[bg][fg]overlay=(W-w)/2:(H-h)/2-H*0.035[comp]"
    filters = [fg, bg, comp]
    last = "comp"

    if subtitle_ass:
        ass_path = Path(subtitle_ass).resolve()
        logger.info("Applying ASS subtitles: %s", ass_path)
        ass = _ffmpeg_escape(ass_path)
        logger.debug("ASS filter path: %s", ass)
        filters.append(f"[{last}]ass='{ass}'[sub]")
        last = "sub"

    if watermark_text:
        font = _drawtext_font_path()
        if font is None:
            logger.warning("No watermark font found; skipping watermark to avoid fontconfig failure")
        else:
            # Simple text watermark top-right; use an explicit fontfile to avoid fontconfig.
            wt = watermark_text.replace("\\", "\\\\").replace(":", r"\:").replace("'", r"\'")
            ff = _escape_drawtext_font(font)
            filters.append(
                f"[{last}]drawtext=text='{wt}':fontfile={ff}:fontcolor=white@0.85:fontsize={36 if hd else 28}:x=w-tw-28:y=28:"
                f"box=1:boxcolor=black@0.35:boxborderw=10[wm]"
            )
            last = "wm"

    filters.append(f"[{last}]format=yuv420p[v]")
    filter_complex = ";".join(filters)

    cmd = [
        "ffmpeg", "-y", "-v", "warning",
        "-ss", f"{start:.3f}",
        "-t", f"{dur:.3f}",
        "-i", str(src),
        "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20" if hd else "23",
        "-c:a", "aac", "-b:a", "160k" if hd else "128k",
        "-movflags", "+faststart",
        str(out),
    ]
    p = _run(cmd, timeout=1200)
    if p.stderr and p.stderr.strip():
        logger.warning("FFmpeg render warnings: %s", p.stderr.strip()[-2000:])
    return out


def generate_thumbnail(source: str | Path, output: str | Path, at_seconds: float) -> Path:
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{max(0, at_seconds):.3f}",
        "-i", str(source),
        "-frames:v", "1",
        "-vf", "scale=540:-2",
        str(out),
    ]
    _run(cmd, timeout=60)
    return out
