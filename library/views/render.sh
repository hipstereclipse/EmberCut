#!/usr/bin/env bash
# Re-render one or more full-resolution landscape clips from the PNG plates.
set -euo pipefail
cd "$(dirname "$0")"
work="$(mktemp -d -p .)"
trap 'rm -f -- "$work/animate" "$work/view.mp4" "$work/sample.png"; rmdir -- "$work"' EXIT
c++ -std=c++17 -O3 -fopenmp -ffast-math -march=native animate.cpp -o "$work/animate"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-5}"
if [ "$#" = 0 ]; then set -- aurora dawn peaks rose; fi
for scene in "$@"; do
    case "$scene" in aurora|dawn|peaks|rose) ;; *) echo "Unknown landscape" >&2; exit 1;; esac
    framing="scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,crop=1920:1080,setsar=1"
    if [[ "$scene" == peaks ]]; then
        framing="scale=2000:1125:flags=lanczos,crop=1920:1080:40:0,setsar=1"
    fi
    ffmpeg -nostdin -v error -i "$scene.png" -vf "$framing" -frames:v 1 -f rawvideo -pix_fmt rgb24 - |
    "$work/animate" "$scene" 0 384 |
    ffmpeg -nostdin -v error -f rawvideo -pixel_format rgb24 -video_size 1920x1080 -framerate 24 -i - \
      -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" -c:v libx264 -preset fast \
      -threads 5 -crf 14 -x264-params "aq-mode=3:qcomp=0.76:keyint=192:scenecut=0" \
      -colorspace bt709 -color_primaries bt709 -color_trc bt709 -an -movflags +faststart \
      -video_track_timescale 48000 "$work/view.mp4"
    mv "$work/view.mp4" "$scene.mp4"
done
