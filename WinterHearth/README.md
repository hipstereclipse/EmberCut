# Embercut example projects

[Install the default media packs](../README.md#install-on-linux) and open any of these files with **Ctrl+O**. Keep the originals in `WinterHearth/` so their media paths resolve. Press **Ctrl+Shift+S** to save your own copy.

## Watch and edit

Download a finished MP4 to watch it without installing Embercut. The corresponding project in the checkout lets you change individual clips, effects and sounds.

| Editable project | MP4 preview | What to try |
| --- | ---: | --- |
| [Embercut by firelight](Embercut-by-Firelight.ember) | [48 s](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Embercut-by-Firelight.mp4) | Twelve shots with editable views, fires and sound. Pause at 00:24 for the tower. |
| [Twelve transitions](Twelve-Transitions.ember) | [26 s](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Twelve-Transitions.mp4) | Double-click a cut to compare all 12 effects and change the easing. |
| [Aurora through the glass](Aurora-Through-the-Glass.ember) | [30 s](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Aurora-Through-the-Glass.mp4) | Compare the northern lights through five different windows. |
| [Mantels and embers](Mantels-and-Embers.ember) | [36 s](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Mantels-and-Embers.mp4) | Compare hickory, cherry and cedar in three surrounds. Jump to 00:30 for the ember bed. |
| [Three wood fires](Three-Wood-Fires.ember) | [54 s](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Three-Wood-Fires.mp4) | Listen for the log breaks in blue oak, green birch and violet pine. |
| [Oak at full blaze](Oak-at-Full-Blaze.ember) | [19 s](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Oak-at-Full-Blaze.mp4) | Start the schedule with the fire already burning. |
| [Birch from first smoke](Birch-from-First-Smoke.ember) | [15 s](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Birch-from-First-Smoke.mp4) | Follow the ignition from the first curl of smoke. |
| [Fire progression](Fire-Progression.ember) | [24 s](https://github.com/hipstereclipse/EmberCut/releases/download/media-v1/Fire-Progression.mp4) | Try the [first cut walkthrough](../README.md#make-your-first-cut) with this birch fire. |

[![Three fireplace surrounds alongside close-ups of the logs and ember bed](../docs/mantels-and-embers.jpg)](../docs/mantels-and-embers.jpg)

## Winter rooms and overnight fire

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
