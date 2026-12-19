#!/bin/bash
set -eu
cd audio
ffmpeg -v error -y -stream_loop 2 -i hearth.wav -c:a aac -b:a 320k "$1"/triple.m4a
ffmpeg -v error -y -i "$1"/triple.m4a -ss 192 -t 192 -c:a copy -movflags +faststart hearth.m4a
python3 check.py
ffmpeg -hide_banner -i hearth.m4a -filter:a ebur128=peak=true -f null - 2>&1 | tail -n 14
