## ADDED Requirements

### Requirement: Accept supported media formats

The system SHALL accept uploads of common video containers (`mp4`, `mov`, `mkv`, `webm`) and audio formats (`mp3`, `wav`, `m4a`) and SHALL reject any other media type with a clear, user-visible error before the upload is consumed by the worker.

#### Scenario: Supported video container is accepted

- **WHEN** the user uploads a file with a supported video MIME type or extension (e.g. `video/mp4`)
- **THEN** the system creates a job, stores the file under the job's working directory, and returns a job id

#### Scenario: Supported audio format is accepted

- **WHEN** the user uploads a file with a supported audio MIME type or extension (e.g. `audio/mpeg`, `audio/wav`)
- **THEN** the system creates a job, stores the file under the job's working directory, and returns a job id

#### Scenario: Unsupported format is rejected

- **WHEN** the user uploads a file whose extension and MIME type are not in the supported list (e.g. `.txt`, `.zip`, `.flv`)
- **THEN** the system responds with HTTP 415 Unsupported Media Type and a message naming the supported formats
- **AND** no job record is created

### Requirement: Bound uploads by available disk space

The system SHALL enforce a per-upload byte budget that prevents any single upload from exhausting the working directory's available disk:

- If `MAX_UPLOAD_MB > 0`, the budget is that many megabytes (hard cap mode).
- If `MAX_UPLOAD_MB = 0` (the default), the budget is `free_disk / 3`, computed at the start of each upload, leaving headroom for ffmpeg's audio extraction, other in-flight jobs, and OS overhead.

The frontend SHALL NOT enforce a static size cap of its own — the server is the single source of truth.

#### Scenario: Hard-cap mode rejects oversized upload

- **WHEN** `MAX_UPLOAD_MB` is configured to a positive value and a request body exceeds that many MB
- **THEN** the server responds with HTTP 413 Payload Too Large and a zh-TW message naming the configured limit
- **AND** no job record is created and the partial upload is removed

#### Scenario: Disk-aware mode rejects upload that exceeds the dynamic budget

- **WHEN** `MAX_UPLOAD_MB = 0` and the streamed upload bytes exceed `free_disk / 3` at the time of the upload
- **THEN** the server responds with HTTP 413 with a zh-TW message stating the approximate maximum derivable from current free disk
- **AND** no job record is created and the partial upload is removed

#### Scenario: Frontend does not block by size

- **WHEN** the user selects any file, regardless of size
- **THEN** the upload control starts the request without rejecting on the basis of file size alone

### Requirement: Create a job record on successful upload

The system SHALL, upon a successful upload, create a job with a unique id, persist the uploaded media to the job's working directory, set the job's initial state to `queued`, and return the id to the client.

#### Scenario: Job id is returned and is unique

- **WHEN** a valid upload completes
- **THEN** the response includes a job id that is a UUIDv4
- **AND** repeated uploads produce distinct job ids

#### Scenario: Job working directory is created

- **WHEN** a valid upload completes
- **THEN** a directory named after the job id exists under `JOBS_DIR`
- **AND** the uploaded media file is present inside that directory under a stable name

### Requirement: Accept per-job transcription options

The system SHALL accept, on the upload request, two optional parameters: `model` (one of `medium`, `large-v3`; default `medium`) and `language` (an ISO 639-1 code or empty for auto-detect), and SHALL associate those choices with the created job.

#### Scenario: Defaults are applied when options are omitted

- **WHEN** the user uploads without supplying `model` or `language`
- **THEN** the created job has `model = "medium"` and `language = null` (auto-detect)

#### Scenario: Invalid model value is rejected

- **WHEN** the upload request includes a `model` value other than `medium` or `large-v3`
- **THEN** the system responds with HTTP 400 and does not create a job
