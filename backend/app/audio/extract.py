from __future__ import annotations

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


class AudioExtractionError(RuntimeError):
    """Raised when ffmpeg fails to extract a canonical audio track."""


def extract_wav(input_path: Path, output_path: Path) -> None:
    """Extract a 16 kHz mono PCM WAV from any ffmpeg-supported input.

    Raises AudioExtractionError on a non-zero ffmpeg exit, carrying a short
    stderr summary for the user-facing error message.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i", str(input_path),
        "-ac", "1",
        "-ar", "16000",
        "-vn",
        "-f", "wav",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        if output_path.exists():
            output_path.unlink(missing_ok=True)
        summary = _stderr_summary(proc.stderr)
        logger.error("ffmpeg failed (exit %s): %s", proc.returncode, proc.stderr)
        raise AudioExtractionError(summary)


def probe_duration(audio_path: Path) -> float:
    """Return audio duration in seconds via ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise AudioExtractionError(_stderr_summary(proc.stderr) or "ffprobe failed")
    try:
        return float(proc.stdout.strip())
    except ValueError as exc:
        raise AudioExtractionError(f"could not parse ffprobe output: {proc.stdout!r}") from exc


def _stderr_summary(stderr: str) -> str:
    """Pick the last non-empty line of ffmpeg stderr, which is usually the error."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    if not lines:
        return "ffmpeg failed without output"
    # ffmpeg's final useful line is typically the last non-empty one.
    return lines[-1][:200]
