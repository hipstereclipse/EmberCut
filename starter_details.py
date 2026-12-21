"""Clip-local finishing for the layered starter gallery.

Only immutable recipes live here. Each selection gets its own editable curves,
cue lists, floor settings and fire schedule, even when adding a scene twice.
"""

import scene_estates


# Scene plate, textile and fibre. Use the room's calibrated perspective,
# contact shadows and cutouts. Leave the original artwork on other floors.
RUGS = {
    'study': ('tabriz', 'wool'),
    'executive': ('weave_trellis', 'silk'),
    'shire': ('weave_border', 'wool'),
    'piano': ('scene_libraryhall', 'silk'),
    'aerie': ('weave_solid', 'wool'),
    'boathouse': ('weave_pinstripe', 'linen'),
    'manor': ('tartan', 'wool'),
    'noel': ('weave_kilim', 'wool'),
    'fjordlodge': ('lattice', 'wool'),
    'hacienda': ('indigo', 'linen'),
    'longhall': ('scene_tower', 'silk'),
    'dog': ('tartan', 'wool'),
}

# The usual animation resumes after each six-second action.
CUES = {
    **scene_estates.CUES,
    'bakery': {'kitchen-046': ((9, 'whistle'), (41, 'steam'))},
    'boathouse': {'tech-010': ((3, 'timer'), (9, 'flash'))},
    'captain': {'home-177': ((6, 'bearing'), (24, 'north'))},
    'coast': {'light-035': ((4, 'beacon'), (34, 'beacon'))},
    'executive': {'tech-001': ((6, 'tune'), (27, 'faulty'))},
    'inn': {'light-015': ((4, 'draft'), (16, 'snuff'))},
    'loft': {'tech-000': ((2, 'tune'), (33, 'faulty'), (39, 'tune'))},
    'newsroom': {'tech-013': ((8, 'flash'), (51, 'timer'), (57, 'flash'))},
    'parlor': {'home-137': ((4, 'window'), (23, 'shake'))},
    'dungeon': {'light-033': ((5, 'surge'), (37, 'faulty'))},
    'keep': {'light-012': ((7, 'draft'), (33, 'draft'))},
}

# Initial ignition, collapse, coals and cooling in seconds. Full flame takes
# the remaining length of the recording. Keep ignition editable even on a hot start.
BURNS = {
    'dungeon': (12, 39, 48, 21, True, 'wisp'),
    'fjordlodge': (18, 32, 61, 27, True, 'updraft'),
    'keep': (26, 51, 63, 31, True, 'draft'),
    'hacienda': (24, 45, 54, 19, False, 'wisp'),
    'longhall': (17, 28, 37, 16, False, 'smoulder'),
}

# Grade, focal point, peak zoom, light at rest and at the peak of the move.
LIGHT = {
    'dunes': ('Ember', .63, .45, 1.12, -.07, .035),
    'midtown': ('Frost', .51, .36, 1.08, .01, -.065),
    'bellagio': ('Matinée', .38, .47, 1.16, -.025, .045),
    'citadel': ('Grove', .52, .46, 1.19, .02, -.085),
    'montmartre': ('Velvet', .50, .35, 1.12, -.04, .03),
    'bulbs': ('Ember', .34, .54, 1.14, .01, -.06),
}

# Use the underlying architecture across variations of the same picture.
SPACES = {
    'Great hall': ('keep', 'dungeon', 'longhall', 'winterhall', 'musicroom', 'palazzo',
                   'chapel', 'elven', 'libraryhall', 'atrium', 'manor'),
    'Courtyard': ('jardin', 'hacienda', 'riad', 'conservatory'),
    'Cabin': ('fjordlodge', 'nordic', 'snowbarn', 'mariner', 'coast', 'chalet', 'crofter',
              'inn', 'noel', 'bakery', 'boathouse', 'shire', 'parlor', 'captain'),
}


def keywords(mix):
    key = mix.slug or mix.key
    yield 'spatial audio stereo'
    if key in RUGS:
        from rug_catalog import DESIGNS, WEAVES
        design, fibre = RUGS[key]
        yield 'rug carpet ' + fibre + ' ' + (DESIGNS.get(design) or WEAVES[design])
    if key in CUES:
        yield 'timed prop cues'
        for actions in CUES[key].values():
            yield ' '.join(action for _, action in actions)
    if key in BURNS:
        yield 'burn schedule collapse coals smoke firewood ' + BURNS[key][-1]
    if key in LIGHT:
        yield 'camera zoom pan keyframes color grade ' + LIGHT[key][0]


def _curve(length, first, peak):
    return [dict(time=t, value=v, ease='Smooth')
            for t, v in ((0., first), (length/2, peak), (length, first))]


def apply(mix, clips):
    key = mix.slug or mix.key
    base = clips[0]
    length = base['duration']
    beds = [c for c in clips if c['track'].startswith('A')]
    for bed in beds:
        bed['scene_id'] = base['scene_id']
    for clip in clips:
        if clip.get('outside'):
            clip['outside_scene'] = base['scene_id']
        actions = CUES.get(key, {}).get(clip.get('prop', '').removeprefix('atelier-'))
        if actions:
            clip['cues'] = [dict(start=t, duration=6., state=state) for t, state in actions]

    if mix.fire:
        insert = clips[2]
        space = next((name for name, plates in SPACES.items() if mix.key in plates), 'Study')
        # Keep the crackle near its grate. The exterior is wider and further away.
        pan = round((insert['x'] - .5)*.78, 3)
        beds[0].setdefault('spatial', dict(room=space, distance=.45, pan=pan))
        beds[1].setdefault('spatial', dict(room=space, distance=1.35, pan=-pan))
        beds[2].setdefault('spatial', dict(room=space, distance=.85, pan=pan*.4))
        if key in BURNS:
            ignite, collapse, coals, cool, hot, smoke = BURNS[key]
            insert['burn'] = dict(enabled=True, wood=mix.fire.wood, end='embers',
                                  ignite=ignite, blaze=length-ignite-collapse-coals-cool,
                                  collapse=collapse, coals=coals, cool=cool, skip_ignite=hot,
                                  smolder=0 if hot else 2, intensity=1., smoke=smoke,
                                  density=.18, break_volume=.68, sound=True, extend=True)
    else:
        space = 'Cabin' if key.endswith('kitchen') else 'Courtyard' if key.endswith('bath') else 'Dry'
        beds[0].setdefault('spatial', dict(room=space, distance=.3, pan=-.12))
        beds[1].setdefault('spatial', dict(room=space, distance=1.1, pan=.16))

    if key in RUGS:
        import rug
        design, material = RUGS[key]
        base['rug'] = dict(rug.select_design(base, design), material=material)
    if key in LIGHT:
        import color_grade
        look, x, y, zoom, low, high = LIGHT[key]
        base['color_grade'] = dict(color_grade.LOOKS[look], strength=32)
        base['keyframes'] = dict(zoom=_curve(length, 1., zoom),
                                 brightness=_curve(length, low, high))
        for channel, focus in (('focus_x', x), ('focus_y', y)):
            if focus != .5:
                base['keyframes'][channel] = _curve(length, .5, focus)
        beds[1]['keyframes'] = dict(gain=_curve(length, .64, 1.08), pan=_curve(length, .24, -.23))
