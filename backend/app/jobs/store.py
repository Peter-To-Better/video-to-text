from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import datetime, timezone

from app.jobs.model import Job, JobState, TERMINAL_STATES


class JobStore:
    """Asyncio-safe in-memory job index.

    Job records live for the lifetime of the FastAPI process. They are persisted
    to the per-job working directory's `job.json` so that downloads survive a
    process restart even though the live index does not.
    """

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = asyncio.Lock()

    async def create(self, job: Job) -> None:
        async with self._lock:
            self._jobs[job.id] = job

    async def get(self, job_id: str) -> Job | None:
        async with self._lock:
            return self._jobs.get(job_id)

    async def update(self, job_id: str, **changes) -> Job | None:
        async with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            updated = job.model_copy(update=changes)
            self._jobs[job_id] = updated
            return updated

    async def delete(self, job_id: str) -> None:
        async with self._lock:
            self._jobs.pop(job_id, None)

    async def all(self) -> list[Job]:
        async with self._lock:
            return list(self._jobs.values())

    async def iter_expired(self, retention_seconds: int) -> list[Job]:
        """Return terminal-state jobs whose age exceeds the retention window.

        Active jobs (queued / extracting / transcribing) are never returned,
        regardless of age.
        """
        cutoff = datetime.now(timezone.utc).timestamp() - retention_seconds
        async with self._lock:
            return [
                job
                for job in self._jobs.values()
                if job.state in TERMINAL_STATES
                and job.created_at.timestamp() < cutoff
            ]
