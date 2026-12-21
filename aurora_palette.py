"""Built aurora palettes, shared by Scene studio and the classic window rooms.

A palette arranges up to four colours left to right along the foreground
curtain and up to four along the dimmer background curtain, like the field
and trim of a rug. The crown tints the high rays. Flow moves the colours
along both sheets a whole number of times per 16-second loop, so the loop
stays seamless.

Settings store the preset index as ``aurora``. Only the Custom entry also
stores ``aurora_colors``: dict(front=[...], back=[...], crown='#rrggbb', flow=0).
"""
import re

STOPS = 4
FLOWS = ('Fixed', 'Drift', 'Flow')
CUSTOM = 'Custom'

# Foreground colours, background colours, crown and flow.
PRESETS = {
    # The first three match the original single-colour lights exactly and
    # keep their native fast path.
    'Emerald': (('#4aff8f',), ('#4aff8f',), '#8238d1', 0),
    'Violet': (('#c44fff',), ('#c44fff',), '#fc3085', 0),
    'Ice blue': (('#21c2ff',), ('#21c2ff',), '#3d3df2', 0),
    'Emerald & rose': (('#3dff8a', '#5effb6'), ('#ff4f9a',), '#b03cff', 0),
    'Teal & amethyst': (('#2effc8', '#2ec8ff'), ('#9b5bff', '#d65bff'), '#d14aff', 1),
    'Polar spectrum': (('#3dff8a', '#2ee6ff', '#8a5bff', '#ff4fb8'), ('#ff4fb8', '#3dff8a'), '#ff3d6e', 1),
    'Solar storm': (('#6dff4a', '#ffd84a', '#ff4a5a'), ('#ff3d7a', '#a64aff'), '#ff2a2a', 1),
}
NAMES = ('Off', *PRESETS, CUSTOM)
CUSTOM_INDEX = len(NAMES) - 1
# Indices the renderers draw without a transmitted palette.
BUILT_IN = (1, 2, 3)

_HEX = re.compile(r'#[0-9a-fA-F]{6}')


def _color(value):
    return value.lower() if isinstance(value, str) and _HEX.fullmatch(value) else None


def _stops(values):
    if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= STOPS:
        return None
    colors = [_color(v) for v in values]
    return None if None in colors else colors


def normalize(raw):
    """Return a clean palette dict, or None when anything is missing or invalid."""
    if not isinstance(raw, dict):
        return None
    front, back, crown = _stops(raw.get('front')), _stops(raw.get('back')), _color(raw.get('crown'))
    flow = raw.get('flow', 0)
    if not (front and back and crown) or type(flow) is not int or not 0 <= flow < len(FLOWS):
        return None
    return dict(front=front, back=back, crown=crown, flow=flow)


def preset(name):
    front, back, crown, flow = PRESETS[name]
    return dict(front=list(front), back=list(back), crown=crown, flow=flow)


def spec(index, raw=None):
    """The palette an aurora setting draws, or None when the aurora is off."""
    if type(index) is not int or not 0 < index < len(NAMES):
        return None
    if index == CUSTOM_INDEX:
        return normalize(raw) or preset('Emerald')
    return preset(NAMES[index])


def match(palette):
    """The preset index with exactly these colours, otherwise Custom."""
    palette = normalize(palette)
    for i, name in enumerate(NAMES[1:-1], 1):
        if palette == preset(name):
            return i
    return CUSTOM_INDEX


def _rgb(color):
    return tuple(int(color[i:i+2], 16)/255 for i in (1, 3, 5))


def native(index, raw=None):
    """Thirty numbers for the renderers, or None for off and the built-in three."""
    if index in BUILT_IN:
        return None
    palette = spec(index, raw)
    if palette is None:
        return None
    values = []
    for stops in (palette['front'], palette['back']):
        values.append(float(len(stops)))
        for i in range(STOPS):
            values.extend(_rgb(stops[min(i, len(stops)-1)]))
    values.extend(_rgb(palette['crown']))
    values.append(float(palette['flow']))
    return tuple(round(v, 4) for v in values)


def argument(values):
    """A single argv token for the window composer."""
    return ','.join(f'{v:g}' for v in values)


def gradient(palette, layer='front'):
    """Colour positions for drawing a strip in the editor."""
    stops = palette[layer]
    if len(stops) == 1:
        return [(0., stops[0]), (1., stops[0])]
    return [(i/(len(stops)-1), c) for i, c in enumerate(stops)]
