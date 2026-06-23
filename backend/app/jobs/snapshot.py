from __future__ import annotations

import json
import logging
from pathlib import Path

from app.jobs.model import Job

logger = logging.getLogger(__name__)


def write_snapshot(path: Path, job: Job) -> None:
    """Write a job.json snapshot atomically alongside the job's outputs.

    Atomic write (tmp + rename) prevents readers from seeing a half-written
    file if the process is killed mid-snapshot.
    """
    tmp = path.with_suffix(path.suffix + ".tmp")
    payload = job.model_dump(mode="json")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    tmp.replace(path)


def read_snapshot(path: Path) -> Job | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        return Job.model_validate(data)
    except (json.JSONDecodeError, ValueError) as exc:
        logger.warning("failed to read snapshot %s: %s", path, exc)
        return None
