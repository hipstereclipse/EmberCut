"""Data-only hearth settings for room files, also readable inside Blender.

Importing the standard scene editor pulls in Qt through the prop library.
Keep the room format independent of Qt and the local media installation.
"""
from copy import deepcopy


WOODS = ('oak', 'birch', 'pine', 'hickory', 'cherry', 'cedar')
FUELS = (*WOODS, 'embers', 'empty')
COLORS = ('natural', 'blue', 'green', 'violet', 'crimson', 'aurora')
_PHASES = ('ignite', 'blaze', 'collapse', 'coals', 'cool')
_LOOK = {'wood', 'flame_color', 'color_strength'}
_BURN = _LOOK.union(_PHASES, ('smolder', 'intensity', 'sound', 'break_volume', 'end',
                              'enabled', 'skip_ignite', 'extend', 'smoke', 'density'))


def _number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f'Expected a fire setting between {low:g} and {high:g}.')


def _look(data):
    if data.get('flame_color', 'natural') not in COLORS:
        raise ValueError('Choose a flame color.')
    _number(data.get('color_strength', 1), 0, 1)


def validate(settings):
    """Only relative adjustments belong here. The camera supplies the projection."""
    if not isinstance(settings, dict) or settings.keys() - _LOOK - {'burn', 'fire_fit'}:
        raise ValueError('Invalid 3D fire settings.')
    if 'fire_fit' in settings:
        import fire_fit
        fire_fit.validate(settings['fire_fit'])
    if settings.get('wood', 'oak') not in FUELS:
        raise ValueError('Choose firewood, embers or an unlit hearth.')
    _look(settings)
    burn = settings.get('burn', {})
    if not isinstance(burn, dict) or burn.keys() - _BURN:
        raise ValueError('Invalid room burn schedule.')
    if not burn:
        return
    if burn.get('wood') not in WOODS or burn.get('end', 'embers') not in ('cold', 'embers'):
        raise ValueError('Choose firewood and a finish for the burn.')
    _look(burn)
    for key in _PHASES:
        value = burn.get(key)
        if type(value) not in (int, float) or not 0 < value <= 43200:
            raise ValueError('Each burn phase needs a positive duration.')
    if sum(burn[key] for key in _PHASES) > 43200.0005:
        raise ValueError('Fire schedule exceeds 12 hours.')
    smolder = burn.get('smolder', 0)
    if type(smolder) not in (int, float) or not 0 <= smolder < burn['ignite']:
        raise ValueError('Smolder must end before ignition finishes.')
    _number(burn.get('intensity', 1), .1, 1.5)
    _number(burn.get('break_volume', 1), 0, 1.5)
    _number(burn.get('density', 0), 0, 1)
    if burn.get('smoke', 'none') not in ('none', 'wisp', 'draft', 'billow', 'updraft', 'smoulder'):
        raise ValueError('Choose a smoke style.')
    for key in ('enabled', 'skip_ignite', 'extend', 'sound'):
        if key in burn and type(burn[key]) is not bool:
            raise ValueError('Invalid fire schedule option.')


def settings(obj):
    """Return a private copy with the original oak loop for older rooms."""
    raw = obj.get('fire', {})
    validate(raw)
    fire = dict(wood='oak', flame_color='natural', color_strength=1.)
    fire.update(deepcopy(raw))
    burn = fire.pop('burn', None)
    if burn and burn.get('enabled', True):
        # A scheduled fire keeps its look when switched back to a steady loop.
        for key in _LOOK:
            fire[key] = burn.setdefault(key, fire[key])
        fire['burn'] = burn
    return fire
