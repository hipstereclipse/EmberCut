#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -f "$work/flames" "$work"/*.rgba; rmdir "$work"' EXIT
if [[ -z "${FX:-}" ]]; then
    c++ -O3 -std=c++17 -ffast-math flames.cpp -o "$work/flames"
    FX="$work"
fi
for kind in birch oak pine; do
    [[ -e "$FX/$kind.rgba" ]] || "$work/flames" "$kind" > "$work/$kind.rgba"
    ffmpeg -y -v error -f rawvideo -r 24 -s 480x320 -pix_fmt rgba -i "$FX/$kind.rgba" -vf 'scale=410:318:flags=lanczos,pad=960:960:275:419:color=black@0,format=argb' -g 24 -threads 2 -c:v qtrle "$kind-light.mov"
    ffmpeg -y -v error -ss 1 -i "$kind-light.mov" -frames:v 1 -pix_fmt rgba "$kind-light.png"
done
