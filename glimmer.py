"""Living lights: find static flames and bulbs in still pictures and animate them.

A painted candle or a string of lights in a photograph never moves. This module
finds those emitters in a still scene plate, an imported photo or a plain prop
image, then a small native filter flickers each one in place on the timeline,
in previews and in exports alike.

Only numbers cross into the native filter. Detection is deterministic, so the
stable identifiers below keep per-light edits attached between sessions.
"""
from functools import lru_cache
import ctypes
import hashlib
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading

import numpy as np

if __package__:
    from . import media_runtime
else:
    import media_runtime

ROOT = Path(__file__).resolve().parent
MODULE = 'embercut_glimmer'
LIBRARY = MODULE + media_runtime.SUFFIX
# The order is the native filter's numbering: only ever add to the end.
# The search finds the first three; the others are chosen by hand.
KINDS = ('flame', 'bulb', 'glow', 'torch', 'pulse', 'blink', 'chase', 'sparkle', 'faulty')
NAMES = dict(flame='Flame', bulb='Bulb', glow='Lamp glow', torch='Torch', pulse='Slow pulse', blink='Blink',
             chase='Chase', sparkle='Sparkle', faulty='Failing lamp')
HINTS = dict(flame='Candles, sconces and oil lamps: flicker, sway and stretch in a shared draft',
             bulb='String lights and chandelier bulbs: a soft shimmer, and a few twinkle',
             glow='Lanterns and shaded lamps: a slow, gentle breath',
             torch='Torches, braziers and campfires: a fast, deep, ragged flicker that leans hard',
             pulse='Beacons and festive lights: an even rise and fall every few seconds',
             blink='Festive lights that switch off and on. Lights flickering in step blink together',
             chase='String lights: a wave of brightness runs along the strand, left to right',
             sparkle='Glitter, jewels, stars and crystal: brief bright flares now and then',
             faulty='A failing tube or loose bulb: steady, then a burst of buzzing dropouts')
FLAMES = ('flame', 'torch')
# Clip controls with their defaults and limits.
FIELDS = dict(strength=(1., 0., 3.), draft=(.35, 0., 1.), twinkle=(.25, 0., 1.), haze=(.5, 0., 1.))
# Quick choices for Liveliness, from barely there to theatrical.
INTENSITIES = (('Subtle', .55), ('Natural', 1.), ('Lively', 1.7), ('Dramatic', 2.6))
# Each light's own character, editable one at a time or for a selection.
LIGHT_FIELDS = dict(amount=(1., 0., 3.), speed=(1., .25, 3.), sway=(1., 0., 2.))
GROUPS = 999
ANALYSIS = 960
LIMIT = 160
_ID = re.compile(r'(?:\d{6}|a\d{1,3})')
_build_lock = threading.Lock()
# Scenes whose native renderer already animates these emitters.
_ANIMATED_BULBS = frozenset((1, 2, 3, 4, 5, 6, 7, 16, 49, 50))


def _number(value, default, low, high):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return min(high, max(low, value)) if math.isfinite(value) else default


# ---------------------------------------------------------------- detection

def _box(a, r):
    """Mean over a (2r+1)² window with clamped edges, from an integral image."""
    p = np.pad(a, r + 1, mode='edge').astype(np.float64)
    s = p.cumsum(0).cumsum(1)
    k = 2 * r + 1
    h, w = a.shape
    return ((s[k:k + h, k:k + w] - s[:h, k:k + w] - s[k:k + h, :w] + s[:h, :w]) / (k * k)).astype(np.float32)


