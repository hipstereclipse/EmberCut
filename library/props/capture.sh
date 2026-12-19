#!/bin/bash
# CC0 field footage by BrillLyle. See credits.md.
set -euo pipefail
cd "$(dirname "$0")"
ffmpeg -y -v error -i "$1" -filter_complex "[0:v]fps=24,trim=end_frame=156,crop=460:380:90:160,deshake=x=14:y=10:w=430:h=320:rx=16:ry=16,split[a][b];[a]trim=start_frame=12,setpts=PTS-STARTPTS[main];[b]trim=end_frame=12,setpts=PTS-STARTPTS[intro];[main][intro]xfade=transition=fade:duration=0.5:offset=5.5,scale=424:382,eq=brightness=-.01:contrast=1.08:saturation=1.22,format=yuva444p,geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='255*clip(min(min(X,W-X)/43,min(Y,H-Y)/39),0,1)',format=rgba,pad=960:960:268:390:color=black@0,setsar=1,format=argb[fire]" -map '[fire]' -frames:v 144 -threads 2 -g 36 -c:v qtrle tavern.mov
ffmpeg -y -v error -ss 1 -i tavern.mov -frames:v 1 -pix_fmt rgba tavern.png
