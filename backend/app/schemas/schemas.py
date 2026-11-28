from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    plan: str
    created_at: datetime

    class Config:
        from_attributes = True


class ClipOut(BaseModel):
    id: str
    video_id: str
    title: str
    start: float
    end: float
    score: float
    reason: str
    status: str
    error_message: str | None = None
    created_at: datetime
    download_url: str | None = None
    preview_url: str | None = None

    class Config:
        from_attributes = True


class VideoOut(BaseModel):
    id: str
    user_id: str
    original_filename: str
    source_url: str | None = None
    mime_type: str
    size_bytes: int
    duration_seconds: float | None
    status: str
    progress: int
    error_message: str | None
    subtitle_style: str
    subtitle_language: str = "auto"
    watermark: bool
    created_at: datetime
    updated_at: datetime
    clips: list[ClipOut] = Field(default_factory=list)

    class Config:
        from_attributes = True


class UploadResponse(BaseModel):
    video: VideoOut
    message: str


class YouTubeUploadRequest(BaseModel):
    youtube_url: str = Field(..., min_length=8)
    subtitle_style: str = "bold_yellow"
    subtitle_language: str = "auto"  # auto|ur|hi


class PlanUpdateRequest(BaseModel):
    plan: str  # free | pro


class DashboardStats(BaseModel):
    total_videos: int
    total_clips: int
    processing_videos: int
    completed_videos: int
    failed_videos: int
    plan: str
    uploads_used: int
    uploads_limit: int | None
    clips_used: int
    clips_limit: int | None
    pro_monthly_price_inr: int


class PaymentProviderOut(BaseModel):
    id: str
    label: str
    enabled: bool
    detail: str


class CheckoutRequest(BaseModel):
    provider: str = Field(..., min_length=2)


class CheckoutOut(BaseModel):
    order_id: str
    provider: str
    amount: int
    currency: str
    status: str
    checkout_url: str | None = None
    instructions: str = ""


class PaymentOrderOut(BaseModel):
    id: str
    provider: str
    amount: int
    currency: str
    status: str
    created_at: datetime
    paid_at: datetime | None = None

    class Config:
        from_attributes = True


class PaymentWebhookOut(BaseModel):
    ok: bool
    order_id: str | None = None
    status: str
    message: str = ""
