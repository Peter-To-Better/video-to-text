## ADDED Requirements

### Requirement: Expose job state via a status endpoint

The system SHALL expose `GET /jobs/{id}` returning the job's current `state`, numeric `progress` (0–1), optional `error` message when failed, and an `outputs` object referencing download URLs when the job is `done`.

#### Scenario: Queued job reports queued state with zero progress

- **WHEN** a job has just been created and the worker has not yet picked it up
- **THEN** `GET /jobs/{id}` returns `state="queued"`, `progress=0`, and no `outputs`

#### Scenario: Unknown job id returns 404

- **WHEN** the client requests a job id that does not exist (never created, or already purged by retention)
- **THEN** the server responds with `404 Not Found`

#### Scenario: Done job reports outputs

- **WHEN** a job is in state `done`
- **THEN** the response's `outputs` object contains URLs for `srt`, `txt`, and `json`

### Requirement: Job states form a single forward-only progression

A job's state SHALL progress through `queued → extracting_audio → transcribing → done`, with `failed` reachable from any non-terminal state. Once a job reaches `done` or `failed`, its state SHALL NOT change again before retention purges it.

#### Scenario: Terminal states are sticky

- **WHEN** a job has reached `done` or `failed`
- **THEN** subsequent `GET /jobs/{id}` calls return the same state until the job is purged

#### Scenario: Failure during extraction does not invoke the model

- **WHEN** `extracting_audio` transitions to `failed`
- **THEN** the worker does not load or invoke the Whisper model for that job

### Requirement: Process one job at a time

The worker SHALL transcribe at most one job at a time. Additional jobs SHALL remain in `queued` state until the worker becomes available.

#### Scenario: Second upload while first is running stays queued

- **WHEN** a job is in state `transcribing` and a second upload arrives
- **THEN** the second job exists in state `queued`
- **AND** the second job's state does not advance until the first reaches `done` or `failed`

### Requirement: Purge job working directories after the retention window

The system SHALL run a background cleanup that removes job working directories whose age exceeds `RETENTION_SECONDS` (default 3600), and SHALL also remove the corresponding entries from the in-memory job state index.

#### Scenario: Expired job directory is deleted

- **WHEN** the cleanup task runs and finds a job directory older than `RETENTION_SECONDS`
- **THEN** the directory and all its files are removed from disk
- **AND** `GET /jobs/{id}` for that id returns `404 Not Found`

#### Scenario: Active job is not purged

- **WHEN** the cleanup task runs while a job is in state `extracting_audio` or `transcribing`
- **THEN** that job is skipped regardless of its directory age

### Requirement: Surface basic operational health

The system SHALL expose `GET /health` returning `{status, jobs_dir_free_bytes, model_cache_present}` so an operator can detect disk-full and model-missing conditions without inspecting the container.

#### Scenario: Health endpoint reports disk and model status

- **WHEN** the operator GETs `/health`
- **THEN** the response is `200 OK` with the documented fields populated

### Requirement: User-facing strings are in Traditional Chinese

The system SHALL render every string an end user can see — frontend labels, buttons, headings, toasts, validation messages, status text — and every API response field intended for end-user consumption (notably the job's `error` field) in Traditional Chinese (zh-TW). Operator-only outputs (server logs, container stderr, HTTP status codes) MAY remain in English.

#### Scenario: Frontend renders Chinese labels

- **WHEN** any frontend view renders in a default browser
- **THEN** all visible labels, buttons, status text, form-field placeholders, and toast messages are in zh-TW

#### Scenario: API error field is in Chinese

- **WHEN** a job fails for any reason and the client polls `GET /api/jobs/{id}`
- **THEN** the response's `error` field contains a zh-TW message describing the failure

#### Scenario: Upload rejection responses are in Chinese

- **WHEN** the backend rejects an upload (unsupported format, oversized, invalid model)
- **THEN** the HTTP response body's user-facing message is in zh-TW
