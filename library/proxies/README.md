# Viewer copies

Run `python3 build.py` with FFmpeg and ffprobe on PATH. It builds missing or stale viewer copies and checks their duration, frame count, frame rate and alpha format before replacing any files. Pass `--force` to rebuild every copy.

The player selects current proxies in a deep copy of the project. Each transparent copy is a straight-alpha QuickTime Animation stream. Most use the actual pixel dimensions shown in a 720p preview to skip expensive real-time alpha filtering. The smoke copies are slightly larger than their originals so that they line up with the default fireplace inserts without resampling. Structural burn poses and the two hanging fabrics use their original files.

The two bundled room videos have 720p H.264 viewer copies with a one-second keyframe interval. Timeline sources stay unchanged. Full-resolution exports use the originals. Removing viewer copies falls back to the source assets.
