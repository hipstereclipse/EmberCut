"""Scene objects with local, time-addressable animation.

The manifest holds measured attachment points in each transparent render.
Only built-in identifiers and bounded numeric values enter a filter score.
"""
import ctypes
from functools import lru_cache
import json
from math import isfinite
from pathlib import Path

ART = Path(__file__).resolve().parent / 'atelier'
ITEMS = json.loads((ART / 'catalog.json').read_text(encoding='utf-8'))

PROFILES = {
    'piano': dict(arpeggio='Arpeggio', chord='Block chords', scale='Scale run'),
    'wheel': dict(steer='Steer to port', helm='Turn to starboard', driftwood='Ride the swell'),
    'spindle': dict(spin='Spin wool', treadle='Pump treadle', unwind='Unwind'),
    'compass': dict(north='Find north', bearing='Sweep bearings', wobble='Needle tremor'),
    'lamp': dict(glow='Warm glow', surge='Switch on & dim', faulty='Loose filament', beacon='Signal flashes'),
    'candle': dict(flame='Quiet flame', draft='Gust of wind', snuff='Blow out & relight'),
    'clock': dict(tick='Tick', sweep='Smooth sweep', fast='Time lapse', rewind='Wind backwards'),
    'steam': dict(steam='Steam curls', whistle='Steam jet', simmer='Rolling boil'),
    'plant': dict(breeze='Soft breeze', gust='Strong gust', pollen='Drifting pollen', firefly='Fireflies'),
    'furniture': dict(window='Moving window light', fire='Fireside reflections', settle='Set down', shake='Tremor'),
    'textile': dict(fire='Fireside reflections', compress='Press & release', window='Moving window light', settle='Set down'),
    'decor': dict(sheen='Polish glint', window='Moving window light', shake='Rattle', settle='Set down'),
    'music': dict(vibrate='Resonance', beat='Rhythmic bounce', sheen='Polish glint'),
    'mirror': dict(sheen='Reflected glint', window='Moving window light', fire='Fireside reflections'),
    'garden': dict(firefly='Fireflies', pollen='Drifting pollen', dapple='Leaf shadows'),
    'water': dict(ripple='Spreading ripples', jet='Fountain spray', rain='Spring shower'),
    'crystal': dict(sparkle='Shimmer', prism='Prismatic light', sheen='Polish glint'),
    'radio': dict(tune='Tune dial', signal='Signal pulse', faulty='Flickering dial'),
    'camera': dict(flash='Shutter flash', burst='Burst exposure', timer='Self-timer'),
    'tv': dict(scan='Scan lines', snow='Analog static', roll='Rolling picture'),
    'speaker': dict(bass='Bass pulse', tremolo='Tremolo', beat='Rhythmic bounce'),
}


def enabled(c):
    return c.get('layer', 'prop') == 'prop' and c.get('prop') in ITEMS


def has_steam(c):
    return enabled(c) and ITEMS[c['prop']]['kind'] == 'steam'


def new_drink(key):
    """Only new cups get a lighter plume. Saved clips retain their original steam."""
    if ITEMS.get(key, {}).get('name', '').endswith(('tea & saucer', 'coffee mug')):
        return {'steam_strength': .35}
    return {}


def _level(c, key, default, maximum):
    value = c.get(key)
    return value if type(value) in (int, float) and 0 <= value <= maximum and isfinite(value) else default


def steam_settings(c):
    return _level(c, 'steam_strength', 1., 1.5), _level(c, 'steam_seconds', 0., 43200.)


def asset(key):
    return ART / (key.removeprefix('atelier-') + '.png')


def states(key):
    return dict(PROFILES[ITEMS[key]['kind']], still='Hold still')


def catalog():
    for key, data in ITEMS.items():
        path = asset(key)
        height = data['w'] * data['aspect'] * 16/9
        kind = data['kind']
        floor = data['group'] in ('Seating', 'Tables', 'Beds', 'Storage', 'Textiles', 'Outdoor') or 'floor lamp' in data['name']
        center = (.93 if floor else .78) - .5*height
        if 'pendant light' in data['name']:
            center = .47*height
        elif 'wall clock' in data['name'] or data['group'] == 'Wall decor':
            center = .32
        yield dict(data, id=key, path=str(path), preview=str(path), thumbnail=str(ART/'thumbs'/path.name),
                   animations=list(PROFILES[kind].values()), x=.5, y=round(center, 4))


def on_floor(item):
    return (item['group'] != 'Wall decor' and item['kind'] != 'wheel' and 'wall clock' not in item['name']
            and item['name'] not in ('Temple wind chimes', 'Oak coat of arms')
            and 'pendant light' not in item['name'])


def natural(key):
    first, second, *_ = states(key)
    return [dict(state=state, cycles=n, effect='rest', amount=40)
            for state, n in ((first, 4), (second, 1), (first, 2))]


def _score(c, clock, pace):
    try:
        from . import behavior, prop_cues
    except ImportError:
        import behavior, prop_cues
    item = ITEMS[c['prop']]
    x, y = item.get('anchor', (.5, .46))
    radius = item.get('radius', .19)
    # Stable small offset so side-by-side pieces have different flicker phases.
    seed = int(c['prop'][-3:]) % 37
    rows = behavior.program(c)
    events = prop_cues.cues(c)
    # Contact shadow is calculated once from the plate. Never add a
    # floor shadow to a hanging light or wall piece.
    ground = on_floor(item)
    header = (clock, pace, x, y, radius, seed, len(rows), len(events), item['kind'],
              _level(c, 'exposure', .9, 1.5), _level(c, 'contact', .7, 1.) if ground else 0)
    if item['kind'] == 'steam':
        header += steam_settings(c)
    lines = [' '.join(map(str, header))]
    lines.extend(f"{r['cycles'] * 6} {r['state']}" for r in rows)
    lines.extend(f"{e['start']} {e['duration']} {e['state']}" for e in events)
    return '\n'.join(lines) + '\n'


def configure(directory, c, index, clock, pace):
    try:
        from . import firelight
    except ImportError:
        import firelight
    (directory / f'object-{index}.scene').write_text(_score(c, clock, pace), encoding='ascii')
    return f'frei0r=filter_name={firelight.MODULE}:filter_params=a{index}'


@lru_cache(maxsize=1)
def renderer():
    try:
        from . import firelight
    except ImportError:
        import firelight
    dll = ctypes.CDLL(str(firelight.module() / firelight.LIBRARY))
    paint = dll.object_frame
    paint.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    paint.restype = ctypes.c_bool
    return paint


@lru_cache(maxsize=32)
def _poster(path, score):
    from PySide6.QtGui import QImage
    image = QImage(str(path)).convertToFormat(QImage.Format_RGBA8888)
    if not image.isNull():
        data = ctypes.addressof(ctypes.c_char.from_buffer(image.bits()))
        renderer()(score.encode('ascii'), data, image.width(), image.height())
    return image


def poster(c, seconds):
    try:
        from . import behavior
    except ImportError:
        import behavior
    return _poster(asset(c['prop']), _score(c, behavior.time_in(c, seconds), 1))
