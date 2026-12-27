# ClipPilot v0.3.0 — codebase guide

This guide documents the v0.3.0 baseline. The v0.4 development branch extends
this architecture with the optional features described in [v0.4 local acceptance](V04-LOCAL-TEST.md).
The existing core pipeline and HTTP API are retained.
It is useful for a Java/Spring Boot engineer reviewing the Python code for the
first time.

## 1. What the application does

ClipPilot is a single-process, local-first application that takes a video, ranks
candidate time intervals, then delegates decoding, cropping, caption rendering
and encoding to FFmpeg. The output is a small set of vertical MP4s and a JSON
record of where each clip came from. The browser and Tkinter UI are alternative
entry points to the same media engine.

The important distinction is between **selection** and **rendering**.
Speech and Music / Visual modes select clips differently. Both call the same
renderer, which creates the resulting video files. That makes it straightforward
to add a new ranking strategy without rewriting the UI or export pipeline.

```mermaid
flowchart LR
    Browser["Browser UI"] --> HTTP["app.py"]
    Desktop["Tkinter desktop.py"] --> Core["clip.build()"]
    CLI["python clip.py"] --> Core
    HTTP --> Core
    Core --> Probe["ffprobe: stream metadata"]
    Probe --> Mode{"Highlight mode"}
    Mode -->|"speech"| Transcript["SRT or faster-whisper"]
    Transcript --> TextRank["clip.select()"]
    Mode -->|"visual"| Signals["visual.measure()"]
    Signals --> WindowRank["visual.choose_windows()"]
    TextRank --> Render["FFmpeg export"]
    WindowRank --> Render
    Render --> MP4["Portrait MP4"]
    Render --> Manifest["review.json"]
    Render --> SRT["SRT in speech mode only"]
```

A rough Spring Boot analogy:

| Python implementation | Familiar Java architectural role |
|---|---|
| `app.py` | Controller + small in-memory job service |
| `web/index.html` | SPA-style frontend (plain HTML/CSS/JavaScript) |
| `desktop.py` | Desktop presentation adapter |
| `clip.build()` | Application service / orchestrator |
| `clip.select()`, `visual.select_visual()` | Strategy implementations |
| `run()`, `visual._ffmpeg()` | Infrastructure adapter for external processes |
| `review.json` | Output DTO / local job manifest |
| `tests/` | Unit and integration tests |

These are conceptual roles, not separate Spring-like framework classes. This
application does not use Spring Boot, Flask, databases, Kafka, Redis, a cloud
queue, authentication service or a web framework.

## 2. Module-by-module walkthrough

### `app.py` — local HTTP and job orchestration

Entry: `python app.py`.

- `main` parses `--out`, `--port` and `--no-browser`, calls `make_server()`,
  opens the local URL and starts `serve_forever()`.
- `make_server(out, port)` creates output folders, an in-memory `jobs`
  dictionary, a reentrant lock (RLock), and a random session token. It returns a
  `ThreadingHTTPServer` bound to **127.0.0.1**.
- The nested `Handler` accepts HTTP requests. It serves the HTML dashboard at
  `/`, validates Host/Origin/token for writes, controls jobs, streams input bytes
  into a temporary folder, serves status, and streams completed media.
- `respond()` serializes a Python dict to JSON with the status code.
- `allowed()` restricts requests to the local host/port. State-changing
  requests need the session token and a matching Origin when one is supplied.
- `read_json()` parses small JSON request bodies, capped at 8192 bytes.
- `send_file()` only serves known job output filenames. It handles single byte
  Range requests (HTTP 206) for video seeking; invalid ranges return 416.
  MP4 requests can add `?download=1` to request attachment disposition.
- `do_GET()` serves page, job metadata and completed output files.
- `do_POST()` creates jobs, accepts files, validates options, starts processing,
  or cancels an upload before processing starts.

A job stores `input`, `state`, `logs`, `clips`, `error`, `video`, `srt`,
and, once complete, the generated output folder. Only one uploading or
running job is allowed per server instance. Processing runs on a daemon worker
thread, leaving the server available to return status. The worker calls
`clip.build()`, loads `review.json` on success, or records the exception on
failure. The worker deletes the temporary input in its `finally` block.

This is a lightweight local job manager. It is not a distributed queue. State
is lost on server restart, but the files written to the output directory remain.
Cancellation currently applies only before processing starts, not to an active
FFmpeg subprocess.

