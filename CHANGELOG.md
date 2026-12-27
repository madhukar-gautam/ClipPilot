# Changelog

## 0.4.0-dev (local feature branch)

- Optional local multilingual semantic relevance ranking with transparent fallback and review scores.
- Optional dominant-face portrait tracking with full-scene fallback.
- Active-word caption style, optional loudness normalization, and 1080p social presets.
- Desktop and dashboard controls, output-folder shortcut, and expanded tests.
- Windows acceptance and optional ML model quality evaluation remain pending.


## 0.3.0 — 2026-12-27
- Music / Visual mode using frame differences and relative audio activity.
- Silent-video support and adaptive, non-overlapping clip lengths.
- Original audio retained in visual mode with brief edge fades; no lyric captions.
- Full-scene and fixed closer left, center, or right framing.
- Browser and desktop mode selection; CLI `--mode` and `--framing`.
- 17 unit tests and local HTTP integration checks. Windows desktop user run
  confirmed three successful visual exports. Browser click interaction and
  macOS still require validation.

## 0.2.1
- Retry speech recognition without VAD when no cues are detected.
- Quiet-audio amplification for recognition only; silent-track diagnostics.

## 0.2.0
- Local web dashboard, preview/download, 720p and 1080p vertical exports.
- Improved transcript ranking and optional local Whisper transcription.
- Original-synthetic QA fixtures and baseline comparison.

## 0.1.0
- Initial CLI and Tkinter prototype for timed-caption-driven shorts.

The Git-ready packaging of v0.3.0 adds documentation, ignore rules,
development dependencies, optional GitLab unit-test pipeline and reproducible
integration checks without changing the existing application's behavior.
