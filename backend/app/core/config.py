from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[2]


def _as_bool(v: str | None, default: bool = False) -> bool:
    if v is None:
        return default
    return v.lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    app_name: str = os.getenv("APP_NAME", "ClipForge AI")
    env: str = os.getenv("ENV", "development")
    # Bind address. Use 0.0.0.0 for LAN/mobile or cloud/VPS access.
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8002"))
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'storage' / 'clipforge.db').as_posix()}")
    storage_dir: Path = Path(os.getenv("STORAGE_DIR", str(BASE_DIR / "storage")))
    upload_dir: Path = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "storage" / "uploads")))
    processed_dir: Path = Path(os.getenv("PROCESSED_DIR", str(BASE_DIR / "storage" / "processed")))
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "500"))
    max_video_seconds: int = int(os.getenv("MAX_VIDEO_SECONDS", "3600"))
    whisper_model: str = os.getenv("WHISPER_MODEL", "small")
    whisper_device: str = os.getenv("WHISPER_DEVICE", "cpu")
    whisper_compute_type: str = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
    free_max_uploads: int = int(os.getenv("FREE_MAX_UPLOADS", "3"))
    free_max_clips_total: int = int(os.getenv("FREE_MAX_CLIPS_TOTAL", "5"))
    pro_monthly_price_inr: int = int(os.getenv("PRO_MONTHLY_PRICE_INR", "2000"))

    # Payments. *_CHECKOUT_URL is the provider/hosted checkout page. A webhook
    # secret is required before an order can ever mark an account as Pro.
    payment_return_url: str = os.getenv("PAYMENT_RETURN_URL", "").strip()
    payment_cancel_url: str = os.getenv("PAYMENT_CANCEL_URL", "").strip()
    jazzcash_checkout_url: str = os.getenv("JAZZCASH_CHECKOUT_URL", "").strip()
    jazzcash_webhook_secret: str = os.getenv("JAZZCASH_WEBHOOK_SECRET", "").strip()
    jazzcash_webhook_header: str = os.getenv("JAZZCASH_WEBHOOK_HEADER", "X-ClipForge-Signature").strip()
    easypaisa_checkout_url: str = os.getenv("EASYPAISA_CHECKOUT_URL", "").strip()
    easypaisa_webhook_secret: str = os.getenv("EASYPAISA_WEBHOOK_SECRET", "").strip()
    easypaisa_webhook_header: str = os.getenv("EASYPAISA_WEBHOOK_HEADER", "X-ClipForge-Signature").strip()
    nayapay_checkout_url: str = os.getenv("NAYAPAY_CHECKOUT_URL", "").strip()
    nayapay_webhook_secret: str = os.getenv("NAYAPAY_WEBHOOK_SECRET", "").strip()
    nayapay_webhook_header: str = os.getenv("NAYAPAY_WEBHOOK_HEADER", "X-ClipForge-Signature").strip()
    card_checkout_url: str = os.getenv("CARD_CHECKOUT_URL", "").strip()
    card_webhook_secret: str = os.getenv("CARD_WEBHOOK_SECRET", "").strip()
    card_webhook_header: str = os.getenv("CARD_WEBHOOK_HEADER", "X-ClipForge-Signature").strip()

    # Manual payment review / admin. Users submit TIDs for JazzCash/EasyPaisa/NayaPay/Card;
    # admin reviews them and approves Pro.
    admin_password: str = os.getenv("ADMIN_PASSWORD", "").strip()
    jazzcash_number: str = os.getenv("JAZZCASH_NUMBER", "").strip()
    jazzcash_iban: str = os.getenv("JAZZCASH_IBAN", "").strip()
    account_title: str = os.getenv("ACCOUNT_TITLE", "").strip()

    ytdlp_cookies_file: str = os.getenv("YTDLP_COOKIES_FILE", "").strip()
    ytdlp_cookies_from_browser: str = os.getenv("YTDLP_COOKIES_FROM_BROWSER", "").strip()
    youtube_max_file_mb: int = int(os.getenv("YOUTUBE_MAX_FILE_MB", "500"))
    max_concurrent_jobs: int = int(os.getenv("MAX_CONCURRENT_JOBS", "2"))

    # Disk hygiene / retention
    retention_enabled: bool = _as_bool(os.getenv("RETENTION_ENABLED"), True)
    retention_keep_recent: int = int(os.getenv("RETENTION_KEEP_RECENT", "10"))
    retention_keep_days: int = int(os.getenv("RETENTION_KEEP_DAYS", "14"))
    retention_failed_days: int = int(os.getenv("RETENTION_FAILED_DAYS", "2"))
    retention_min_free_gb: float = float(os.getenv("RETENTION_MIN_FREE_GB", "3"))
    temp_max_age_hours: int = int(os.getenv("TEMP_MAX_AGE_HOURS", "24"))

    cors_origins: list[str] = None  # type: ignore
    cors_origin_regex: str | None = None

    def __post_init__(self) -> None:
        origins = os.getenv(
            "CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001",
        )
        self.cors_origins = [o.strip() for o in origins.split(",") if o.strip()]

        # Free public hosts used by this deployment always get an explicit
        # regex. Development additionally allows localhost on any port.
        cloud_regex = (
            r"^https://[a-zA-Z0-9-]+\.vercel\.app$"
            r"|^https://[a-zA-Z0-9-]+\.hf\.space$"
            r"|^https://[a-zA-Z0-9-]+\.trycloudflare\.com$"
            r"|^https://[a-zA-Z0-9-]+\.app\.lhr\.life$"
            r"|^https://[a-zA-Z0-9-]+\.loca\.lt$"
        )
        local_regex = r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$"
        default_regex = f"{local_regex}|{cloud_regex}" if self.env.lower() != "production" else cloud_regex
        regex = os.getenv("CORS_ORIGIN_REGEX", default_regex).strip()
        self.cors_origin_regex = regex or None

        # Normalize relative paths against backend dir
        for attr in ("storage_dir", "upload_dir", "processed_dir"):
            p = getattr(self, attr)
            if not p.is_absolute():
                setattr(self, attr, (BASE_DIR / p).resolve())
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.processed_dir.mkdir(parents=True, exist_ok=True)
        if self.ytdlp_cookies_file:
            cf = Path(self.ytdlp_cookies_file)
            if not cf.is_absolute():
                cf = (BASE_DIR / cf).resolve()
            self.ytdlp_cookies_file = str(cf)


settings = Settings()
