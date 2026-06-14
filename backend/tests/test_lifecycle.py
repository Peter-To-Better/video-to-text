from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path

import pytest

# The full lifecycle test transcribes with faster-whisper `tiny`. Skipped by default
# because it downloads ~150 MB of model weights and takes 30+ seconds. Enable with:
#   RUN_LIFECYCLE_TEST=1 pytest tests/test_lifecycle.py
#
# Run on a host with ffmpeg available; the sine_wav fixture synthesises the input.

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIFECYCLE_TEST") != "1",
    reason="set RUN_LIFECYCLE_TEST=1 to run the end-to-end transcription test",
)


async def test_full_lifecycle_with_tiny_model(
    temp_settings, sine_wav: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Force the worker to use the tiny model so the test is cheap.
    settings = temp_settings.model_copy(update={"default_model": "tiny"})  # type: ignore[arg-type]

    from app.jobs.model import Job, JobState
    from app.jobs.paths import JobPaths
    from app.jobs.worker import Worker

    worker = Worker(settings=settings)
    await worker.start()
    try:
        # Pre-place an "upload" as a copy of the sine_wav fixture under .mp3 extension.
        job = Job(
            original_filename="hello.mp3",
            upload_extension=".mp3",
            model="tiny",  # type: ignore[arg-type]
            language=None,
        )
        paths = JobPaths.for_job(settings, job.id, job.upload_extension)
        paths.ensure_dir()
        shutil.copy(sine_wav, paths.upload)

        await worker.submit(job)

        # Poll up to 90s
        for _ in range(90):
            await asyncio.sleep(1)
            current = await worker.store.get(job.id)
            assert current is not None
            if current.state in (JobState.done, JobState.failed):
                break

        final = await worker.store.get(job.id)
        assert final is not None
        assert final.state == JobState.done, f"job failed: {final.error}"
        assert paths.srt.exists() and paths.txt.exists() and paths.json.exists()
    finally:
        await worker.stop()
