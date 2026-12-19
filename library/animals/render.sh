#!/bin/bash
# Build the articulated sleeping-cat states. All states begin and end on
# the same resting pose. Preview times show the characteristic gesture.
set -euo pipefail
cd "$(dirname "$0")"
out=${OUT:-.}
mkdir -p "$out"
build=$(mktemp -d "$out/.cat-XXXXXXXX")
trap 'rm -f "$build"/*; rmdir "$build"' EXIT
c++ -std=c++17 -O3 -ffast-math cat.cpp -o "$build/rig"
ffmpeg -v error -y -i ../props/source/cat.png -vf \
    'format=gbrap,premultiply=inplace=1,scale=1200:600:flags=lanczos,unpremultiply=inplace=1,format=rgba' \
    -frames:v 1 -f rawvideo "$build/source.rgba"
render_state(){
    "$build/rig" "$1" < "$build/source.rgba" | \
        ffmpeg -v error -y -f rawvideo -r 24 -pix_fmt rgba -s 640x320 -i pipe:0 -pix_fmt argb \
            -threads 1 -g 48 -c:v qtrle "$build/$1.mov"
    ffmpeg -v error -y -i "$build/$1.mov" -vf "select=eq(n\\,$2)" -frames:v 1 -pix_fmt rgba "$build/$1.png"
}
render_state breathing 29 & a=$!
render_state ear-flick 27 & b=$!
render_state tail-flick 42 & c=$!
render_state nestle 41 & d=$!
status=0
for pid in "$a" "$b" "$c" "$d"; do wait "$pid" || status=1; done
if [[ "$status" != 0 ]]; then exit 1; fi
for f in "$build"/*.mov "$build"/*.png; do mv -f "$f" "$out/"; done
