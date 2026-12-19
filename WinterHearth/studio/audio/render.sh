#!/usr/bin/env bash
# Render the PCM cycle and isolate the middle AAC cycle so neither encoder
# priming nor trailing padding is reinserted when looping by stream copy.
set -euo pipefail
cd "$(dirname "$0")"
work="$(mktemp -d)"
trap 'rm -f -- "$work/hearth" "$work/triple.m4a"; rmdir -- "$work"' EXIT
c++ -std=c++17 -O3 hearth.cpp -o "$work/hearth"
"$work/hearth"
ffmpeg -loglevel error -y -stream_loop 2 -i hearth.wav -c:a aac -b:a 320k "$work/triple.m4a"
ffmpeg -loglevel error -y -i "$work/triple.m4a" -ss 192 -t 192 -c:a copy -movflags +faststart hearth.m4a
ffprobe -v error -select_streams a:0 -show_entries stream=codec_name,sample_rate,start_pts,duration_ts,duration,nb_frames,bit_rate -of default=nw=1 hearth.m4a
