"""Compile and feed Embercut's small in-process FFmpeg lighting filter.

Only numeric scene data crosses the boundary. Every command has its own working
directory, including during live tuning. The project never names executable code.
"""
import atexit
import ctypes
from functools import lru_cache
import hashlib
import math
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
from threading import Lock
import time

try:
    from . import behavior, media_runtime
except ImportError:
    import behavior, media_runtime

ROOT = Path(__file__).resolve().parent
CANDLES = ('beeswax', 'candlestick')
SOURCES = CANDLES + behavior.HEARTHS
MODULE = 'embercut_light'
LIBRARY = MODULE + media_runtime.SUFFIX
_build_lock = Lock()
FIELDS = dict(power=(1, .25, 1.6), flicker=(.52, 0, 1), light=(.77, 0, 1.5),
              radius=(1, .3, 2), shadows=(.66, 0, 1), density=(.45, 0, 1),
              linger=(3.5, .5, 12), turbulence=(.5, 0, 1), sparks=(.25, 0, 1),
              snuff=(-1, -1, 86400), seed=(73, 1, 65535), ember_glow=(1, 0, 2))


def number(value, default=0, low=0, high=86400):
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        return default
    return min(high, max(low, n)) if math.isfinite(n) else default


def enabled(c):
    return (c.get('layer') == 'prop' and c.get('prop') in SOURCES
            and isinstance(c.get('firelight'), dict) and c['firelight'].get('enabled') is True)


def fuels(c):
    """Textures needed across the entire clip, including its final coal bed."""
    if c.get('prop') not in behavior.HEARTHS:
        return set()
    if c.get('burn'):
        wood = c['burn']['wood']
        if wood not in behavior.FIREWOOD:
            raise ValueError('Choose a type of firewood')
        return {wood, 'embers'}
    return {behavior.fire_state(c, row['state']) for row in behavior.program(c)}.intersection(behavior.FUEL)


@lru_cache(maxsize=1)
def _supported():
    # Older installations without the optional filter can still play their
    # bundled loops and one-way schedules with the original plate renderer.
    if media_runtime.WINDOWS:
        return poster_ready() and (media_runtime.BIN / 'ffmpeg.exe').is_file()
    if not shutil.which('c++') or not shutil.which('ffmpeg'):
        return False
    result = subprocess.run(['ffmpeg', '-hide_banner', '-filters'], capture_output=True, timeout=10)
    return b' frei0r ' in result.stdout


def native_hearth(c):
    if c.get('layer') != 'prop' or c.get('prop') not in behavior.HEARTHS:
        return False
    return bool(fuels(c) or c.get('smoke', 'none') != 'none') and _supported()


