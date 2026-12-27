# ClipPilot

**Local-first video highlight extraction and vertical clip generation.**

ClipPilot converts long videos into shorter, portrait-oriented MP4 clips.
It runs on a personal computer, supports speech-based and non-speech footage,
and provides an optional local browser dashboard, a Tkinter desktop interface,
and a command-line interface.


## Features

| Feature | Speech / Podcast | Music / Visual |
|---|---|---|
| Input | Video with dialogue and SRT or optional ASR | Video with music, activity, or no audio |
| Selection | Transcript relevance or optional semantic embeddings, hooks, sentence boundaries | Visual motion and relative audio activity |
| Captions | Classic or active-word captions + separate SRT | None; no sung-lyric transcription |
| Audio | Original track; optional loudness normalization | Original track with brief edge fades; optional normalization; silent input remains silent |
| Output | 720×1280 or 1080×1920 MP4 | 720×1280 or 1080×1920 MP4 |
| Review | Source timestamps and ranking points in JSON | Source timestamps in JSON |
| Optional model | faster-whisper for automatic transcription | No model, account or extra Python package required |

Both modes support full-scene framing with blurred portrait background and
fixed closer left, center, or right crops. Optional smart framing detects a
dominant visible face and smoothly follows it in a vertical crop. It is not
active-speaker diarization; when no dominant face is reliably detected, the
full scene is preserved. Duration is approximate; Music / Visual mode adapts
to short recordings and avoids overlap. No semantic vision model, cloud upload,
automatic posting or guarantee of virality is provided.

## Architecture at a glance

```mermaid
flowchart TD
    UI["Browser dashboard: web/index.html"] --> API["app.py: local HTTP and job orchestration"]
    DESK["desktop.py: Tkinter + worker thread"] --> ENGINE["clip.py: validate, select, render"]
    CLI["clip.py CLI"] --> ENGINE
    API --> ENGINE
    ENGINE --> SPEECH["Speech: SRT or local Whisper / TF-IDF and rules"]
    ENGINE --> VISUAL["visual.py: motion + audio activity / interval selection"]
    SPEECH --> RENDER["FFmpeg: portrait video + original audio"]
    VISUAL --> RENDER
    RENDER --> EXPORTS["MP4 + review.json; SRT only for speech"]
```

See [Codebase guide](docs/ARCHITECTURE.md) for the complete request-to-export
flow, functions, algorithms, data contracts, API, threading model and
maintainability considerations.

## Prerequisites

- Python 3.10–3.12 (3.12 used in the verified development tests).
- FFmpeg and ffprobe on PATH, with libx264. Speech captions also require the
  libass `subtitles` filter.
- A desktop web browser for the dashboard. Tkinter is optional for the desktop UI.

Check:

```powershell
python --version
ffmpeg -version
ffprobe -version
```

