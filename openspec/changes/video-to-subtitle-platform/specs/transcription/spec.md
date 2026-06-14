## ADDED Requirements

### Requirement: Extract a canonical audio track before transcription

The system SHALL extract a 16 kHz mono PCM WAV audio track from the uploaded media using `ffmpeg` before invoking the speech model, and SHALL surface extraction failures as a job-level error without leaving the job in an indeterminate state.

#### Scenario: Audio is extracted from a video container

- **WHEN** the worker begins processing a queued job whose upload is a video container
- **THEN** the job transitions to state `extracting_audio`
- **AND** an `audio.wav` file (16 kHz, mono) is produced in the job working directory

#### Scenario: ffmpeg failure marks the job as failed

- **WHEN** ffmpeg exits with a non-zero status during extraction
- **THEN** the job transitions to state `failed` with an error message that includes the ffmpeg stderr summary
- **AND** the partial `audio.wav` (if any) is removed

### Requirement: Run the selected Whisper model and emit segments

The system SHALL run `faster-whisper` against the extracted audio using the job's `model` and `language` settings, and SHALL produce an ordered list of segments where each segment has a start time, end time, and text.

#### Scenario: Auto-detect language when none is supplied

- **WHEN** the job's `language` field is null
- **THEN** the worker lets Whisper detect the language and records the detected language code on the job

#### Scenario: Use the supplied language hint when present

- **WHEN** the job's `language` is a non-empty ISO 639-1 code
- **THEN** the worker invokes Whisper with `language=<code>` and skips detection

#### Scenario: Segments are produced in chronological order

- **WHEN** transcription completes successfully
- **THEN** the produced segments are ordered by `start` ascending
- **AND** each segment's `end` is greater than or equal to its `start`

### Requirement: Report per-segment progress while transcribing

The system SHALL update job progress after each emitted segment so that `GET /jobs/{id}` returns a numeric `progress` value between 0 and 1 that reflects how much of the audio has been processed.

#### Scenario: Progress monotonically increases during transcription

- **WHEN** a job is in state `transcribing`
- **THEN** successive `GET /jobs/{id}` responses return non-decreasing `progress` values

#### Scenario: Progress reaches 1.0 on completion

- **WHEN** the job transitions to state `done`
- **THEN** the final `progress` value is 1.0

### Requirement: Optional maximum audio duration

The system SHALL, when `MAX_DURATION_MIN` is configured to a positive integer, reject any job whose extracted audio duration exceeds that many minutes, marking the job as failed before invoking the model. When `MAX_DURATION_MIN = 0` (the default) the duration check SHALL be skipped entirely.

#### Scenario: Duration cap enabled and exceeded

- **WHEN** `MAX_DURATION_MIN > 0` and the extracted `audio.wav` is longer than `MAX_DURATION_MIN` minutes
- **THEN** the job transitions to state `failed` with an error naming the duration limit
- **AND** the model is not invoked

#### Scenario: Duration cap disabled

- **WHEN** `MAX_DURATION_MIN = 0`
- **THEN** the worker proceeds to transcription regardless of the audio's duration

### Requirement: Per-job transcription timeout

The system SHALL, when `JOB_TIMEOUT_SECONDS > 0`, cancel a transcription that runs for longer than the configured number of seconds, marking the job as failed with a timeout-specific zh-TW error and releasing the model so the next queued job can start. When `JOB_TIMEOUT_SECONDS = 0` no timeout SHALL be applied.

#### Scenario: Timeout fires and job is marked failed

- **WHEN** `JOB_TIMEOUT_SECONDS > 0` and a job's transcription has been running for more than the configured number of seconds
- **THEN** the worker signals cancellation, the segment loop exits on its next iteration, and the job transitions to state `failed` with an error naming the timeout in minutes

#### Scenario: Timed-out thread releases the model before next job starts

- **WHEN** a job is timed out
- **THEN** the worker awaits the transcription thread's actual exit before pulling the next job from the queue
- **AND** the next job's transcription does not race the timed-out one for the GPU / model

#### Scenario: Timeout disabled

- **WHEN** `JOB_TIMEOUT_SECONDS = 0`
- **THEN** the worker waits indefinitely for the transcription to finish

### Requirement: Recover from GPU out-of-memory by retrying with reduced precision

The system SHALL, when a GPU `CUDA out of memory` error occurs during transcription, retry the same job exactly once with `compute_type="int8_float16"`, and SHALL surface a clear error only if the retry also fails.

#### Scenario: OOM triggers one int8_float16 retry

- **WHEN** the first attempt fails with a CUDA OOM error
- **THEN** the worker retries the same job once with reduced-precision compute
- **AND** if the retry succeeds, the job transitions to `done` normally

#### Scenario: Repeated OOM marks the job as failed

- **WHEN** both the initial attempt and the int8_float16 retry fail with OOM
- **THEN** the job transitions to `failed` with an error explaining that the selected model exceeds available GPU memory

### Requirement: Enable Silero VAD preprocessing by default

The system SHALL invoke `faster-whisper` with `vad_filter=True` (Silero VAD) by default, and SHALL respect a `WHISPER_VAD_ENABLED=false` environment variable as an opt-out.

#### Scenario: VAD is on for a default deployment

- **WHEN** a job begins transcription with default environment configuration
- **THEN** the worker invokes the Whisper model with `vad_filter=True`

#### Scenario: Operator can disable VAD via env var

- **WHEN** the deployment sets `WHISPER_VAD_ENABLED=false`
- **THEN** the worker invokes the Whisper model without the VAD filter
- **AND** the job's behaviour otherwise matches the default
