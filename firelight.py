"""Compile and feed Embercut's small in-process FFmpeg lighting filter.

Only numeric scene data crosses the boundary. Every command has its own working
directory, including during live tuning. The project never names executable code.
"""
from functools import lru_cache
import hashlib
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Lock

try:
    from . import behavior
except ImportError:
    import behavior

ROOT = Path(__file__).resolve().parent
CANDLES = ('beeswax', 'candlestick')
SOURCES = CANDLES + behavior.HEARTHS
MODULE = 'embercut_light'
_build_lock = Lock()
FIELDS = dict(power=(1, .25, 1.6), flicker=(.52, 0, 1), light=(.77, 0, 1.5),
              radius=(1, .3, 2), shadows=(.66, 0, 1), density=(.45, 0, 1),
              linger=(3.5, .5, 12), turbulence=(.5, 0, 1), sparks=(.25, 0, 1),
              snuff=(-1, -1, 86400), seed=(73, 1, 65535))


def number(value, default=0, low=0, high=86400):
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        return default
    return min(high, max(low, n)) if math.isfinite(n) else default


def enabled(c):
    return (c.get('layer') == 'prop' and c.get('prop') in SOURCES
            and isinstance(c.get('firelight'), dict) and c['firelight'].get('enabled') is True)


def settings(c):
    raw = c.get('firelight')
    data = raw if isinstance(raw, dict) else {}
    result = {k: number(data.get(k), *span) for k, span in FIELDS.items()}
    result['enabled'] = enabled(c)
    result['seed'] = int(result['seed'])
    if c.get('prop') in CANDLES:
        result.update(density=number(data.get('density'), .25, 0, 1), sparks=0.)
    else:
        result['snuff'] = -1.
    return result


def wind(project):
    raw = project.get('wind')
    data = raw if isinstance(raw, dict) else {}
    points = {}
    if isinstance(data.get('keys'), list):
        for item in data['keys'][:32]:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                points[round(number(item[0]), 3)] = number(item[1], 0, -1, 1)
    return dict(strength=number(data.get('strength'), 0, -1, 1),
                gust=number(data.get('gust'), .14, 0, 1),
                period=number(data.get('period'), 4, .5, 30),
                keys=[[t, v] for t, v in sorted(points.items())])


def example():
    """A short, editable scene with wind reversal and a lingering wick trail."""
    from props import winter_scene
    p = winter_scene(duration=12)
    p.update(title='A candle in a draft', markers=[2.9, 7., 8.7],
             description='A cross-draft passes through a candlelit chamber. The wick goes out '
                         'at seven seconds and a trail of smoke curls away over the desk.',
             wind=dict(strength=0, period=3.7, gust=.13, keys=[
                 [0., .02], [1.6, .03], [2.9, -.59], [4.1, -.09], [5.7, .21],
                 [7., .84], [7.65, .34], [8.7, .04], [10.4, -.20], [12., .01]]))
    _, bed, fireplace, candle, cat = p['clips']
    bed['fade'] = .42
    fireplace['firelight'] = dict(settings(fireplace), enabled=True, density=.36, light=.86,
                                  shadows=.94, linger=3.75, sparks=.44, flicker=.68, seed=535)
    candle.update(w=.143, x=.687, y=.654, firelight=dict(
        settings(candle), enabled=True, density=.54, light=1.17, radius=1.14, linger=4.8,
        shadows=.89, snuff=7., flicker=.56, turbulence=.65, power=1.12, seed=15))
    cat['program'] = [dict(state=state, cycles=1, effect='rest', amount=40)
                      for state in ('breathing', 'ear-flick')]
    return p


@lru_cache(maxsize=1)
def module():
    # The canvas and transport can request the same first build concurrently.
    with _build_lock:
        return _build_module()


def _build_module():
    """Cache by source content. No project-supplied path, flags or shell."""
    files = ['firelight.cpp', 'frame.hpp', 'smoke.hpp', 'flame.hpp',
             'flight.hpp', 'meteor.hpp', 'sky_lantern.hpp', 'saucer.hpp']
    digest = hashlib.sha256(b''.join((ROOT/name).read_bytes() for name in files)).hexdigest()[:16]
    cache = Path(os.environ.get('XDG_CACHE_HOME') or (Path.home()/'.cache'))
    folder = cache.absolute()/'Embercut'/('firelight-'+digest)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = folder/(MODULE+'.so')
    if target.is_file():
        return folder
    compiler = shutil.which('c++')
    if not compiler:
        raise RuntimeError('Firelight and sky props need a C++17 compiler for the first build. Install g++ and try again.')
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staged = Path(tmp)/target.name
        proc = subprocess.run([compiler, '-std=c++17', '-O3', '-fPIC', '-shared',
                               str(ROOT/'firelight.cpp'), '-o', str(staged)],
                              capture_output=True, timeout=90)
        if proc.returncode:
            raise RuntimeError('Could not build Firelight. '+proc.stderr.decode(errors='replace')[-950:])
        os.replace(staged, target)
    return folder


