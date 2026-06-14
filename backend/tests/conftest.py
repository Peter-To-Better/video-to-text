from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from app.settings import LayoutConfig, Settings


@pytest.fixture
def temp_settings(tmp_path: Path) -> Settings:
    """A Settings instance whose jobs_dir / model_cache_dir live under tmp_path."""
    jobs_dir = tmp_path / "jobs"
    models_dir = tmp_path / "models"
    jobs_dir.mkdir()
    models_dir.mkdir()
    return Settings(
        jobs_dir=jobs_dir,
        model_cache_dir=models_dir,
        max_upload_mb=10,
        max_duration_min=60,
        retention_seconds=3600,
    )


@pytest.fixture
def default_layout() -> LayoutConfig:
    return LayoutConfig(
        max_chars_per_line=42,
        max_lines_per_cue=2,
        max_cue_seconds=7.0,
        min_cue_seconds=1.0,
        min_gap_ms=100,
    )


@pytest.fixture(scope="session")
def sine_wav(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A 5-second 16 kHz mono sine-wave WAV synthesised by ffmpeg.

    Used by extract / lifecycle tests as a stand-in for a real upload —
    Whisper happily transcribes this to a (mostly empty) transcript.
    """
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not available")
    out = tmp_path_factory.mktemp("fixtures") / "sine.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f", "lavfi",
            "-i", "sine=frequency=440:duration=5",
            "-ac", "1",
            "-ar", "16000",
            str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out
