from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RawSegment:
    """A segment as emitted by Whisper: one start/end pair, one chunk of text."""

    start: float
    end: float
    text: str


@dataclass
class Cue:
    """A subtitle cue ready for rendering: timing plus pre-wrapped lines."""

    start: float
    end: float
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def duration(self) -> float:
        return self.end - self.start
