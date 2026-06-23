from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field

# Server-side allowlist of Whisper model names. The frontend dropdown only
# surfaces `medium` and `large-v3` (per design Decision 1); `tiny` / `base` /
# `small` are accepted here so operators on CPU-only hosts can set
# `DEFAULT_MODEL=small` for faster transcription on dev machines or
# small-instance prod.
#
# `Job.model` is plain `str` so test fixtures can use any model name without
# bypassing this allowlist — validation happens at the upload boundary.
SUPPORTED_MODELS: tuple[str, ...] = (
    "tiny",
    "base",
    "small",
    "medium",
    "large-v3",
)

# MIME types and extensions accepted at the upload boundary.
SUPPORTED_EXTENSIONS: tuple[str, ...] = (".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".m4a")
SUPPORTED_MIME_TYPES: tuple[str, ...] = (
    "video/mp4",
    "video/quicktime",
    "video/x-matroska",
    "video/webm",
    "audio/mpeg",
    "audio/mp3",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/mp4",
    "audio/x-m4a",
)


class JobState(str, Enum):
    queued = "queued"
    extracting_audio = "extracting_audio"
    transcribing = "transcribing"
    done = "done"
    failed = "failed"


TERMINAL_STATES = frozenset({JobState.done, JobState.failed})


class Job(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    state: JobState = JobState.queued
    progress: float = 0.0
    error: str | None = None

    model: str = "medium"
    language: str | None = None  # None = auto-detect
    language_detected: str | None = None

    original_filename: str
    upload_extension: str  # ".mp4" etc., stored so we can name downloads

    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    audio_duration_seconds: float | None = None

    def is_terminal(self) -> bool:
        return self.state in TERMINAL_STATES

    @property
    def filename_stem(self) -> str:
        stem = (
            self.original_filename.rsplit(".", 1)[0]
            if "." in self.original_filename
            else self.original_filename
        )
        return stem or "subtitles"
