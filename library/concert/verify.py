"""Verify the installed lossless concert collection without any network access."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess as sp


ROOT = Path(__file__).resolve().parent


def check(t):
    f = ROOT.parent / t["file"]
    if f.resolve().parent != ROOT or f.suffix != ".flac":
        raise ValueError(t["file"])
    with f.open("rb") as src:
        checksum = hashlib.file_digest(src, "sha256").hexdigest()
    if checksum != t["sha256"]:
        raise ValueError(f"Checksum mismatch in {f.name}")
    stream = json.loads(sp.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_streams",
        "-of", "json", str(f),
    ]))["streams"][0]
    if (stream["codec_name"], stream["channels"], stream["sample_rate"],
            stream["bits_per_raw_sample"]) != ("flac", 2, "48000", "24"):
        raise ValueError(f"Unexpected audio format in {f.name}")
    if stream["duration_ts"] != round(t["duration"] * 48000):
        raise ValueError(f"Incorrect duration for {f.name}")
    sp.run([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "1",
        "-i", str(f), "-map", "0:a:0", "-f", "null", "-",
    ], check=True)
    return stream["duration_ts"]


def main():
    tracks = json.loads((ROOT / "index.json").read_text())
    if len({t["sha256"] for t in tracks}) != len(tracks):
        raise ValueError("Duplicate files in the catalog")
    if {p.name for p in ROOT.glob("*.flac")} != {Path(t["file"]).name for t in tracks}:
        raise ValueError("The catalog and the local FLAC files differ")
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        samples = sum(pool.map(check, tracks))
    print(f"Verified {len(tracks)} stereo performances, {samples/48000:.3f} seconds")


if __name__ == "__main__":
    main()
