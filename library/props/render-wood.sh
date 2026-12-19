#!/bin/bash
# Rebuild the firewood overlay loops for use with the three -empty.png surrounds.
set -euo pipefail
cd "$(dirname "$0")"
out=${OUT:-.}
mkdir -p "$out"
build=$(mktemp -d "$out/.render-wood-XXXXXXXX")
trap 'rm -f "$build"/*; rmdir "$build"' EXIT
c++ -std=c++17 -O3 -ffast-math lighting.cpp -o "$build/lighting"
c++ -std=c++17 -O3 -ffast-math flames.cpp -o "$build/flames"
for name in birch oak embers pine; do
    case "$name" in
        birch) y=644 ;;
        oak) y=648 ;;
        embers) y=656 ;;
        pine) y=646 ;;
    esac
    ffmpeg -v error -y -i "source/$name.png" \
       -vf "format=gbrap,premultiply=inplace=1,scale=402:134:flags=lanczos,pad=960:960:279:$y:color=black@0,gblur=sigma=0.44:planes=15,unpremultiply=inplace=1,format=rgba" \
       -frames:v 1 -f rawvideo "$build/base.rgba"
    if [[ -n "${FLAME_DIR:-}" ]]; then
        raw="$FLAME_DIR/$name.rgba"
    else
        raw="$build/fire.rgba"
        "$build/flames" "$name" > "$raw"
    fi
    "$build/lighting" "$name" "$build/base.rgba" "$raw" | \
        ffmpeg -v error -y -f rawvideo -pix_fmt rgba -s 960x960 -r 24 -i pipe:0 -pix_fmt argb \
        -threads 2 -g 48 -c:v qtrle "$build/$name.mov"
    ffmpeg -v error -y -ss 1 -i "$build/$name.mov" -frames:v 1 -pix_fmt rgba "$build/$name.png"
done
for f in "$build"/*.mov "$build"/*.png; do mv -f "$f" "$out/"; done
