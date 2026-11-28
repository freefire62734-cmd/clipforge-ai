from __future__ import annotations

import logging
from pathlib import Path
from .transcription import SegmentTS, WordTS

logger = logging.getLogger(__name__)

# ASS subtitle styles. Word-level highlighting is done by emitting one event per
# word window, each showing the whole short line with the active word recolored.
# Events now run from one word start to the next (not word start to word end), so
# captions stay stable through normal speech and clear quickly during real pauses.

STYLES = {
    "bold_yellow": {
        "font": "Arial Black",
        "fontsize": 42,
        "primary": "&H00FFFFFF",
        "secondary": "&H0000FFFF",  # active word: yellow (ASS BGR)
        "outline": "&H00000000",    # solid black outline
        "back": "&H90000000",       # semi-transparent black shadow
        "bold": -1,
        "italic": 0,
        "outline_w": 4,
        "shadow": 2,
        "alignment": 2,             # bottom-center anchor (horizontal center; height via margin_v)
        "margin_v": 600,            # lower-middle of a 1920px frame (~31% up from the bottom)
        "margin_h": 30,             # wider usable width so long phrases stay on one line
    },
    "clean_white": {
        "font": "Arial",
        "fontsize": 42,
        "primary": "&H00FFFFFF",
        "secondary": "&H0000D7FF",
        "outline": "&H00000000",
        "back": "&H90000000",
        "bold": 0,
        "italic": 0,
        "outline_w": 3,
        "shadow": 2,
        "alignment": 2,
        "margin_v": 600,            # lower-middle of a 1920px frame (~31% up from the bottom)
        "margin_h": 30,             # wider usable width so long phrases stay on one line
    },
    "neon_cyan": {
        "font": "Arial Black",
        "fontsize": 42,
        "primary": "&H00FFFFFF",
        "secondary": "&H00FFFF00",  # cyan in ASS BGR
        "outline": "&H00101010",
        "back": "&H90000000",
        "bold": -1,
        "italic": 0,
        "outline_w": 4,
        "shadow": 2,
        "alignment": 2,
        "margin_v": 600,            # lower-middle of a 1920px frame (~31% up from the bottom)
        "margin_h": 30,             # wider usable width so long phrases stay on one line
    },
}

PRO_ONLY_STYLES = {"neon_cyan"}

# Caption compactness / timing
# Captions are grouped to fit ONE visual line; WrapStyle 2 prevents libass from
# auto-wrapping, so the width guard below is what decides when a new group starts.
MAX_WORDS_PER_LINE = 11
MAX_CHARS_PER_LINE = 48
PAUSE_GAP = 0.28      # gap above this is treated as a real speech pause
PAUSE_TAIL = 0.10     # keep caption this long after the last word, then clear
MIN_EVENT = 0.06
BOUNDARY_TRIM = 0.01  # avoid double-render at adjacent event boundaries

PLAYRES_W = 1080
# Conservative per-character width weights (em fractions) calibrated against
# GDI measurements of the actual Windows fonts used by the styles above.
_NARROW_CHARS = set("iljtfr.,:;'!|()[]  ")
_WIDE_CHARS = set("mwMW@%")
_FONT_WIDTH_FACTOR = {"Arial Black": 1.18, "Arial": 1.02}


def available_styles(plan: str) -> list[str]:
    if plan == "pro":
        return list(STYLES.keys())
    return [k for k in STYLES.keys() if k not in PRO_ONLY_STYLES]


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


def _word_text(w: WordTS) -> str:
    return str(w.word or "").strip()


def _ends_sentence(token: str) -> bool:
    return token.endswith((".", "!", "?", ":", ";"))


def _estimated_width(text: str, style: dict) -> float:
    """Conservative estimate of rendered text width in PlayRes pixels."""
    units = 0.0
    for ch in text:
        if ch in _NARROW_CHARS:
            units += 0.32
        elif ch in _WIDE_CHARS:
            units += 0.88
        elif ch.isupper():
            units += 0.70
        else:
            units += 0.58
    factor = _FONT_WIDTH_FACTOR.get(style.get("font", "Arial"), 1.10)
    return units * float(style.get("fontsize", 42)) * factor


def _group_words(words: list[WordTS], style: dict) -> list[list[WordTS]]:
    """Group words into lines that fit on ONE rendered line whenever possible."""
    groups: list[list[WordTS]] = []
    current: list[WordTS] = []
    current_text = ""
    chars = 0
    max_width = PLAYRES_W - 2 * float(style.get("margin_h", 30))

    for w in words:
        token = _word_text(w)
        if not token:
            continue
        candidate = f"{current_text} {token}".strip() if current_text else token
        addition = len(token) + (1 if current else 0)
        if current and (
            len(current) >= MAX_WORDS_PER_LINE
            or chars + addition > MAX_CHARS_PER_LINE
            or _estimated_width(candidate, style) > max_width
            or _ends_sentence(_word_text(current[-1]))
        ):
            groups.append(current)
            current = []
            current_text = ""
            chars = 0
            candidate = token
        current.append(w)
        current_text = candidate
        chars += addition

    if current:
        groups.append(current)
    return groups


