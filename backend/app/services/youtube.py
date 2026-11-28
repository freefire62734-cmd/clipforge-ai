from __future__ import annotations

import logging
import re
from pathlib import Path
from urllib.parse import urlparse

from fastapi import HTTPException
from yt_dlp import YoutubeDL

from ..core.config import settings

logger = logging.getLogger(__name__)


YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
    "youtu.be", "www.youtu.be",
}


def validate_youtube_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="YouTube URL is required.")
    try:
        p = urlparse(url)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid YouTube URL.")
    host = (p.netloc or "").lower()
    if host not in YOUTUBE_HOSTS:
        raise HTTPException(status_code=400, detail="Only YouTube URLs are allowed.")
    if host.endswith("youtu.be"):
        if not p.path.strip("/"):
            raise HTTPException(status_code=400, detail="Invalid YouTube video URL.")
    else:
        # allow watch/shorts/embed/live paths; basic sanity check
        if not any(seg in p.path for seg in ["/watch", "/shorts/", "/embed/", "/live/"]):
            # also allow youtu.be style id? no; keep simple
            if p.path.strip("/") == "":
                raise HTTPException(status_code=400, detail="Invalid YouTube video URL.")
    return url


def _safe_title(title: str) -> str:
    title = re.sub(r"[^\w\s.-]+", "", title, flags=re.UNICODE).strip()
    title = re.sub(r"\s+", " ", title)
    return title[:120] or "youtube-video"


def _clean_error(err: Exception | None) -> str:
    """Strip ANSI color codes and collapse yt-dlp progress noise."""
    msg = str(err) if err else "Unknown error"
    msg = re.sub(r"\x1b\[[0-9;]*m", "", msg)
    msg = re.sub(r"\s+", " ", msg).strip()
    return msg[-1000:]


def _is_cookie_auth_error(err: Exception | None) -> bool:
    msg = _clean_error(err).lower()
    return any(
        s in msg
        for s in [
            "sign in to confirm you're not a bot",
            "sign in to confirm you’re not a bot",
            "use --cookies-from-browser or --cookies",
            "cookies-from-browser",
            "--cookies",
        ]
    )


def _cookies_from_browser_arg(raw: str) -> tuple[str, ...] | None:
    """Parse YTDLP_COOKIES_FROM_BROWSER into yt-dlp tuple form.

    Accepts: "chrome", "edge", "firefox", "chrome:Default", "chrome:Profile 1:C:/path".
    """
    raw = (raw or "").strip()
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(":")]
    if len(parts) == 1:
        return (parts[0],)
    if len(parts) == 2:
        browser, profile = parts
        return (browser, profile) if profile else (browser,)
    browser = parts[0]
    profile = parts[1]
    container = ":".join(parts[2:]).strip()  # Windows paths may include ':'
    if container:
        return (browser, profile, container)
    return (browser, profile)


def _apply_cookie_opts(ydl_opts: dict, *, use_browser: bool) -> dict:
    opts = dict(ydl_opts)
    cookie_file = (settings.ytdlp_cookies_file or "").strip()
    if cookie_file:
        p = Path(cookie_file)
        if p.exists() and p.is_file():
            opts["cookiefile"] = str(p)
            logger.info("yt-dlp using cookies file: %s", p)
        else:
            logger.warning("YTDLP_COOKIES_FILE set but not found: %s", cookie_file)
    if use_browser:
        browser_arg = _cookies_from_browser_arg(settings.ytdlp_cookies_from_browser)
        if browser_arg:
            opts["cookiesfrombrowser"] = browser_arg
            logger.info("yt-dlp using cookies from browser: %s", browser_arg[0])
    return opts


def _extract(ydl_opts: dict, url: str):
    with YoutubeDL(ydl_opts) as ydl:
        return ydl.extract_info(url, download=True), ydl


def download_youtube_video(url: str, user_id: str, video_id: str) -> tuple[Path, str]:
    """
    Downloads a YouTube video to storage/uploads/<user_id>/<video_id>.mp4 using yt-dlp.
    Returns (path, title).
    """
    validate_youtube_url(url)
    out_dir = settings.upload_dir / user_id
    out_dir.mkdir(parents=True, exist_ok=True)
    out_tpl = str(out_dir / f"{video_id}.%(ext)s")

    base_opts = {
        "outtmpl": out_tpl,
        "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "no_color": True,
        "restrictfilenames": False,
        "overwrites": True,
        # Transient GoogleVideo read timeouts are common on local connections.
        "retries": 5,
        "fragment_retries": 5,
        "extractor_retries": 3,
        "socket_timeout": 20,
        "concurrent_fragment_downloads": 1,
        # Hard cap on download size so a bad URL cannot fill the disk.
        "max_filesize": settings.youtube_max_file_mb * 1024 * 1024,
        # keep local MVP simple; avoid huge downloads by preferring <=1080p when available
        "format_sort": ["res:1080", "ext:mp4:m4a", "codec:h264:aac"],
    }

    attempts: list[tuple[str, dict]] = []
    attempts.append(("default", _apply_cookie_opts(base_opts, use_browser=False)))
    browser_arg = _cookies_from_browser_arg(settings.ytdlp_cookies_from_browser)
    if browser_arg:
        attempts.append(("browser-cookies", _apply_cookie_opts(base_opts, use_browser=True)))

    last_err: Exception | None = None
    info = None
    ydl = None
    for mode, opts in attempts:
        try:
            info, ydl = _extract(opts, url)
            if mode != "default":
                logger.info("yt-dlp download succeeded using %s fallback", mode)
            break
        except Exception as e:
            last_err = e
            logger.warning("yt-dlp download attempt failed (%s): %s", mode, _clean_error(e))
            if mode == "default" and browser_arg and _is_cookie_auth_error(e):
                logger.info("Retrying yt-dlp with cookies from browser due to auth/bot check")
                continue
            if not (mode == "default" and browser_arg and _is_cookie_auth_error(e)):
                # if browser attempt also fails, or not a cookie error, stop
                break

    if info is None or ydl is None:
        msg = _clean_error(last_err) if last_err else "Could not fetch YouTube video info."
        if _is_cookie_auth_error(last_err):
            msg = (
                "YouTube download failed: authentication/bot check. "
                "Set YTDLP_COOKIES_FILE to a cookies.txt export, or set YTDLP_COOKIES_FROM_BROWSER "
                "(e.g. chrome, edge, firefox). " + msg
            )
        raise HTTPException(status_code=400, detail=f"YouTube download failed: {msg}")

    title = _safe_title(str(info.get("title") or "YouTube Video"))
    filename = ydl.prepare_filename(info)
    path = Path(filename)
    # if merge produced mp4 with different ext
    if path.suffix.lower() != ".mp4":
        mp4 = path.with_suffix(".mp4")
        if mp4.exists():
            path = mp4
    if not path.exists():
        # fallback: find file by video_id prefix
        matches = list(out_dir.glob(f"{video_id}.*"))
        if not matches:
            raise HTTPException(status_code=500, detail="YouTube download completed but file was not found.")
        path = matches[0]
    return path, title
