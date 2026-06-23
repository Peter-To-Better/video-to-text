from __future__ import annotations

import asyncio
import logging
import shutil
import threading
from contextlib import suppress
from pathlib import Path

from app import transcribe
from app.audio.extract import AudioExtractionError, extract_wav, probe_duration
from app.jobs.model import Job, JobState
from app.jobs.paths import JobPaths
from app.jobs.snapshot import write_snapshot
from app.jobs.store import JobStore
from app.settings import Settings
from app.subtitles.render import render_json, render_srt, render_txt
from app.subtitles.types import Cue

logger = logging.getLogger(__name__)

CLEANUP_INTERVAL_SECONDS = 300  # 5 minutes


class Worker:
    """Single-concurrency job worker + retention cleanup, lifecycled with the app."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = JobStore()
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []
        self._loop: asyncio.AbstractEventLoop | None = None

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._tasks = [
            asyncio.create_task(self._process_loop(), name="worker-process-loop"),
            asyncio.create_task(self._cleanup_loop(), name="worker-cleanup-loop"),
        ]

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with suppress(asyncio.CancelledError):
                await task
        self._tasks = []

    async def submit(self, job: Job) -> None:
        paths = JobPaths.for_job(self.settings, job.id, job.upload_extension)
        await self.store.create(job)
        write_snapshot(paths.snapshot, job)
        await self.queue.put(job.id)

    # ------------------------------------------------------------------
    # Internal loops
    # ------------------------------------------------------------------

    async def _process_loop(self) -> None:
        while True:
            job_id = await self.queue.get()
            try:
                await self._process_job(job_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("unhandled error processing job %s", job_id)
                await self._fail(job_id, "處理過程發生未預期的錯誤，請重試")

    async def _cleanup_loop(self) -> None:
        while True:
            try:
                await self._run_cleanup_once()
            except Exception:
                logger.exception("retention cleanup raised")
            await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)

    # ------------------------------------------------------------------
    # Job pipeline
    # ------------------------------------------------------------------

    async def _process_job(self, job_id: str) -> None:
        job = await self.store.get(job_id)
        if job is None:
            return
        paths = JobPaths.for_job(self.settings, job.id, job.upload_extension)

        # Extract
        updated = await self._transition(
            job_id, paths, state=JobState.extracting_audio, progress=0.0
        )
        if updated is None:
            return
        try:
            await asyncio.to_thread(extract_wav, paths.upload, paths.audio)
        except AudioExtractionError as exc:
            await self._fail(job_id, f"音訊擷取失敗：{exc}")
            return

        try:
            duration = await asyncio.to_thread(probe_duration, paths.audio)
        except AudioExtractionError as exc:
            await self._fail(job_id, f"無法讀取音訊長度：{exc}")
            return

        # Duration cap is opt-in: max_duration_min = 0 means no limit.
        if self.settings.max_duration_min > 0:
            max_seconds = self.settings.max_duration_min * 60
            if duration > max_seconds:
                await self._fail(
                    job_id,
                    f"音訊長度 {int(duration)} 秒超過上限 {self.settings.max_duration_min} 分鐘",
                )
                return

        # Transcribe
        updated = await self._transition(
            job_id,
            paths,
            state=JobState.transcribing,
            progress=0.0,
            audio_duration_seconds=duration,
        )
        if updated is None:
            return

        progress_cb = self._make_progress_cb(job_id)
        cancel_event = threading.Event()

        try:
            cues, detected_lang, info_duration = await self._run_transcribe(
                updated, paths, progress_cb, cancel_event
            )
        except transcribe.TranscriptionError as exc:
            await self._fail(job_id, str(exc))
            return
        except transcribe.Cancelled:
            minutes = max(1, self.settings.job_timeout_seconds // 60)
            await self._fail(
                job_id,
                f"轉錄時間超過上限（{minutes} 分鐘），請改用較短的影片或較小的模型",
            )
            return
        except RuntimeError as exc:
            logger.exception("unexpected runtime error during transcription")
            await self._fail(job_id, f"轉錄失敗：{exc}")
            return

        # Write outputs
        effective_duration = info_duration or duration
        await asyncio.to_thread(_write_outputs, paths, cues, detected_lang, effective_duration)

        await self._transition(
            job_id,
            paths,
            state=JobState.done,
            progress=1.0,
            language_detected=detected_lang,
        )

    async def _run_transcribe(
        self,
        job: Job,
        paths: JobPaths,
        progress_cb,
        cancel_event: threading.Event,
    ) -> tuple[list[Cue], str, float]:
        """Run transcribe.run in a worker thread, enforcing the per-job timeout.

        On timeout we set the cancellation event and then await the thread to
        actually exit (the segment loop notices the flag on its next iteration).
        This prevents the next queued job from racing the timed-out one for the
        GPU / model.
        """
        loop = asyncio.get_running_loop()
        future = loop.run_in_executor(
            None,
            lambda: transcribe.run(
                paths.audio,
                model=job.model,
                language=job.language,
                vad_enabled=self.settings.whisper_vad_enabled,
                layout_config=self.settings.layout,
                progress_cb=progress_cb,
                cancel=cancel_event,
            ),
        )
        timeout = self.settings.job_timeout_seconds
        if timeout <= 0:
            return await future
        try:
            return await asyncio.wait_for(asyncio.shield(future), timeout=timeout)
        except TimeoutError:
            cancel_event.set()
            # Block until the worker thread actually exits — this is what makes
            # the timeout safe to overlap with the next job.
            try:
                return await future
            except transcribe.Cancelled:
                raise
            except Exception:
                # Thread may have crashed instead of cooperatively cancelling.
                raise transcribe.Cancelled("transcription cancelled (thread crash)")

    async def _transition(
        self,
        job_id: str,
        paths: JobPaths,
        **changes,
    ) -> Job | None:
        updated = await self.store.update(job_id, **changes)
        if updated is not None:
            write_snapshot(paths.snapshot, updated)
        return updated

    async def _fail(self, job_id: str, message: str) -> None:
        job = await self.store.get(job_id)
        if job is None:
            return
        paths = JobPaths.for_job(self.settings, job.id, job.upload_extension)
        await self._transition(job_id, paths, state=JobState.failed, error=message)
        logger.info("job %s failed: %s", job_id, message)

    def _make_progress_cb(self, job_id: str):
        loop = self._loop
        if loop is None:
            return lambda _p: None

        store = self.store

        def cb(progress: float) -> None:
            clamped = max(0.0, min(0.99, float(progress)))
            asyncio.run_coroutine_threadsafe(store.update(job_id, progress=clamped), loop)

        return cb

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    async def _run_cleanup_once(self) -> None:
        expired = await self.store.iter_expired(self.settings.retention_seconds)
        for job in expired:
            paths = JobPaths.for_job(self.settings, job.id, job.upload_extension)
            await asyncio.to_thread(_purge_dir, paths.job_dir)
            await self.store.delete(job.id)
            logger.info("retention: purged job %s", job.id)


def _write_outputs(paths: JobPaths, cues: list[Cue], language: str, duration: float) -> None:
    paths.srt.write_text(render_srt(cues), encoding="utf-8")
    paths.txt.write_text(render_txt(cues), encoding="utf-8")
    paths.json.write_text(render_json(cues, language=language, duration=duration), encoding="utf-8")


def _purge_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
