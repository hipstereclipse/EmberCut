# Setup, recovery and troubleshooting

[Windows setup](windows.md) · [Linux quick start](../README.md#install-on-linux) · [Media downloads](https://github.com/hipstereclipse/EmberCut/releases/tag/media-v1) · [Editing guide](guide.md)

## System requirements

For Windows 10 or 11 x64, use the [Windows installer](windows.md). The following instructions cover Linux. Use a writable local checkout. Run the commands below from the repository root, in a Bash shell.

| Component | What to check |
| --- | --- |
| Python | Use Python 3.11 or newer with venv and pip. [requirements.txt](../requirements.txt) lists PySide6, NumPy and Requests. |
| Video | The `ffmpeg` and `ffprobe` commands must be on PATH. The renderer uses libx264, AAC, drawtext, frei0r and the `-/filter_complex` file option. |
| Native code | Use a C++17 compiler available as `c++`, with OpenMP support. The live mixer needs the FFmpeg development headers and libraries for libavfilter and libavutil. |
| Desktop | Qt 6 Widgets and Multimedia need a working desktop session and an audio output for listening. The offscreen platform is for tests. |
| Disk | Allow about 6 GB for standard media setup or 10 GB for all media. Budget separately for the checkout, Python environment, generated files and exports. |

The Linux build was exercised with Python 3.14, PySide6 6.11 and 6.12, GCC 16 and FFmpeg 9.0.1. Check the available features on your machine before installing.

```bash
python3 --version
c++ --version
ffprobe -version | head -1
ffmpeg -hide_banner -encoders | grep -E 'libx264| aac '
ffmpeg -hide_banner -filters | grep -E 'drawtext|frei0r '
printf '[0:v]null[v]' | ffmpeg -v error -f lavfi -i color=s=32x32 \
  -/filter_complex /dev/stdin -map '[v]' -frames:v 1 -f null -
```

The last command renders one test frame. An unsupported option means your FFmpeg build cannot load the editor's generated filter graphs.

## Media packs

[media.json](../media.json) pins the release tag, ZIP sizes, SHA-256 digests and the expected contents of each pack. [fetch_media.py](../fetch_media.py) uses the Python standard library. It verifies existing files, downloads incomplete packs one at a time and installs missing files only. Downloads use temporary space on the checkout's filesystem.

| Pack | Size | Contents |
| --- | ---: | --- |
| `rooms.zip` | 1.72 GB | Room plates, fireplace surrounds, fuel stages, candles, other props and ten fire recordings |
| `motion.zip` | 1.22 GB | Animated animals, fabric, plants, smoke, window views, playback proxies, castle media, wind and effects |
| `acoustic.zip` | 1.25 GB | Environmental loops, six Fireside Ballads, and the original music and fire archives |
| `interiors.zip` | 1.58 GB | 552 mantel renders for the fireplace rooms, rugs and floors |
| `journeys.zip` | 0.68 GB | 20 standalone pieces |
| `concert.zip` | 1.10 GB | 14 classical performances |
| `sets.zip` | 0.95 GB | Six themed music sets |
| `atmospheres.zip` | 0.84 GB | 16 ambient tracks |

The first four packs are the default. The last four add 56 music selections. The `.zip` and `.tar.gz` files labeled **Source code** by GitHub contain the checkout alone.

### Offline media installation

On an internet-connected machine, download the first three ZIPs or all seven from the [media release](https://github.com/hipstereclipse/EmberCut/releases/tag/media-v1). Copy the unopened packs to one directory on the editing machine. You'll also need a copy of the repository, its Python dependencies and the system tools listed above.

```bash
python3 fetch_media.py --from-dir /path/to/packs
python3 fetch_media.py --check
```

Add `--all` to both commands for the complete collection. The second command reads local files only. To verify the ZIPs separately, put the release's `SHA256SUMS` beside the seven ZIPs and run `sha256sum -c SHA256SUMS` in that directory.

If a download is interrupted, run the same command again. A partial ZIP will be downloaded from the beginning. Move a modified file aside if you want the installer to restore its release version. Restart Embercut after adding sounds.

## Native components

Run these commands after following the [Python setup](../README.md#install-on-linux). The first command builds the window compositor in the checkout. The others warm the native caches and exercise the window renderer.

```bash
source .venv/bin/activate
bash library/window/build.sh
python firelight.py
python -c 'import scenery_native, live_mixer, transition_fx; scenery_native.module(); live_mixer.module(); transition_fx.module()'
python library/window/smoke_test.py
```

The application builds firelight, scenery, transitions, the 3D placement renderer and the live mixer as needed. Compiled modules are cached under `$XDG_CACHE_HOME/Embercut`, normally `~/.cache/Embercut`. A source change creates a new cache entry. `update.py` rebuilds the window compositor when its source changes. After a manual `git pull`, run `bash library/window/build.sh`. The [viewer copies](../library/proxies/README.md) speed up some previews. Exports and full-size thumbnails use the original media.

The [3D room builder](../ROOMS.md#set-up-rendering) works in Draft mode with the tools above. For Cycles, install Blender 4.2 or later and make `blender` available on PATH or set `EMBERCUT_BLENDER` to its executable.

## Project files and recovery

| Location | What to keep |
| --- | --- |
| Your `.ember` file | Timeline, edit settings, markers, references to media and project metadata |
| Imported source paths | Original audio, images and footage |
| `~/.local/share/Embercut/` | Generated scenes, mixed music queues, created artwork and `last-draft.ember` |
| `library/`, `scenes/`, `hearth/`, `sky/` and `WinterHearth/` | Installed and bundled assets used by the examples |

The data location follows `XDG_DATA_HOME`. Use **Project menu → Restore local draft** after a crash. The draft is shared across projects, so keep separate saves. A regular project uses absolute source paths. If you move it to another computer, bring the original media and generated files too, then select each missing clip and use **Replace source**.

The examples under `WinterHearth/` use paths relative to that folder. Open them in place and use **Ctrl+Shift+S** to start a new project. The [menu installer](../install-desktop.sh) writes a per-user desktop entry with the current checkout path. Rerun it if you move the checkout.

## Common problems

| Symptom | Next step |
| --- | --- |
| No room on first launch, or files missing in an example | Run `python3 fetch_media.py --check`. Run it without `--check` to install absent files. |
| Only six songs in Sounds | Run `python3 fetch_media.py --all` to add the other music packs, then restart the application. |
| Missing Qt modules | Activate `.venv`, run `python -m pip install -r requirements.txt` and launch with `./Launch-Embercut.sh`. |
| Native filter fails to build | Run the native component commands above. Check that `c++` is on PATH and that the FFmpeg headers match the installed libraries. |
| Window renderer unavailable | Run `bash library/window/build.sh` in the checkout. Check for OpenMP support if the build fails. |
| Playback stutters | Allow the first native build to finish. Check the media packs for missing viewer copies and compare a short Draft export. |
| Fire restarts in the middle of the film | Use **Timeline only** with the burn and picture extended to the intended length. **Repeat to** restarts every clip in the edit. |
| Export runs out of space | A long render can require tens of gigabytes. Allow space for the temporary encode and final MP4 on the destination drive. |
| No sound in the export | Check the clip and lane mute controls. The volume under the viewer affects playback only. |

## Developer checks

The full suite uses the complete media collection, a compiler, FFmpeg and synthetic service responses. No live credentials are needed.

```bash
source .venv/bin/activate
python fetch_media.py --all --check
QT_QPA_PLATFORM=offscreen python -m unittest discover -v
```

To check the media installer by itself without installing Qt, downloading packs or opening a window, run `python3 -m unittest -v test_fetch_media`. For an export check, render the [birch example](../WinterHearth/Fire-Progression.ember) with **Timeline only** and inspect your output.

```bash
ffprobe -v error -show_entries stream=codec_name,width,height,sample_rate,channels \
  -show_entries format=duration -of json /path/to/export.mp4
```

With the original project settings, expect H.264 at 1920×1080, AAC at 48 kHz with two channels and a duration of 24 seconds.