### `web/index.html` — browser UI

A single self-contained document with embedded CSS and JavaScript. No Node
package manager, React build step, external CDN or account is required.

- Input controls choose a local video, Speech or Music / Visual mode, an
  optional SRT, duration, quantity, resolution and framing.
- `updateMode()` hides caption/transcription controls in visual mode and explains
  the selected strategy.
- `request()` wraps `fetch`, adds the server-provided `X-ClipPilot-Token`, reads
  JSON and throws the server error on failure.
- `start()` validates inputs, creates a job, uploads files to the loopback server,
  sends configuration to the job's start endpoint and polls status every 800 ms.
- `render()` constructs one result card per clip: video preview, duration,
  source time range, MP4 download, and SRT download when `captions` is true.
  Text is inserted using `textContent`.
- `disable()` prevents changing inputs during processing; `say()` updates
  status/error messages. On failure before start, the UI asks the server to
  cancel the temporary upload.

Although the page says "upload", bytes move from the browser to a server on the
same computer, not to an external web service.

### `desktop.py` — alternate Tkinter frontend

Entry: `python desktop.py`.

It creates file pickers for video, SRT and output directory, with mode, framing,
duration and count controls. The bundled demo sets the Speech mode and sample
paths. Pressing Export starts a background thread that invokes `clip.build()`.

A thread-safe `Queue` carries messages to the UI. The Tkinter main thread calls
`poll()` via `root.after(200, poll)` and updates the log panel; the worker
does not directly modify Tkinter widgets. A `None` message indicates job
completion. The button is disabled until the worker completes.

This path doesn't run the HTTP server or show the browser dashboard. Its
default output is `~/ClipPilot`, and its default quality is 720p. The browser
client or CLI exposes 1080p.

### `clip.py` — common application service and media renderer

Entry: `python clip.py …`. It also exports the shared `build()` API used by
both UIs. `VERSION`, `MODES` and `FRAMINGS` define shared values.

| Function | Responsibility |
|---|---|
| `run(*args, cwd)` | Runs FFmpeg/ffprobe as an argument list, captures stdout/stderr, raises on nonzero exit status. No shell string execution. |
| `stamp(t)` | Converts seconds to an SRT timestamp `HH:MM:SS,mmm`. |
| `clean(text)` | Removes markup/braces/backslashes and normalizes whitespace. |
| `read_srt(path)` | Parses UTF-8 SRT blocks into sorted timed text cues; rejects files with no valid cues. |
| `captions(rows, start, end)` | Clips cues to the selected interval, divides long captions into roughly seven-word groups, and rewrites timestamps relative to the output clip. |
| `transcribe_video()` | Converts media audio into 16 kHz mono PCM, loads optional Whisper, and forms timed sentence groups. |
| `is_end(text)` | Detects simple sentence-ending punctuation. |
| `relevance_weights(rows)` | Computes TF-IDF similarity to transcript centroid, or returns default weights if optional scikit-learn is unavailable. |
| `select(rows, duration, target, count)` | Enumerates and ranks nonoverlapping speech candidates. |
| `build(video, out, …)` | Validates options/media, selects strategy, renders clips, and writes an output manifest. |

The CLI uses `argparse` to map flags directly to `build()` arguments. The
engine raises actionable exceptions, which the CLI prints, the desktop displays,
and the HTTP worker saves in job status.

### `visual.py` — non-speech selection strategy

This module imports only Python standard-library modules. It does not invoke
Whisper or need scikit-learn.

- `_ffmpeg()` runs FFmpeg and returns binary stdout, e.g. raw frames or PCM.
- `measure(video, duration, has_audio)` produces motion, audio-energy and
  brightness arrays in half-second bins.
- `_scale(values)` normalizes activity relative to a robust 90th-percentile cap.
- `choose_windows(duration, target, count, motion, energy, bright)` uses
  those signals to select ordered, nonoverlapping time windows. Short sources
  are partitioned with adaptive lengths; longer sources use dynamic programming.
- `select_visual()` logs the analysis, calls the other functions, and returns
  the chosen intervals with a ranking label.

## 3. End-to-end execution

1. The UI/CLI collects media path, mode, optional captions, approximate seconds,
   requested clip count, resolution, framing, and output destination.
