<h1 align="center"><img src="emblem.svg" alt="" width="36" height="36"> Embercut</h1>

<p align="center"><strong>A Windows and Linux video editor for building animated scenes and long-form ambience.</strong><br>
Arrange a room, time a meteor shower, mix a soundtrack and render an MP4 on your own machine.</p>

<p align="center">
  <a href="#install-on-windows">Windows</a> ·
  <a href="#install-on-linux">Linux</a> ·
  <a href="https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Embercut-by-Firelight.mp4">48-second tour (MP4)</a> ·
  <a href="WinterHearth/README.md">Demos &amp; projects</a> ·
  <a href="docs/guide.md">Editing guide</a> ·
  <a href="docs/guide.md#keyboard-shortcuts">Shortcuts</a> ·
  <a href="docs/setup.md">Troubleshooting</a>
</p>

[![Embercut’s winter chamber with a separate hearth, candle and sleeping cat above the video and audio tracks](docs/editor.png)](docs/editor.png)

Start with a photo, video or blank timeline, or choose **Winter chamber** for an editable room. The [first-scene guide](docs/guide.md#start-a-scene) walks through the controls. Move the candle, change the wood, or make a gust of wind blow the flame out on cue. Each prop has its own timing. Import your own video, pictures and sound, or start with a [bundled example](WinterHearth/README.md).

Embercut uses **Python, Qt 6, C++ and FFmpeg**. Once the media packs are installed, editing, playback, scene rendering and export work offline. You can use the editor without an account or API key.

## Install on Windows

Use **64-bit Windows 10 or 11** on an Intel or AMD PC. Choose either download.

- **Just the installer** — [Download Embercut-Setup-x64.exe](https://github.com/hipstereclipse/EmberCut/releases/download/windows-x64-v1/Embercut-Setup-x64.exe) and run it.
- **From this repository** — choose [Code → Download ZIP](https://github.com/hipstereclipse/EmberCut/archive/refs/heads/main.zip), select **Extract All**, open the extracted folder and double-click **Install-Embercut.exe** beside `embercut.py`. Keep the folder together until setup finishes.

Setup installs Python, Qt, FFmpeg, the native effects and the studio library for your account. It downloads about **4.6 GB** by default. Allow **8 GB free** or **12 GB** with the extra music selected. No Git, compiler or administrator access is needed.

Open **Embercut** from Start or the desktop. Find the sample timelines under **Start → Embercut → Example projects**. After setup you can remove the downloaded files and work offline.

The installers are unsigned, so Windows may show an unknown-publisher warning. See [checksums, offline setup, updates and removal](docs/windows.md).

## Install on Linux

You'll need **Python 3.11+** with pip and venv, **Git**, **g++** with C++17 and OpenMP, and **FFmpeg** with ffprobe, libx264, AAC, drawtext and frei0r. Install the development headers for **libavfilter** and **libavutil** too. [Check your tools and disk space](docs/setup.md#system-requirements) before downloading the media.

```bash
git clone https://github.com/hipstereclipse/EmberCut.git
cd EmberCut
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python fetch_media.py
bash library/window/build.sh
./Launch-Embercut.sh
```

The launcher finds `.venv` on subsequent runs. The first preview can take a little longer while the native effects compile. To add Embercut to the current user's applications menu, run `./install-desktop.sh` from the checkout.

| Media setup | Download | What's included |
| --- | ---: | --- |
| `python fetch_media.py` | 4.19 GB | All example projects, rooms, props, viewer copies and 126 sounds, including six songs |
| `python fetch_media.py --all` | 7.76 GB total | Everything above plus Journeys, Concert, themed sets and Atmospheres, for 182 sounds and 62 music selections |

The installer checks SHA-256 hashes and skips complete packs. You can add the remaining music later and restart the editor. For a machine without internet access, use the [release ZIPs](https://github.com/hipstereclipse/EmberCut/releases/tag/media-v1) and [offline setup instructions](docs/setup.md#offline-media-installation).

**Updating an existing clone?** Close Embercut, run `git pull --ff-only` in the checkout, then rebuild the window renderer with `bash library/window/build.sh`. Keep your installed media packs. Git includes the new scenes, wood textures and mantels.

## Make your first cut

[Watch the 24-second birch fire](https://github.com/hipstereclipse/EmberCut/releases/download/media-v1/Fire-Progression.mp4) and try its [editable timeline](WinterHearth/Fire-Progression.ember) before committing to an overnight render.

1. Press **Ctrl+O** and open `WinterHearth/Fire-Progression.ember` from your checkout or the Windows example folder. Press **Space** to watch the logs burn down, then **Ctrl+Shift+S** to save your own copy.
2. Press **Ctrl+L**. Select **Yule hearth** and open **Burn schedule**. Choose **Oak** and set **Smolder** and **Flame rise** separately. Try the [three colored fires](WinterHearth/Three-Wood-Fires.ember) for a 54-second example with synchronized log breaks. Choose **Apply schedule**, then **Apply layers**.
3. Scrub to the brightest point. Press **Ctrl+Shift+T** and choose a frame for the cover. Add a title or choose **None** to save a clean still.
4. Press **Ctrl+E**, select **Timeline only** and choose a destination. The exported MP4 should run for 24 seconds with a single ignition and a stereo fire recording.

[![Thumbnail studio showing five candidate frames, the Nightfall cover and placement controls](docs/thumbnail.png)](docs/thumbnail.png)

## Direct the scene

Browse [60 starters](docs/guide.md#browse-the-scene-collection) on the start screen or choose **Scenes** in the editor. Click a thumbnail to start. Click an object in the viewer to select it, or click a window, mantel or fire to preview changes before applying them. In any of the 34 fireplace rooms, you can mirror the room, change the fire and choose from 18 animated views through the glass. Try **Glacier chalet** with **Starlit Rockies** outside, then turn on the emerald aurora.

[![Glacier chalet with a stone fireplace and northern lights in the scene browser](docs/scenes.png)](docs/scenes.png)

Open [Mantels and embers](WinterHearth/Mantels-and-Embers.ember) to compare chestnut and brick, carved marble, and walnut with glazed tile. Use **Layers → Preview props → Mantels** to [pair a surround with any of six woods](docs/guide.md#choose-a-mantel-and-firewood). Tune **Ember glow** in **Firelight & wind**.

For a guided starting point, use the **Project menu** beside the logo.

| Example | What to try |
| --- | --- |
| **Open scene sampler** | Jump to 00:24 for the astronomer's tower. Select V1 to change the view or T1 to adjust the fire. |
| **Open firelight example** | Watch the candle go out at seven seconds. Move the **Snuff at** cue, drag a wind keyframe and compare the result with **Original**. |
| **Open night sky example** | Scrub to 7.5 seconds. Select the meteor on T1 and change **Flight & timing** to cue a single streak or a sequence of visits. |
| **Open 12-hour fire example** | Right-click the hearth on T1 and use **Jump to fire stage** to inspect the coals without playing through the night. |

[![Night sky timeline showing a meteor, a flying saucer and a lantern reflected in a mountain lake](docs/night-sky.png)](docs/night-sky.png)

| [Scene layers](docs/guide.md#build-and-animate-a-room) | [Window and weather](docs/guide.md#build-and-animate-a-room) |
| :--- | :--- |
| [![Drag and resize the hearth on the scene canvas](docs/layers.png)](docs/layers.png) | [![Adjust violet northern lights and snowfall over the Moonlit Alps](docs/weather.png)](docs/weather.png) |
| Stack props, images and titles. Give a cat an ear twitch or let a curtain react to a gust. | Change the view through the glass. Add an animated aurora, adjust its brightness and layer snow, rain or fog in front. |
| [Firelight and wind](docs/guide.md#light-a-scene-and-direct-the-wind) | [Flight and timing](docs/guide.md#time-a-flyby) |
| [![Candle flame controls and wind curve](docs/firelight.png)](docs/firelight.png) | [![A timed flyby with its path and reflection settings](docs/flight.png)](docs/flight.png) |
| Shape the flame, smoke trail and light on nearby objects. | Place a flight on the timeline and adjust its path, entrance and exit. |

## Edit the cuts

[Watch all 12 transitions in 26 seconds](https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Twelve-Transitions.mp4) or open [Twelve Transitions](WinterHearth/Twelve-Transitions.ember). Double-click a cut between adjacent videos on the same lane to [preview an effect](docs/guide.md#transition-between-video-clips). Try **Film burn**, change its duration in frames and listen to the audio crossfade on the timeline. The cut stays in place.

[![Film burn between Starlit Rockies and Bavarian citadel with duration, easing and audio controls](docs/transitions.png)](docs/transitions.png)

For a long ambience video, right-click a V1 or V2 clip to [extend the scene to hours](docs/guide.md#extend-a-scene-to-hours). The matching layers and sound beds follow the new timing.

## Mix the soundtrack

The timeline has **two video lanes**, a **T1 layer stack** and **five audio lanes**. Use the monitor volume to change what you hear while editing. Use clip or lane volume to change the exported mix.

[![A four-song queue with a two-second crossfade, song volume, EQ and lane selection](docs/playlist.png)](docs/playlist.png)

- **Build a bed.** Put **Quiet Hearth** on A1 and **Through the Shutters** on A2. Start the wind at about a third of the fire level. Check the balance in the [mixer](docs/mixer.png) before adding music.
- **Arrange songs.** Press **Ctrl+Shift+M**, search for `ballads` and queue two tracks. Drag to reorder them. The crossfade also connects the last track back to the first.
- **Shape the sound.** Apply the [seven-band EQ](docs/equalizer.png) to one placement or queue entry. Use **Bypass EQ** to compare it with the original.

The [sound catalog](library/README.md) lists artists, durations, recording sources, gain settings and rebuild instructions. The full collection runs for over 16 hours.

## Export a loop or a continuous burn

[![Blue oak fire with six timed stages and controls for color and log sounds](docs/fire-progression.png)](docs/fire-progression.png)

| Goal | Export setting | Result |
| --- | --- | --- |
| One fire that gradually turns to coals | **Timeline only** on a [scheduled fire](docs/guide.md#program-a-fireplace) | Each stage runs once. A 12-hour edit at 24 fps renders 1,036,800 frames. |
| A steady scene that repeats overnight | **Repeat to → 12 hours** on a short cycle | Embercut encodes the cycle and reuses it. Everything in the edit starts over at each boundary, including ignition. |
| A short preview for review | **Draft** quality on a short copy | A smaller test export for checking timing, transitions and sound. |

Video exports use **H.264 and 48 kHz stereo AAC** in MP4. Choose HD, Full HD, QHD, UHD, vertical or square at 24, 25, 30, 50 or 60 fps. Thumbnail studio exports JPEG or PNG at 1280×720 or 1920×1080.

> **Keep the source media with your projects.** Saved `.ember` files contain edit decisions and local media paths. Use **Replace source** to relink a moved clip. **Restore local draft** recovers the last shared draft. Save named copies to keep separate projects.

## Guides and development

| Guide | Contents |
| --- | --- |
| [Editing guide](docs/guide.md) | Layer animation, keyframes, burn schedules, audio queues, shortcuts and export |
| [Setup and troubleshooting](docs/setup.md) | Pack contents, offline installs, native builds, recovery and test commands |
| [Example projects](WinterHearth/README.md) | Eight MP4 previews with editable timelines, two winter rooms, a 12-hour fire and the original castle sequence |
| [Gemini](GEMINI.md) and [OpenAI](docs/guide.md#optional-ai-tools) | Optional prompt refinement, artwork and listing drafts |
| [YouTube](YOUTUBE.md) | Manual upload, desktop OAuth, channel reports and publication review |

The local prompt builder works offline. Connected tools send the selected request to the provider and may incur charges. **Export** writes a local file. **Publish** opens a separate review step and defaults to private.

### Source map

| Entry point | Responsibility |
| --- | --- |
| [embercut.py](embercut.py) · [timeline.py](timeline.py) · [util.py](util.py) | Qt studio, editing commands, project loading and autosave |
| [engine.py](engine.py) · [player.py](player.py) | FFmpeg filter graphs, transport, frame capture and MP4 output |
| [scenery.py](scenery.py) · [scene_timing.py](scene_timing.py) · [transitions.py](transitions.py) | Scene catalog, duration changes and transitions between clips |
| [layers.py](layers.py) · [firelight.py](firelight.py) · [flight.py](flight.py) | Layer placement, fire simulation and timed motion |
| [sounds.py](sounds.py) · [live_mixer.py](live_mixer.py) | Sound catalog, queues, live EQ and audio mixing |
| [fetch_media.py](fetch_media.py) · [media.json](media.json) | Release downloads and per-file integrity checks |

With the full media collection installed and the virtual environment active, run the offline regression suite with `QT_QPA_PLATFORM=offscreen python -m unittest discover -v`. Service tests use simulated responses.

## Credits and licensing

Read the [audio terms](library/LICENSE.txt) and [collection credits](library/README.md) for the distinction between Embercut Originals and external recordings. The [filmed iron grate](library/props/credits.md) has its own credit. The artwork notes cover [rooms and props](library/props/PROMPTS.md), [landscapes](library/views/PROMPTS.md), [mantels and wood](hearth/PROMPTS.md) and [animated scenes](scenes/PROMPTS.md).

The audio license covers the materials it identifies. No separate software license has been specified for the application.
