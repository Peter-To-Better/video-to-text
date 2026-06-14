## Context

Greenfield project. The operator wants a self-hostable web platform where a non-technical user uploads a video in a browser and downloads SRT / TXT / JSON subtitle outputs produced by an open-source speech-to-text model. The proposal fixes four high-level choices: React frontend, FastAPI backend, `faster-whisper` for transcription, and no user accounts. This document fills in the architecture-level decisions those four choices leave open.

Constraints:

- Single-operator deploy via `docker compose up`. No managed cloud services in the MVP.
- Whisper model weights are large (1.5 GB for `medium`, ~3 GB for `large-v3`). The container must not re-download them every restart.
- Transcribing a 30-minute video can take several minutes even on GPU; the request that triggers it cannot block the HTTP connection.
- One user at a time is the realistic concurrency for a self-hosted instance. The design should not over-engineer for multi-tenant scale.

## Goals / Non-Goals

**Goals:**

- Browser-only UX: upload, watch progress, download outputs.
- Accept common video containers (mp4, mov, mkv, webm) and audio formats (mp3, wav, m4a).
- Three output formats: SRT, plain-text TXT, JSON with per-segment timestamps.
- Default to `medium` Whisper model; allow the user to pick `large-v3` per job for higher quality at the cost of speed.
- Auto-detect language; allow the user to override with a language hint to skip detection.
- Bounded disk usage via a retention window — files purged after expiry.
- Single `docker compose up` brings the whole stack online; works on CPU-only hosts and uses GPU automatically when available.

**Non-Goals:**

