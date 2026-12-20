# Window compositor

Windows setup includes `compose.exe` and its matching FFmpeg build. See [Windows setup](../../docs/windows.md) to rebuild it. On Linux, build with `./build.sh`. The C++17 compiler needs OpenMP. FFmpeg with libx264 must be on PATH. The compositor does not download anything.

```
./compose ../props/room.png ../views/aurora.mp4 snow 54 /tmp/winter.mp4
./compose ../props/cabin.png - fog 76 /tmp/fog.png --still
./compose ../props/cabin.png ../../scenes/tarn.png snow 20 /tmp/lights.mp4 --aurora 1 72
```

The five positional arguments are the room plate, view, weather, intensity and output. The room plate must be the supplied room.png or cabin.png. Use a landscape still, a 16 second loop, or a single hyphen to retain the original glass. Options are none, rain, storm, snow, blizzard and fog. Intensity is an integer from 0 to 100. Zero and none leave the supplied view's own motion and weather unchanged.

Use `--aurora PALETTE BRIGHTNESS` after the output path and before `--still`. The palettes are 0 (off), 1 (emerald), 2 (violet) and 3 (ice blue). Brightness is a percentage from 0 to 100. The lights move independently of weather and respect the leadwork.

Movie output is silent H.264 at 1920 × 1080, 24 fps and 384 frames. Appending `--still` produces a PNG of the first frame. Supplied landscapes and still views loop seamlessly. Other videos repeat or trim to 16 seconds, so prepare their endpoints to match. Weather evolves independently of the landscape and is periodic. The leaded lancets and seated foreground are traced in the original aspect ratio. Glass edges pick up reflected light from the new view.

The process prints `frame=N` to stderr. SIGTERM cancels an active render. Output is replaced atomically on success. Run `python3 smoke_test.py` after building to check still output, source protection, edge coverage and weather selection.