@lru_cache(maxsize=12)
def _texture(wood, width):
    """Prefilter in premultiplied alpha, preserving fine bark without shimmer."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    art = QImage(str(behavior.texture_path(wood)))
    if art.isNull():
        raise ValueError(f'Missing {wood} firewood artwork.')
    art = art.scaled(width, width//3, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    art = art.convertToFormat(QImage.Format_RGBA8888)
    return bytes(art.constBits())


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


@lru_cache(maxsize=1)
def _folder():
    """Cache by source content. No project-supplied path, flags or shell."""
    if media_runtime.WINDOWS:
        return media_runtime.BIN
    files = ['firelight.cpp', 'frame.hpp', 'smoke.hpp', 'flame.hpp', 'hearth.hpp', 'blaze.hpp',
             'atelier.hpp', 'kinetics.hpp', 'flight.hpp', 'motion.hpp', 'meteor.hpp', 'sky_lantern.hpp', 'saucer.hpp']
    digest = hashlib.sha256(b''.join((ROOT/name).read_bytes() for name in files)).hexdigest()[:16]
    cache = Path(os.environ.get('XDG_CACHE_HOME') or (Path.home()/'.cache'))
    return cache.absolute()/'Embercut'/('firelight-'+digest)


def _build_module():
    if media_runtime.WINDOWS:
        return media_runtime.plugin_folder(MODULE)
    folder = _folder()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = folder/LIBRARY
    if target.is_file():
        return folder
    compiler = shutil.which('c++')
    if not compiler:
        raise RuntimeError('Firelight and sky props need a C++17 compiler for the first build. Install g++ and try again.')
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staged = Path(tmp)/target.name
        proc = subprocess.run([compiler, '-std=c++17', '-O3', '-fPIC', '-shared',
                               '-fopenmp', '-Wl,-z,nodelete',
                               str(ROOT/'firelight.cpp'), '-o', str(staged)],
                              capture_output=True, timeout=90)
        if proc.returncode:
            raise RuntimeError('Could not build Firelight. '+proc.stderr.decode(errors='replace')[-950:])
        os.replace(staged, target)
    return folder


_plates = {}
_plate_lock = Lock()


@lru_cache(maxsize=1)
def _plate_folder():
    folder = Path(tempfile.mkdtemp(prefix='embercut-candles-'))
    atexit.register(shutil.rmtree, folder, True)
    return folder


def _private(folder):
    """True while the plate folder is still the private one mkdtemp made."""
    try:
        info = folder.lstat()
    except OSError:
        return False
    if os.name != 'posix':
        return stat.S_ISDIR(info.st_mode)
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077


def _unlit(key):
    """Draw each unlit candle plate once per process. An unchanged file also
    lets engine._inspect reuse its probe instead of running FFprobe per render."""
    source = behavior.ART/'source'/(key+'.png')
    try:
        stamp = source.stat()
    except OSError:
        raise ValueError('Missing unlit candle artwork.') from None
    with _plate_lock:
        if not _private(_plate_folder()):
            # A temp cleaner removed the folder during a long session. Start a new
            # private one: another account could have claimed the old name.
            _plate_folder.cache_clear()
            _plates.clear()
        name = f'{key}-{stamp.st_mtime_ns}-{stamp.st_size}-unlit.png'
        path = _plates.get(name)
        if path is not None and path.is_file():
            return path
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QRadialGradient
        art = QImage(str(source))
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
        path = _plate_folder()/name
        if not plate.save(str(path)):
            raise OSError('Could not stage the candle artwork.')
        _plates[name] = path
        return path


def instances(c, directory):
    """Keep only the layers below the native flame, fuel and plume."""
    if c['prop'] in CANDLES:
        # Both candle masters already contain a flame. Start at the original
        # unlit artwork and reproduce the padding of render-props.sh.
        path = _unlit(c['prop'])
        for part, cue in behavior.instances(c):
            yield dict(part, path=str(path)), cue
    else:
        yield from behavior.instances(c, native=True)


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
            self.paths[path] = index, data
            if self.latest:
                self._write(path, *self.latest)

    def _write(self, path, data, air):
        index, original = self.paths[path]
        try:
            scratch = path.with_suffix('.new')
            scratch.write_text(_controls(data if index == self.selected else original, air))
            # On Windows the filter can briefly hold the controls file open.
            for attempt in range(5):
                try:
                    scratch.replace(path)
                    break
                except PermissionError:
                    if not media_runtime.WINDOWS or attempt == 4:
                        raise
                    time.sleep(.002)
        except FileNotFoundError:
            # The stream has already completed and retired its directory.
            self.paths.pop(path, None)

    def update(self, data, air):
        with self.lock:
            self.latest = data, air
            for path in list(self.paths):
                self._write(path, data, air)


def _placement(c):
    phase = number(c.get('phase'))
    span = number(c.get('duration'))
    length = max(phase+span, number(c.get('phase_length')))
    rows = behavior.program(c)
    keys = []
    if c.get('keyframes'):
        if __package__:
            from . import motion
        else:
            import motion
        keys = list(motion.native_keys(c))
    result = _line(number(c.get('x'), .5, 0, 1), number(c.get('y'), .5, 0, 1),
                   number(c.get('w'), .25, 0, 32), math.radians(number(c.get('rotation'), 0, -1e6, 1e6) % 360),
                   number(c.get('opacity'), 1, 0, 1), number(c.get('start')), span, phase, length,
                   number(c.get('fade'), 0, 0, length/2), number(c.get('offset'), 0, 0, 1e7),
                   number(c.get('speed'), 1, .5, 2), -len(rows) if keys else len(rows))
    if keys:
        result += _line(len(keys)) + ''.join(keys)
    end = 0
    for row in rows:
        end += 6*row['cycles']
        wood = (c.get('burn') or {}).get('wood', behavior.fire_state(c, row['state']))
        if wood in behavior.FIREWOOD:
            state = 5 + behavior.FUEL.index(wood)
        else:
            state = {'empty': 1, 'embers': 2, 'tavern': 3, 'still': 4}.get(wood, 0)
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


def _hearth_controls(c, project):
    """Use the chosen smoke motion when scene simulation is switched off."""
    data = settings(c)
    if data['enabled']:
        return data, wind(project), 0
    obj = c.get('burn') or c
    presets = {'wisp': (1, .03, 3.6, .47), 'draft': (2, .65, 4.2, .56),
               'billow': (3, .01, 4.6, .82), 'updraft': (4, -.045, 3.5, .68),
               'smoulder': (5, .02, 5., .38)}
    style, drift, linger, turbulence = presets.get(obj.get('smoke'), (0, 0, 3.5, .5))
    # Keep preset smoke independent from the scene wind and the disabled
    # Firelight settings. A side draft moves smoke, not the flame roots.
    data = settings({})
    data.update(light=0, shadows=0, sparks=.4, turbulence=turbulence, linger=linger,
                density=number(obj.get('density'), .55, 0, 1) if style else 0)
    return data, wind({'wind': dict(strength=drift, gust=.12)}), style


def hearth_skew(c):
    # Scene perspective is measured across the opening, which occupies
    # the middle 44% of each square surround, log and flame plate.
    return number(c.get('skew'), 0, -.12, .12) / .44


def _scene(c, start, live, size, style, playback=False):
    skew = hearth_skew(c) if c['prop'] in behavior.HEARTHS else 0
    burn = c.get('burn') or {}
    times = behavior.burn_times(burn)[1:] if burn else [0]*5
    events = behavior.break_events(burn) if burn else []
    color = behavior.flame_color(c)
    _, edge, core = behavior.FLAMES[color]
    return (_line(start, SOURCES.index(c['prop']), int(live is not None)) + _placement(c)
            + _line(*times, int(burn.get('end') == 'cold'), number(burn.get('intensity'), 1, .1, 1.5))
            + _line(size, skew, style, int(enabled(c)), int(playback))
            + _line(int(color != 'natural'), int(color == 'aurora'), int(edge[1:], 16), int(core[1:], 16),
                    number((burn or c).get('color_strength'), 1, 0, 1))
            + _line(behavior.smolder_time(burn) if burn else 0, len(events))
            + ''.join(_line(*event) for event in events))


def configure(directory, project, index, start, live, *, slot=None, width=1920, playback=False):
    """Serialize fixed geometry and dynamic controls for a single native pass."""
    clips = project['clips']
    c = clips[index]
    data, air, style = _hearth_controls(c, project)
    if not enabled(c):
        live = None
    woods = fuels(c)
    # Share one texture per species and resolution across the whole graph.
    pixels = width * number(c.get('w'), .25, 0, 32) * (402/960)
    size = next(n for n in (240, 384, 576, 864, 1296, 1728, 2172) if n >= min(pixels, 2172))
    for wood in woods:
        target = directory/f'fuel-{size}-{behavior.FUEL.index(wood)}.rgba'
        if not target.exists():
            target.write_bytes(_texture(wood, size))
    fixed = _scene(c, start, live, size if woods else 0, style, playback)
    for other in clips if enabled(c) else ():
        # A prop on a drawn path has no fixed silhouette to cast.
        if (other is c or other.get('hidden') or other.get('layer') != 'prop' or other.get('motion_path')
                or other['start'] >= c['start']+c['duration']
                or other['start']+other['duration'] <= c['start']):
            continue
        mask = _silhouette(other.get('prop'))
        if mask:
            fixed += mask + _placement(other)
    # The same light can appear on both sides of an edit with different clocks.
    if slot is None:
        slot = index
    (directory/f'light-{slot}.scene').write_text(fixed)
    path = directory/f'light-{slot}.controls'
    path.write_text(_controls(data, air))
    if live is not None:
        live.register(index, path, data)
    return f'format=rgba,frei0r=filter_name={MODULE}:filter_params={slot}'


@lru_cache(maxsize=1)
def _poster_function():
    draw = ctypes.CDLL(str(module()/LIBRARY)).hearth_poster
    draw.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
    draw.restype = ctypes.c_bool
    return draw


@lru_cache(maxsize=len(behavior.HEARTHS))
def _surround(prop):
    """Keep one clean square per prop so scrubbing only redraws the fire."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    fmt = QImage.Format_RGBA8888_Premultiplied
    if prop == 'inset':
        image = QImage(960, 960, fmt)
        image.fill(Qt.transparent)
        return image
    image = QImage(str(behavior.surround(prop)))
    if not image.isNull():
        return image.scaled(960, 960, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(fmt)


@lru_cache(maxsize=8)
def _poster(prop, wood, size, params):
    plate = _surround(prop)
    if plate is None:
        return None
    image = plate.copy()
    addr = ctypes.addressof(ctypes.c_char.from_buffer(image.bits()))
    if _poster_function()(addr, 960, _texture(wood, size), _texture('embers', size), params.encode()):
        return image


def poster_ready():
    return (_folder()/LIBRARY).is_file()


def poster(c, clock, project=None):
    """Render just the local hearth, leaving the Layers transform to Qt."""
    wood = (c.get('burn') or {}).get('wood', behavior.fire_state(c, c.get('wood', 'default')))
    # Never compile the filter inside a paint event. The installed stills
    # remain available while the player builds the library for the first time.
    if wood not in behavior.FUEL or not poster_ready():
        return None
    speed = number(c.get('speed'), 1, .5, 2)
    time = number(c.get('start')) + max(0., clock - number(c.get('offset'))) / speed
    local = dict(layer='prop', prop=c['prop'], wood=wood, burn=c.get('burn'), offset=clock,
                 flame_color=behavior.flame_color(c), color_strength=c.get('color_strength'),
                 firelight=c.get('firelight'), smoke=c.get('smoke'), density=c.get('density'),
                 start=time, duration=1, w=1, speed=speed)
    data, air, style = _hearth_controls(local, project or {})
    data.update(light=0, shadows=0)
    size = 384
    params = _scene(local, time, None, size, style) + _controls(data, air)
    return _poster(c['prop'], wood, size, params)


if __name__ == '__main__':
    print(module())
