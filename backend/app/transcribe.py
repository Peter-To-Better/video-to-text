from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path

from app.settings import LayoutConfig
from app.subtitles.layout import apply_layout
from app.subtitles.types import Cue, RawSegment

logger = logging.getLogger(__name__)


class TranscriptionError(RuntimeError):
    """Raised when transcription fails irrecoverably (e.g., repeated OOM)."""


class Cancelled(Exception):
    """Raised when transcription is cancelled mid-run via the cancel event.

    The worker sets the event when the per-job timeout fires; the next
    iteration of the segment loop notices the flag and raises this, releasing
    the GPU / model before the worker starts the next job.
    """


# Cache loaded models keyed by (name, compute_type). Loading a Whisper model
# is expensive (~10–30 s plus model download on first use); reusing them across
# jobs is essential to overall throughput.
_model_cache: dict[tuple[str, str], object] = {}


def _get_model(name: str, compute_type: str):
    # Imported lazily so the rest of the app can be imported in environments
    # where faster-whisper is not installed (e.g., layout / render unit tests).
    from faster_whisper import WhisperModel

    key = (name, compute_type)
    if key not in _model_cache:
        logger.info("loading whisper model name=%s compute_type=%s", name, compute_type)
        _model_cache[key] = WhisperModel(name, device="auto", compute_type=compute_type)
    return _model_cache[key]


ProgressCallback = Callable[[float], None]


def run(
    audio_path: Path,
    *,
    model: str,
    language: str | None,
    vad_enabled: bool,
    layout_config: LayoutConfig,
    progress_cb: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> tuple[list[Cue], str, float]:
    """Transcribe an audio file and return (cues, detected_language, duration).

    On CUDA OOM, retries once with `compute_type="int8_float16"` (per design
    Decision 1 / spec). If both attempts fail, raises TranscriptionError.

    If `cancel` is provided, the segment loop checks it on every iteration and
    raises `Cancelled` when set. This is how the worker enforces the per-job
    timeout without leaking a thread that keeps the GPU busy.
    """
    try:
        raw, info = _do_transcribe(
            audio_path, model, language, vad_enabled, "default", progress_cb, cancel
        )
    except Cancelled:
        raise
    except RuntimeError as exc:
        if not _is_oom(exc):
            raise
        logger.warning("CUDA OOM on first attempt; retrying with int8_float16")
        try:
            raw, info = _do_transcribe(
                audio_path, model, language, vad_enabled, "int8_float16", progress_cb, cancel
            )
        except RuntimeError as exc2:
            if _is_oom(exc2):
                raise TranscriptionError(
                    f"模型 {model} 超出 GPU 記憶體上限，請改用較小的模型"
                ) from exc2
            raise

    cues = apply_layout(raw, layout_config)
    detected_language = getattr(info, "language", None) or language or "auto"
    duration = float(getattr(info, "duration", 0.0) or 0.0)
    return cues, detected_language, duration


def _do_transcribe(
    audio_path: Path,
    model_name: str,
    language: str | None,
    vad_enabled: bool,
    compute_type: str,
    progress_cb: ProgressCallback | None,
    cancel: threading.Event | None,
) -> tuple[list[RawSegment], object]:
    model = _get_model(model_name, compute_type)
    segments_iter, info = model.transcribe(
        str(audio_path),
        vad_filter=vad_enabled,
        language=language,
    )
    raw: list[RawSegment] = []
    duration = float(getattr(info, "duration", 0.0) or 0.0)
    for segment in segments_iter:
        if cancel is not None and cancel.is_set():
            raise Cancelled("transcription cancelled by timeout")
        raw.append(
            RawSegment(start=float(segment.start), end=float(segment.end), text=segment.text)
        )
        if progress_cb and duration > 0:
            progress_cb(min(0.99, segment.end / duration))
    return raw, info


def _is_oom(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "out of memory" in msg or "cuda" in msg and "memory" in msg
