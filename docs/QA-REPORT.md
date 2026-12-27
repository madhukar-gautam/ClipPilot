# Private quality report | 27 December 2026

Version 0.2.0. This is one controlled synthetic English speech test, not a
claim about production videos or viral performance. Output quality on genuine
podcast/lecture footage has not been validated.

## Acceptance test

An original 233.57-second two-voice synthetic recording was created with three
pre-marked standalone explanations and distracting introductory, promotional and
neutral segments. It used no music or employer footage. The same file and reference
transcript were used for baseline and revised ranking. The revised app also ran
the speech model directly on the audio, without accepting a supplied SRT.

| Gold segment | Expected speech region | v0.2 auto-selected clip |
|---|---:|---:|
| A / Limit work in progress | 55.573–79.313s | 55.620–78.700s |
| B / Test a small known example | 136.680–159.203s | 136.720–159.060s |
| C / Write useful handoffs | 189.293–212.698s | 189.240–212.200s |

All three selected clips overlap distinct gold regions and avoid both introductory
and promotional distractors. All three are ~22–23 seconds against a 30-second
target. The old ranker on the reference transcript selected the promotional segment,
one gold-overlapping clip extending into the outro, and an intro/neutral segment.
On the *same automatic transcript* the old ranker found two gold-overlapping
clips extending into unrelated material, plus the promotional segment. The revised
ranker selected all three marked moments without substantial surrounding material.
This comparison is a single fixture, with rules tuned on it; no out-of-sample
accuracy estimate is claimed.

**Important:** base Whisper sometimes misrecognizes synthetic voice words (for
example, “handoffs” became “handball”). The complete ASR→ranking→export path worked,
but automatic caption accuracy is not acceptable for publication without review.
Reference SRT export produced the same three topics with corrected words.
The current app does not promise correct word-by-word timing; long captions are
split at estimated positions within cues.

## Verification

- Seven unit tests passed for SRT parsing, timing, invalid input, ranking,
  nonoverlap, distractor rejection and parameter validation.
- Tested with Python 3.12 and system FFmpeg on Linux. The local HTTP interface
  served the page, rejected an unauthenticated job write, processed the supplied
  demo, accepted uploaded video/SRT locally, returned job status, and delivered
  MP4, SRT and JSON files. JS syntax passed. The demo exported three 720×1280 MP4s;
  an uploaded sample exported one 1080×1920 MP4 with audio.
- Actual automatic speech pipeline completed using faster-whisper 1.2.1 and
  the base model; output files decoded successfully and have H.264 picture and
  non-silent AAC audio. Sample frames show visible captions in the portrait image.
- A browser automation test could not run: Chromium binary was unavailable,
  and browser download was blocked. Browser click interaction/playback and the
  legacy Tk GUI are therefore not certified; actual Windows/macOS installs are
  untested.
- Private runtime and source package only; no sales, customer data, account,
  public hosting, subscription, or external video upload.

## Reproduce

Run `python -m unittest discover -s tests -v`.
If the FFmpeg build has the flite and drawtext filters, generate the same
original synthetic fixture with `python tests/generate_fixture.py qa-generated`.
Use `python clip.py qa-generated/fixture.mp4 --transcribe --target 30 --count 3`
or supply `--srt qa-generated/fixture.srt`. The fixture's reference cues, expected
regions and automatic transcript are included under tests/fixtures.

## Release gate

Use a rights-cleared 5–10 minute genuine speech video, manually annotate three
useful excerpts, and compare top-three picks against those timestamps. Check
caption correctness, complete speech boundaries, sound, framing and
cross-platform installation before approving a customer download. Confirm a
distinct brand and checkout-facing identity privacy before publishing.

## v0.2.1 transcription hotfix
11 unit tests passed, including mocked no-cue retry, quiet-audio gain, normal speech path and silent-track detection. The SRT export path was smoke-tested with the supplied demo. The fallback has not yet been verified on the user's video or on Windows; no claim is made that it resolves that specific footage.

## v0.3.0 Music / Visual mode | 27 December 2026

The revised engine was exercised on a private 44.69-second landscape street
performance recording containing music. The private source and outputs are
not included in this distribution. Full HD portrait export ran without a
speech model or SRT file, automatically reducing three requested 30-second
clips to approximately 14.9 seconds each, covering the full recording with
no overlap or lyric captions. Source audio was retained with a small gain
reduction and short edge fades. FFprobe and a full decode verified all three
1080 × 1920 H.264/AAC exports; representative frames were reviewed.

The local HTTP interface was exercised with real uploaded performance
footage using closer-right framing (three 720p MP4s with AAC), supplied
speech demo (three captioned MP4s), and generated silent video (two
uncaptioned MP4s, no added audio). The test verified output metadata,
missing SRT behavior for visual mode, MP4 range requests and JSON timestamps.
The actual browser UI could not be click-tested in this environment; JavaScript
syntax passed. Windows/macOS launch still needs user confirmation.

17 unit tests passed, including quiet/no-cue ASR fallback, silent and short
visual input, nonoverlap and motion/audio activity ranking. Visual tests
contain synthetic activity scenarios; no accuracy or virality claims.
Visual mode is a lightweight heuristic, not semantic AI scene analysis.

## Git-ready package validation

The v0.3.0 source behavior is unchanged. A reproducible HTTP/FFmpeg smoke
test uses the original synthetic demo and a temporary generated silent clip.
It checks speech and visual modes, original/silent audio, aspect ratio,
completed manifests, captions only when expected, media byte ranges and a
missing-token rejection. Run `python tests/integration_smoke.py` from the
repository root. No user media or model downloads are required for this
integration check.

The Windows desktop execution was confirmed by successful user-provided
export logs for three visual clips. This does not establish Windows browser
UI test coverage or macOS compatibility.

Git-ready package checks completed:
- 17/17 unit tests passed.
- Local HTTP + FFmpeg integration passed for three captioned speech clips,
  two silent visual clips and two visual clips with original synthetic audio.
- All five application source files match the tested v0.3.0 release.
- A new disposable local Git repository staged all 30 expected files and
  successfully made a test commit. Simulated private media, transcripts,
  exported clips, model cache files, .env and virtual environment files were
  correctly ignored. No Git remote was configured and no push was performed.
