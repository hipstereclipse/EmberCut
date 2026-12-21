"""Individual fittings for the original room layouts. Never applied to saved rooms."""
from copy import deepcopy

import room_models
import room_rug_styles
import room_rugs


# Matching frame patterns across the windows of a room. Leave plain
# casements in the rooms that need them, including the empty floor plans.
_WINDOWS = {
    'Georgian': 'yuletide stocking morning inkfire writer suite match harvest',
    'Picture': 'silver skyline whiteout coast lagoon solstice belvedere trail sunny loft',
    'Prairie': 'woodland listening glasshouse vinyl fireplace tabby stillness',
    'Diamond lattice': 'halloween haunted abbey banquet storybook apothecary scriptorium',
    'Fanlight': 'valentine sugarplum foyer birthday hanukkah concierge easter',
    'Double-hung': 'retreat beacon bakery lesson florist breakfast',
}
FRAMES = {key: style for style, keys in _WINDOWS.items() for key in keys.split()}

# One selection per composition, including a few rugs borrowed from the
# photographic collection. A cut follows the existing furniture footprint.
TEXTILES = {
    'yuletide': 'Highland wool', 'stocking': 'scene_noel', 'woodland': 'Braided oval',
    'silver': 'Cloud bouclé', 'sugarplum': 'savon', 'banquet': 'scene_longhall',
    'halloween': 'Midnight silk', 'haunted': 'scene_tower', 'patrick': 'Juniper scallop',
    'thanksgiving': 'Saffron kilim', 'kwanzaa': 'Cochineal', 'lunar': 'scene_riad',
    'hanukkah': 'Lagoon lattice', 'newyear': 'Midnight silk', 'valentine': 'Garnet round',
    'eid': 'scene_jardin', 'ramadan': 'Indigo lattice', 'diwali': 'Cypress',
    'fireplace': 'scene_chalet', 'retreat': 'Highland wool', 'harvest': 'Saffron kilim',
    'lagoon': 'Lagoon lattice', 'coast': 'Harbour linen', 'tea': 'scene_ryokan',
    'glasshouse': 'Braided oval', 'skyline': 'Fawn hide', 'listening': 'scene_loft',
    'match': 'Cypress', 'morning': 'Braided oval', 'solstice': 'Oatmeal',
    'tabby': 'Highland wool', 'sunny': 'Cloud bouclé', 'foxhide': 'scene_studio',
    'orchard': 'Juniper scallop', 'inkfire': 'scene_libraryhall', 'whiteout': 'Atlas wool',
    'gambit': 'scene_manor', 'concierge': 'Garnet round', 'beacon': 'Coastal linen',
    'astronomer': 'Midnight silk', 'apothecary': 'scene_study', 'vinyl': 'Indigo lattice',
    'writer': 'scene_tea', 'collector': 'scene_captain', 'loft': 'scene_aerie',
}

# The animated insert needs a clear view of the firebox. Each of these
# layouts has a camera with a tested sight line, including the stove shots.
HEARTHS = {
    'yuletide': ('Regency limestone', 'cherry'), 'stocking': ('Ranch house', 'birch'),
    'halloween': ('Barley twist', 'oak'), 'patrick': ('London stock', 'oak'),
    'fireplace': ('Foundry brick', 'cedar'), 'inkfire': ('Barley twist', 'hickory'),
    'whiteout': ('Plaster & oak', 'pine'), 'gambit': ('Painted craftsman', 'oak'),
    'concierge': ('Deco sunburst', 'cherry'), 'beacon': ('Lagoon tile arch', 'cedar'),
    'tabby': ('Oak & tile hearth', 'birch'), 'thanksgiving': ('Fieldstone hearth', 'hickory'),
    'kwanzaa': ('Prairie walnut', 'cherry'), 'lunar': ('Slate hearth', 'pine'),
    'abbey': ('Regency limestone', 'oak'), 'banquet': ('Barley twist', 'oak'),
    'woodland': (None, 'pine'), 'trail': (None, 'cedar'),
    'harvest': (None, 'hickory'), 'retreat': (None, 'birch'),
}

# Use a shorter apron where the original rug runs close to the firebox.
_APRONS = {'patrick': 'Stone slab', 'fireplace': 'Stone slab', 'tabby': 'Flush'}


def apply(room, key):
    """Finish construction before expanding the individual pillows and links."""
    if key in TEXTILES:
        textile = TEXTILES[key]
        rug = next(o for o in room['objects'] if o['kind']=='rug')
        if textile in room_rug_styles.DESIGNS:
            before = deepcopy(room)
            room_rug_styles.dress(rug, textile)
            room_rugs.settle(room, before)
        else:
            room_rugs.dress(rug, textile)
    for obj in room['objects']:
        if obj['kind']=='window' and key in FRAMES:
            obj['window_style'] = FRAMES[key]
        if obj['kind'] in ('window','fireplace'):
            style = obj.get('window_style') or obj.get('hearth_style')
            if style and obj['name']==room_models.MODELS[obj['kind']][0]:
                obj['name'] = style
        if obj['kind'] in ('fireplace','stove') and key in HEARTHS:
            style, wood = HEARTHS[key]
            if style:
                obj.update(name=style, hearth_style=style, color=room_models.HEARTH_COLORS[style])
                if key in _APRONS:
                    obj['hearth_base'] = _APRONS[key]
            room['fire_loop'] = True
            obj['fire'] = dict(wood=wood)
            if key == 'halloween':
                obj['fire'].update(flame_color='violet', color_strength=.63)
            if key in ('fireplace','retreat'):
                # A complete miniature burn within the builder's default 12 s shot.
                obj['fire']['burn'] = dict(enabled=True, wood=wood, end='embers',
                    ignite=2, blaze=4, collapse=2, coals=2.5, cool=1.5, skip_ignite=key=='fireplace',
                    sound=True, break_volume=.55, smoke='wisp', density=.12)
