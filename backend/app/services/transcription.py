from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable
from faster_whisper import WhisperModel
from ..core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class WordTS:
    start: float
    end: float
    word: str


@dataclass
class SegmentTS:
    start: float
    end: float
    text: str
    words: list[WordTS]


_model: WhisperModel | None = None


def get_model() -> WhisperModel:
    global _model
    if _model is None:
        logger.info(
            "Loading Whisper model %s (device=%s, compute_type=%s)",
            settings.whisper_model,
            settings.whisper_device,
            settings.whisper_compute_type,
        )
        _model = WhisperModel(
            settings.whisper_model,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
        )
        logger.info("Whisper model loaded")
    return _model


def transcribe_video(
    audio_or_video_path: str,
    progress_cb: Callable[[int], None] | None = None,
    language: str | None = None,
) -> list[SegmentTS]:
    """
    Real transcription using Faster-Whisper. Returns segments with word timestamps.
    progress_cb receives rough percent [0-100].
    language: None/"auto" for detection, or language code like "ur"/"hi".
    """
    logger.info("Starting transcription: %s", audio_or_video_path)
    model = get_model()
    lang = (language or "").strip().lower()
    if lang in {"", "auto"}:
        lang = None
    segments_iter, info = model.transcribe(
        audio_or_video_path,
        language=lang,
        word_timestamps=True,
        vad_filter=True,
        beam_size=5,
    )
    duration = float(getattr(info, "duration", 0.0) or 0.0)
    out: list[SegmentTS] = []
    last_pct = 0
    for seg in segments_iter:
        words = []
        if seg.words:
            for w in seg.words:
                if w.word is None:
                    continue
                words.append(WordTS(start=float(w.start or seg.start), end=float(w.end or seg.end), word=str(w.word)))
        out.append(SegmentTS(start=float(seg.start), end=float(seg.end), text=(seg.text or "").strip(), words=words))
        if progress_cb and duration > 0:
            pct = min(99, int((float(seg.end) / duration) * 100))
            if pct >= last_pct + 2:
                last_pct = pct
                progress_cb(pct)
    if progress_cb:
        progress_cb(100)
    logger.info("Transcription complete: %d segments", len(out))
    return out
