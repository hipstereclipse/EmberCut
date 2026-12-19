#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
out=${OUT:-.}
mkdir -p "$out"
build=$(mktemp -d "$out/.render-props-XXXXXXXX")
trap 'rm -f "$build"/*; rmdir "$build"' EXIT
c++ -std=c++17 -O3 -ffast-math lighting.cpp -o "$build/lighting"
if [[ -n "${FIRE:-}" && -n "${CANDLE:-}" ]]; then
    fire="$FIRE"
    candle="$CANDLE"
else
    c++ -std=c++17 -O3 -ffast-math flames.cpp -o "$build/flames"
    fire="$build/fire.rgba"
    candle="$build/candle.rgba"
    "$build/flames" fire > "$fire"
    "$build/flames" candle > "$candle"
fi
# Bases in each category share a footprint. Filter premultiplied edges to
# avoid fringe colors, then add shadows and firelight in the lighting pass.
render_element() {
    local name=$1 raw=$2 canvas=$3 base=$4
    ffmpeg -v error -y -i "source/$name.png" -vf \
      "format=gbrap,premultiply=inplace=1,$base,gblur=sigma=0.45:planes=15,unpremultiply=inplace=1,format=rgba" \
      -frames:v 1 -f rawvideo "$build/base.rgba"
    if [[ "$canvas" = 960x960 ]]; then
        "$build/lighting" "$name" "$build/base.rgba" empty | \
          ffmpeg -v error -y -f rawvideo -pix_fmt rgba -s "$canvas" -i pipe:0 -frames:v 1 "$build/$name-empty.png"
    fi
    "$build/lighting" "$name" "$build/base.rgba" "$raw" | \
      ffmpeg -v error -y -f rawvideo -pix_fmt rgba -s "$canvas" -r 24 -i pipe:0 -pix_fmt argb \
      -threads 2 -g 48 -c:v qtrle "$build/$name.mov"
    ffmpeg -v error -y -ss 1 -i "$build/$name.mov" -frames:v 1 -pix_fmt rgba "$build/$name.png"
}
render_element beeswax "$candle" 512x720 'scale=386:386:flags=lanczos,pad=512:720:63:312:color=black@0'
render_element candlestick "$candle" 512x720 'scale=362:543:flags=lanczos,pad=512:720:75:157:color=black@0'
render_element stone "$fire" 960x960 'scale=816:816:flags=lanczos,pad=960:960:72:63:color=black@0'
render_element gothic "$fire" 960x960 'scale=816:816:flags=lanczos,pad=960:960:72:63:color=black@0'
render_element lodge "$fire" 960x960 'scale=816:816:flags=lanczos,pad=960:960:72:84:color=black@0'
# Publish only fully encoded loops and matching stills.
for f in "$build"/*.mov "$build"/*.png; do mv -f "$f" "$out/"; done
