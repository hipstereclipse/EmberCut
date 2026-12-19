#!/bin/bash
set -euo pipefail
tmp="$1"
bash prepare.sh "$tmp"
bash build.sh "$tmp"
OMP_NUM_THREADS=6 "$tmp"/movie "$tmp" 1152 | ffmpeg -v warning -stats -f rawvideo -pix_fmt rgb24 -s 2560x1440 -r 24 -i - -vf 'scale=out_color_matrix=bt709:flags=lanczos+accurate_rnd,format=yuv420p' -c:v libx264 -preset medium -crf 16.8 -threads 9 -g 288 -keyint_min 288 -sc_threshold 0 -bf 2 -x264-params 'aq-mode=3:aq-strength=0.93:deblock=-1,-1' -color_trc bt709 -colorspace bt709 -color_primaries bt709 -movflags +faststart -video_track_timescale 24000 -y Hall.mp4
