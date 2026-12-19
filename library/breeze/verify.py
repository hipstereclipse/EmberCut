"""Check the cutout movies and the transition between final and first frames."""
import json
import math
from pathlib import Path
import statistics
import subprocess

root = Path(__file__).resolve().parent


def verify(movie):
    stream = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", movie
    ]))["streams"][0]
    assert stream["codec_name"] == "qtrle" and stream["pix_fmt"] == "argb"
    assert stream["nb_frames"] == "144" and stream["avg_frame_rate"] == "24/1"
    assert float(stream["duration"]) == 6
    frame = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", movie, "-frames:v", "1",
        "-pix_fmt", "rgba", "-f", "rawvideo", "-"
    ])
    still = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", movie.with_suffix(".png"),
        "-pix_fmt", "rgba", "-f", "rawvideo", "-"
    ])
    assert frame == still
    width = stream["width"]
    height = stream["height"]
    changes = []
    with subprocess.Popen([
        "ffmpeg", "-v", "error", "-i", movie,
        "-vf", "alphaextract", "-pix_fmt", "gray", "-f", "rawvideo", "-"
    ], stdout=subprocess.PIPE) as reader:
        for i in range(144):
            frame = reader.stdout.read(width * height)
            assert len(frame) == width * height
            edge = frame[:width] + frame[-width:] + frame[::width] + frame[width-1::width]
            assert max(edge) <= 1
            samples = frame[::17]
            if i == 0:
                first = samples
            else:
                changes.append(math.dist(previous, samples))
            previous = samples
        assert reader.wait() == 0
    assert min(changes) > 0
    assert math.dist(first, previous) < 2 * statistics.median(changes)
    print(movie.name, "OK")


for asset in ("curtain", "cloth", "flowers", "evergreen"):
    calm = root / (asset + "-calm.mov")
    gust = root / (asset + "-gust.mov")
    assert calm.with_suffix(".png").read_bytes() == gust.with_suffix(".png").read_bytes()
    verify(calm)
    verify(gust)