def _synthesize_words(seg: SegmentTS, clip_start: float, clip_end: float) -> list[WordTS]:
    """Approximate word timings for segments that only have segment-level timing."""
    tokens = [t for t in (seg.text or "").split() if t.strip()]
    if not tokens:
        return []
    ss = max(clip_start, seg.start)
    se = min(clip_end, seg.end)
    if se <= ss:
        return []
    weights = [max(1, len(t)) for t in tokens]
    total = sum(weights)
    cursor = ss
    out: list[WordTS] = []
    for token, weight in zip(tokens, weights):
        dur = (se - ss) * weight / total
        out.append(WordTS(start=cursor, end=cursor + dur, word=token))
        cursor += dur
    return out


def _line_text(group: list[WordTS], active_idx: int, style: dict) -> str:
    parts: list[str] = []
    for j, w in enumerate(group):
        token = _escape_ass(_word_text(w))
        if not token:
            continue
        if j == active_idx:
            parts.append(f"{{\\c{style['secondary']}\\b1}}{token}{{\\r}}")
        else:
            parts.append(f"{{\\c{style['primary']}}}{token}{{\\r}}")
    return " ".join(parts)


def _add_word_events(
    words: list[WordTS],
    clip_start: float,
    clip_end: float,
    style: dict,
    events: list[str],
) -> None:
    # ASS timeline is relative to the rendered clip, not the source video.
    dur = max(0.0, clip_end - clip_start)
    rel: list[WordTS] = []
    for w in words:
        ws = w.start - clip_start
        we = w.end - clip_start
        if we <= 0 or ws >= dur:
            continue
        rel.append(WordTS(max(0.0, ws), min(dur, we), w.word))

    words = sorted(rel, key=lambda w: w.start)
    for group in _group_words(words, style):
        line_start = group[0].start
        line_end = min(dur, group[-1].end + PAUSE_TAIL)
        if line_end - line_start < MIN_EVENT:
            continue

        group_end = min(dur, group[-1].end)
        for i, w in enumerate(group):
            ws = w.start
            if i + 1 < len(group):
                nxt = group[i + 1]
                gap = nxt.start - w.end
                if gap > PAUSE_GAP:
                    # Real pause: end shortly after this word, leave a clean gap.
                    we = min(dur, w.end + PAUSE_TAIL)
                else:
                    # Normal speech: stay visible until the next word begins.
                    we = min(dur, nxt.start - BOUNDARY_TRIM)
            else:
                we = line_end if line_end > group_end else group_end + PAUSE_TAIL

            we = max(we, ws + MIN_EVENT)
            we = min(we, dur)
            if we - ws < MIN_EVENT:
                continue

            text = _line_text(group, i, style)
            events.append(f"Dialogue: 0,{_ass_time(ws)},{_ass_time(we)},Default,,0,0,0,,{text}")


def write_ass_for_clip(
    segments: list[SegmentTS],
    clip_start: float,
    clip_end: float,
    out_path: str | Path,
    style_name: str = "bold_yellow",
) -> Path:
    style_name = style_name if style_name in STYLES else "bold_yellow"
    s = STYLES[style_name]
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,{s['font']},{s['fontsize']},{s['primary']},{s['secondary']},{s['outline']},{s['back']},{s['bold']},{s['italic']},0,0,100,100,0,0,1,{s['outline_w']},{s['shadow']},{s['alignment']},{s['margin_h']},{s['margin_h']},{s['margin_v']},1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    events: list[str] = []

    for seg in segments:
        if seg.end <= clip_start or seg.start >= clip_end:
            continue

        words = [w for w in seg.words if w.end > clip_start and w.start < clip_end]
        if not words:
            words = _synthesize_words(seg, clip_start, clip_end)

        if words:
            _add_word_events(words, clip_start, clip_end, s, events)
        else:
            ss = max(clip_start, seg.start) - clip_start
            se = min(clip_end, seg.end + PAUSE_TAIL) - clip_start
            if se - ss <= MIN_EVENT:
                continue
            text = _escape_ass(seg.text.strip())
            if text:
                events.append(f"Dialogue: 0,{_ass_time(ss)},{_ass_time(se)},Default,,0,0,0,,{text}")

    if not events:
        # Ensure file exists; render will still work without visible subs.
        events.append("Dialogue: 0,0:00:00.00,0:00:00.50,Default,,0,0,0,, ")

    out.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    logger.info("ASS subtitles written: %s (%d events)", out, len(events))
    return out