def _components(mask):
    """8-connected regions as arrays of (y, x), from run-length union-find."""
    parent = []

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    runs, prev = [], []
    for y in np.flatnonzero(mask.any(1)).tolist():
        if runs and runs[-1][0] != y - 1:
            prev = []
        edges = np.diff(np.concatenate(([0], mask[y].view(np.int8), [0])))
        current, j = [], 0
        for s, e in zip(np.flatnonzero(edges == 1).tolist(), np.flatnonzero(edges == -1).tolist()):
            label = len(parent)
            parent.append(label)
            # Half-open runs touch, including diagonally, when ps <= e and pe >= s.
            while j < len(prev) and prev[j][1] < s:
                j += 1
            k = j
            while k < len(prev) and prev[k][0] <= e:
                a, b = find(label), find(prev[k][2])
                if a != b:
                    parent[max(a, b)] = min(a, b)
                k += 1
            current.append((s, e, label))
            runs.append((y, s, e, label))
        prev = current
    groups = {}
    for y, s, e, label in runs:
        groups.setdefault(find(label), []).append((y, s, e))
    for group in groups.values():
        ys = np.concatenate([np.full(e - s, y) for y, s, e in group])
        xs = np.concatenate([np.arange(s, e) for y, s, e in group])
        yield ys, xs


def _linear(v):
    return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4).astype(np.float32)


