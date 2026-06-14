from __future__ import annotations

import json

from app.subtitles.types import Cue


def _format_timestamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, ms = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def render_srt(cues: list[Cue]) -> str:
    """Render cues as a SubRip (.srt) document."""
    blocks: list[str] = []
    for i, cue in enumerate(cues, start=1):
        header = f"{_format_timestamp(cue.start)} --> {_format_timestamp(cue.end)}"
        body = cue.text or ""
        blocks.append(f"{i}\n{header}\n{body}\n")
    return "\n".join(blocks)


def render_txt(cues: list[Cue]) -> str:
    """Render cues as one cue per line of plain text — no timestamps."""
    return "\n".join(cue.text.replace("\n", " ").strip() for cue in cues if cue.text.strip()) + ("\n" if cues else "")


def render_json(cues: list[Cue], language: str, duration: float) -> str:
    payload = {
        "language": language,
        "duration": float(duration),
        "segments": [
            {
                "start": round(cue.start, 3),
                "end": round(cue.end, 3),
                "text": cue.text,
            }
            for cue in cues
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
