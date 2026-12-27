# Dependencies and distribution notes — release candidate

This ZIP contains project source code, documentation, an original synthetic sample,
and quality tests. It does not distribute Python, FFmpeg binaries, codec
libraries, speech model weights, or installed Python packages. Customers install
those dependencies directly from the upstream sources.

- Python: https://www.python.org/psf/license/
- FFmpeg: https://ffmpeg.org/legal.html (a separately installed build may contain
  different licensed components; users and any future binary distributor must
  comply with the applicable terms).
- scikit-learn: https://github.com/scikit-learn/scikit-learn/blob/main/COPYING
- faster-whisper (MIT): https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE
- Whisper base converted model (MIT as stated in the model card):
  https://huggingface.co/Systran/faster-whisper-base
- Supporting dependencies are transitive and are also installed by users, not
  bundled with this package.

Before a paid release, review third-party licensing, codec/patent implications
in intended markets, original source rights, employment/IP obligations,
and proposed commercial terms. Do not package binaries or models into an installer
without a fresh license review. No trademark clearance or legal advice is implied.
