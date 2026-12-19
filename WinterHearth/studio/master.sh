#!/bin/bash
set -eu
ffmpeg -loglevel error -y -stream_loop 3 -i Hall.mp4 -i audio/hearth.m4a -c copy -movflags +faststart -metadata title="Winter Hearth • Christmas at the Castle" ../Winter-Hearth-Loop.mp4
ffmpeg -loglevel error -y -i ../Winter-Hearth-Loop.mp4 -t 24 -c copy -movflags +faststart ../Winter-Hearth-Preview.mp4
ffmpeg -loglevel error -y -i Hall.mp4 -frames:v 1 -q:v 1 ../Winter-Hearth.jpg
ffprobe -v error -show_entries stream=nb_frames,start_time,duration,width,height,codec_name,sample_rate,channels -of default=nw=1 ../Winter-Hearth-Loop.mp4
