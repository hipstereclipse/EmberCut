#!/bin/bash
# Extract small, transparent representations of the simulated fuel for Qt.
set -euo pipefail
cd "${1:-$(dirname "$0")}"
mkdir -p stages
for name in oak pine birch; do
    for frame in 0 8 17 32 50 60 70 80 90 100 110 120 130 137 143; do
        seek=$(awk -v frame="$frame" 'BEGIN {printf "%.6f",frame/3}')
        ffmpeg -v error -y -ss "$seek" -i "$name-burn.mov" -frames:v 1 \
            -vf 'crop=608:304:176:528,format=rgba' -update 1 "stages/$name-$frame.png"
    done
done