- User accounts, persistent history, multi-user isolation, sharing links. (Future change.)
- Word-level timestamps, speaker diarization, translation. (Whisper's segment-level output is enough for v1.)
- Live / streaming transcription. Batch only.
- Editing the transcript in-browser. Download-and-edit-elsewhere is the v1 workflow.
- Horizontal scaling, distributed job queues, S3-backed storage. The MVP is a single host.
- Mobile-native apps. Web responsive is enough.

## Decisions

### Decision 1: Whisper variant — `faster-whisper` (CTranslate2)

We will use `faster-whisper` (SYSTRAN/faster-whisper) as the runtime, with model size as a per-job parameter (`medium` default, `large-v3` available).

**Why:** ~4× faster than the reference `openai-whisper` and uses substantially less VRAM, while loading the same Whisper checkpoints. Stable Python API, active maintenance, supports CPU (int8) and GPU (float16) backends from a single install.

**Alternatives considered:**

- `openai-whisper` (reference) — slower, higher memory, no real upside.
- `whisper.cpp` — fast on CPU, but its Python bindings lag behind the C++ core; would push us toward a Node binding instead, fighting our chosen stack.
- `WhisperX` — adds word-level timestamps and diarization, which are explicit non-goals. Heavier install (forced-alignment models). Revisit if we add word-level timing.
- NVIDIA Canary / Distil-Whisper — Canary's Chinese support and ecosystem are weaker; Distil-Whisper is English-focused.

**Model size policy:** `medium` is the default because it transcribes ~30 min of audio in ~2–4 min on a single mid-range GPU with quality that is usable for most content. `large-v3` is exposed as an opt-in for users who care about Chinese / accent accuracy or transcribe **code-switched content** (e.g., Chinese narration with English technical terms) and accept a 2–3× slowdown — `large-v3`'s multilingual training handles language switches mid-utterance noticeably better than `medium`. The UI surfaces this as a hint next to the model selector. `tiny`/`base`/`small` are *not* exposed in the UI — they save little time on a GPU and the quality drop is hard to explain to end users. If we later add a CPU-only deployment profile, we can revisit exposing `small`.

### Decision 2: Background processing — in-process worker via FastAPI `BackgroundTasks` + asyncio queue (no Redis in MVP)

A single FastAPI process owns both the HTTP API and an in-process worker. Submitting a job enqueues it onto an `asyncio.Queue`; a long-running background task pulls jobs one at a time and runs the transcription in a worker thread (`asyncio.to_thread`) so the event loop stays responsive for status polls.

**Why:** Self-hosted single-operator workloads almost always have concurrency of 1. A Redis + RQ/Celery split triples the moving parts (broker, worker process, supervision) for zero benefit at this scale. The in-process design lets `docker compose up` bring up a single backend service. Job state lives in an in-memory dict keyed by job id, persisted nowhere — acceptable because the retention window is already short and a crash invalidates only in-flight jobs.

**Concurrency cap:** the worker pulls one job at a time. Whisper saturates a GPU; running two concurrently produces no throughput gain and causes OOMs on smaller cards.

**Alternatives considered:**

- Redis + RQ — only justified once we need multi-worker or cross-restart durability. Both are non-goals.
- Celery — heavier than RQ, same trade-off.
- Spawning a subprocess per job — adds startup cost (model load is the slow part) and complicates progress reporting.

**Trade-off accepted:** if the backend process restarts, in-flight jobs are lost and the client sees the job id go 404. Acceptable for an MVP; documented in the API contract.

### Decision 3: Job state machine and progress reporting

States: `queued` → `extracting_audio` → `transcribing` → `done` | `failed`.

The worker updates the in-memory job record at each transition. During `transcribing`, `faster-whisper` exposes a per-segment iterator yielding `(segment, info)`; we know `info.duration` (audio length in seconds) and each segment's `end` timestamp, so progress = `segment.end / info.duration`. We update the job record after each segment.

`GET /jobs/{id}` returns `{state, progress: 0–1, error?, outputs?: {srt, txt, json}}`. The frontend polls every 1 s while `state` is not terminal, then stops.

**Why poll instead of WebSocket / SSE:** simpler client and server code, no long-lived connection to manage across browser tabs / page reloads / docker restarts, and the worst case latency (1 s) is irrelevant when transcription itself takes minutes.

**Alternative considered:** SSE for push progress — viable later if we add multi-job parallelism and the polling overhead becomes visible. Not worth it for 1-job-at-a-time.

### Decision 4: Storage — local filesystem under a per-job directory

Each job gets `JOBS_DIR/<job-id>/` containing:

```
upload.<original-ext>
audio.wav            # ffmpeg-extracted, 16 kHz mono
output.srt
output.txt
output.json
job.json             # state, error, timestamps
```

`job-id` is a UUIDv4. `JOBS_DIR` is a Docker volume so it survives container restarts.

**Why filesystem and not object storage:** single-host MVP, no need for cross-process or cross-host access to artifacts. Filesystem reads are the fastest way to stream downloads back to the browser.

**Retention:** a background asyncio task runs every 5 minutes, deletes job directories older than `RETENTION_SECONDS` (default 3600 = 1 hour), and removes their entries from the in-memory state dict. The retention window is the only thing bounding disk usage; the UI surfaces it on the upload page ("downloads expire in 1 hour").

### Decision 5: Audio extraction via `ffmpeg`

The worker shells out to `ffmpeg` to extract a 16 kHz mono PCM wav from any uploaded container before feeding it to Whisper. This decouples Whisper's input requirements from whatever the user uploaded and lets us accept mp4 / mov / mkv / webm / mp3 / wav / m4a uniformly.

**Why not pass the container directly to faster-whisper:** `faster-whisper` does call ffmpeg internally, but doing the extraction ourselves gives us (a) a single failure point to surface bad uploads with a clear error, (b) a canonical audio file we can reuse if we later add re-runs with a different model.

**Trade-off:** doubles transient disk usage during the extracting state. Acceptable.

### Decision 6: Upload size is disk-aware; duration and job-timeout are opt-in

The original design hard-coded a 500 MB upload cap and a 60-minute duration cap. Operator feedback during build was that for a self-hosted single-user platform these are arbitrary and surprising — the operator's actual constraint is "don't fill my disk and don't let a stuck job block the queue." We replaced the three independent static limits with two dynamic ones:

- **Server-side upload budget** (`MAX_UPLOAD_MB`):
  - `> 0` → hard MB cap (legacy mode for operators who want a fixed ceiling).
  - `= 0` (default) → disk-aware: budget = `free_disk / 3` computed at upload start. Leaves ⅔ of free disk for the ffmpeg-extracted wav (~115 MB/hour), other in-flight jobs, and OS overhead. Floor at 100 MB so tiny dev volumes still accept something.
- **Duration cap** (`MAX_DURATION_MIN`):
  - `> 0` → reject post-extraction if longer.
  - `= 0` (default) → no duration check.
- **Per-job transcription timeout** (`JOB_TIMEOUT_SECONDS`, default `7200`):
  - `> 0` → cancel after the configured number of seconds, mark job `failed` with a zh-TW timeout error, await the worker thread's exit before pulling the next job.
  - `= 0` → no timeout.
- **Reverse proxy / FastAPI**: nginx `client_max_body_size 0` (no static cap) plus `proxy_request_buffering off` (already set) so multi-GB uploads stream straight to FastAPI without buffering at the proxy. Starlette streams to disk in 1 MB chunks.
- **Frontend**: no static size cap on the dropzone; the server is the single source of truth. The mutation surfaces the server's 413 error to the user verbatim.

**Why timeout was promoted to a first-class concern:** without a duration cap and an unbounded upload size, a single stuck or unreasonably long job would hold the worker for hours or days, blocking every other user. The duration cap was the previous defence; replacing it with a wall-clock timeout is the right gate because it bounds *worker time*, not *content length* (a 60-minute mp3 on CPU `medium` takes far longer than a 60-minute mp3 on GPU).

**Why the timeout uses a `threading.Event` cancellation token rather than `asyncio.wait_for` alone:** `asyncio.wait_for` cancels the awaitable on timeout, but `asyncio.to_thread` cannot be cancelled — the OS thread keeps running and holds the GPU / model. The next queued job would race the timed-out one for the model and OOM. By shielding the future from `wait_for`'s cancellation, setting a `threading.Event` that the segment loop checks on every iteration, and then `await`-ing the future to actually exit, we guarantee the thread releases the model before the next job starts.

**Trade-offs accepted:**
- A malicious or unaware user can fill 33% of free disk with one upload. Acceptable because the platform's threat model is "single trusted operator," not "public service."
- Disk-budget snapshots at upload start. Concurrent uploads each see the same snapshot and could collectively exceed `2/3 free`. Acceptable for single-operator workloads; revisit if we add multi-user.
- Timeout cancellation latency = up to one Whisper segment iteration (typically 1–5 s on GPU, longer on CPU). Documented; acceptable.

### Decision 7: Frontend stack — React 18 + Vite + TypeScript + TanStack Query

Standard SPA stack: Vite for dev server / build, TypeScript end-to-end, TanStack Query to manage the job-polling state machine (background refetch with `refetchInterval` until terminal state). For file upload UI, `react-dropzone` provides the drag-and-drop affordance without pulling in a heavier toolkit.

**Why not Next.js:** no SEO, no server-side rendering need, no API routes — it's strictly a client to the FastAPI backend. Vite is lighter and faster for a pure SPA.

**Styling:** Tailwind CSS for utility-first styling without committing to a design system. Single-page UI doesn't justify a component library.

### Decision 8: Deployment — single `docker-compose.yml`

Three services:

- `frontend` — nginx serving the built React SPA, also reverse-proxying `/api/*` to the backend.
- `backend` — FastAPI + worker, mounts `jobs-volume` and `models-volume`.
- (optional) `gpu` — if `nvidia-container-toolkit` is present, backend declares GPU access via `deploy.resources.reservations.devices`; falls back to CPU automatically when not.

Model weights live in `models-volume`, downloaded on first job request and cached. Operator can pre-warm by running `docker compose exec backend python -c 'from faster_whisper import WhisperModel; WhisperModel("medium")'`.

### Decision 9: VAD preprocessing enabled by default

The worker invokes `faster-whisper` with `vad_filter=True` (Silero VAD), which strips silence and non-speech audio before the speech model sees it. Operator can opt out by setting `WHISPER_VAD_ENABLED=false`.

**Why:** Whisper's most common failure mode in self-hosted deployments is *hallucinating* text on stretches of silence, music, or low-volume background noise — producing strings of garbled or invented content that wreck the SRT. Silero VAD eliminates the upstream cause of this rather than trying to detect and filter hallucinations downstream. `faster-whisper` bundles Silero, so the cost is essentially free.

**Why operator-toggleable rather than hardcoded:** edge case — extremely soft speech (whispered audio, quiet podcasts) can be misclassified as silence and dropped. Operators with that content need an escape hatch. We do not expose it per-job because the user usually cannot diagnose this.

**Default VAD parameters:** rely on Silero defaults (`min_silence_duration_ms=2000`, `speech_pad_ms=400`). Exposing the parameter knobs at the env-var or per-job level is YAGNI for v1.

### Decision 10: Subtitle layout post-processing

Whisper emits segments tuned for its own training objective, not for human reading: a single segment can be 12 seconds long, contain 80 characters, or appear immediately adjacent to the next one. We add a `backend/app/subtitles/layout.py` module that takes Whisper's raw segments and rewrites them into display-ready cues against the following defaults (all env-configurable):

| Knob | Env var | Default |
|------|---------|---------|
| Max characters per line (width units) | `SUB_MAX_CHARS_PER_LINE` | 42 |
| Max lines per cue | `SUB_MAX_LINES_PER_CUE` | 2 |
| Max cue duration (seconds) | `SUB_MAX_CUE_SECONDS` | 7.0 |
| Min cue duration (seconds) | `SUB_MIN_CUE_SECONDS` | 1.0 |
| Min inter-cue gap (milliseconds) | `SUB_MIN_GAP_MS` | 100 |

Character width is computed CJK-aware: any character in the CJK Unified Ideographs / Hiragana / Katakana / Hangul ranges counts as 2 width units; everything else counts as 1. With the 42-default this works out to ~21 CJK characters or ~42 ASCII characters per line, the rule-of-thumb used by Netflix / TED-style subtitle guides.

**Pipeline order** (applied to the segment array Whisper produces, before any output rendering):

1. **Time-split long segments** — if a segment exceeds `SUB_MAX_CUE_SECONDS`, split at the latest sentence-end punctuation (`。！？.!?`) that falls within the limit; if none, split at the latest comma (`，,`); if none, hard-split at the time proportional to the character midpoint. Recurse on each half.
2. **Line-wrap each cue's text** — wrap at the rightmost whitespace / punctuation boundary that keeps each line ≤ `SUB_MAX_CHARS_PER_LINE` width units; if no boundary exists (e.g. a long CJK run), hard-wrap at the width limit.
3. **Split over-width cues into separate cues** — if a cue still needs more than `SUB_MAX_LINES_PER_CUE` lines, split it into multiple cues, dividing the cue's duration proportionally to character count.
4. **Trim gaps** — for each pair of adjacent cues, if `next.start − prev.end < SUB_MIN_GAP_MS`, set `prev.end = next.start − SUB_MIN_GAP_MS`.
5. **Merge tiny cues** — optional: if a cue is shorter than `SUB_MIN_CUE_SECONDS` and merging with its neighbour stays within line / duration limits, merge.

**The same post-processed cue array drives all three outputs.** SRT cues come directly from this array; TXT writes one cue's text per line; JSON's `segments` array reflects the post-processed cues. This keeps the three outputs internally consistent — a user comparing JSON timestamps against the SRT will see exact matches.

**Trade-off accepted:** time-splitting within a Whisper segment is approximated by character position because we do not have word-level timestamps. The split point can be off by up to ~1 second for long segments. Documented; revisit if we add WhisperX later.

**Alternative considered:** apply layout only to SRT and emit raw Whisper segments in JSON, marketed as "JSON gives you the source of truth." Rejected because (a) the user's stated use case is subtitles, not research-grade raw output, and (b) consistency across outputs is more valuable than preserving Whisper's idiosyncratic segmentation.

### Decision 11: User-facing language — Traditional Chinese (zh-TW) only

All user-facing strings — frontend labels, frontend toast / error messages, backend `error` fields returned through the API, and the upload-rejection messages from the size / format guards — are in Traditional Chinese (zh-TW). No i18n abstraction (no `react-i18next`, no message catalogues): strings are inlined in the React components and the FastAPI error responses.

**Why no i18n library:** the immediate target audience is Chinese-speaking, the operator already commits to Chinese deployment, and a single-language SPA does not justify the indirection. Adding `react-i18next` later when a real second language appears is straightforward; pretending to be i18n-ready while only ever shipping one language is the worst of both worlds.

**Backend log messages**: kept in English. Logs are an operator concern and English keeps them grep-able against library stack traces. Only API response fields targeted at the end user are Chinese.

**Mixed-content guidance**: next to the model selector, the UI surfaces a short hint — "**含英文術語的中文內容建議使用 large-v3**" — pointing users with code-switched audio to the higher-quality model. This is a labelled hint, not a forced behaviour.

### Decision 12: Frontend coding conventions (file naming, hook usage, component decomposition)

These conventions apply to all code under `frontend/` and are encoded in `openspec/config.yaml` so future changes inherit them.

**File naming — kebab-case throughout.** Every file in the React app uses kebab-case for its filename: `upload-zone.tsx`, `job-progress.tsx`, `download-panel.tsx`, `use-job.ts`, `format-duration.ts`. PascalCase export names inside the file are unchanged (`export function UploadZone()`). Why: consistent with URL conventions, avoids the OS-case-sensitivity bug class on macOS / Linux mismatches, and grep-friendly. Enforced via ESLint `unicorn/filename-case: { case: "kebabCase" }`.

**Minimize `useEffect`.** Before adding a `useEffect`, evaluate in this order:

1. Can the value be **derived in render** from props or state? → just compute it.
2. Can it be **memoised** with `useMemo`? → use `useMemo`.
3. Is it triggered by a user action? → put it in an **event handler**, not an effect.
4. Only if synchronising React state with an **external system** (DOM API, network subscription, focus management, `localStorage`) — then `useEffect` is appropriate.

Anti-patterns to avoid:
- Effects that update React state in response to other React state (use derived values).
- Effects that fetch data (use TanStack Query).
- Effects whose dependency array exists to silence the linter rather than to model a real subscription.

Enforced via `react-hooks/exhaustive-deps: error` plus review.

**Prefer `useMemo`.** For non-trivial computations (formatting, filtering, layout calculation) and for stabilising object / array references that flow into child components or other hooks' deps. Pair with `useCallback` for function references passed to memoised children. Don't memoise primitive values that React already compares cheaply; the goal is correctness of referential equality, not premature speed optimisation.

**Decompose components.** Target ~150 lines per component file. Split when:

- The component renders multiple distinct concerns. The platform's single page is composed of `<UploadZone>`, `<JobOptions>`, `<JobProgress>`, `<DownloadPanel>` — not one monolithic `<App>`.
- The component owns more than one independent state machine.
- Logic could be reused (extract into a custom hook in a `use-*.ts` file).

Soft-enforced via `max-lines-per-function: ['warn', 150]`. Hard splits are a review decision.

**Why call these out in design rather than letting reviewers catch them:** they affect the shape of the file tree we commit on day one. Renaming `UploadZone.tsx` to `upload-zone.tsx` after the fact triggers git case-only renames that are painful on macOS. Establishing the conventions before scaffolding is cheap; retrofitting is not.

## Risks / Trade-offs

- **In-memory job state lost on backend restart** → operator-visible 404s for any in-flight job. Mitigation: the API documents this; the frontend treats 404 on a polled job as a terminal failure with a clear message.
- **Filesystem retention is the only bound on disk** → a stuck cleanup task lets disk fill silently. Mitigation: cleanup runs on a watchdog with structured logging; expose `/health` that reports `JOBS_DIR` disk free.
- **Whisper model download (~3 GB) on first run** → first job appears to hang for minutes. Mitigation: surface a distinct `loading_model` state and document pre-warming in the README.
- **GPU OOM on `large-v3` with small cards** → job fails opaquely. Mitigation: worker catches `RuntimeError: out of memory`, retries once with `compute_type="int8_float16"`, and surfaces a clear error if that also fails.
- **No auth + public deploy = open transcription service** → anyone who finds the URL can use the operator's compute. Mitigation: README is explicit that this is a single-user / trusted-network deploy; add HTTP basic auth via reverse proxy as the documented hardening step (not built into the app).
- **Polling at 1 s with N tabs open** → small constant load, but acceptable for single-operator scale.
- **No durable job history** → if a user closes the tab during transcription, the job continues but they cannot recover the job id. Mitigation: persist the active job id in `localStorage` on the frontend and offer "resume" if a job is still alive on page reload.
- **VAD drops very soft speech** → whispered audio or quiet podcasts can be misclassified as silence and disappear from the output. Mitigation: `WHISPER_VAD_ENABLED=false` escape hatch; documented in the README troubleshooting section.
- **Layout time-splits within a Whisper segment** → split timestamps can be off by ~1 second on very long segments because we lack word-level timing. Mitigation: documented; users for whom this matters can opt to use the raw JSON from a future "research mode" flag (not in v1).
- **Single-language UI** → users who do not read Chinese cannot operate the platform. Mitigation: explicit non-goal in v1; English / i18n is a future change.

## Migration Plan

Greenfield project, no migration. Initial deploy steps:

1. `git clone` and `cp .env.example .env`.
2. `docker compose up -d` (downloads images, mounts volumes).
3. First job triggers a one-time model download into `models-volume`; surface this in the UI as `loading_model`.

Rollback: `docker compose down` removes the running stack without touching volumes; re-running an older image tag restores the previous version.

## Open Questions

- Should the retention window be configurable per upload (e.g., user picks "delete after 10 min" for sensitive content)? Default fixed for v1; revisit if users ask.
- Do we need to expose the language list explicitly in the UI, or is auto-detect + a freeform "language code" field sufficient? Lean toward auto-detect with an optional dropdown of the 20 most common Whisper-supported languages; decide during frontend implementation.
- Should `large-v3` ever be the default when a GPU is detected? Probably not — speed predictability matters more for the default UX. Leave `medium` as default; let opinionated operators flip it via env var.
