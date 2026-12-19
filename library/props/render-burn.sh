#!/bin/bash
# Generate one-way fuel states, without a baked-in flame or smoke clock.
set -euo pipefail
cd "$(dirname "$0")"
out=${OUT:-.}
mkdir -p "$out"
build=$(mktemp -d "$out/.burn-XXXXXXXX")
trap 'rm -f "$build"/*; rmdir "$build"' EXIT
c++ -std=c++17 -O3 -ffast-math burn.cpp -o "$build/burn"
for name in birch oak pine embers; do
    ffmpeg -v error -y -i "source/$name.png" \
        -vf 'format=gbrap,premultiply=inplace=1,scale=804:268:flags=lanczos,unpremultiply=inplace=1,format=rgba' \
        -frames:v 1 -f rawvideo "$build/$name.rgba"
done
render_burn() {
    "$build/burn" "$1" "$build/$1.rgba" "$build/embers.rgba" | \
        ffmpeg -v error -y -f rawvideo -pix_fmt rgba -s 960x960 -r 24 -i pipe:0 -pix_fmt argb \
        -threads 1 -g 24 -c:v qtrle "$build/$1-burn.mov"
    ffmpeg -v error -y -ss 13.33 -i "$build/$1-burn.mov" -frames:v 1 -pix_fmt rgba "$build/$1-burn.png"
}
render_burn birch & a=$!
render_burn oak & b=$!
render_burn pine & c=$!
status=0
for pid in "$a" "$b" "$c"; do wait "$pid" || status=1; done
if [[ "$status" != 0 ]]; then exit 1; fi
for f in "$build"/*.mov "$build"/*.png; do mv -f "$f" "$out/"; done
bash burn-posters.sh "$out"