def find(rgba, exclude=None):
    """Return emitters in an RGBA uint8 array, strongest first.

    An emitter is a clipped, compact core that is at least three times brighter
    in linear light than its neighbourhood. Sunlit walls, brass glints and
    floor sheen stay below that ratio, and their cores are not clipped.
    """
    h, w = rgba.shape[:2]
    scale = w / ANALYSIS
    alpha = rgba[..., 3].astype(np.float32) / 255
    rgb = rgba[..., :3].astype(np.float32) / 255 * alpha[..., None]
    luma = np.array([.2126, .7152, .0722], np.float32)
    Y = rgb @ luma
    L = _linear(rgb) @ luma
    reach = max(6, round(w / 40))
    bgY, bgL = _box(Y, reach), _box(L, reach)
    seed = (Y >= .88) & (L >= 3 * np.maximum(bgL, 1e-3)) & (alpha > .5)
    core = (Y >= .70) & (Y - bgY >= .10) & (alpha > .5)
    found = []
    for ys, xs in _components(core):
        if not seed[ys, xs].any():
            continue
        area = len(xs)
        x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
        bw, bh = x1 - x0, y1 - y0
        # Windows, lamp shades, sky and the edge of the frame are not small emitters.
        if area > .0035 * w * h or bw > .05 * w or bh > .09 * h:
            continue
        if x0 == 0 or y0 == 0 or x1 == w or y1 == h:
            continue
        if area / (bw * bh) > .82 and min(bw, bh) >= 6 * scale:
            continue
        # Centre on the hottest part, which is low in a flame and central in a bulb.
        values = Y[ys, xs]
        hot = values >= min(.9, float(values.max()) - .02)
        cx, cy = float(xs[hot].mean() + .5), float(ys[hot].mean() + .5)
        if exclude is not None and exclude(cx / w, cy / h):
            continue
        # The glow colour: a ring just outside the core, weighted toward light.
        r = max(2, math.ceil(max(bw, bh) * .9))
        ax0, ax1, ay0, ay1 = max(0, x0 - r), min(w, x1 + r), max(0, y0 - r), min(h, y1 + r)
        patch = rgb[ay0:ay1, ax0:ax1]
        outside = ~core[ay0:ay1, ax0:ax1]
        weight = (patch.max(2) * outside) ** 2
        colour = (patch * weight[..., None]).reshape(-1, 3).sum(0) / max(1e-6, float(weight.sum()))
        tint = colour / max(float(colour.max()), 1e-6)
        # A halo: light falls off around an emitter, unlike a sharp glint.
        rad = max(1.5, .5 * math.hypot(bw, bh))
        gy, gx = np.ogrid[max(0, int(cy - 6 * rad - 5)):min(h, int(cy + 6 * rad + 6)),
                          max(0, int(cx - 6 * rad - 5)):min(w, int(cx + 6 * rad + 6))]
        dist = np.hypot(gx + .5 - cx, gy + .5 - cy)
        window = L[gy, gx]
        inner = window[(dist > rad + 1) & (dist <= 2 * rad + 2)]
        outer = window[(dist > 4 * rad + 3) & (dist <= 6 * rad + 5)]
        glow = float(np.median(inner) / max(1e-4, float(np.median(outer)))) if inner.size and outer.size else 1.
        found.append(dict(x=cx / w, y=cy / h, w=bw / w, h=bh / h, base=y1 / h, area=area / scale**2,
                          tint=tuple(round(float(v), 3) for v in tint), glow=glow,
                          warm=bool(tint[0] >= tint[1] >= tint[2] * .98 and tint[0] - tint[2] > .18),
                          ratio=float(L[ys, xs].max() / max(1e-3, float(bgL[int(cy), int(cx)]))),
                          aspect=bh / max(1, bw)))
    # Fragments of one flame, its wick and its holder belong to the largest part.
    found.sort(key=lambda f: -f['area'])
    kept = []
    for f in found:
        if any(math.hypot((f['x'] - k['x']) * w, (f['y'] - k['y']) * h)
               < 1.1 * max(k['w'] * w, k['h'] * h) + 3 * scale for k in kept):
            continue
        if f['area'] >= 10 or (f['area'] >= 3 and f['glow'] >= 1.6):
            kept.append(f)
    # A blob of a few pixels has no reliable shape, so tiny lamps count as round.
    kept = [f for f in kept if _emitter(f)]
    small = [f for f in kept if f['area'] <= 60 and f['aspect'] < 2]
    for f in kept:
        crowd = sum(math.hypot((f['x'] - o['x']) * w / h, f['y'] - o['y']) < .09 for o in small) - 1
        f['kind'] = _classify(f, crowd)
    # An amber lamp on a strand of coloured bulbs is one of them, not a flame.
    for f in kept:
        if f['kind'] == 'flame' and f['aspect'] < 1.3 and f['area'] <= 60:
            near = sorted(kept, key=lambda o: math.hypot((f['x'] - o['x']) * w / h, f['y'] - o['y']))[1:5]
            near = [o for o in near if math.hypot((f['x'] - o['x']) * w / h, f['y'] - o['y']) < .3]
            if near and sum(o['kind'] == 'bulb' for o in near) * 2 >= len(near):
                f['kind'] = 'bulb'
    kept.sort(key=lambda f: -min(f['ratio'], 40) * math.sqrt(f['area']))
    kept = kept[:LIMIT]
    # A pinpoint near a flame is its reflection in brass, copper or glass, and
    # flickers with it. Far from any flame, a lone pinpoint is just a glint.
    flames = [f for f in kept if f['kind'] in ('flame', 'glow') and f['area'] >= 12]
    out = []
    for f in kept:
        if f['area'] < 12 and f['kind'] != 'bulb':
            near = min(flames, default=None, key=lambda o: math.hypot((f['x'] - o['x']) * w / h, f['y'] - o['y']))
            if near is None or math.hypot((f['x'] - near['x']) * w / h, f['y'] - near['y']) > .22:
                continue
            f['follow'] = light_id(near)
        out.append(f)
    return out


def _emitter(f):
    """Lamps and flames tint their surroundings. Glints keep the surface colour.

    A candle, oil lamp or lantern casts a saturated amber pool. Sunlit tables,
    steel armour and polished stone around a specular highlight stay close to
    neutral. Coloured bulbs are saturated too. Long thin streaks are
    reflections on glass or floors.
    """
    r, g, b = f['tint']
    if f['aspect'] > 4 or 1 / max(f['aspect'], 1e-3) > 4:
        return False
    if f['warm']:
        return b <= .62 and g <= .82
    return 1 - min(f['tint']) > .45


