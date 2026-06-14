---
name: dev-up
description: Bring up the video-to-text dev stack via docker compose and pre-warm the Whisper model so the first transcription job doesn't appear stuck at `loading_model` for several minutes. Use when the user says "start the app", "bring it up", "run the stack", or wants to test a change end-to-end locally.
---

# dev-up

Start the full stack the way the README expects.

## Steps

1. From the repo root, bring up the compose stack:
   ```
   docker compose -f infra/docker-compose.yml up -d
   ```

2. **Pre-warm the Whisper model.** First-run downloads (~1.5 GB for `medium`, ~3 GB for `large-v3`) make the first real job sit at `loading_model` for minutes. Run this once after the backend container is healthy:
   ```
   docker compose -f infra/docker-compose.yml exec backend \
     python -c 'from faster_whisper import WhisperModel; WhisperModel("medium")'
   ```
   Substitute the model name from `.env` if it isn't `medium`.

3. Verify:
   - Backend health: `curl -fsS http://localhost:8000/healthz` (or whatever the configured health route is).
   - Frontend: open `http://localhost` (compose serves it via the reverse proxy) or `http://localhost:5173` if running the Vite dev server separately.

## Backend-only dev loop

If the user is iterating on backend code and wants the Vite hot-reload story:

```
cd backend && pip install -e '.[dev]' && uvicorn app.main:app --reload --port 8000
cd frontend && npm install && npm run dev   # http://localhost:5173, proxies /api → :8000
```

## Notes

- GPU is auto-detected via `nvidia-container-toolkit`; CPU fallback is normal.
- This is a **single-user, no-auth** deploy. Don't expose the port to the public internet without a reverse-proxy auth layer.
- One concurrent job at a time — queued uploads wait, they don't fail.
