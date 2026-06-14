from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health, jobs
from app.jobs.worker import Worker
from app.settings import get_settings

logger = logging.getLogger("app")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s :: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    worker = Worker(settings=settings)
    app.state.worker = worker
    await worker.start()
    logger.info("worker started; jobs_dir=%s model_cache_dir=%s", settings.jobs_dir, settings.model_cache_dir)
    try:
        yield
    finally:
        await worker.stop()
        logger.info("worker stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="video-to-text", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    app.include_router(jobs.router, prefix="/api")
    app.include_router(health.router, prefix="/api")
    return app


app = create_app()