def _classify(f, crowd):
    saturated = 1 - min(f['tint']) > .45
    if saturated and not f['warm']:
        return 'bulb'
    if f['tint'][1] < .42 and f['tint'][2] < .3:
        # Deep red glass. A flame's pool always keeps some yellow.
        return 'bulb'
    if f['area'] <= 60 and f['aspect'] < 2 and crowd >= 5:
        # A strand or a chandelier: many small lamps close together.
        return 'bulb'
    if f['warm'] and (f['aspect'] >= 1.25 or f['area'] <= 40) and f['area'] <= 450:
        return 'flame'
    return 'glow'


def light_id(f):
    return f'{min(999, round(f["x"] * 1000)):03d}{min(999, round(f["y"] * 1000)):03d}'


# ----------------------------------------------------------- what is eligible

def _scenery():
    if __package__:
        from . import scenery
    else:
        import scenery
    return scenery


def _still(path):
    return Path(str(path or '')).suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp', '.bmp')


def eligible(c):
    """Return why a clip can have living lights, or '' when it cannot.

    Videos and animated props already move, so only still artwork qualifies.
    """
    if not isinstance(c, dict) or not _still(c.get('path')):
        return ''
    if c.get('layer') == 'prop':
        if __package__:
            from . import behavior, props
        else:
            import behavior, props
        # Fireplaces and their surrounds belong to the firelight simulation.
        own = c.get('prop') in _OWN_ANIMATION or c.get('prop') in behavior.HEARTHS
        return 'prop' if props.relightable(c) and not own else ''
    if c.get('layer') == 'image' or (str(c.get('track', '')).startswith('V') and not c.get('layer')):
        return 'scene' if _scenery().spec_for(c) else 'photo'
    return ''


# Plain props that already animate their own light, or have none worth finding.
_OWN_ANIMATION = frozenset(('beeswax', 'candlestick', 'cat'))


# Built-in plates lit by electric lamps. Their lamps are found and listed, but
# start off: a filament or LED does not flicker like a flame.
_ELECTRIC = frozenset((
    'aerie', 'penthouse', 'loft', 'executive', 'studio', 'piano', 'newsroom', 'study', 'brownstone',
    'libraryhall', 'musicroom', 'palazzo', 'fjordlodge', 'atrium', 'boathouse', 'snowbarn', 'kyotohall',
    'midtown', 'montmartre', 'comokitchen', 'alpinekitchen', 'surkitchen', 'kyotokitchen', 'pariskitchen',
    'comobath', 'alpinebath', 'surbath', 'kyotobath', 'parisbath'))


def _default_on(c):
    scene = _scenery().spec_for(c)
    if scene is None:
        return True
    # Outdoor nature plates have glints and stars, not lamps. The Christmas
    # and city scenes keep their own bulbs but still gain flame flicker.
    return scene.fireplace or scene.windows or scene.estate or scene.index in _ANIMATED_BULBS


def settings(c):
    """Bounded clip settings. A clip saved before this feature uses the defaults."""
    raw = c.get('glimmer') if isinstance(c.get('glimmer'), dict) else {}
    data = {key: _number(raw.get(key, d), d, lo, hi) for key, (d, lo, hi) in FIELDS.items()}
    data['on'] = raw['on'] if isinstance(raw.get('on'), bool) else _default_on(c)
    data['seed'] = int(_number(raw.get('seed', 29), 29, 1, 65535))
    lights = {}
    for key, value in (raw.get('lights') or {}).items() if isinstance(raw.get('lights'), dict) else ():
        if isinstance(key, str) and _ID.fullmatch(key) and isinstance(value, dict):
            entry = {}
            if isinstance(value.get('on'), bool):
                entry['on'] = value['on']
            if value.get('kind') in KINDS:
                entry['kind'] = value['kind']
            for field, (d, lo, hi) in LIGHT_FIELDS.items():
                if field in value:
                    entry[field] = _number(value[field], d, lo, hi)
            # Lights in one group flicker in step, like the candles of a chandelier.
            group = value.get('group')
            if type(group) is int and 1 <= group <= GROUPS:
                entry['group'] = group
            lights[key] = entry
    data['lights'] = lights
    added = []
    for item in raw.get('added', ())[:LIMIT] if isinstance(raw.get('added'), list) else ():
        if isinstance(item, dict) and item.get('kind') in KINDS:
            entry = dict(x=_number(item.get('x'), .5, 0., 1.), y=_number(item.get('y'), .5, 0., 1.),
                         size=_number(item.get('size'), .012, .002, .12), kind=item['kind'])
            tint = item.get('tint')
            if isinstance(tint, (list, tuple)) and len(tint) == 3:
                entry['tint'] = [round(_number(v, 1., 0., 1.), 3) for v in tint]
            added.append(entry)
    data['added'] = added
    return data


