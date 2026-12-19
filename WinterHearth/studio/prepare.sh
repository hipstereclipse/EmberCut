#!/bin/bash
set -eu
mkdir -p "$1"
ffmpeg -v error -i hall.png -vf 'scale=2560:1440:flags=lanczos+accurate_rnd,format=gbrp,unsharp=5:5:0.25:5:5:0.25,format=rgb24' -pix_fmt rgb24 -f rawvideo -y "$1"/hall.rgb
