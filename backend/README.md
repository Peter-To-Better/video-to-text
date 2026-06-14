# video-to-text backend

FastAPI app + in-process asyncio worker that transcribes uploaded media into SRT / TXT / JSON.

See the repo-root `README.md` for architecture and the full design under `openspec/changes/video-to-subtitle-platform/`.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
uvicorn app.main:app --reload --port 8000
```

## Tests

```bash
pytest
```

## Conventions

- File names: `snake_case` (Python standard).
- Module layout: `app/<capability>/<module>.py`.
- User-facing API `error` strings: zh-TW. Log messages and exception types: English.