# ---------------------------------------------------------- finding by clip

def _exclusion(c):
    """Areas where another part of Embercut already animates the light."""
    scene = _scenery().spec_for(c)
    if scene is None:
        return None
    glass = None
    try:
        import window_pick
        if scene.key in window_pick._MASKS:
            bits = np.unpackbits(np.frombuffer(window_pick._mask(scene.key), np.uint8))[:180 * 320]
            glass = bits.reshape(180, 320).astype(bool)
            # A little clearance for the bloom of lamps on the glazing bars.
            grown = glass.copy()
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                grown |= np.roll(np.roll(glass, dy, 0), dx, 1)
            glass = grown
    except Exception:
        glass = None
    hearth = _scenery().HEARTHS.get(scene.key)

    def exclude(x, y):
        if glass is not None and glass[min(179, int(y * 180)), min(319, int(x * 320))]:
            return True
        if hearth:
            # The fire plate square, measured on a 640 × 360 proof.
            px, py, half = x * 640, y * 360, hearth.size / 2
            if abs(px - hearth.centre) < half * .8 and hearth.floor - hearth.size * .75 < py < hearth.floor + 4:
                return True
        return False
    return exclude


def _read(path, width=ANALYSIS):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    image = QImage(str(path))
    if image.isNull():
        return None
    if image.width() != width:
        image = image.scaledToWidth(width, Qt.SmoothTransformation)
    image = image.convertToFormat(QImage.Format_RGBA8888)
    data = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    return data[:, :image.width() * 4].reshape(image.height(), image.width(), 4).copy()


@lru_cache(maxsize=48)
def _cached(path, stamp, scene_key):
    rgba = _read(path)
    if rgba is None:
        return ()
    exclude = _exclusion(dict(scene=scene_key)) if scene_key else None
    lights = find(rgba, exclude)
    scene = _scenery().BY_KEY.get(scene_key)
    out = []
    for f in lights:
        entry = dict(f, id=light_id(f))
        # Bulbs in these scenes already twinkle, chase or wave natively.
        # A candle or lantern there is still a still, so a clear tall flame
        # away from the strands stays free.
        alone = all(o is f or math.hypot((f['x'] - o['x']) * 16 / 9, f['y'] - o['y']) > .045 for o in lights)
        entry['animated'] = bool(scene and scene.index in _ANIMATED_BULBS and not (
            f['kind'] == 'flame' and f['area'] >= 25 and f['aspect'] >= 1.5 and alone))
        entry['electric'] = bool(scene and scene.key in _ELECTRIC)
        if entry['electric'] and entry['kind'] == 'flame':
            entry['kind'] = 'glow'
        out.append(entry)
    return tuple(out)


def detect(c):
    """Every emitter found in a clip's artwork, with its automatic state."""
    path = Path(str(c.get('path') or ''))
    try:
        st = path.stat()
    except OSError:
        return []
    scene = _scenery().spec_for(c)
    return [dict(f) for f in _cached(str(path), (st.st_mtime_ns, st.st_size), scene.key if scene else '')]


