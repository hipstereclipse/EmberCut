"""Editable sky props. A visit is timed in the original, unsplit layer's clock."""
from bisect import bisect_right
import ctypes
from functools import lru_cache
import math
from pathlib import Path
import random

try:
    from . import firelight
except ImportError:
    import firelight

ART = Path(__file__).resolve().parent / 'sky'
STYLES = [
    ('ufo', 'UFO', 'Sky', .135, .50, .24),
    ('meteor', 'Fireball meteor', 'Sky', .16, .47, .20),
    ('sky-lantern', 'Sky lantern', 'Sky', .055, .52, .38),
]
# The order of the three props and each one's paths matches flight.hpp.
MOTIONS = {
    'ufo': {'hover': 'Hover', 'cruise': 'Fly past', 'dart': 'Arrive, scan & dash'},
    'meteor': {'streak': 'Diagonal streak', 'plunge': 'Steep descent', 'graze': 'Skim the horizon'},
    'sky-lantern': {'rise': 'Float upward', 'drift': 'Drift across', 'hover': 'Sway in place'},
}
DEFAULTS = {
    'ufo': dict(mode='whole', duration=6., fade=.45, travel=.65, detail=.72),
    'meteor': dict(mode='once', duration=1.45, fade=.22, travel=.76, detail=.85),
    'sky-lantern': dict(mode='whole', duration=9., fade=1., travel=.48, detail=.77),
}


def enabled(c):
    key = c.get('prop')
    return c.get('layer') == 'prop' and isinstance(key, str) and key in MOTIONS


def new_settings(key):
    """Give separately placed objects independent, saved schedules."""
    return settings(dict(prop=key, flight=dict(seed=random.SystemRandom().randint(1, 65535))))


def settings(c):
    key = c['prop']
    data = c.get('flight')
    data = data if isinstance(data, dict) else {}
    defaults = DEFAULTS[key]

    def choose(name, options, fallback):
        value = data.get(name)
        return value if isinstance(value, str) and value in options else fallback

    def number(name, default, low=0., high=43200.):
        return firelight.number(data.get(name), default, low, high)

    gap = number('gap_min', 2., .25)
    return dict(mode=choose('mode', ('whole', 'once', 'random'), defaults['mode']),
                delay=number('delay', 0.), duration=number('duration', defaults['duration'], .1),
                fade=number('fade', defaults['fade'], 0., 21600.),
                gap_min=gap, gap_max=max(gap, number('gap_max', 7., .25)),
                seed=int(number('seed', 73, 1, 65535)),
                motion=choose('motion', MOTIONS[key], next(iter(MOTIONS[key]))),
                direction=choose('direction', ('right', 'left', 'either'), 'right'),
                reflect=data.get('reflect') is True, waterline=number('waterline', .60, 0., 1.),
                travel=number('travel', defaults['travel'], 0., 1.5),
                detail=number('detail', defaults['detail'], 0., 1.))


def _times(c):
    phase = firelight.number(c.get('phase'), 0, 0, 43200)
    duration = firelight.number(c.get('duration'), 0, 0, 43200)
    span = max(phase + duration, firelight.number(c.get('phase_length')))
    return phase, duration, span


@lru_cache(maxsize=8)
def _schedule(span, mode, delay, duration, low, high, seed):
    """Keep random gaps stable across seeks. Never enumerate timeline frames."""
    if mode == 'whole':
        return ((0., span),)
    if delay >= span:
        return ()
    if mode == 'once':
        return ((delay, min(span, delay + duration)),)
    rng = random.Random(seed)
    # Reserve enough room for the first pass even on short clips.
    on = delay + rng.random() * min(high, max(0., span - delay - duration))
    result = []
    while on < span:
        result.append((on, min(on + duration, span)))
        on += duration + rng.uniform(low, high)
        if on + duration > span + 1e-8:
            break
    return tuple(result)


def _events(c, data):
    return _schedule(_times(c)[2], data['mode'], data['delay'], data['duration'],
                     data['gap_min'], data['gap_max'], data['seed'])


def visits(c):
    """Visible portions of the visits, in absolute project seconds."""
    phase, length, _ = _times(c)
    zero = c['start'] - phase
    return [(zero + max(a, phase), zero + min(b, phase+length))
            for a, b in _events(c, settings(c)) if a < phase+length and b > phase]


def _at(c, data, seconds):
    local = seconds - c['start'] + _times(c)[0]
    events = _events(c, data)
    i = bisect_right(events, (local+1e-8, math.inf)) - 1
    if i >= 0 and local + 1e-8 < events[i][1]:
        return i, events[i]


def visible(c, seconds):
    return (c['start'] <= seconds < c['start']+c['duration']
            and _at(c, settings(c), seconds) is not None)


def reveal_time(c, seconds):
    """Show an object for editing even if the playhead was in a long gap."""
    data = settings(c)
    windows = visits(c)
    if not windows:
        return seconds
    a, b = min(windows, key=lambda pair: max(pair[0]-seconds, seconds-pair[1]))
    edge = min(.05, (b-a)/3) if data['mode'] != 'whole' or c.get('fade') else 0.
    return seconds if a+edge <= seconds < b-edge else (a+b)/2


def description(c):
    data = settings(c)
    mode = data['mode']
    timing = 'Whole clip' if mode == 'whole' else 'Once' if mode == 'once' else 'Random visits'
    if mode != 'whole':
        timing += f"  ·  {data['duration']:g} s"
        if not visits(c):
            timing = 'No visits inside this clip'
    path = 'Drawn path' if c.get('motion_path') else MOTIONS[c['prop']][data['motion']]
    return path + '  ·  ' + timing


