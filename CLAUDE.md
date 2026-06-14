# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Self-hostable video → subtitle platform. Browser uploads video → FastAPI extracts audio with `ffmpeg` → `faster-whisper` transcribes → SRT/TXT/JSON downloads. Single-host docker-compose deploy, in-process asyncio worker, **1 concurrent job**, filesystem-backed job dirs purged after `RETENTION_SECONDS`.

**No authentication.** Designed for single-user / trusted-network only — do not propose features that assume multi-tenancy or auth without flagging that constraint.

## Layout

- `backend/` — Python 3.11 FastAPI app (`app/<capability>/<module>.py`, e.g. `app/jobs/`, `app/subtitles/`, `app/audio/`), tests in `backend/tests/`
- `frontend/` — React 18 + Vite + TS + Tailwind + TanStack Query (scaffold not yet committed)
- `infra/` — docker-compose for single-host deploy
- `openspec/` — spec-driven change management; see `openspec/config.yaml` and `openspec/changes/`

## Dev commands

Full stack (matches production):
```
docker compose -f infra/docker-compose.yml up -d
```

Backend dev loop (from `backend/`):
```
pip install -e '.[dev]'
uvicorn app.main:app --reload --port 8000
pytest
ruff check
ruff format
```

Frontend dev loop (from `frontend/`, once scaffolded):
```
npm install
npm run dev   # http://localhost:5173, proxies /api → :8000
```

## Code style

**Backend (Python)** — ruff configured in `backend/pyproject.toml`: `line-length=100`, `target-version=py311`, rules `E,F,W,I,B,UP`. `snake_case` filenames per Python standard.

**Frontend (TypeScript/React)**:
- **Filenames are kebab-case** for every file in the React app, including components (`upload-zone.tsx`, `use-job.ts`). PascalCase export names inside are unchanged (`export function UploadZone()`).
- **Minimize `useEffect`.** Before reaching for it, check if the value can be (a) derived in render from props/state, (b) memoised with `useMemo`, or (c) handled inside an event handler. `useEffect` is reserved for synchronising with an external system (DOM API, network subscription) — not for data flow between components.
- **Prefer `useMemo`** for non-trivial computations and for stabilising object/array/callback references passed to children or used in hook deps. Pair with `useCallback` when passing a function to a memoised child.
- **Decompose components** at ~150 lines. Split when a component renders multiple distinct concerns or owns more than one independent state machine.

## User-facing language

All frontend UI text, frontend errors, and API `error` field strings are **Traditional Chinese (zh-TW)**. Server logs and exception types stay English. **No i18n library** — strings are inlined.

## Gotchas

- **`ffmpeg` is a hard system dep** (used to extract audio from uploads). Required in both dev and docker images.
- **First job triggers a one-time Whisper model download** (~1.5 GB for `medium`, ~3 GB for `large-v3`) into `models-volume`. Job will sit at `loading_model` for several minutes — **expected, not a bug.** Pre-warm with:
  ```
  docker compose -f infra/docker-compose.yml exec backend \
    python -c 'from faster_whisper import WhisperModel; WhisperModel("medium")'
  ```
- GPU auto-detected via `nvidia-container-toolkit`; falls back to CPU.
- Required env vars (see `.env.example`): `JOBS_DIR`, `MODEL_CACHE_DIR`, `CORS_ALLOW_ORIGINS`.
- Subtitle layout invariants: CJK-aware line wrap, max 7 s per cue, ≥ 100 ms gaps, max 42 chars/line (configurable). Keep these in mind for any change to the cue array post-processing in `app/subtitles/`.

## Change workflow

This repo uses **OpenSpec** for non-trivial changes (`openspec/changes/<change-name>/`). Before implementing a feature larger than a small fix, check `openspec/config.yaml` rules and prefer the `/opsx:propose` or `/opsx:new` flow over ad-hoc edits.