On Windows, FFmpeg can be installed with `winget install --id Gyan.FFmpeg -e --source winget`.
Open a new terminal after installation. Official starting points:
[Python downloads](https://www.python.org/downloads/) and
[FFmpeg downloads](https://ffmpeg.org/download.html).

## Quick start

### 1. Start the dashboard

Open the repository root (the folder containing `app.py`) in a terminal:

```powershell
python app.py
```

Open **http://127.0.0.1:8765** if the browser does not open automatically.
On Windows, `start-windows.bat` is an equivalent launcher. On macOS/Linux:

```bash
bash start-mac-linux.sh
```

Click **Try supplied speech demo** to test the bundled synthetic sample with
its SRT file. To process your own video, choose **Music / Visual** if it contains
music or no dialogue, or **Speech / Podcast** for spoken content.

Pick the clip count, approximate duration, portrait resolution and framing,
then choose **Generate clips**. Preview and download the results.

### 2. Optional automatic speech transcription

Music / Visual mode and supplied SRT processing work without optional Python
packages. To enable automatic captions, install the optional model dependencies.

Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ai.txt
.\.venv\Scripts\python.exe app.py
```

macOS/Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-ai.txt
.venv/bin/python app.py
```

The first transcription downloads Whisper model files. Inference then runs
locally on the CPU. Videos are never sent to a speech API.
`requirements.txt` is optional for better text ranking; without scikit-learn,
the engine uses its basic scoring rules.

### Optional v0.4 polish features

Install the additional local ML dependencies if you want semantic ranking and
smart face framing:

```powershell
python -m pip install -r requirements-pro.txt
```

Use the **Semantic** ranking option for speech clips. It downloads a multilingual
sentence embedding model on first use, then runs on CPU. If the model or
dependency is unavailable, it falls back to standard ranking and logs that
decision. The score combines topic relevance, hooks, information density,
pacing and sentence boundaries; it is not a prediction of views. The **Smart**
framing option uses a local OpenCV face detector, not speaker recognition.
With multiple prominent faces or unreliable detection, the full scene is safer.

Active-word captions use Whisper word timing when available; SRT timing is
estimated within each cue. Choose classic or no burned-in captions if preferred.
SRT remains available for speech clips even with burned-in captions disabled.
Audio normalization is optional, targeting -16 LUFS / -1.5 dBTP via FFmpeg's
single-pass loudnorm filter. Platform presets share the same 1080×1920 H.264
portrait format; they do not automatically publish or guarantee platform acceptance.

### 3. Desktop interface

```powershell
python desktop.py
```

Choose a video, mode, optional captions, target duration, framing and output folder.
The desktop uses the same engine as the dashboard. Custom defaults to 720p;
choose a social platform preset for 1080p. The Open output button opens
the actual generated folder after export.

### 4. Command line

```powershell
# Speech using supplied subtitles
python clip.py example/talk.mp4 --srt example/talk.srt --target 14 --count 3

# Speech using local Whisper (optional dependencies installed)
python clip.py "input.mp4" --transcribe --target 30 --count 3 --quality 1080p

# Music / visual: no speech dependency; no lyric captions
python clip.py "performance.mp4" --mode visual --target 30 --count 3 --quality 1080p --framing full

# Closer fixed portrait framing and explicit output folder
python clip.py "input.mp4" --mode visual --framing close-right --out exports
```

```powershell
# v0.4 polished clip export (install requirements-pro.txt for semantic/smart)
python clip.py "input.mp4" --transcribe --ranker semantic --framing smart --caption-style highlight --normalize --preset reels
```

Supported options: `--mode speech|visual`, `--target 5..120`,
`--count 1..20`, `--quality 720p|1080p`, `--framing full|close-center|close-left|close-right|smart`,
`--srt`, `--transcribe`, `--model`, `--language`, `--out`,
`--ranker standard|semantic`, `--caption-style classic|highlight|none`,
`--normalize`, `--preset custom|tiktok|reels|shorts`.

## Output locations

| Entry point | Default output folder |
|---|---|
| Dashboard | `~/ClipPilot/exports` (Windows: `%USERPROFILE%\ClipPilot\exports`) |
| Tkinter desktop | `~/ClipPilot` (Windows: `%USERPROFILE%\ClipPilot`) |
| CLI | `exports/` relative to the current directory |

Each run creates a unique `shorts-...` folder, e.g.:

```text
shorts-abc123/
├── clip-01.mp4
├── clip-02.mp4
├── clip-03.mp4
├── clip-01.srt        # speech mode only
├── clip-02.srt        # speech mode only
├── clip-03.srt        # speech mode only
└── review.json         # source time ranges and processing metadata
```

The browser can download individual files directly. `review.json` uses the
original video's timeline in seconds; exported subtitle timecodes are relative
to each clip.

## Repository layout

```text
ClipPilot/
├── app.py                 # Local HTTP server, jobs and preview endpoints
├── clip.py                # Shared media pipeline and speech selection
├── visual.py              # Visual/audio measurements and interval optimization
├── polish.py              # Semantic ranking, active-word captions and smart framing
├── desktop.py             # Tkinter frontend
├── web/index.html         # Browser UI, CSS, JavaScript
├── example/               # Original synthetic demo and SRT (no private footage)
├── tests/                 # Unit tests, synthetic fixtures and integration tests
├── docs/                  # Architecture, QA, Git workflow and dependency notes
├── requirements.txt       # Optional TF-IDF ranking
├── requirements-pro.txt   # Optional semantic model and face detection
├── requirements-ai.txt    # Optional local Whisper
├── requirements-dev.txt   # Test dependencies without Whisper/model downloads
├── start-windows.bat
├── start-mac-linux.sh
├── .gitignore
├── .gitattributes
├── .editorconfig
├── .gitlab-ci.yml          # Unit-test CI for GitLab repositories
├── CHANGELOG.md
└── README.md
```

## Testing

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

The lightweight suite uses synthetic inputs and mocked Whisper responses; no
large model download or personal footage is needed. For FFmpeg/HTTP integration:

```powershell
python tests/integration_smoke.py
```

The integration script uses temporary storage, the original supplied demo and
a generated silent test clip. It requires FFmpeg/ffprobe; it does not require
Whisper. See [QA report](docs/QA-REPORT.md) for coverage and remaining gaps.

## Git workflow

See [Git commit guide](docs/GIT-WORKFLOW.md) for safe first-commit steps and
instructions for a pre-existing GitLab remote. Source archives, outputs,
personal videos, local environments, caches and credentials must not enter Git.
The repository deliberately contains no user's video or generated personal clip.

## Troubleshooting

- **Install FFmpeg and ffprobe on PATH:** Install FFmpeg, close the terminal,
  reopen it and run both version commands.
- **No spoken captions:** Use Music / Visual mode for performances or silent
  footage. For dialogue, supply a good SRT or use optional Whisper. The engine
  retries without voice filtering when necessary; review all captions.
- **Port already in use:** Stop the old dashboard or run `python app.py --port 8766`
  and open its printed address.
- **No clips visible:** Open the latest `shorts-...` folder under your selected
  output location. The desktop and dashboard have different defaults.
- **Wrong mode or version:** Stop the old Python process, run from this repository,
  and check the dashboard header says v0.4.0-dev.

## Privacy, limitations and release status

- The dashboard binds only to loopback (`127.0.0.1`) and is not designed for
  production hosting or multi-user access. Do not expose its port externally.
- The browser copies input to a temporary local folder. The engine removes
  that input after completion, failure, or pre-start cancellation. A hard shutdown
  may leave abandoned `.input-*` directories; exports remain intentionally.
- Selection is heuristic, not semantic visual understanding; captions and timing
  require human review. Speech mode is best on clear spoken audio.
- No user footage is included. Use only media you own or have permission to edit.
- Third-party binaries, models and installed packages are not bundled.
  See [dependency notices](docs/THIRD-PARTY.md).

The project license and public-facing name remain to be selected before any
public or paid distribution. Keep this repository private until reviewed.
