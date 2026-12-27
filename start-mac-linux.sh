#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "Install Python 3.10–3.12."; exit 1; }
command -v ffmpeg >/dev/null || { echo "Install FFmpeg with ffprobe, libass and libx264."; exit 1; }
if [ -x .venv/bin/python ]; then exec .venv/bin/python app.py; fi
exec python3 app.py
