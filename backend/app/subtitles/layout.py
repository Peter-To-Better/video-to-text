from __future__ import annotations

from app.settings import LayoutConfig
from app.subtitles.types import Cue, RawSegment
from app.subtitles.width import char_width, width

# Punctuation classes used both for time-splitting and line-wrapping.
SENTENCE_END = "。！？.!?"
COMMA_LIKE = "，,、;；:："
BREAKABLE_WHITESPACE = " 　\t"


def apply_layout(segments: list[RawSegment], config: LayoutConfig) -> list[Cue]:
    """Convert Whisper's raw segments into display-ready cues.

    Pipeline (in order):
    1. Time-split segments that exceed `max_cue_seconds`.
    2. Line-wrap each cue's text to fit `max_chars_per_line` width units.
    3. Split cues whose wrapped form needs more than `max_lines_per_cue` lines.
    4. Trim adjacent cues to enforce `min_gap_ms`.
    5. Merge tiny cues with their successor when limits allow.

    The function is idempotent: applying it again to its own output (via
    `cues_to_segments`) yields an identical cue list.
    """
    # 1. Time-split
    split_segs: list[RawSegment] = []
    for seg in segments:
        split_segs.extend(_time_split(seg, config.max_cue_seconds))

    # 2. Line-wrap each segment into a Cue
    wrapped: list[Cue] = []
    for seg in split_segs:
        lines = wrap_lines(seg.text.strip(), config.max_chars_per_line)
        if not lines:
            continue
        wrapped.append(Cue(start=seg.start, end=seg.end, lines=lines))

    # 3. Split cues that need more than max_lines_per_cue lines
    expanded: list[Cue] = []
    for cue in wrapped:
        expanded.extend(_split_cue_by_lines(cue, config.max_lines_per_cue))

    # 4. Trim gaps
    gapped = _enforce_gaps(expanded, config.min_gap_ms)

    # 5. Merge tiny cues
    return _merge_tiny(gapped, config)


def cues_to_segments(cues: list[Cue]) -> list[RawSegment]:
    """Convert cues back to raw segments — useful for testing idempotence."""
    return [RawSegment(start=c.start, end=c.end, text=c.text) for c in cues]


# ---------------------------------------------------------------------------
# Step 1: time-split
# ---------------------------------------------------------------------------

def _time_split(seg: RawSegment, max_seconds: float) -> list[RawSegment]:
    """Split a segment whose duration exceeds max_seconds.

    Prefers sentence-end punctuation, then comma-like, then proportional
    character position. Recurses until every piece fits within max_seconds.
    """
    duration = seg.end - seg.start
    if duration <= max_seconds or not seg.text.strip():
        return [seg]

    text = seg.text
    n = len(text)
    # Largest character index whose proportional time ≤ max_seconds.
    cutoff = max(1, int(n * (max_seconds / duration)))
    cutoff = min(cutoff, n - 1)

    split_idx = _latest_in(text, SENTENCE_END, cutoff)
    if split_idx is None:
        split_idx = _latest_in(text, COMMA_LIKE, cutoff)
    if split_idx is None:
        split_idx = _latest_in(text, BREAKABLE_WHITESPACE, cutoff)
    if split_idx is None:
        # Hard split at proportional position.
        split_idx = cutoff - 1

    left_chars = split_idx + 1
    left_text = text[:left_chars].strip()
    right_text = text[left_chars:].strip()

    if not left_text or not right_text:
        return [seg]

    mid_time = seg.start + duration * (left_chars / n)
    left = RawSegment(start=seg.start, end=mid_time, text=left_text)
    right = RawSegment(start=mid_time, end=seg.end, text=right_text)
    return _time_split(left, max_seconds) + _time_split(right, max_seconds)


def _latest_in(text: str, chars: str, upper: int) -> int | None:
    """Return the largest index i ≤ upper such that text[i] is in chars."""
    for i in range(min(upper, len(text) - 1), -1, -1):
        if text[i] in chars:
            return i
    return None


# ---------------------------------------------------------------------------
# Step 2: line wrap
# ---------------------------------------------------------------------------

