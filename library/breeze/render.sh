#!/usr/bin/env bash
# Render all variants, or pass selected cutout names as arguments.
set -euo pipefail
cd "$(dirname "$0")"
build="$(mktemp -d -p .)"
trap 'rm -f -- "$build"/*; rmdir -- "$build"' EXIT
c++ -std=c++17 -O3 -ffast-math -march=native -Wall -Wextra animate.cpp -o "$build/breeze"
if [[ $# = 0 ]]; then set -- curtain cloth evergreen flowers; fi
one(){
    local s=$1 mode=$2 name="$1-$2"
    "$build/breeze" "$s" "$mode" < "$build/$s.rgba" |
        ffmpeg -v error -f rawvideo -pix_fmt rgba -r 24 -s "${width}x560" -i - \
            -pix_fmt argb -g 48 -c:v qtrle -threads 2 "$build/$name.mov"
    ffmpeg -v error -i "$build/$name.mov" -frames:v 1 -pix_fmt rgba "$build/$name.png"
}
for s in "$@"; do
    case "$s" in
        cloth|curtain) w=176; width=288;;
        flowers) w=480; width=544;;
        evergreen) w=352; width=416;;
        *) echo "Unknown asset" >&2; exit 1;;
    esac
    ffmpeg -v error -i "../props/source/$s.png" -vf \
        "format=gbrap,premultiply=inplace=1,scale=$((w*2)):1056:flags=lanczos,format=rgba" \
        -frames:v 1 -f rawvideo "$build/$s.rgba"
    one "$s" calm & pid=$!
    one "$s" gust
    wait "$pid"
    cmp "$build/$s-calm.png" "$build/$s-gust.png"
    for mode in calm gust; do
        mv "$build/$s-$mode.mov" "$build/$s-$mode.png" .
    done
done