def lights(c):
    """Detected and added lights merged with the clip's edits, in render order."""
    data = settings(c)
    merged = []
    seen = set()
    for f in detect(c):
        if f['id'] in seen:
            continue
        seen.add(f['id'])
        edit = data['lights'].get(f['id'], {})
        merged.append(dict(f, on=edit.get('on', not (f['animated'] or f['electric'])), kind=edit.get('kind', f['kind']),
                           added=False, **_character(edit)))
    by_id = {l['id']: l for l in merged}
    for l in merged:
        source = by_id.get(l.get('follow'))
        if source and 'on' not in data['lights'].get(l['id'], {}):
            l['on'] = source['on']
    for i, item in enumerate(data['added']):
        key = f'a{i}'
        edit = data['lights'].get(key, {})
        # The size of an added light is its height as a fraction of the picture.
        size, kind = item['size'], edit.get('kind', item['kind'])
        width = size * (.42 if kind in FLAMES else 1.) * 9/16
        merged.append(dict(id=key, x=item['x'], y=item['y'], w=width, h=size, base=item['y'] + size * .45,
                           tint=tuple(item.get('tint', (1., .62, .25))), kind=kind, on=edit.get('on', True),
                           added=True, animated=False, electric=False, area=0, **_character(edit)))
    return merged


def _character(edit):
    data = {field: edit.get(field, d) for field, (d, _, _) in LIGHT_FIELDS.items()}
    data['group'] = edit.get('group', 0)
    return data


def active(c):
    """True when the clip has at least one light to animate."""
    if not eligible(c):
        return False
    data = settings(c)
    return data['on'] and data['strength'] > 0 and any(l['on'] and l['amount'] > 0 for l in lights(c))


def similar(c, light):
    """Lights of the same kind and about the same size, for quick selection."""
    out = []
    for other in lights(c):
        if other['kind'] != light['kind']:
            continue
        ratio = max(other['h'], 1e-4) / max(light['h'], 1e-4)
        if .45 <= ratio <= 2.2:
            out.append(other['id'])
    return out


# ------------------------------------------------------------- native score

def rows(c):
    """The lights the native filter draws, in the order of the score's lines."""
    return [l for l in lights(c) if l['on'] and l['amount'] > 0]


def score(c, clock, *, mirror=False):
    """Serialize one clip: a header, then one line per light. Numbers only."""
    data = settings(c)
    rows_ = rows(c)
    order = {l['id']: i for i, l in enumerate(rows_)}
    # A group shares one rhythm and feels the draft at the same moment.
    groups = {}
    for l in rows_:
        if l['group']:
            groups.setdefault(l['group'], []).append(l['x'])
    out = [f'glimmer 3\n{clock:.6f} {data["strength"]:.4f} {data["draft"]:.4f} {data["twinkle"]:.4f} '
           f'{data["haze"]:.4f} {data["seed"]} {len(rows_)}\n']
    for l in rows_:
        x = 1 - l['x'] if mirror else l['x']
        air = sum(groups[l['group']]) / len(groups[l['group']]) if l['group'] else l['x']
        air = 1 - air if mirror else air
        key = f'group{l["group"]}' if l['group'] else l['id']
        digest = hashlib.blake2s(key.encode(), digest_size=4).digest()
        out.append(f'{KINDS.index(l["kind"])} {x:.5f} {l["y"]:.5f} {l["w"]:.5f} {l["h"]:.5f} '
                   f'{l["base"]:.5f} {l["tint"][0]:.3f} {l["tint"][1]:.3f} {l["tint"][2]:.3f} '
                   f'{l["amount"]:.3f} {int.from_bytes(digest, "little") % 65521} '
                   f'{order.get(l.get("follow"), -1)} {l["speed"]:.3f} {l["sway"]:.3f} {air:.5f}\n')
    return ''.join(out)


def configure(directory, c, slot, clock, *, mirror=False):
    """Write the light list for one pass and return its FFmpeg filter."""
    (Path(directory) / f'glimmer-{int(slot)}.scene').write_text(score(c, clock, mirror=mirror))
    return f'frei0r=filter_name={MODULE}:filter_params=g{int(slot)}'