def instances(c, directory):
    """Keep the existing action/burn graph, replace pre-baked plume and wick."""
    if c['prop'] in CANDLES:
        # Both candle masters already contain a flame. Start at the original
        # unlit artwork and reproduce the padding of render-props.sh.
        from PySide6.QtGui import QColor, QImage, QPainter, QRadialGradient
        key = c['prop']
        path = directory/(key+'-unlit.png')
        if not path.is_file():
            from PySide6.QtCore import Qt
            art = QImage(str(behavior.ART/'source'/(key+'.png')))
            if art.isNull():
                raise ValueError('Missing unlit candle artwork.')
            plate = QImage(512, 720, QImage.Format_ARGB32_Premultiplied)
            plate.fill(Qt.transparent)
            x, y, w, h = (63, 312, 386, 386) if key == 'beeswax' else (75, 157, 362, 543)
            with QPainter(plate) as p:
                # Ambient contact remains when a wick is snuffed. The moving
                # penumbra and reflected light are evaluated per video frame.
                taper = key == 'candlestick'
                p.save()
                p.translate(256 if taper else 243, 685 if taper else 670)
                p.scale(130 if taper else 178, 30 if taper else 37)
                shadow = QRadialGradient(0, 0, 1)
                shadow.setColorAt(0, QColor(6, 3, 2, 238))
                shadow.setColorAt(.47, QColor(8, 4, 3, 144))
                shadow.setColorAt(1, QColor(10, 5, 3, 0))
                p.fillRect(-1, -1, 2, 2, shadow)
                p.restore()
                p.drawImage(x, y, art.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
                # Remove the painted highlight on the wax before relighting.
                p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
                wax = QRadialGradient(256 if taper else 243, 176 if taper else 362, 68 if taper else 135)
                wax.setColorAt(0, QColor(43, 24, 16, 112))
                wax.setColorAt(1, QColor(43, 24, 16, 0))
                p.fillRect(plate.rect(), wax)
            if not plate.save(str(path)):
                raise OSError('Could not stage the candle artwork.')
        for part, cue in behavior.instances(c):
            yield dict(part, path=str(path)), cue
    else:
        # Do not modify the saved choice. It returns when Firelight is disabled.
        muted = dict(c, smoke='none')
        if c.get('burn'):
            muted['burn'] = dict(c['burn'], smoke='none')
        yield from behavior.instances(muted)


def _line(*values):
    return ' '.join(map(str, values))+'\n'


def _controls(data, air):
    return (_line(*(data[k] for k in FIELDS))
            + _line(air['strength'], air['gust'], air['period'], len(air['keys']))
            + ''.join(_line(*key) for key in air['keys']))


class Live:
    """One private control file per light, replaced between preview frames."""
    def __init__(self, selected):
        self.selected = selected
        self.lock = Lock()
        self.paths = {}
        self.latest = None

    def register(self, index, path, data):
        with self.lock:
            self.paths[index] = path, data
            if self.latest:
                self._write(index, *self.latest)

    def _write(self, index, data, air):
        path, original = self.paths[index]
        try:
            scratch = path.with_suffix('.new')
            scratch.write_text(_controls(data if index == self.selected else original, air))
            scratch.replace(path)
        except FileNotFoundError:
            # The stream has already completed and retired its directory.
            self.paths.pop(index, None)

    def update(self, data, air):
        with self.lock:
            self.latest = data, air
            for index in list(self.paths):
                self._write(index, data, air)


def _placement(c):
    phase = number(c.get('phase'))
    span = number(c.get('duration'))
    length = max(phase+span, number(c.get('phase_length')))
    rows = behavior.program(c)
    result = _line(number(c.get('x'), .5, 0, 1), number(c.get('y'), .5, 0, 1),
                   number(c.get('w'), .25, 0, 32), math.radians(number(c.get('rotation'), 0, -1e6, 1e6) % 360),
                   number(c.get('opacity'), 1, 0, 1), number(c.get('start')), span, phase, length,
                   number(c.get('fade'), 0, 0, length/2), number(c.get('offset'), 0, 0, 1e7),
                   number(c.get('speed'), 1, .5, 2), len(rows))
    end = 0
    for row in rows:
        end += 6*row['cycles']
        state = {'empty': 1, 'embers': 2, 'tavern': 3, 'still': 4}.get(behavior.fire_state(c,row['state']), 0)
        result += _line(end, state, list(behavior.MOTION).index(row['effect']), row['amount']/100)
    return result


@lru_cache(maxsize=32)
def _silhouette(key):
    # The prop palette is closed. Use only the bundled still of each prop,
    # avoiding decodes of arbitrary project paths just to build a shadow.
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    if key == 'cat':
        path = behavior.LIB/'animals/breathing.png'
    elif key in behavior.BOTANICAL:
        path = behavior.LIB/'breeze'/(key+'-calm.png')
    elif key in CANDLES:
        path = behavior.ART/(key+'.png')
    elif key in ('kettle', 'lantern', 'books', 'logs', 'gifts'):
        path = behavior.ART/'source'/(key+'.png')
    else:
        return None
    art = QImage(str(path))
    if art.isNull():
        return None
    mask = art.scaled(48, 48, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_Alpha8)
    return _line(art.height()/art.width(), bytes(mask.constBits()).hex())


def configure(directory, project, index, start, live):
    """Serialize fixed geometry and dynamic controls for a single native pass."""
    clips = project['clips']
    c = clips[index]
    data = settings(c)
    burn = c.get('burn') or {}
    times = behavior.burn_times(burn)[1:] if burn else [0]*5
    fixed = (_line(start, SOURCES.index(c['prop']), int(live is not None)) + _placement(c)
             + _line(*times, int(burn.get('end') == 'cold'), number(burn.get('intensity'), 1, .1, 1.5)))
    for other in clips:
        if (other is c or other.get('hidden') or other.get('layer') != 'prop'
                or other['start'] >= c['start']+c['duration']
                or other['start']+other['duration'] <= c['start']):
            continue
        mask = _silhouette(other.get('prop'))
        if mask:
            fixed += mask + _placement(other)
    (directory/f'light-{index}.scene').write_text(fixed)
    path = directory/f'light-{index}.controls'
    path.write_text(_controls(data, wind(project)))
    if live is not None:
        live.register(index, path, data)
    return f'format=rgba,frei0r=filter_name={MODULE}:filter_params={index}'


if __name__ == '__main__':
    print(module())
