#!/usr/bin/env bash
set -eu
root="$(dirname "$(readlink -f "$0")")"
python=python3
if [[ -x "$root/.venv/bin/python" ]]; then
  python="$root/.venv/bin/python"
fi
"$python" -c 'from PySide6 import QtCore,QtWidgets,QtMultimedia,QtSvg; import requests,numpy' || {
  echo "Install the dependencies with python3 -m pip install -r requirements.txt in your virtual environment." >&2
  exit 1
}
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || {
  echo "Embercut requires FFmpeg and ffprobe." >&2
  exit 1
}
if [[ ! -f "$root/library/props/room.mp4" || ! -f "$root/library/animals/breathing.mov" ]]; then
  echo "Install the studio media with python3 \"$root/fetch_media.py\" first." >&2
  exit 1
fi
exec "$python" "$root/embercut.py" "$@"
