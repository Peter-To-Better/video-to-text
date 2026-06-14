from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import jobs as jobs_api
from app.jobs.model import Job
from app.settings import Settings


def _has_cjk(s: str) -> bool:
    return bool(re.search(r"[一-鿿]", s))


class _StubWorker:
    """A test double that records submissions without actually transcribing."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.submitted: list[Job] = []
        from app.jobs.store import JobStore

        self.store = JobStore()

    async def submit(self, job: Job) -> None:
        await self.store.create(job)
        self.submitted.append(job)


@pytest.fixture
def client(temp_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr("app.settings.get_settings", lambda: temp_settings)
    monkeypatch.setattr("app.api.jobs.get_settings", lambda: temp_settings)

    app = FastAPI()
    app.state.worker = _StubWorker(temp_settings)
    app.include_router(jobs_api.router, prefix="/api")
    return TestClient(app)


def test_invalid_model_returns_400_with_chinese_message(client: TestClient) -> None:
    response = client.post(
        "/api/jobs",
        files={"file": ("foo.mp4", b"\x00" * 16, "video/mp4")},
        data={"model": "extra-large"},
    )
    assert response.status_code == 400
    assert _has_cjk(response.json()["detail"])


def test_unsupported_format_returns_415_with_chinese_message(client: TestClient) -> None:
    response = client.post(
        "/api/jobs",
        files={"file": ("foo.flv", b"\x00" * 16, "video/x-flv")},
    )
    assert response.status_code == 415
    assert _has_cjk(response.json()["detail"])


def test_oversized_upload_returns_413_with_chinese_message(
    client: TestClient, temp_settings: Settings
) -> None:
    payload = b"\x00" * (temp_settings.max_upload_bytes + 1024)
    response = client.post(
        "/api/jobs",
        files={"file": ("foo.mp4", payload, "video/mp4")},
    )
    assert response.status_code == 413
    assert _has_cjk(response.json()["detail"])


def test_valid_upload_returns_201_with_job_id(client: TestClient) -> None:
    response = client.post(
        "/api/jobs",
        files={"file": ("hello.mp4", b"\x00" * 1024, "video/mp4")},
    )
    assert response.status_code == 201
    body = response.json()
    assert "job_id" in body
    assert len(body["job_id"]) > 0


def test_uploaded_file_lands_in_job_dir(client: TestClient, temp_settings: Settings) -> None:
    response = client.post(
        "/api/jobs",
        files={"file": ("hello.mp4", b"abc123", "video/mp4")},
    )
    job_id = response.json()["job_id"]
    upload = temp_settings.jobs_dir / job_id / "upload.mp4"
    assert upload.exists()
    assert upload.read_bytes() == b"abc123"
