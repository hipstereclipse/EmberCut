#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
build=$(mktemp -d)
trap 'rm -f "$build/snowfall"; rmdir "$build"' EXIT
c++ -O3 -std=c++17 snowfall.cpp -o "$build/snowfall"
name="${1:-room}"
ffmpeg -nostdin -loglevel error -i "$name.png" -vf scale=1920:1080:flags=lanczos -f rawvideo -pix_fmt rgb24 - | "$build/snowfall" "${@}" | ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s 1920x1080 -r 24 -i - -vf 'scale=out_color_matrix=bt709:flags=lanczos,format=yuv420p' -color_primaries bt709 -colorspace bt709 -color_trc bt709 -c:v libx264 -threads 6 -g 96 -preset fast -crf 15 -movflags +faststart "$name.mp4"
