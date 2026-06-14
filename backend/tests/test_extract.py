from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from app.audio.extract import AudioExtractionError, extract_wav, probe_duration


pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg / ffprobe not available",
)


def test_extract_wav_writes_mono_16k(tmp_path: Path, sine_wav: Path) -> None:
    out = tmp_path / "audio.wav"
    extract_wav(sine_wav, out)
    assert out.exists()
    # ffprobe to assert sample rate + channels
    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "stream=sample_rate,channels",
            "-of", "default=noprint_wrappers=1",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "sample_rate=16000" in result.stdout
    assert "channels=1" in result.stdout


def test_extract_wav_raises_on_invalid_input(tmp_path: Path) -> None:
    bad = tmp_path / "not_audio.txt"
    bad.write_text("this is not a media file")
    with pytest.raises(AudioExtractionError):
        extract_wav(bad, tmp_path / "out.wav")


def test_probe_duration_returns_about_five_seconds(sine_wav: Path) -> None:
    duration = probe_duration(sine_wav)
    assert 4.5 <= duration <= 5.5