def wrap_lines(text: str, max_width: int) -> list[str]:
    """Wrap text into lines whose width is ≤ max_width.

    Pre-existing newlines in the input are honoured as forced breaks (this is
    what makes the layout pass idempotent — re-wrapping already-wrapped text is
    a no-op).
    """
    if max_width <= 0:
        return [text] if text else []
    lines: list[str] = []
    for part in text.split("\n"):
        lines.extend(_wrap_single(part, max_width))
    return lines


def _wrap_single(text: str, max_width: int) -> list[str]:
    text = text.strip()
    if not text:
        return []

    out: list[str] = []
    pos = 0
    n = len(text)
    while pos < n:
        cum = 0
        end = pos
        last_break: int | None = None
        while end < n:
            w = char_width(text[end])
            if cum + w > max_width:
                break
            cum += w
            ch = text[end]
            if ch in BREAKABLE_WHITESPACE:
                last_break = end + 1
            elif ch in SENTENCE_END or ch in COMMA_LIKE:
                last_break = end + 1
            end += 1
        if end >= n:
            line = text[pos:end].rstrip()
            if line:
                out.append(line)
            break
        if last_break and last_break > pos:
            line = text[pos:last_break].rstrip()
            if line:
                out.append(line)
            pos = last_break
            while pos < n and text[pos] in BREAKABLE_WHITESPACE:
                pos += 1
        else:
            line = text[pos:end].rstrip()
            if line:
                out.append(line)
            pos = end
    return out


# ---------------------------------------------------------------------------
# Step 3: split over-line cues
# ---------------------------------------------------------------------------

def _split_cue_by_lines(cue: Cue, max_lines: int) -> list[Cue]:
    if len(cue.lines) <= max_lines:
        return [cue]

    groups: list[list[str]] = [
        cue.lines[i : i + max_lines] for i in range(0, len(cue.lines), max_lines)
    ]
    char_counts = [sum(len(line) for line in g) or 1 for g in groups]
    total = sum(char_counts)
    duration = cue.end - cue.start

    out: list[Cue] = []
    t = cue.start
    for i, (group, cc) in enumerate(zip(groups, char_counts, strict=True)):
        if i == len(groups) - 1:
            end_t = cue.end
        else:
            end_t = t + duration * (cc / total)
        out.append(Cue(start=t, end=end_t, lines=group))
        t = end_t
    return out


# ---------------------------------------------------------------------------
# Step 4: enforce inter-cue gaps
# ---------------------------------------------------------------------------

def _enforce_gaps(cues: list[Cue], min_gap_ms: int) -> list[Cue]:
    if not cues:
        return cues
    min_gap = min_gap_ms / 1000.0
    out = [Cue(start=c.start, end=c.end, lines=list(c.lines)) for c in cues]
    for i in range(len(out) - 1):
        gap = out[i + 1].start - out[i].end
        if gap < min_gap:
            new_end = out[i + 1].start - min_gap
            if new_end > out[i].start:
                out[i] = Cue(start=out[i].start, end=new_end, lines=out[i].lines)
    return out


# ---------------------------------------------------------------------------
# Step 5: merge tiny cues
# ---------------------------------------------------------------------------

def _merge_tiny(cues: list[Cue], config: LayoutConfig) -> list[Cue]:
    if not cues:
        return cues
    out: list[Cue] = [Cue(start=cues[0].start, end=cues[0].end, lines=list(cues[0].lines))]
    for cue in cues[1:]:
        prev = out[-1]
        if prev.duration < config.min_cue_seconds and _can_merge(prev, cue, config):
            out[-1] = Cue(
                start=prev.start,
                end=cue.end,
                lines=prev.lines + cue.lines,
            )
        else:
            out.append(Cue(start=cue.start, end=cue.end, lines=list(cue.lines)))
    return out


def _can_merge(prev: Cue, nxt: Cue, config: LayoutConfig) -> bool:
    merged_lines = prev.lines + nxt.lines
    if len(merged_lines) > config.max_lines_per_cue:
        return False
    if any(width(line) > config.max_chars_per_line for line in merged_lines):
        return False
    merged_duration = nxt.end - prev.start
    if merged_duration > config.max_cue_seconds:
        return False
    return True