2. `build()` checks the input path and supported option ranges. It confirms
   FFmpeg/ffprobe are installed.
3. `ffprobe` produces JSON stream metadata. A video stream is required.
   Speech requires audio; visual mode can work with no audio. Speech uses
   the playable minimum of the audio and video durations; visual uses video length.
4. The selected strategy proposes one or more intervals on the original timeline.
5. A unique `shorts-…` output directory is created for the job.
6. For each interval, the renderer optionally creates SRT, builds a portrait
   filter graph, invokes FFmpeg, and records export information.
7. A successful run writes `review.json` and returns the directory. A partially
   generated current MP4 is removed if FFmpeg fails. Prior exported clips may
   remain, but the dashboard records the job as failed rather than claiming it
   completed.
8. The frontend previews the output and offers downloads. No social post is
   sent automatically.

## 4. Speech selection in more detail

### A. Get the transcript

When the user supplies an SRT, `read_srt()` returns rows shaped like:

```python
(start_seconds, end_seconds, "caption text")
```

If automatic captions were requested:

1. FFmpeg decodes the first audio stream to 16 kHz mono signed 16-bit PCM.
2. NumPy converts PCM to float32 samples normalized to −1…1.
3. A near-silent track (peak < 0.0001) is rejected before model inference.
4. `faster-whisper` loads the default base model with CTranslate2 CPU int8,
   four CPU threads, beam size 5, and word timestamps.
5. Voice activity detection (VAD) initially filters likely non-speech.
6. If no usable cues are found, a second pass disables VAD. Quiet audio can
   be boosted for recognition only, bounded to 20×. Output audio is unaffected.
7. Word timestamps are grouped at sentence punctuation, pauses longer than
   1.2 seconds, or a 32-word cap. If segment word timestamps are unavailable,
   segment timestamps are used. Cues are clipped to playable media duration.

The first run downloads model files. No API key or remote speech API is used.
Whisper is the actual learned AI model in this project. Singing, overlapping
speakers, accents, background music and noise can reduce accuracy.

### B. TF-IDF and ranking

Each cue is a small text document. Optional scikit-learn vectorizes them using
TF-IDF (term frequency / inverse document frequency). Cosine similarity to the
average transcript vector estimates relevance. It is a lexical relevance signal,
not semantic embeddings or a large language model.

The engine tries successive cue windows around the target duration. It
prefers complete sentence starts/ends, limits cross-gap windows and calculates
a score with:

- Opening/hook language, such as question-shaped explanatory phrases.
- Transcript relevance; speech density and words-per-second.
- Sentence-ending punctuation and explanatory vocabulary.
- Penalties for length deviation, filler/promotional speech, dependent
  sentence openings and trailing questions.

Candidates are sorted by score and accepted greedily if they do not overlap
another chosen clip. Weak candidates may be skipped, so speech mode can
return fewer than the requested maximum.

### C. Captions

Source cue times are adjusted to the selected clip. Long cues are split into
shorter groups with estimated sub-timings, written to SRT, and burned into
the MP4 with FFmpeg/libass. The exact split-word timing is approximate; the
source SRT can be corrected and rerun.

## 5. Music / Visual selection in more detail

This strategy was introduced because videos such as live music, sports, travel
or silent footage do not necessarily contain usable dialogue.

### A. Measure activity

FFmpeg samples the source at two frames per second, downscales them to
96×54, converts to grayscale, and adds padding when needed. Each frame becomes
an array of pixel values. Motion is the mean absolute difference between
adjacent frames, divided by 255:

```text
motion = sum(abs(pixel_now - pixel_previous)) / (255 * pixels_per_frame)
```

Average frame brightness is also measured. If audio exists, FFmpeg decodes it to
4 kHz mono PCM. Every 2,000-sample half-second bin gets a root-mean-square (RMS)
amplitude representing relative audio energy, not recognized lyrics or musical beats.

### B. Normalize and score windows

Motion and audio signals are independently scaled against their 90th percentile,
so one unusually loud or fast moment is less likely to dominate everything.

For each half-second bin, approximate activity is:

```text
0.66 * normalized_motion
+ 0.30 * normalized_audio_energy
+ 0.04 * brightness_term
```

Abrupt global frame changes and very dark frames are discounted. A boundary
score favors quieter or visually steadier cut points, while also recognizing
a strong frame change. These are lightweight signals, not object detection,
face tracking, semantic event analysis, or a beat grid.

