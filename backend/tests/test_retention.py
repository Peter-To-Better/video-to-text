from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.jobs.model import Job, JobState
from app.jobs.paths import JobPaths
from app.jobs.worker import Worker
from app.settings import Settings


async def test_expired_terminal_job_is_purged(temp_settings: Settings) -> None:
    settings = temp_settings.model_copy(update={"retention_seconds": 60})
    worker = Worker(settings=settings)

    old_done = Job(
        original_filename="foo.mp4",
        upload_extension=".mp4",
        state=JobState.done,
        created_at=datetime.now(timezone.utc) - timedelta(hours=2),
    )
    paths = JobPaths.for_job(settings, old_done.id, old_done.upload_extension)
    paths.ensure_dir()
    (paths.job_dir / "marker").write_text("present")
    await worker.store.create(old_done)

    await worker._run_cleanup_once()

    assert await worker.store.get(old_done.id) is None
    assert not paths.job_dir.exists()


async def test_active_job_is_not_purged(temp_settings: Settings) -> None:
    settings = temp_settings.model_copy(update={"retention_seconds": 60})
    worker = Worker(settings=settings)

    running = Job(
        original_filename="foo.mp4",
        upload_extension=".mp4",
        state=JobState.transcribing,
        created_at=datetime.now(timezone.utc) - timedelta(hours=2),
    )
    paths = JobPaths.for_job(settings, running.id, running.upload_extension)
    paths.ensure_dir()
    (paths.job_dir / "marker").write_text("present")
    await worker.store.create(running)

    await worker._run_cleanup_once()

    assert await worker.store.get(running.id) is not None
    assert paths.job_dir.exists()
