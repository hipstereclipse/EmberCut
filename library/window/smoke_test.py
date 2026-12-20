"""Exercise the standalone compositor and its still preview."""
import os
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
compose = str(root / ("compose.exe" if os.name == "nt" else "compose"))
ffmpeg = str(root.parents[1] / "windows/bin/ffmpeg.exe") if os.name == "nt" else "ffmpeg"
props = root.parent / "props"
views = root.parent / "views"


def pixels(path):
    return subprocess.check_output([
        ffmpeg, "-v", "error", "-i", str(path), "-vf", "scale=1920:1080:flags=lanczos",
        "-pix_fmt", "rgb24", "-frames:v", "1", "-f", "rawvideo", "pipe:1"
    ])


def pixel(data, x, y):
    i = (1920 * y + x) * 3
    return data[i:i+3]


def run(out, foreground, background, weather, intensity, ok=True, aurora=None):
    options = ['--aurora', *map(str, aurora)] if aurora else []
    code = subprocess.run([compose, foreground, background, weather, str(intensity), out,
                           *options, "--still"], capture_output=True, timeout=12)
    if ok:
        assert code.returncode == 0, code.stderr
        return pixels(out)
    assert code.returncode != 0


with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    out = temp / "Vallée & 雪"
    out.mkdir()
    out /= "view 'with punctuation'.png"
    for name, guards in [
        ("room", [(1305, 371), (1168, 90), (1455, 680), (1405, 793)]),
        ("cabin", [(1640, 675), (1800, 566), (1752, 803), (1503, 785)]),
    ]:
        plate = props / (name + ".png")
        source = pixels(plate)
        assert run(out, plate, "-", "none", 0) == source
        assert run(out, plate, "-", "snow", 0) == source
        assert run(out, plate, "-", "none", 0, aurora=(1, 0)) == source
        glow = run(out, plate, "-", "none", 0, aurora=(1, 72))
        assert glow != source
        for pos in guards:
            assert pixel(glow, *pos) == pixel(source, *pos)
        states = set()
        for weather in ("snow", "rain", "blizzard", "fog", "storm"):
            frame = run(out, plate, "-", weather, 61)
            assert frame != source
            states.add(hash(frame))
            for pos in guards:
                assert pixel(frame, *pos) == pixel(source, *pos)
        assert len(states) == 5
        for bg in (views / "rose.mp4", views / "aurora.png"):
            frame = run(out, plate, bg, "none", 33)
            assert pixel(frame, 1173, 355) != pixel(source, 1173, 355)
            for pos in guards:
                assert pixel(frame, *pos) == pixel(source, *pos)
            assert run(out, plate, bg, "rain", 0) == frame
            assert run(out, plate, bg, "rain", 0, aurora=(3, 78)) != frame
    run(out, plate, "-", "none", 0, False, aurora=(4, 18))
    run(out, plate, "-", "none", 0, False, aurora=(1, 101))
    run(out, plate, "-", "snow", "11x", False)
    run(out, plate, "-", "fog", 110, False)
    run(out, plate, "-", "unknown", 1, False)
    before = out.read_bytes()
    run(out, plate, out, "none", 0, False)
    assert out.read_bytes() == before
    assert list(out.parent.iterdir()) == [out]
print("Window composer checks passed")
