from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.settings import Settings


@dataclass(frozen=True)
class JobPaths:
    job_dir: Path
    upload: Path
    audio: Path
    srt: Path
    txt: Path
    json: Path
    snapshot: Path

    @classmethod
    def for_job(cls, settings: Settings, job_id: str, upload_extension: str) -> "JobPaths":
        job_dir = settings.jobs_dir / job_id
        return cls(
            job_dir=job_dir,
            upload=job_dir / f"upload{upload_extension}",
            audio=job_dir / "audio.wav",
            srt=job_dir / "output.srt",
            txt=job_dir / "output.txt",
            json=job_dir / "output.json",
            snapshot=job_dir / "job.json",
        )

    def ensure_dir(self) -> None:
        self.job_dir.mkdir(parents=True, exist_ok=True)

    def output_path(self, fmt: str) -> Path:
        if fmt == "srt":
            return self.srt
        if fmt == "txt":
            return self.txt
        if fmt == "json":
            return self.json
        raise ValueError(f"unknown output format: {fmt}")
