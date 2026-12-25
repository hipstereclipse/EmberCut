<h1 align="center"><img src="emblem.svg" alt="" width="36" height="36"> Embercut</h1>

<p align="center"><strong>A Windows and Linux video editor for building animated scenes and long-form ambience.</strong><br>
Arrange a room, time a meteor shower, mix a soundtrack and render an MP4 on your own machine.</p>

<p align="center">
  <a href="https://github.com/hipstereclipse/EmberCut/releases/tag/rooms-v2">Get rooms-v2</a> ·
  <a href="#install-on-windows">Windows</a> ·
  <a href="#install-on-linux">Linux</a> ·
  <a href="https://github.com/hipstereclipse/EmberCut/releases/download/scenes-and-firelight/Embercut-by-Firelight.mp4">48-second tour (MP4)</a> ·
  <a href="WinterHearth/README.md">Demos &amp; projects</a> ·
  <a href="ROOMS.md">3D room builder</a> ·
  <a href="docs/guide.md">Editing guide</a> ·
  <a href="docs/guide.md#keyboard-shortcuts">Shortcuts</a> ·
  <a href="docs/setup.md">Troubleshooting</a>
</p>

[![Snowbound with a book in the Embercut editor, with separate clock, cat, fireplace and sound tracks](docs/snowbound.png)](docs/snowbound.png)

