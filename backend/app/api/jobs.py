from __future__ import annotations

import logging
import shutil
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from app.jobs.model import (
    SUPPORTED_EXTENSIONS,
    SUPPORTED_MIME_TYPES,
    SUPPORTED_MODELS,
    Job,
    JobState,
)
from app.jobs.paths import JobPaths
from app.jobs.worker import Worker
from app.settings import Settings, get_settings

logger = logging.getLogger(__name__)

router = APIRouter()

OUTPUT_CONTENT_TYPES = {
    "srt": "application/x-subrip",
    "txt": "text/plain; charset=utf-8",
    "json": "application/json",
}


def _worker(request: Request) -> Worker:
    return request.app.state.worker


def _settings_dep() -> Settings:
    return get_settings()


@router.post("/jobs", status_code=201)
async def create_job(
    request: Request,
    file: UploadFile = File(...),
    model: str | None = Form(None),
    language: str | None = Form(None),
) -> JSONResponse:
    settings = get_settings()
    worker = _worker(request)

    # Validate model
    chosen_model = (model or settings.default_model).strip()
    if chosen_model not in SUPPORTED_MODELS:
        raise HTTPException(
            status_code=400,
            detail=f"不支援的模型：{chosen_model}。可用：{', '.join(SUPPORTED_MODELS)}",
        )

    # Validate extension / MIME
    original_filename = file.filename or "upload"
    extension = _extract_extension(original_filename)
    if extension not in SUPPORTED_EXTENSIONS:
        if not file.content_type or file.content_type not in SUPPORTED_MIME_TYPES:
            raise HTTPException(
                status_code=415,
                detail=f"不支援的檔案格式。可用：{', '.join(SUPPORTED_EXTENSIONS)}",
            )

    # Construct job + paths first so we can stream into the destination directly.
    chosen_language = (language or "").strip() or None
    job = Job(
        original_filename=original_filename,
        upload_extension=extension or ".bin",
        model=chosen_model,  # type: ignore[arg-type]
        language=chosen_language,
    )
    paths = JobPaths.for_job(settings, job.id, job.upload_extension)
    paths.ensure_dir()

    # Compute the upload byte budget. Two modes:
    #   - Hard cap mode: `MAX_UPLOAD_MB > 0` → that many MB, period.
    #   - Disk-aware mode: `MAX_UPLOAD_MB = 0` → take free_disk / 3, leaving
    #     room for ffmpeg's audio.wav extraction, other in-flight jobs, and OS.
    upload_budget = _compute_upload_budget(settings)
    written = 0
    try:
        with paths.upload.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if upload_budget > 0 and written > upload_budget:
                    out.close()
                    paths.upload.unlink(missing_ok=True)
                    shutil.rmtree(paths.job_dir, ignore_errors=True)
                    raise HTTPException(
                        status_code=413,
                        detail=_oversize_message(settings, upload_budget),
                    )
                out.write(chunk)
    finally:
        await file.close()

    await worker.submit(job)
    logger.info("queued job %s (%s, %.1f MB)", job.id, original_filename, written / 1_048_576)

    return JSONResponse(status_code=201, content={"job_id": job.id})


@router.get("/jobs/{job_id}")
async def get_job(request: Request, job_id: str) -> dict:
    worker = _worker(request)
    job = await worker.store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="找不到該工作")

    body: dict = {
        "id": job.id,
        "state": job.state.value,
        "progress": job.progress,
        "model": job.model,
        "language": job.language,
        "language_detected": job.language_detected,
        "original_filename": job.original_filename,
    }
    if job.error:
        body["error"] = job.error
    if job.state == JobState.done:
        body["outputs"] = {
            "srt": f"/api/jobs/{job.id}/output/srt",
            "txt": f"/api/jobs/{job.id}/output/txt",
            "json": f"/api/jobs/{job.id}/output/json",
        }
    return body


@router.get("/jobs/{job_id}/output/{fmt}")
async def download_output(request: Request, job_id: str, fmt: str) -> FileResponse:
    if fmt not in OUTPUT_CONTENT_TYPES:
        raise HTTPException(status_code=404, detail="找不到該下載格式")
    worker = _worker(request)
    job = await worker.store.get(job_id)
    if job is None or job.state != JobState.done:
        raise HTTPException(status_code=404, detail="該工作尚未完成或已過期")

    settings = get_settings()
    paths = JobPaths.for_job(settings, job.id, job.upload_extension)
    file_path: Path = paths.output_path(fmt)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="輸出檔案不存在")

    download_name = f"{job.filename_stem}.{fmt}"
    return FileResponse(
        path=file_path,
        media_type=OUTPUT_CONTENT_TYPES[fmt],
        filename=download_name,
    )


def _extract_extension(filename: str) -> str:
    if "." not in filename:
        return ""
    return "." + filename.rsplit(".", 1)[1].lower()


def _compute_upload_budget(settings: Settings) -> int:
    """Return the byte budget for an upload, or 0 to disable the check entirely."""
    if settings.max_upload_mb > 0:
        return settings.max_upload_bytes
    try:
        free = shutil.disk_usage(settings.jobs_dir).free
    except (FileNotFoundError, PermissionError):
        # Disk check unavailable — fail open rather than block all uploads.
        return 0
    # Leave 2/3 of free disk for ffmpeg's audio.wav, other in-flight jobs, and
    # OS overhead. Floor at 100 MB so tiny dev volumes still accept something.
    return max(free // 3, 100 * 1024 * 1024)


def _oversize_message(settings: Settings, upload_budget: int) -> str:
    if settings.max_upload_mb > 0:
        return f"檔案超過上限 {settings.max_upload_mb} MB"
    mb = upload_budget // (1024 * 1024)
    return f"剩餘可用空間不足，最大可上傳約 {mb} MB"
