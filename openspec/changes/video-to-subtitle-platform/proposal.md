## Why

Content creators, educators, and researchers regularly need subtitles or plain transcripts from video files, but mainstream options force a trade-off: paid SaaS (Otter, Rev) costs per minute and uploads private content to third parties, while running Whisper locally requires a Python environment most users do not have. This change introduces a self-hostable web platform that lets a user drop a video into a browser, runs an open-source speech model on the server, and returns SRT / TXT / JSON outputs — keeping content on infrastructure the operator controls and the per-job cost at zero.

## What Changes

- Add a React single-page frontend with a drag-and-drop upload area, job progress display, language hint selector, model-size selector (`medium` default / `large-v3` high-quality), and a download panel offering SRT / TXT / JSON.
- Add a FastAPI backend exposing: `POST /jobs` (multipart upload, returns job id), `GET /jobs/{id}` (status + progress), `GET /jobs/{id}/output/{format}` (download).
- Add an asynchronous transcription worker that runs `faster-whisper` (CTranslate2 Whisper) against the uploaded media, emits segment-level timestamps, and writes SRT / TXT / JSON outputs to a job working directory.
- Add a single-job lifecycle: upload → enqueue → transcribe → outputs ready → downloads available for a bounded retention window → files purged. No accounts, no persistent history.
- Add audio extraction via `ffmpeg` so common video containers (mp4, mov, mkv, webm) are accepted alongside raw audio (mp3, wav, m4a).
- Bound uploads by a disk-aware budget rather than a static megabyte cap: each upload may use at most `free_disk / 3` bytes by default, with a hard `MAX_UPLOAD_MB` cap as an opt-in. Duration limit is opt-in (off by default). A per-job transcription timeout (default 2 hours, configurable, disable by setting to 0) prevents a stuck or unreasonably long job from blocking the worker queue.
- Add a docker-compose deployment that bundles frontend, backend, worker, and model cache so the platform can be brought up with a single command on a host with a GPU (optional) or CPU only.
- Enable Whisper Silero VAD preprocessing by default to suppress hallucinations on silence and non-speech audio.
- Add a subtitle layout post-processing pass (max characters per line, max lines per cue, max cue duration, minimum inter-cue gap) so SRT / TXT / JSON outputs are immediately usable rather than raw Whisper segments.
- Render the user interface, the upload form labels, and the API's `error` field in Traditional Chinese (zh-TW). A multi-language UI (i18n) is deferred.
- Surface a UI hint that mixed Chinese / English content (e.g., Chinese narration with English technical terms) is best transcribed with the `large-v3` model.

## Capabilities

### New Capabilities

- `video-upload`: Accept user-submitted video/audio files through the browser, validate size and format, persist to a per-job working directory, and create a transcription job record.
- `transcription`: Run an open-source Whisper model against uploaded media, produce timestamped segments, and expose progress to the API.
- `subtitle-export`: Render transcription segments into downloadable SRT, plain-text TXT, and timestamped JSON outputs.
- `job-lifecycle`: Track per-job state (queued / running / done / failed), enforce a retention window, and clean up working directories after expiry.

### Modified Capabilities

<!-- Greenfield project — no existing specs to modify. -->

## Impact

- **New code**: `frontend/` (React + Vite + TypeScript SPA), `backend/` (FastAPI app + worker), `infra/` (docker-compose, Dockerfiles).
- **New runtime dependencies**: Python 3.11, `faster-whisper`, `ffmpeg`, FastAPI / Uvicorn, an in-process job queue (or Redis + RQ if we outgrow it).
- **New frontend dependencies**: React 18, Vite, TypeScript, a file-upload component, TanStack Query for job polling.
- **External assets**: Whisper model weights (~1.5 GB for `medium`, ~3 GB for `large-v3`) downloaded on first run and cached in a docker volume.
- **Disk**: Per-job working directory holds the uploaded media plus three output files; retention window (default 1 hour) bounds total disk usage.
- **New backend module** `backend/app/subtitles/layout.py` post-processes Whisper segments into display-ready cues; its output is what gets written to SRT / TXT / JSON. The API contract is unchanged.
- **No impact on existing systems**: greenfield project, no migration or backwards compatibility concerns.