To try the scene above, open **Layered** on the start screen, search for **Snowbound with a book** and click the picture. Select the mantel clock, the sleeping cat or the fire to change its timing. Open **Suggested scores** to hear music for the scene. You can also [start from your own footage](docs/guide.md#start-a-scene) or [open an example project](WinterHearth/README.md).

Embercut uses Python, Qt 6, C++ and FFmpeg. Editing, playback and export work offline after setup. You can use the editor without an account or API key.

## New on `main`

- **One-step updates.** Choose **Project → Check for updates…** to install the latest version and restart. Only changed files are downloaded. [Update an older copy](#update-embercut).
- **Layered weather.** Stack up to four kinds in a scene, such as rain outside with fog drifting through the room. Seven new kinds include hail, fireflies and falling leaves. [Layer the weather](docs/guide.md#choose-a-photographic-scene).
- **Six new window views** show mosques and Arab landscapes, from Moonlit Cairo to an Omani oasis at dawn. Use them in photographic rooms, the classic rooms and 3D rooms.
- **Living lights** make painted candles, sconces, lanterns and string lights in a still picture flicker, sway or twinkle. Edit, group or add lights one by one. [Bring painted lights to life](docs/guide.md#bring-painted-candles-and-lights-to-life).
- **Motion paths** let you draw the route of a prop, image, title or sky object, with a size and depth at each point. Animals follow their own walking paths, and foreground masks let them pass behind trees and ridges. See the [Studio guide](STUDIO.md).
- **Mantels, rugs and floors.** Fireplace rooms offer pre-rendered mantel styles. Rooms can take rugs and new floors, and 3D rooms can swap furniture, sofas and hearths.
- **Studio tools.** Press **Ctrl+P** to search every command. Exports run in the background while you keep editing. Subtitles, revisions, workspaces, proxies for smooth playback and custom aurora colors are new too.
- **3D hearths and wood stoves** have editable firewood, flame color and burn schedules. Frame the full firebox and enable **Animate visible fire with sound**. Use a steady fire or time the burn from smolder to cooling coals. [Set up a fire and time a 3D shot](ROOMS.md#set-the-fire-and-time-a-3d-shot).
- **3D animals and plants** can change actions on cue. Schedule a start and duration in the room builder or choose **Trigger at playhead** on a timeline shot. **All cameras** carries fire and cue timing across cuts. [Schedule and review cues](ROOMS.md#set-the-fire-and-time-a-3d-shot).

The Windows installer and source ZIP linked below are for the `rooms-v2` release. To try these changes on Windows, download the [`main` source ZIP](https://github.com/hipstereclipse/EmberCut/archive/refs/heads/main.zip), choose **Extract All** and run **Install-Embercut.exe** beside `embercut.py`. Setup reuses media you already installed. On Linux, follow the Git clone instructions below. Already installed? [Update your copy](#update-embercut) instead.

## What’s new in rooms-v2

- **Scene starters** now include [56 layered arrangements](#direct-the-scene) among 128 scenes. Choose an arrangement to edit the view, props and sound separately.
- **3D rooms** include [85 starting layouts](#build-a-3d-room-on-either-platform), new staircases and balconies, moving skies, and 33 animated animal and plant models.
- **Animated objects** include 520 designs. [Schedule a cue](docs/guide.md#place-and-animate-catalog-objects) to change an action at an exact point on the timeline.
- **Editing tools** include [color grading and timeline navigation](#color-and-timeline-tools), [suggested scores and music credits](#mix-the-soundtrack) and a [Python plugin API](PLUGINS.md).

## Install on Windows

Use **Windows 10 or 11 x64** on an Intel or AMD PC. Allow **10 GB free** for the standard installation or **14 GB** with extra music. Setup installs Python, Qt, FFmpeg and the native renderers for your account. You can install without Git, a compiler or administrator access.

1. [Download **Embercut-Setup-x64.exe** (359 MB)](https://github.com/hipstereclipse/EmberCut/releases/download/rooms-v2/Embercut-Setup-x64.exe). The installer is unsigned, so Windows may show an unknown-publisher warning. You can [verify the download](docs/windows.md#first-installation) against the [release checksums](https://github.com/hipstereclipse/EmberCut/releases/download/rooms-v2/SHA256SUMS.txt).
2. Close any running copy of Embercut and double-click the installer. Leave the standard library selected or add **Additional music and atmospheres**. Choose whether to create a desktop shortcut.
3. Select **Install** and stay connected while setup downloads and verifies about **6.2 GB** of runtime files and media. The extra music adds about **3.6 GB**.
4. Select **Finish** to launch Embercut, or open it later from **Start → Embercut**. Choose **Build 3D room** to try a starter room, or open **Start → Embercut → Example projects** for sample timelines.

**Already downloaded the [source ZIP](https://github.com/hipstereclipse/EmberCut/archive/refs/tags/rooms-v2.zip)?** Choose **Extract All**, then run **Install-Embercut.exe** beside `embercut.py` and follow steps 2–4. This smaller installer reads the app and artwork from the extracted folder. Keep the files together until setup finishes. You only need one installer.

The standard library includes 126 sounds and three suggested scores. With extra music you get 182 sounds and 21 scores. To resume an interrupted installation, run setup again. It checks existing media and reuses complete packs. For new versions, see [Update Embercut](#update-embercut). See [offline setup, troubleshooting and removal](docs/windows.md).

## Install on Linux

You'll need **Python 3.11+** with pip and venv, **Git**, **g++** with C++17 and OpenMP, and **FFmpeg** with ffprobe, libx264, AAC, drawtext, frei0r and the `-/filter_complex` option. Install the development headers for **libavfilter** and **libavutil** too. [Check your tools and disk space](docs/setup.md#system-requirements) before downloading the media.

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
| `python fetch_media.py` | 5.77 GB | All examples, rooms, props, mantel renders, rugs, floors and preview files, plus 126 sounds (six songs) and three suggested scores |
| `python fetch_media.py --all` | 9.34 GB total | Everything above plus Journeys, Concert, themed sets and Atmospheres, for 182 sounds (62 music selections) and 21 suggested scores |

The installer checks SHA-256 hashes and skips complete packs. You can add the remaining music later and restart the editor. For a machine without internet access, use the [release ZIPs](https://github.com/hipstereclipse/EmberCut/releases/tag/media-v1) and [offline setup instructions](docs/setup.md#offline-media-installation).

## Update Embercut

In the editor, choose **Project → Check for updates…**, review what's new and select **Update**. Embercut asks you to save, installs the changes and offers to restart. It contacts GitHub only when you choose this command. Your projects, settings and edited examples stay as they are.

You can also update from outside the editor.

- **Windows:** close Embercut and open **Start → Embercut → Update Embercut**.
- **Linux:** run `./update.py` in the checkout.

The updater also downloads any new standard media, and new extra music if you already have some. On Linux it rebuilds the window renderer when needed. It stops without changing your files if the update would overwrite code you edited in a clone.

**If your copy doesn't have the update command yet,** use these steps once. On Windows, close Embercut and run this in PowerShell:

```powershell
cd "$env:LOCALAPPDATA\Programs\Embercut"
Invoke-WebRequest https://raw.githubusercontent.com/hipstereclipse/EmberCut/main/update.py -OutFile update.py
.\runtime\python.exe -X utf8 update.py
```

On Linux, run this in your clone:

```bash
git switch main
git pull --ff-only
source .venv/bin/activate
python update.py
```

## Build a 3D room on either platform

Choose **Build 3D room** on the start screen, pick a layout such as [Grand foyer](ROOMS.md#add-a-staircase-and-balcony) and select **Create room**. The 85 layouts include four empty floor plans. Use **Draft · placement** to try a shot without any additional software. Windows setup includes the placement renderer. Linux compiles it on first use.

Try **Magnolia Estate** to [edit a staircase or balcony](ROOMS.md#add-a-staircase-and-balcony). In **Furnish → Animals & plants**, add a [3D animal or seasonal tree](ROOMS.md#place-3d-animals-and-plants). Open **Room → Outside** to [animate the sky and weather](ROOMS.md#animate-the-view-outside).

After adding a room shot to the timeline, use its Inspector controls or right-click the shot to edit the fire or motion cues. Double-click an amber cue bar to adjust the action, or use **Jump to fire stage** to check a long burn. [Edit a rendered shot](ROOMS.md#set-the-fire-and-time-a-3d-shot).

For **Cycles** previews and final shots, install Blender 4.2 or later. See the [rendering instructions](ROOMS.md#set-up-rendering) if Embercut cannot find it. The [3D model library](room_catalog.md) searches locally and downloads photos and selected models on demand.

## Color and timeline tools

Use **Ctrl+Shift+C** to [grade the timeline](docs/guide.md#grade-the-timeline), compare a look against the original or export an RGB LUT. Press **Ctrl+J** to [find a clip, marker or frame](docs/guide.md#navigate-a-long-edit).

### Add an editor command

Open **Tools → Plugins → Manage plugins**. Choose **Add example**, select **Scene markers** and review it with **View code**. Enable it to run **Mark picture cuts** on the current timeline. Only enable plugins you trust. They run with your account’s permissions. The [plugin guide](PLUGINS.md) covers custom commands, project events and recovery.

## Make your first cut

[Watch the 24-second birch fire](https://github.com/hipstereclipse/EmberCut/releases/download/media-v1/Fire-Progression.mp4) and try its [editable timeline](WinterHearth/Fire-Progression.ember) before committing to an overnight render.

1. Press **Ctrl+O** and open `WinterHearth/Fire-Progression.ember` from your checkout or the Windows example folder. Press **Space** to watch the logs burn down, then **Ctrl+Shift+S** to save your own copy.
2. Press **Ctrl+L**. Select **Yule hearth** and open **Edit burn schedule…**. Choose **Oak** and set **Smolder** and **Flame rise** separately. Try the [three colored fires](WinterHearth/Three-Wood-Fires.ember) for a 54-second example with synchronized log breaks. Choose **Apply schedule**, then **Apply layers**.
3. Scrub to the brightest point. Press **Ctrl+Shift+T** and choose a frame for the cover. Add a title or choose **None** to save a clean still.
4. Press **Ctrl+E**, select **Timeline only** and choose a destination. The exported MP4 should run for 24 seconds with a single ignition and a stereo fire recording.

[![Thumbnail studio showing five candidate frames, the Nightfall cover and placement controls](docs/thumbnail.png)](docs/thumbnail.png)

## Direct the scene

Choose **New → Layered** for 56 scenes with editable props and sound. Try **Snowbound with a book** and use the sliders icon to change the weather before adding it to the timeline. Drag an [animated object](docs/guide.md#place-and-animate-catalog-objects) onto the picture or [place wildlife outside the window](docs/guide.md#place-wildlife-plants-and-trees).

[![The Layered collection on the start screen, with room and wildlife scenes](docs/layered.png)](docs/layered.png)

Browse [all 128 starters](docs/guide.md#browse-the-scene-collection) on the start screen. Click a thumbnail to start. Click an object in the viewer to select it, or click a window, mantel or fire to preview changes before applying them. In any of the 46 fireplace rooms, you can mirror the room, change the fire and choose from 18 animated views through the glass. For a wider shot, open **All collections → Wide rooms**. Click the flames for the fire and sound controls, or the logs to choose wood. Revisit your own generated images in **My backgrounds**.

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

Open **Suggested scores** to find music for the current scene. The editor only suggests arrangements that use installed recordings. Choose **Use score** to load the tracks into the music queue. You can also append tracks to an existing queue. When the edit is ready, [copy the music credits](YOUTUBE.md#copy-a-music-track-list) with timestamps.

The timeline has **two video lanes**, a **T1 layer stack** and **five audio lanes**. Use the monitor volume to change what you hear while editing. Use clip or lane volume to change the exported mix.

[![A four-song queue with a two-second crossfade, song volume, EQ and lane selection](docs/playlist.png)](docs/playlist.png)

- **Build a bed.** Put **Quiet Hearth** on A1 and **Through the Shutters** on A2. Start the wind at about a third of the fire level. Check the balance in the [mixer](docs/mixer.png) before adding music.
- **Arrange songs.** Press **Ctrl+Shift+M**, choose **Individual songs**, search for `ballads` and queue two tracks. Drag to reorder them. The crossfade also connects the last track back to the first.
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
| [Windows installation](docs/windows.md) | Installer checksums, offline setup, updates and removal |
| [3D room builder](ROOMS.md) | Layouts, stairs, animals, weather, lighting, cameras and timeline shots |
| [Studio guide](STUDIO.md) | Foreground masks, animal and motion paths, keyframes, linked editing, recovery and queued exports |
| [Plugin API](PLUGINS.md) | Example plugin, registration, timeline edits and safe mode |
| [Music guide](library/README.md#find-and-arrange-music) | Installed collections, suggested scores, queues and credits |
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
| [room_ui.py](room_ui.py) · [room_render.py](room_render.py) · [room_view.cpp](room_view.cpp) | 3D builder, shot rendering and the interactive placement view |
| [scene_recipes.py](scene_recipes.py) · [atelier.py](atelier.py) · [nature.py](nature.py) | Layered starters, animated props, wildlife and plants |
| [sounds.py](sounds.py) · [score_sets.py](score_sets.py) · [live_mixer.py](live_mixer.py) | Sound catalog, scores, queues, live EQ and audio mixing |
| [windows/build.py](windows/build.py) · [Windows build guide](docs/windows.md#rebuild-the-windows-packages) | Native Windows binaries and installer packaging |
| [fetch_media.py](fetch_media.py) · [media.json](media.json) | Release downloads and per-file integrity checks |

With the full media collection installed and the virtual environment active, run the offline regression suite with `QT_QPA_PLATFORM=offscreen python -m unittest discover -v`. Service tests use simulated responses.

## Credits and licensing

Read the [audio terms](library/LICENSE.txt) and [collection credits](library/README.md) for the distinction between Embercut Originals and external recordings. The [filmed iron grate](library/props/credits.md) has its own credit. The artwork notes cover [rooms and props](library/props/PROMPTS.md), [landscapes](library/views/PROMPTS.md), [mantels and wood](hearth/PROMPTS.md), [animated scenes](scenes/PROMPTS.md) and [wildlife](wildlife/PROMPTS.txt).

The audio license covers the materials it identifies. No separate software license has been specified for the application.
