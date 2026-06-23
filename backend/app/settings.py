from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True)
class LayoutConfig:
    """Subtitle layout constraints, derived from Settings.

    All five knobs are env-configurable so operators can tune for their content
    (long-form podcasts vs. snappy YouTube clips, English vs. CJK).
    """

    max_chars_per_line: int
    max_lines_per_cue: int
    max_cue_seconds: float
    min_cue_seconds: float
    min_gap_ms: int


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Upload constraints. `max_upload_mb = 0` switches to disk-aware mode: each
    # upload is bounded by `free_disk / 3` so an in-flight upload cannot starve
    # the ffmpeg extraction and other jobs. Set to a positive number to enforce
    # a hard cap instead.
    max_upload_mb: int = 0
    # `max_duration_min = 0` disables the post-extraction duration cap. Set to
    # a positive number to reject audio longer than that many minutes.
    max_duration_min: int = 0

    # Job retention
    retention_seconds: int = 3600

    # Per-job transcription timeout. `0` disables it. Default 2 hours catches
    # stuck jobs from blocking the worker queue forever.
    job_timeout_seconds: int = 7200

    # Whisper
    default_model: str = "large-v3-turbo"
    whisper_vad_enabled: bool = True

    # Storage
    jobs_dir: Path = Path("/data/jobs")
    model_cache_dir: Path = Path("/data/models")

    # Subtitle layout
    sub_max_chars_per_line: int = 42
    sub_max_lines_per_cue: int = 2
    sub_max_cue_seconds: float = 7.0
    sub_min_cue_seconds: float = 1.0
    sub_min_gap_ms: int = 100

    # CORS
    cors_allow_origins: str = "http://localhost:5173,http://localhost"

    @property
    def cors_allow_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]

    @property
    def layout(self) -> LayoutConfig:
        return LayoutConfig(
            max_chars_per_line=self.sub_max_chars_per_line,
            max_lines_per_cue=self.sub_max_lines_per_cue,
            max_cue_seconds=self.sub_max_cue_seconds,
            min_cue_seconds=self.sub_min_cue_seconds,
            min_gap_ms=self.sub_min_gap_ms,
        )

    @property
    def max_upload_bytes(self) -> int:
        """Hard upload cap in bytes, or 0 when running in disk-aware mode."""
        return self.max_upload_mb * 1024 * 1024


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
        _settings.jobs_dir.mkdir(parents=True, exist_ok=True)
        _settings.model_cache_dir.mkdir(parents=True, exist_ok=True)
    return _settings
