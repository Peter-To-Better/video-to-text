from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.jobs.model import Job, JobState
from app.jobs.store import JobStore


def _make_job(**overrides) -> Job:
    defaults = dict(original_filename="foo.mp4", upload_extension=".mp4")
    defaults.update(overrides)
    return Job(**defaults)


async def test_create_and_get() -> None:
    store = JobStore()
    job = _make_job()
    await store.create(job)
    fetched = await store.get(job.id)
    assert fetched is not None
    assert fetched.id == job.id


async def test_get_unknown_returns_none() -> None:
    store = JobStore()
    assert await store.get("nonexistent") is None


async def test_update_returns_new_job_with_changes() -> None:
    store = JobStore()
    job = _make_job()
    await store.create(job)
    updated = await store.update(job.id, state=JobState.transcribing, progress=0.5)
    assert updated is not None
    assert updated.state == JobState.transcribing
    assert updated.progress == 0.5
    # original instance not mutated
    assert job.state == JobState.queued


async def test_delete_removes_entry() -> None:
    store = JobStore()
    job = _make_job()
    await store.create(job)
    await store.delete(job.id)
    assert await store.get(job.id) is None


async def test_iter_expired_returns_only_terminal_and_old() -> None:
    store = JobStore()
    old_done = _make_job(
        created_at=datetime.now(timezone.utc) - timedelta(hours=2),
        state=JobState.done,
    )
    old_running = _make_job(
        created_at=datetime.now(timezone.utc) - timedelta(hours=2),
        state=JobState.transcribing,
    )
    fresh_done = _make_job(state=JobState.done)
    for j in (old_done, old_running, fresh_done):
        await store.create(j)

    expired = await store.iter_expired(retention_seconds=3600)
    expired_ids = {j.id for j in expired}
    assert old_done.id in expired_ids
    assert old_running.id not in expired_ids
    assert fresh_done.id not in expired_ids
