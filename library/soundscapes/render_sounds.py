"""Render five circular environments and seven one-shots for Embercut.

From library/, run python3 soundscapes/render_sounds.py, then python3 catalogue.py.
The original synthesis toolkit in source/ supplies the stereo scene, foley,
mastering and verification routines. No samples or external audio are used.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "source"))
from ambience import Field, RATE, SECS, TAU
from effects import Effect, axis, edges, pulse
from render import master, master_effect
from verify import check


def owl_phrase(add, rng, start, base, gain, pan):
    """The lead-in pair of hoots gives way to a slower, descending answer."""
    for offset, duration, pitch, level in [(0, .25, .93, .56), (.35, .52, 1, 1),
                                           (1.36, .39, .87, .78), (2, .62, .78, .65)]:
        t = axis(duration)
        freq = base * pitch * (1 + .039*np.sin(np.pi*t/duration) - .057*t/duration)
        freq *= 1 + .006*np.sin(TAU*8.2*t)
        phase = TAU * np.cumsum(freq) / RATE
        voice = np.sin(phase) + .107*np.sin(2*phase) + .023*np.sin(3*phase)
        breath = np.convolve(rng.normal(size=len(t)), np.hanning(61)/90, mode="same")
        call = (voice + breath) * edges(t, .087, duration*.55)
        add(start + offset, call, pan, level*gain)
        add(start + offset + .173, call, -pan*.65, .14*level*gain)


def night_watch(scene):
    scene.field(-1.25, 78, 1490, .41 + .08*scene.drift(.22), .42)
    scene.field(-.42, 510, 6900, .1 + .015*scene.drift(.68))
    for time, pitch, pan, level in [(2.4, 354, -.44, 1.1), (11, 408, .66, .67),
                                    (26, 363, -.41, 1), (44, 400, .63, .62),
                                    (51, 351, -.48, .87)]:
        owl_phrase(scene.add, scene.rng, time, pitch, level, pan)
    for time in scene.times(.48):
        scene.burst(time, scene.u(.4, 2.7), .077, scene.u(-.8, .8), 2800, 640)


def ginger_cat(scene):
    scene.field(-1.28, 58, 910, .092, .62)
    # During inhalation, individual throaty pulses come closer together.
    # Wrap each pulse across the seam independently of the breathing cycle.
    t = axis(.071)
    for cycle in range(24):
        start = cycle * SECS/24
        for inhale in (0, 1):
            count = int(scene.rng.integers(35, 39) if inhale else scene.rng.integers(29, 33))
            dt = SECS / (48*count)
            strength = scene.u(.87, 1.05) if inhale else scene.u(1.07, 1.25)
            scene.burst(start, 1.27, .093, -.05, 1600, 390)
            for j in range(count):
                arc = np.sin(np.pi*j/count)
                level = (.23 + .77*arc) * strength * scene.u(.86, 1.14)
                f = (93 + 17*arc + 14*inhale) * scene.u(.94, 1.06)
                phase = TAU*t*f
                wave = np.sin(phase) + .31*np.sin(2.41*phase) + .18*np.sin(3.8*phase)
                scene.add(start + j*dt + scene.u(-.001, .001),
                          wave*pulse(t, .002, .012), -.06, level)
            start += SECS/48


def soup_pot(scene):
    scene.field(-1.3, 93, 1480, .38 + .067*scene.drift(.42), .42)
    scene.field(-.5, 1270, 5500, .11 + .016*scene.drift(.79))
    scene.drops(42, 617, .0041, 1.29)
    scene.drops(7, 241, .018, 1.85)
    for time in scene.times(.47):
        # Brief rattles as steam escapes under the iron lid.
        for j in range(int(scene.u(2, 5))):
            scene.bell(time, 317, .051, scene.u(.44, .87), -.16,
                       [(1, 1), (2.24, .72), (3.87, .51), (7.02, .32)], .0009)
            scene.burst(time, .026, .28, -.12, 2780)
            time += scene.u(.047, .115)


def below_decks(scene):
    scene.field(-1.65, 37, 515, .68 + .14*scene.drift(.18), .4)
    for j in range(11):
        start = (j+.2)*SECS/11 + scene.u(-.38, .38)
        pan = scene.u(-.78, .78)
        scene.burst(start, 5, .54, pan, 403, 125)
        scene.burst(start + 1.45, 3.44, .218, pan, 2230, 680)
        # Stick-slip motion of the hull under the load of the wave.
        freq = scene.u(104, 182)
        time = start + scene.u(.85, 2.8)
        for k in range(int(scene.u(18, 26))):
            tension = np.sin(np.pi*k/26)
            scene.bell(time, freq*(1 + .24*tension), .043, tension*scene.u(.46, 1.46),
                       -pan, [(1, 1), (1.58, .64), (2.36, .46), (4.18, .17)], .0019)
            time += scene.u(.022, .068)*(1.56 - tension)


def mill_race(scene):
    scene.field(-1.25, 72, 1830, .49 + .054*scene.drift(.28), .57)
    scene.field(-.53, 530, 7200, .22 + .028*scene.drift(.61))
    scene.drops(31, 1160, .004, .84)
    # Eight paddles per revolution. One loose board knocks twice.
    for time in np.arange(0, SECS, 1):
        pan = scene.u(-.51, -.33)
        scene.bell(time, 118, .097, scene.u(.93, 1.44), pan, [(1, 1), (1.83, .47), (3.22, .33)])
        if time % 8 == 3:
            scene.bell(time + .17, 161, .089, 1.04, pan, [(1, 1), (2.12, .44), (4.6, .27)])
        scene.burst(time - .085, .55, .58, pan, 1370, 115)
        scene.burst(time + .08, .79, .36, pan + .68, 4820, 615)


def visitor(s):
    for time, level in [(.03, 1), (.277, .86), (.58, 1.17)]:
        s.ring(time, 118, .084, level, -.12, [(1, 1), (1.59, .72), (3.46, .31), (6.19, .12)])
        s.burst(time, .026, 224, 1840, .45*level, -.12)
        s.burst(time + .063, .023, 49, 278, .24, -.1)
    s.space(1.34, .32)


def pour(s):
    # As the mug fills, air volume falls and the resonance rises.
    for time in s.rand(.08, 2.51, 438):
        fraction = time/2.5
        f = 387*s.rand(.71, 1.64)/np.sqrt(1-.82*fraction)
        t = axis(.074)
        wave = np.sin(TAU*f*t*(1 + 6*t))*pulse(t, .0009, .014)
        s.mix(time, wave, s.rand(-.19, .12), s.rand(.11, .52))
    t = axis(2.72)
    s.mix(.01, s.band(t, 450, 4490)*edges(t, .36, .53), -.05, .123)
    for time in (2.67, 2.92, 3.32):
        s.pitch(time, .074, 830, 1640, .27, -.04, .67, .001, .07)
    s.space(.58, .14)


def porcelain(s):
    for time, f, level in [(.03, 1220, 1), (.087, 1210, .54), (.19, 1207, .21),
                           (.72, 1824, .31), (.88, 1824, .45)]:
        s.ring(time, f, .156, level, .13, [(1, 1), (1.007, .41), (2.27, .48), (4.31, .29)], .00056)
        s.burst(time, .009, 579, 5240, .38*level, .13)
    s.burst(.018, .046, 133, 668, .27)
    s.space(.64, .15)


def sparks(s):
    s.burst(.017, .142, 48, 410, .82)
    s.ring(.03, 146, .13, .57, 0, [(1, 1), (1.51, .53), (2.37, .49)])
    s.burst(.11, .41, 274, 6290, .13, -.1, .073)
    for time in s.rng.exponential(.58, 223):
        if time < 2.8:
            s.burst(.033 + time, s.rand(.002, .011), 940, s.rand(2160, 9830),
                    s.rand(.078, .47)/(1+time), s.rand(-.83, .83), .00031)
    s.space(.68, .11)


def horse(s):
    for beat in range(13):
        time = .061 + beat*.397
        distance = (beat - 6)/3
        gain = 1/(1 + distance**2)
        pan = .73*np.tanh(distance)
        for dt, f, level in [(0, 263, .87), (.096, 218, 1)]:
            t = time + dt + s.rand(-.014, .014)
            s.ring(t, f*s.rand(.96, 1.05), .036, gain*level, pan,
                   [(1, 1), (1.67, .61), (3.21, .44)], .00093)
            s.burst(t, .023, 432, 3260, .43*gain, pan)
            s.burst(t + .005, .065, 43, 153, .38*gain, pan)
    s.space(.98, .23)


def hoots(s):
    owl_phrase(s.mix, s.rng, .043, 329, 1, .14)
    s.space(1.23, .28)


def thunder(s):
    for j in range(15):
        t = .02 + s.rand(0, .23)
        s.burst(t, .078, 78, s.rand(310, 1890), .32, s.rand(-.56, .56))
    for t in s.rand(.23, 3.8, 48):
        s.burst(t, .33, 32, s.rand(70, 217), .98*np.exp(-.69*t), s.rand(-.84, .84), .071)
    s.space(1.67, .27)


LOOPS = [
    (night_watch, "Night Watch", "Owls in the pines", "Two distant owls trade calls over soft rustling branches."),
    (ginger_cat, "Ginger Cat", "Cat purring", "A close, sleepy purr with a slow breathing rhythm."),
    (soup_pot, "Castle Kitchen", "Soup simmering", "A bubbling pot and an occasional rattle of the iron lid."),
    (below_decks, "Below Decks", "Wooden ship", "Creaking timbers and waves against a ship's hull."),
    (mill_race, "Mill Race", "Waterwheel", "Wooden paddles turn in a rushing stream."),
]
SHOTS = [
    (visitor, "A Late Visitor", "Door knock", "Three knocks on a heavy door in a stone hall.", 2),
    (pour, "Fill the Tankard", "Drink pouring", "A stream fills a mug, followed by a few last drops.", 4),
    (porcelain, "Tea for Two", "Porcelain clink", "A teacup meets a saucer and a spoon taps the rim.", 2),
    (sparks, "Log Collapse", "Fireplace sparks", "A log falls in the grate and sends up a shower of sparks.", 4),
    (horse, "Through the Gate", "Horse hoofbeats", "A horse trots past on cobblestones from left to right.", 6),
    (hoots, "Barn at Dusk", "Owl call", "A single phrase of four hoots with a soft echo.", 4),
    (thunder, "Over the Keep", "Thunderclap", "A crack of lightning followed by receding thunder.", 6),
]


def render(number, entry):
    synth, name, genre, notes, *length = entry
    if length:
        seconds = length[0]
        kind = "Effects"
        scene = Effect(number, seconds)
        synth(scene)
        scene.a *= edges(axis(seconds), .004, .26)[:, None]
        audio = master_effect(scene.a, number)
    else:
        seconds = SECS
        kind = "Ambience"
        scene = Field(number)
        synth(scene)
        audio = master(scene.x, -24, number)
    filename = name.lower().replace(" ", "-") + ".flac"
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        dest = Path(folder) / filename
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "s32le",
                        "-ar", str(RATE), "-ac", "2", "-i", "-", "-c:a", "flac",
                        "-threads", "1", "-metadata", "title="+name, "-metadata", "genre="+genre,
                        "-metadata", "album=Embercut Originals", "-metadata", "artist=Embercut",
                        str(dest)], input=audio.tobytes(), check=True)
        dest.replace(HERE / filename)
    return dict(name=name, kind=kind, genre=genre, duration=seconds, file="soundscapes/"+filename,
                artist="Embercut", license="Embercut Originals", notes=notes)


if __name__ == "__main__":
    tracks = [render(i, entry) for i, entry in enumerate(LOOPS + SHOTS, 140)]
    results = [check(job) for job in enumerate(tracks)]
    assert len({row[0] for row in results}) == len(tracks)
    (HERE / "index.json").write_text(json.dumps(tracks, indent=2) + "\n")
    for _, seam, peak, balance, name in results:
        print(f"{name}: {peak:.1f} dBFS, {balance:+.1f} dB L/R, seam {seam:.2f} × RMS")
