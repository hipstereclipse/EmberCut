"""Make transparent viewer copies. Run from any directory with Python 3 and FFmpeg."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
LIBRARY = HERE.parent
FOLDERS = ("animals", "smoke", "props", "breeze")


def inspect(path):
    text = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,pix_fmt,codec_name,avg_frame_rate,nb_frames,duration",
        "-of", "json", str(path),
    ])
    return json.loads(text)["streams"][0]


def size(source):
    # Precompute the actual 720p preset sizes where possible, avoiding two
    # colour conversions and two alpha operations per overlay, per frame.
    group = source.parent.name
    if source.suffix == ".mp4":
        return 1280, 720
    if group == "animals":
        return 238, 119
    if group == "smoke":
        return 586, 586
    if group == "breeze":
        return (198, 204) if source.stem.startswith("flowers") else (225, 303)
    if source.stem in ("beeswax", "candlestick"):
        return 133, 187
    if source.stem in ("pine", "oak"):
        return 586, 586
    return 384, 384


def generate(source, force):
    dest = HERE / source.relative_to(LIBRARY)
    dest.parent.mkdir(exist_ok=True)
    if not force and dest.exists() and dest.stat().st_mtime_ns >= source.stat().st_mtime_ns:
        return
    original = inspect(source)
    w, h = size(source)
    if abs(w / h - original['width'] / original['height']) > .005:
        raise ValueError("Unexpected shape: " + str(source))
    with tempfile.TemporaryDirectory(dir=dest.parent) as d:
        temp = Path(d) / dest.name
        if source.suffix == ".mp4":
            codec, pix_fmt = "h264", "yuv420p"
            options = ["-vf", "scale=1280:720:flags=bilinear,setsar=1", "-c:v", "libx264",
                       "-preset", "veryfast", "-crf", "14", "-bf", "0", "-threads", "4",
                       "-g", "24", "-pix_fmt", pix_fmt, "-movflags", "+faststart"]
        else:
            codec, pix_fmt = "qtrle", "argb"
            options = ["-vf", "format=gbrap,premultiply=inplace=1,"
                       f"scale={w}:{h}:flags=bicubic,format=gbrap,"
                       "unpremultiply=inplace=1,format=argb,setsar=1",
                       "-c:v", "qtrle", "-g", "24", "-threads", "1"]
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-filter_threads", "2",
            "-i", str(source), "-an", "-map", "0:v:0",
            "-fps_mode", "passthrough", *options, str(temp),
        ], check=True)
        result = inspect(temp)
        if any(original[key] != result[key] for key in ("avg_frame_rate", "nb_frames", "duration")):
            raise ValueError("Timing changed: " + str(source))
        if (result["codec_name"], result["pix_fmt"], result["width"], result["height"]) != (codec, pix_fmt, w, h):
            raise ValueError("Unexpected proxy format: " + str(source))
        temp.replace(dest)
    print(dest.relative_to(HERE), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Rebuild up-to-date files too")
    args = parser.parse_args()
    files = [p for category in FOLDERS for p in sorted((LIBRARY / category).glob("*.mov"))
             if p.is_file() and not p.stem.endswith("-burn") and not p.stem.startswith(("cloth-", "curtain-"))]
    files.sort(key=lambda p: p.stem not in ("wisp", "pine", "oak", "beeswax", "breathing", "ear-flick", "tail-flick", "nestle"))
    files.extend(LIBRARY / "props" / name for name in ("room.mp4", "cabin.mp4"))
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda f: generate(f, args.force), files))
