# A Castle Christmas

After [installing the media](../README.md#install-on-linux), keep the project files in this folder. Open them in [Embercut](../README.md) with **Ctrl+O**. The app also offers **Project menu → Open 12-hour fire example**.

- [Watch the accelerated birch fire](https://github.com/hipstereclipse/EmberCut/releases/download/media-v1/Fire-Progression.mp4) or [edit its 24-second timeline](Fire-Progression.ember).
- [Edit the overnight oak fire](Winter-Chamber-12h.ember). The wood breaks down over 12 hours, ending with glowing embers. Use **Export → Timeline only** to create the full MP4.
- [Start with the winter room](Winter-Chamber.ember) or [the alpine cabin](Alpine-Cabin.ember) for a steady flame.
- [Use the 1080p cover](Winter-Chamber-Cover.jpg) or [choose the clean frame](Winter-Chamber.jpg).

## Original castle project

The original [castle sequence](Winter-Hearth.ember) uses separate source media in the studio folder. The following production notes describe its earlier export. The archival master and standalone loop are not included.

The MP4 runs 43,200 seconds. It contains 1,036,800 progressive H.264 frames at 2560 × 1440 and 24 fps with 48 kHz stereo AAC. The room artwork was generated at 1672 × 941, then upscaled for compositing. The 48-second visual cycle includes a volumetric fire, moving sparks, flickering candles, layered snow, reflected light, ripples and rising steam. The original 192-second audio cycle contains synthesized fire, quiet wind and room reflections. There is no music or dialogue.

## Suggested YouTube listing

**A Castle Christmas • 12 Hours of Crackling Fire & Snowfall | Medieval Winter Ambience**

Settle into a candlelit castle hall on Christmas Eve. Snow falls over the moonlit village while logs crackle beside the tree and steam rises from a cup of mulled wine. Twelve hours of fire and soft winter wind, with no voices or music.

Original animation with AI-assisted background artwork and a synthesized stereo soundscape.

**Tags**   medieval Christmas, fireplace ambience, cozy winter, snowfall, castle ambience, Christmas Eve, crackling fire

Review the audience and AI-use fields before publishing. The upload requires a verified channel. See [YouTube limits](https://support.google.com/youtube/answer/71673) and [AI disclosure guidance](https://support.google.com/youtube/answer/14328491).

## Reproduction notes

Source files are in studio. The compositor uses C++20, OpenMP and libpng. The sound generator uses C++17. This project uses FFmpeg and NumPy for encoding and verification. To rebuild in a separate copy, run the shell scripts from studio. Pass the same empty scratch directory to build-fire.sh and encode.sh. Then run audio/render.sh and master.sh. The scripts regenerate media at fixed names, so keep the original project intact while experimenting. Preview.mp4 is an optional seek proxy and is ignored if the original video is newer.

The filesystem-specific repeat.py expands the index of this exact 192-second file and clones aligned payloads in the destination MP4. It requires a Linux filesystem supporting FICLONERANGE and a fresh destination filename. The general editor uses FFmpeg stream copying for portable exports. verify.py checks real decodes across boundaries, including the final second.