@lru_cache(maxsize=1)
def _folder():
    """Cache by source content. No project-supplied path, flags or shell."""
    digest = hashlib.sha256((ROOT / 'glimmer.cpp').read_bytes()).hexdigest()[:16]
    cache = Path(os.environ.get('XDG_CACHE_HOME') or (Path.home() / '.cache'))
    return cache.absolute() / 'Embercut' / ('glimmer-' + digest)


def module():
    """Build the native filter once and install it atomically in the cache."""
    if media_runtime.WINDOWS:
        # Setup installs the prebuilt filter beside the other frei0r plugins.
        return media_runtime.plugin_folder(MODULE)
    folder = _folder()
    target = folder / LIBRARY
    with _build_lock:
        if target.is_file():
            return folder
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        compiler = shutil.which('c++')
        if not compiler:
            raise RuntimeError('Living lights need a C++17 compiler for the first build. Install g++ and try again.')
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            staged = Path(tmp) / target.name
            proc = subprocess.run([compiler, '-std=c++17', '-O3', '-fPIC', '-shared',
                                   str(ROOT / 'glimmer.cpp'), '-o', str(staged)],
                                  capture_output=True, timeout=90)
            if proc.returncode:
                raise RuntimeError('Could not build the living lights filter. ' +
                                   proc.stderr.decode(errors='replace')[-950:])
            os.replace(staged, target)
    return folder


@lru_cache(maxsize=1)
def supported():
    """Older installations without frei0r keep their still pictures unchanged."""
    if __package__:
        from . import firelight
    else:
        import firelight
    return (media_runtime.WINDOWS or bool(shutil.which('c++'))) and firelight._supported()


def filters(directory, c, slot, clock, *, mirror=False):
    """FFmpeg filters for a still that is already looped to one frame per tick."""
    if not active(c) or not supported():
        return []
    return [configure(directory, c, slot, clock, mirror=mirror)]


# -------------------------------------------------------- in-process preview

@lru_cache(maxsize=1)
def _library():
    lib = ctypes.CDLL(str(module() / LIBRARY))
    lib.glimmer_create.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    lib.glimmer_create.restype = ctypes.c_void_p
    lib.glimmer_destroy.argtypes = [ctypes.c_void_p]
    lib.glimmer_destroy.restype = None
    lib.glimmer_frame.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_double]
    lib.glimmer_frame.restype = ctypes.c_int
    lib.glimmer_levels.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_void_p, ctypes.c_int]
    lib.glimmer_levels.restype = ctypes.c_int
    return lib


class Preview:
    """Animate one still in the editor with exactly the export's filter."""
    def __init__(self, image, text):
        from PySide6.QtGui import QImage
        self.source = image.convertToFormat(QImage.Format_RGBA8888)
        if self.source.bytesPerLine() != self.source.width() * 4:
            self.source = self.source.copy()
        self.frame = QImage(self.source.size(), QImage.Format_RGBA8888)
        self._lib = _library()
        self._ptr = self._lib.glimmer_create(text.encode('ascii'), self.source.width(), self.source.height())
        if not self._ptr:
            raise ValueError('Could not read the light list.')
        self.count = int(text.split('\n', 2)[1].split()[-1])
        self._levels = (ctypes.c_float * max(1, self.count))()

    def render(self, seconds):
        src = ctypes.c_char.from_buffer(self.source.bits())
        dst = ctypes.c_char.from_buffer(self.frame.bits())
        self._lib.glimmer_frame(self._ptr, ctypes.addressof(src), ctypes.addressof(dst), float(seconds))
        return self.frame

    def levels(self, seconds):
        """Brightness of each drawn light at a moment, 1 as painted, in score order."""
        n = self._lib.glimmer_levels(self._ptr, float(seconds), self._levels, self.count)
        return self._levels[:n]

    def close(self):
        if self._ptr:
            self._lib.glimmer_destroy(self._ptr)
            self._ptr = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