def _header(c, data, start):
    phase, duration, span = _times(c)
    key = c['prop']
    values = (start, list(MOTIONS).index(key), list(MOTIONS[key]).index(data['motion']),
              {'left': -1, 'right': 1, 'either': 0}[data['direction']],
              data['travel'], data['detail'], data['seed'], 0 if data['mode']=='whole' else data['fade'],
              firelight.number(c.get('x'), .5, 0, 1), firelight.number(c.get('y'), .5, 0, 1),
              firelight.number(c.get('w'), .15, .01, 2),
              math.radians(firelight.number(c.get('rotation'), 0, -360, 360)),
              firelight.number(c.get('opacity'), 1, 0, 1), firelight.number(c.get('start')),
              duration, phase, span, firelight.number(c.get('fade'), 0, 0, span/2),
              firelight.number(c.get('offset'), 0, 0, 1e7), firelight.number(c.get('speed'), 1, .5, 2),
              data['waterline'] if data['reflect'] else -1.)
    header = ' '.join(map(str, values)) + '\n'
    if c.get('keyframes'):
        if __package__:
            from . import motion
        else:
            import motion
        header += ''.join(motion.native_keys(c))
    if c.get('motion_path'):
        if __package__:
            from . import motion_path
        else:
            import motion_path
        motion_path.validate(c)
        header += ''.join(motion_path.native_lines(c))
    return header


def configure(directory, c, index, start, end=math.inf):
    """Only generated numbers enter the private filter file or FFmpeg graph."""
    data = settings(c)
    events = _events(c, data)
    phase, length, _ = _times(c)
    begin = phase + max(0., start-c['start'])
    stop = phase + min(length, end-c['start'])
    first = max(0, bisect_right(events, (begin, math.inf))-1)
    with (directory / f'sky-{index}.scene').open('w') as out:
        out.write(_header(c, data, start))
        for i in range(first, len(events)):
            on, off = events[i]
            if on >= stop:
                break
            if off > begin:
                out.write(f'{i} {on} {off}\n')
    return f'format=rgba,frei0r=filter_name={firelight.MODULE}:filter_params=s{index}'


@lru_cache(maxsize=1)
def renderer():
    """Load the very same compositor for the draggable Layers canvas."""
    lib = ctypes.CDLL(str(firelight.module() / firelight.LIBRARY))
    draw = lib.sky_frame
    draw.argtypes = [ctypes.c_char_p, ctypes.c_double, ctypes.c_void_p,
                     ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_float)]
    draw.restype = ctypes.c_int
    return draw


def paint(image, c, seconds):
    """Composite into a tightly packed RGBA8888 stage and return the hit box."""
    if image.isNull() or image.depth() != 32 or image.bytesPerLine() != 4*image.width():
        raise ValueError('Flight preview needs a tightly packed RGBA frame.')
    data = settings(c)
    active = _at(c, data, seconds)
    if not active:
        return
    i, (on, off) = active
    params = (_header(c, data, 0) + f'{i} {on} {off}\n').encode()
    box = (ctypes.c_float * 4)()
    pixels = ctypes.addressof(ctypes.c_char.from_buffer(image.bits()))
    if renderer()(params, seconds, pixels, image.width(), image.height(), box):
        return tuple(box)


def example():
    """An editable flyby, a seeded meteor shower and a near-field lantern."""
    import scenery
    import util

    p = util.baseproject('Strange lights over the Rockies')
    back = scenery.BY_KEY['tarn'].clip()
    length = 16.
    back['duration'] = length
    lake = str(util.LIB/'ambience'/'sheltered-bay.flac')
    hum = str(util.LIB/'ambience'/'distant-beacon.flac')
    flyby = str(util.LIB/'effects'/'low-flyby.flac')
    p.update(media=[back['path'], lake, hum, flyby], markers=[2., 5.5, 9.5, 11.],
             description='A meteor breaks up above a mountain lake. A visitor stops to scan '
                         'the water and a warm paper lantern drifts past.',
             tags='mountain lake, meteor, UFO, sky lantern, night sky')

    def prop(key, x, y, width, **controls):
        name = next(row[1] for row in STYLES if row[0] == key)
        return dict(track='T1', layer='prop', prop=key, name=name, start=0., duration=length,
                    path=str(ART/(key+'.png')), opacity=1., x=x, y=y, w=width, rotation=0., fade=0.,
                    program=[], flight=settings(dict(prop=key, flight=dict(controls, reflect=True))))

    p['clips'] = [
        back, dict(track='A1', name='Sheltered Bay', path=lake, start=0., duration=length,
                   fade=.55, bed=True, volume=.64),
        prop('ufo', .43, .27, .178, mode='once', motion='dart', travel=1.18, detail=.95,
             delay=2., duration=9., fade=.25, seed=391),
        prop('meteor', .48, .129, .168, mode='random', direction='either', motion='graze',
             travel=.84, duration=1.45, fade=.28, gap_min=3.2, gap_max=5.4, seed=67),
        prop('sky-lantern', .716, .365, .054, mode='once', delay=6., duration=10.,
             fade=1.05, direction='left', travel=.62, detail=.66, seed=781),
        dict(track='A2', name='Distant Beacon', path=hum, start=1.9, duration=9.2,
             fade=1., volume=.66),
        dict(track='A4', name='Low Flyby', path=flyby, start=8.95, duration=3.,
             fade=.16, volume=.4),
    ]
    return p
