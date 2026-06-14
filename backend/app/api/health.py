from __future__ import annotations

import shutil

from fastapi import APIRouter

from app.settings import get_settings

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    jobs_free = _free_bytes(settings.jobs_dir)
    return {
        "status": "ok",
        "jobs_dir_free_bytes": jobs_free,
        "model_cache_present": _model_cache_present(settings.model_cache_dir),
    }


def _free_bytes(path) -> int:
    try:
        return shutil.disk_usage(path).free
    except (FileNotFoundError, PermissionError):
        return -1


def _model_cache_present(model_cache_dir) -> bool:
    try:
        return any(model_cache_dir.iterdir())
    except (FileNotFoundError, PermissionError):
        return False
