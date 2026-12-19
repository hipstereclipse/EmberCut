# Animated landscapes

Each H.264 clip is a 16 second cycle of 384 frames at 1920 × 1080 and 24 fps in BT.709. The first frame is only present once. Repeat the whole clip directly. Audio is separate.

- **Aurora** uses folded green and violet emission layers, starlight, changing cabin light, reflection on the lake and two rising plumes.
- **Dawn** follows the sun angle through two drifting layers of valley mist and sparse airborne motes.
- **Peaks** adds moonlight, shifting high cloud, stars and falling crystals at different depths and shutter speeds. A small crop at the edges keeps the lower pine branches in frame.
- **Rose** renders directional wave slopes and sun glints from a perspective projection. Wave frequencies are locked to the loop period.

The PNG landscapes are original generated plates. See PROMPTS.md for the descriptions. The moving layers are computed in C++ without resampling the scene geometry from frame to frame.

To render again, run `./render.sh` with FFmpeg, libx264 and a C++17 compiler supporting OpenMP. Pass one or more scene names to select particular clips, for example `./render.sh peaks dawn`. The script replaces the corresponding MP4 files after successful encoding.
