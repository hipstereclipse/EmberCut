#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
bin=$(mktemp)
trap 'rm -f "$bin"' EXIT
c++ -O3 -ffast-math -std=c++17 plumes.cpp -o "$bin"
names=(wisp billow draft updraft smoulder)
for i in "${!names[@]}"; do
    file=${names[i]}
    "$bin" "$i" | ffmpeg -v error -y -f rawvideo -s 480x480 -r 24 -pix_fmt rgba -i - -g 36 -pix_fmt argb -c:v qtrle "$file.mov"
    ffmpeg -y -v error -ss 1 -i "$file.mov" -frames:v 1 -pix_fmt rgba "$file.png"
done