### C. Short footage versus long footage

- For a short source, the feasible number of clips is at most the source duration
  divided by five seconds. Clip length adapts to cover the source with reasonably
  even segments; cut boundaries can move within a small range to improve timing.
  For example, a 44.7-second source with a target of 30 seconds and a maximum of
  three clips yields about 15 seconds per clip.
- For a long source, candidate intervals have fixed target length and start every
  0.5 seconds. Prefix sums make average activity evaluation efficient. Based on
  each candidate's end time, binary search identifies the last compatible earlier
  candidate. A dynamic programming table chooses high-scoring combinations for
  the requested number of clips without overlap:

```text
DP[k][i] = max(
    DP[k][i-1],                          # skip candidate i
    weight[i] + DP[k-1][compatible(i)]   # include candidate i
)
```

Backtracking recovers the selected set, then outputs intervals in chronological
order. Ties and variations in camera motion or ambient noise can influence
ranking; the output is a suggestion, not proof of artistic quality.

The algorithm can process music and silence without transcribing either.
No new audio track, music, lyrics, voice or generated soundtrack is created.

## 6. Portrait rendering

Each selected interval uses FFmpeg's input seeking and requested duration.

Default framing splits the video into two paths:
- Background: scale, crop to portrait, blur, dim, then scale to export size.
- Foreground: scale the original image to fit inside portrait bounds, maintaining
  aspect ratio.
- Overlay: position the foreground centrally over the blurred background.

The closer framing options first crop wide foreground footage to roughly 4:3
and anchor the crop to left, center or right. This is a fixed crop and might
cut off subjects that move; use Full scene for multiple performers.

Speech uses the `subtitles` filter whenever captions are present. Music /
Visual deliberately does not create subtitles. Both modes encode H.264 MP4
using libx264 and `yuv420p` pixel format for broad playback compatibility.
Audio is encoded to AAC if present. In visual mode, the source audio gets
a 1 dB reduction and short edge fades, and silent input stays silent.
Metadata and chapters are stripped from exports; review timestamps remain
in a separate JSON file.

Example manifest entry (illustrative, not real media data):

```json
{
  "file": "clip-01.mp4",
  "start": 0.0,
  "end": 15.0,
  "opening": "Visual highlight 1 · source coverage",
  "ranking": "Visual motion + source audio activity (heuristic)",
  "quality": "1080p",
  "mode": "visual",
  "framing": "full",
  "captions": false,
  "audio": true
}
```

In speech mode, `opening` instead holds the opening cue text. It may contain
private content; do not commit real export manifests.

## 7. HTTP API contract

These routes run only on the local loopback listener. The dashboard's server
injects a fresh token into its HTML. POST requests need
`X-ClipPilot-Token: <current session token>`. Job IDs are random 24-character
hexadecimal strings.

| Method / path | Input | Output / purpose |
|---|---|---|
| GET `/` | None | HTML page with version and token |
| POST `/api/jobs` | Empty body | 201 with job ID; 409 if another job is active |
| POST `/api/jobs/{id}/video` | Raw local video bytes | Copies to job's temporary input (limit 2 GB) |
| POST `/api/jobs/{id}/srt` | Raw UTF-8 SRT bytes | Optional captions (limit 20 MB) |
| POST `/api/jobs/{id}/start` | JSON settings | 202 accepted; worker thread starts |
| GET `/api/jobs/{id}` | None | Current state, log messages, clips and error |
| GET `/api/jobs/{id}/clip-01.mp4` | Optional Range header | Streams complete clip; range 206 / invalid 416 |
| GET `/api/jobs/{id}/clip-01.srt` | None | Speech captions when available |
| GET `/api/jobs/{id}/review.json` | None | Source timeline / manifest |
| POST `/api/jobs/{id}/cancel` | Empty body | Abandon a pre-start upload, delete temp data |

Example start request:

```json
{
  "demo": false,
  "mode": "visual",
  "target": 30,
  "count": 3,
  "quality": "1080p",
  "framing": "full",
  "transcribe": false
}
```

When `demo=true`, the supplied synthetic video and captions are used in
Speech mode. The job progresses like this:

