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


def run(out, foreground, background, weather, intensity, ok=True, aurora=None, framing=None, palette=None):
    options = ['--aurora', *map(str, aurora)] if aurora else []
    if palette:
        options.extend(['--palette', palette])
    if framing:
        options.extend(['--framing', *map(str, framing)])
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
    gradient = temp / 'gradient.png'
    rgb = b''.join(bytes((x, y, 100)) for y in range(256) for x in range(256))
    subprocess.run([ffmpeg, '-v', 'error', '-f', 'rawvideo', '-s', '256x256',
                    '-pix_fmt', 'rgb24', '-i', 'pipe:0', '-frames:v', '1', str(gradient)],
                   check=True, input=rgb)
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
        # A built palette: red then yellow in front, blue behind, no crown.
        built = ",".join(map(str, [2, 1, 0, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0,
                                   1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1]))
        colored = run(out, plate, "-", "none", 0, aurora=(8, 72), palette=built)
        assert colored not in (glow, source)
        for pos in guards:
            assert pixel(colored, *pos) == pixel(source, *pos)
        assert run(out, plate, "-", "none", 0, aurora=(8, 0), palette=built) == source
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
            assert run(out, plate, bg, "none", 0, framing=(1, 0, 0)) == frame
            assert run(out, plate, bg, "none", 0, framing=(1, 1, 0)) != frame
            assert run(out, plate, bg, "none", 0, framing=(2, 0, 0)) != frame
        # Red increases to the right, green toward the bottom. Moving the
        # image down and right exposes the top-left portion of the source.
        a = run(out, plate, gradient, "none", 0, framing=(2, 1, 1))
        b = run(out, plate, gradient, "none", 0, framing=(2, -1, -1))
        for channel in (0, 1):
            assert pixel(a, 1550, 370)[channel] + 95 < pixel(b, 1550, 370)[channel]
        for pos in guards:
            assert pixel(a, *pos) == pixel(b, *pos) == pixel(source, *pos)
    run(out, plate, gradient, "none", 0, False, framing=(0, 1, 1))
    run(out, plate, gradient, "none", 0, False, framing=(2, -2, 0))
    run(out, plate, gradient, "none", 0, False, framing=(2, 0, "nan"))
    run(out, plate, "-", "none", 0, False, aurora=(4, 18))
    run(out, plate, "-", "none", 0, False, aurora=(8, 72), palette="1,2,3")
    run(out, plate, "-", "none", 0, False, aurora=(8, 72), palette=",".join(["5"]*30))
    run(out, plate, "-", "none", 0, False, aurora=(8, 72), palette="-" + ",".join(["1"]*30))
    run(out, plate, "-", "none", 0, False, aurora=(1, 101))
    run(out, plate, "-", "snow", "11x", False)
    run(out, plate, "-", "fog", 110, False)
    run(out, plate, "-", "unknown", 1, False)
    before = out.read_bytes()
    run(out, plate, out, "none", 0, False)
    assert out.read_bytes() == before
    assert list(out.parent.iterdir()) == [out]
print("Window composer checks passed")
