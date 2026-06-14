## ADDED Requirements

### Requirement: Produce SRT, TXT, and JSON outputs for every successful job

The system SHALL, on successful transcription, write three output files to the job working directory: `output.srt` (SubRip), `output.txt` (plain text, no timestamps), and `output.json` (segment array with timestamps), and SHALL expose them via `GET /jobs/{id}/output/{format}`.

#### Scenario: All three outputs exist after a successful job

- **WHEN** a job's state becomes `done`
- **THEN** files `output.srt`, `output.txt`, and `output.json` exist under the job working directory
- **AND** `GET /jobs/{id}` includes a non-null `outputs` object with URLs for each format

#### Scenario: Download endpoint serves the requested format

- **WHEN** the client issues `GET /jobs/{id}/output/srt`
- **THEN** the server responds with `200 OK`, `Content-Type: application/x-subrip`, and `Content-Disposition: attachment; filename="<original-stem>.srt"`

#### Scenario: Download for missing or in-flight job returns 404

- **WHEN** the client requests an output before the job reaches `done` or after retention has elapsed
- **THEN** the server responds with `404 Not Found`

### Requirement: SRT output conforms to the SubRip format

The SRT output SHALL be a UTF-8 text file containing numbered cues with timestamps in `HH:MM:SS,mmm --> HH:MM:SS,mmm` form and one blank line between cues.

#### Scenario: Cue numbering starts at 1 and increments

- **WHEN** an SRT file is produced
- **THEN** the first cue index is `1` and each subsequent cue's index is one greater than the previous

#### Scenario: Timestamps use comma as the millisecond separator

- **WHEN** a cue spans 00:01:23.450 to 00:01:25.000
- **THEN** the cue header reads `00:01:23,450 --> 00:01:25,000`

### Requirement: TXT output contains plain text only

The TXT output SHALL contain the concatenated segment text without timestamps, with one segment per line and no leading or trailing whitespace on each line.

#### Scenario: TXT contains no timestamp markers

- **WHEN** a TXT file is produced
- **THEN** the file contains no `-->` substrings and no time codes

#### Scenario: One segment per line

- **WHEN** transcription produced N segments
- **THEN** the TXT file contains exactly N non-empty lines

### Requirement: JSON output is a structured segment array

The JSON output SHALL be a UTF-8 JSON object of the form `{language: string, duration: number, segments: [{start: number, end: number, text: string}, ...]}`, where `start` and `end` are seconds as floats.

#### Scenario: JSON parses and matches the documented schema

- **WHEN** a JSON output is produced
- **THEN** the file parses as JSON and contains top-level keys `language`, `duration`, and `segments`
- **AND** every element of `segments` has numeric `start`, numeric `end`, and string `text`

#### Scenario: Detected language is recorded in JSON

- **WHEN** the job ran with auto-detect language
- **THEN** the JSON's `language` field equals the language code Whisper reported

### Requirement: Post-process Whisper segments into display-ready cues

The system SHALL run Whisper's raw segments through a layout pass before any output is written. The post-processed cues SHALL satisfy these constraints, all of which are configurable via environment variables:

- Each cue's duration SHALL be at most `SUB_MAX_CUE_SECONDS` (default 7.0).
- Each cue SHALL render in at most `SUB_MAX_LINES_PER_CUE` lines (default 2).
- Each line SHALL contain at most `SUB_MAX_CHARS_PER_LINE` width units (default 42), where a width unit equals 2 for CJK characters and 1 for all others.
- The gap between any two adjacent cues SHALL be at least `SUB_MIN_GAP_MS` milliseconds (default 100).

The same post-processed cue array SHALL drive all three outputs (SRT, TXT, JSON), so that timestamps and segment text are consistent across formats.

#### Scenario: A long raw segment is split into multiple cues

- **WHEN** Whisper emits a segment whose duration exceeds `SUB_MAX_CUE_SECONDS`
- **THEN** the layout pass splits it into multiple cues
- **AND** each resulting cue's duration is at most `SUB_MAX_CUE_SECONDS`

#### Scenario: A long cue text wraps onto multiple lines

- **WHEN** a single cue's text exceeds `SUB_MAX_CHARS_PER_LINE` width units
- **THEN** the SRT cue renders with up to `SUB_MAX_LINES_PER_CUE` lines, none exceeding `SUB_MAX_CHARS_PER_LINE` width units

#### Scenario: CJK characters count as two width units

- **WHEN** counting line width for a cue containing CJK characters
- **THEN** each CJK character contributes 2 to the per-line width count
- **AND** each ASCII or Latin-script character contributes 1

#### Scenario: Adjacent cues respect the minimum gap

- **WHEN** two consecutive cues from Whisper would be separated by less than `SUB_MIN_GAP_MS` milliseconds
- **THEN** the earlier cue's end time is trimmed so the gap is at least `SUB_MIN_GAP_MS`

#### Scenario: SRT, TXT, and JSON describe the same cues

- **WHEN** a job completes with N post-processed cues
- **THEN** the SRT contains N cues with matching start / end / text
- **AND** the TXT contains N non-empty lines with the same text in the same order
- **AND** the JSON's `segments` array has length N with matching start, end, and text fields