```mermaid
stateDiagram-v2
    [*] --> uploading
    uploading --> cancelled: cancel before start
    uploading --> running: start accepted
    running --> complete: all clips and manifest written
    running --> error: exception
```

The UI polls the job endpoint instead of using WebSockets, and file results
are available through the server only while its in-memory job state remains.

## 8. Security, reliability and scaling considerations

These are relevant before moving from a local utility to a paid public product:

- The HTTP server is deliberately loopback-only. It checks Host and Origin,
  validates writes with a per-process token, uses random job identifiers and
  fixed output filename patterns. The page restricts external loading.
  This is a local defensive baseline, not production authentication, multi-user
  isolation, rate limiting or a completed security audit.
- Uploads are streamed in chunks and capped at 2 GB/video and 20 MB/SRT.
  Input names are replaced with server-controlled names, preventing arbitrary
  filesystem access through upload filenames. The media file itself remains
  untrusted; keep FFmpeg and Python dependencies updated.
- One job runs per instance; the UI remains responsive with worker threading.
  The Tkinter and CLI entry points have no shared cross-process job lock.
  Status is in RAM; there is no queue persistence, restart recovery, cancellation
  of active FFmpeg, per-stage progress estimate or parallel render pool.
- Visual analysis buffers sampled frames and low-rate audio in memory.
  Speech inference buffers normalized PCM and loads a model. The cost increases
  with source length. Rendering decodes/encodes segments, and it is the main
  compute cost.
- For long sources, the visual optimizer uses a candidate grid (roughly two
  positions per second), O(N log N) compatibility search and O(KN) dynamic
  programming for K clips over N windows. Prefix sums make scoring each candidate
  interval constant time. Speech candidate enumeration depends on how many cues
  fit in each window; very dense transcripts and long requested clips cost more.
- Empty or malformed input raises clear errors; partial current MP4 is deleted.
  The temp input is cleaned after worker exit. A forced process termination can
  leave orphaned input directories or partial exports.
- For a hosted product, do not simply forward the local port. Evolve toward
  authenticated accounts, isolated object storage, durable jobs, worker quotas,
  cancellation and timeouts, resource limits, observability, secure media
  processing, clear privacy policy and retention settings.

## 9. Tests, dependencies, and extension points

- `test_clip.py`: timestamp formatting, SRT parsing/validation, clip-relative
  captions, nonoverlap, filler rejection and invalid parameters.
- `test_transcription.py`: mocks the recognizer to verify retry, quiet-audio
  gain, normal path and silent-track failure.
- `test_visual.py`: short-source coverage, below-five-second sources,
  silent/static media, visual motion, audio activity and count feasibility.
- `integration_smoke.py`: optional real FFmpeg + local HTTP integration;
  checks demo and generated silent input, MP4 dimensions/audio, SRT mode
  differences, Range requests and manifest.
- `generate_fixture.py` and `tests/fixtures`: original synthetic English QA
  speech, manually identified expected moments and saved synthetic transcript
  results. The optional regeneration script requires FFmpeg with flite/drawtext.
- `requirements.txt`: optional scikit-learn; `requirements-ai.txt`: adds the
  faster-whisper runtime; `requirements-dev.txt`: light test dependencies.
  FFmpeg and model weights are separately installed.
- Browser UI click automation was unavailable during development. User logs
  confirm successful Windows desktop visual exports; real spoken-video caption
  quality, macOS install, and public security have not yet been certified.

### Where I would extend the code next

| Change | Start here |
|---|---|
| Improve dialogue highlight quality | `clip.select()` and labeled speech evaluations |
| Detect useful action/events instead of simple activity | `visual.measure()` / `choose_windows()` and a separate tested vision strategy |
| Optional smart crop or face tracking | Extract a framing function from `clip.build()`; add crop plans per selected interval |
| Add progress and cancel | `app.py` worker lifecycle and subprocess handling; use cooperative cancellation |
| Better caption timing or styles | `clip.transcribe_video()`, `captions()` and subtitle-style filter |
| Add project history | Replace in-memory jobs with a small persistent store; keep paths scoped |
| Distribute a desktop installer | Dependency/license review, versioned builds and cross-platform acceptance tests |

Keep selection strategies independent of rendering and presentation. Validate
on rights-cleared media with manually marked expected clips; compare captions,
cut boundaries, visual composition, audio and timestamps. The current code is
a useful working MVP, not yet a certified production SaaS.
