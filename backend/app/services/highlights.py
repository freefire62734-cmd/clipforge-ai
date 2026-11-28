from __future__ import annotations

import re
from dataclasses import dataclass
from .transcription import SegmentTS

HOOK_WORDS = {
    "secret", "mistake", "why", "how", "best", "worst", "crazy", "insane", "amazing", "shocking",
    "never", "always", "stop", "must", "important", "truth", "money", "fast", "easy", "hard",
    "you", "your", "watch", "look", "wait", "what", "wow",
}

FILLER = {"uh", "um", "like", "you know", "sort of", "kind of"}


@dataclass
class Highlight:
    start: float
    end: float
    score: float
    title: str
    reason: str


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _score_window(segments: list[SegmentTS]) -> tuple[float, str]:
    text = _normalize_text(" ".join(s.text for s in segments))
    words = re.findall(r"[a-zA-Z']+", text)
    if not words:
        return 0.0, "No speech"
    word_count = len(words)
    unique_ratio = len(set(words)) / max(1, word_count)
    hook_hits = sum(1 for w in words if w in HOOK_WORDS)
    punct_bonus = 1.5 if any(ch in text for ch in "?!") else 0.0
    filler_hits = sum(text.count(f) for f in FILLER)
    length_sec = max(0.1, segments[-1].end - segments[0].start)
    density = word_count / length_sec  # words/sec

    # Heuristic: prefer energetic, hooky, concise windows with moderate speech density.
    score = 0.0
    score += min(4.0, hook_hits * 0.6)
    score += min(2.0, unique_ratio * 2.0)
    score += punct_bonus
    score += min(2.0, density / 3.0)
    score -= min(2.0, filler_hits * 0.3)
    # penalize too short/long
    if length_sec < 12:
        score -= (12 - length_sec) * 0.08
    if length_sec > 45:
        score -= (length_sec - 45) * 0.05

    reason_bits = []
    if hook_hits:
        reason_bits.append(f"hook words ({hook_hits})")
    if punct_bonus:
        reason_bits.append("expressive punctuation")
    reason_bits.append(f"speech density {density:.1f} w/s")
    reason_bits.append(f"unique ratio {unique_ratio:.2f}")
    return max(0.0, score), ", ".join(reason_bits)


def _title_from_text(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    cleaned = re.sub(r"[^\w\s'?!.-]", "", cleaned)
    words = cleaned.split()
    title = " ".join(words[:7]).strip() or "Highlight Clip"
    return title[:60]


def detect_highlights(
    segments: list[SegmentTS],
    max_clips: int = 5,
    min_len: float = 15.0,
    max_len: float = 40.0,
) -> list[Highlight]:
    """
    Real transcript-based heuristic highlight detection.
    Slides over transcript segments to form candidate windows and ranks by score.
    """
    if not segments:
        return []

    # Build candidate windows by contiguous segments
    candidates: list[Highlight] = []
    n = len(segments)
    for i in range(n):
        j = i
        while j < n:
            window = segments[i : j + 1]
            start = float(window[0].start)
            end = float(window[-1].end)
            dur = end - start
            if dur > max_len:
                break
            if dur >= min_len:
                score, reason = _score_window(window)
                text = " ".join(s.text for s in window).strip()
                candidates.append(Highlight(start=start, end=end, score=score, title=_title_from_text(text), reason=reason))
            j += 1

    if not candidates:
        # Fallback: chunk whole transcript
        total_start = segments[0].start
        total_end = segments[-1].end
        t = total_start
        while t < total_end and len(candidates) < max_clips:
            e = min(total_end, t + min_len)
            window = [s for s in segments if s.end > t and s.start < e]
            score, reason = _score_window(window) if window else (0.1, "Fallback window")
            text = " ".join(s.text for s in window).strip()
            candidates.append(Highlight(start=t, end=e, score=score, title=_title_from_text(text), reason=reason))
            t += min_len

    candidates.sort(key=lambda h: h.score, reverse=True)

    selected: list[Highlight] = []
    for cand in candidates:
        if len(selected) >= max_clips:
            break
        overlap = False
        for s in selected:
            inter = max(0.0, min(cand.end, s.end) - max(cand.start, s.start))
            union = (cand.end - cand.start) + (s.end - s.start) - inter
            if union > 0 and (inter / union) > 0.35:
                overlap = True
                break
        if not overlap:
            selected.append(cand)

    selected.sort(key=lambda h: h.start)
    # Re-title with index for UI clarity
    for idx, h in enumerate(selected, 1):
        h.title = f"{idx}. {h.title}"[:60]
    return selected
