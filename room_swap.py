"""Build a private, validated room for a proposed in-place object replacement."""
from copy import deepcopy
from pathlib import Path

import room_arrange
import room_data as data
import room_life
import room_models as models
import room_pillows as pillows
import room_stairs
import room_sofas
import room_surfaces as surfaces
import room_throws

# Objects built into a wall or fitted to a run keep their aperture or envelope.
FITTED = (*data.OPENINGS, *data.SHELVES, *surfaces.DECKS, 'curtains', 'blinds')
HANGING = ('pendant', 'chandelier', 'redlantern')
HEARTHS = ('fireplace', 'stove')
BUILT_IN_ONLY = (*data.OPENINGS, *HEARTHS, *surfaces.DECKS, *room_stairs.MODELS)


def imported_model(path, title, credit='', size=None, is_sofa=False, is_pillow=False):
    """Share import validation, units and ownership flags with ordinary placement."""
    import room_view
    data.glb_header(path)
    obj = dict(kind='glb', name=title.strip()[:100] or 'Model', power=1., color='#aba199',
               wall=-1, x=0, y=0, z=0, angle=0, path=str(path), credit=credit)
    mesh = room_view.imported(obj)
    dims = size or (mesh[1] if mesh else (1, 1, 1))
    factor = max(1, max(dims)/8)
    obj.update(zip('wdh', (max(.001, n/factor) for n in dims)))
    if is_sofa:
        obj['is_sofa'] = True
    elif is_pillow:
        obj['loose_pillow'] = True
    return obj


def library_group(obj):
    """Preselect a matching category, including for previously downloaded models."""
    kind = obj['kind']
    if kind == 'glb' and Path(obj['path']).stem.startswith('ABO-'):
        from room_catalog import catalog
        asin = Path(obj['path']).stem[4:]
        try:
            return next(m.group for m in catalog() if m.asin == asin)
        except (StopIteration, OSError, ValueError, EOFError, KeyError):
            pass
    if room_throws.sofa(obj):
        return 'Sofas'
    if pillows.loose(obj) or kind in ('rug', 'curtains'):
        return 'Rugs & textiles'
    if kind in ('plant', 'vase', 'urn') or models.MODELS.get(kind, ('', ''))[1] in ('Flowers', 'Plants'):
        return 'Planters & vases'
    if kind in ('mirror', 'art', 'clockcase'):
        return 'Art & mirrors'
    if kind in ('chair', 'diningchair', 'stool', 'bench'):
        return 'Chairs & stools'
    return {'Tables':'Tables & desks', 'Storage':'Storage', 'Lighting':'Lights',
            'Bedroom':'Beds'}.get(models.MODELS.get(kind, ('', ''))[1])


def choices(obj):
    """A library model with a known role can also return to the built-in range."""
    from room_alternatives import alternatives
    if obj['kind'] != 'glb':
        yield from alternatives(obj)
        return
    if pillows.loose(obj):
        group = ('pillow',)
    elif pillows.seating(obj):
        group = pillows.SEATS
    else:
        category = library_group(obj)
        group = [k for k in models.MODELS if category and library_group({'kind': k}) == category]
    for key in group:
        yield models.MODELS[key][0], key, {}


def replacement(old, choice, ceiling, keep_size=False):
    """Return one new instance, carrying only settings understood by its model."""
    label, kind, settings = choice
    source = old['kind']
    default_name = source != 'glb' and old['name'] in (
        models.MODELS[source][0], old.get('hearth_style'), old.get('window_style'))

    def carry(*keys):
        item.update({k: deepcopy(old[k]) for k in keys if k in old})

    if source == kind and kind != 'glb':
        item = deepcopy(old)
    elif source in room_life.FAMILY and kind in room_life.FAMILY:
        item = deepcopy(old)
        room_life.switch(item, kind)
    else:
        if kind == 'glb':
            item = deepcopy(settings)
            # Local files do not declare a seat or pillow role.
            if pillows.seating(old) and not pillows.loose(item):
                item['is_sofa'] = True
            elif pillows.loose(old) and not pillows.seating(item):
                item['loose_pillow'] = True
            if pillows.seating(item):
                carry('sofa_front', 'seat_height')
        else:
            item = data.model(kind, 0, 0)
        carry('x', 'y', 'z', 'angle', 'support', 'power')
        if source != 'glb' and not default_name:
            carry('name')
        if source in data.OPENINGS and kind in data.OPENINGS:
            carry('wall')
        if source in data.SHELVES and kind in data.SHELVES:
            carry('shelves', 'stocked', 'rows', 'empty', 'collection', 'seed', 'bay', 'finish')
        if source in HEARTHS and kind in HEARTHS:
            carry('fire')
            if kind == 'stove':
                item['h'] = max(.001, ceiling-old['z'])
        if source in room_stairs.MODELS and kind in room_stairs.MODELS:
            carry('h', 'steps', 'finish', *room_stairs.COLORS)
        if kind in surfaces.DECKS:
            carry('finish')
        if kind in data.UPHOLSTERED and old.get('textile')!=room_sofas.TEXTILES.get(source):
            carry('textile')
        if room_throws.sofa(item) and room_throws.sofa(old):
            carry(*room_throws.COLORS)
        if source in room_life.MODELS and kind in room_life.MODELS:
            carry('pace', 'phase', 'season', 'cues')
            if room_life.action(old) in room_life.ACTIONS[kind]:
                item['action'] = room_life.action(old)
            if 'cues' in item:
                item['cues'] = room_life.cues(item)
            room_life.resize(item, old['h']/models.MODELS[source][4])
        for key, (_, values) in data.DECOR.get(kind, {}).items():
            if key in data.DECOR.get(source, {}) and old.get(key) in values:
                carry(key)
        if source in FITTED and kind in FITTED:
            carry(*'wdh')
    if kind != 'glb':
        item.update(deepcopy(settings))
        if kind == 'rug' and 'w' in settings:
            import room_rug_styles
            if not item.get('rug_outline'):
                item.pop('rug_outline', None)
            if default_name or old.get('name') in room_rug_styles.DESIGNS:
                item['name'] = label
        if default_name and kind in ('window', 'fireplace'):
            item['name'] = label
    if keep_size:
        carry(*'wdh')
    if source=='glb' and pillows.seating(old) and kind in pillows.SEATS:
        facing = pillows.frame(old)
        item['angle'] = (facing['angle']+180)%360-180
        if keep_size:
            item.update(w=facing['w'],d=facing['d'])
    if source in HANGING and kind in HANGING and abs(old['z']+old['h']-ceiling) < .001:
        item['h'] = min(ceiling, item['h'])
        item['z'] = ceiling-item['h']
    if kind in pillows.SEATS:
        # Loose pillows already have their own indices. Do not spawn a new
        # default layout when the user reopens the document.
        item['pillows'] = 'None'
    return item


def preview(before, index, choice, keep_size=False):
    """Every trial starts at the same original. The accepted copy is the edit."""
    if not 0 <= index < len(before['objects']):
        raise ValueError('Select an object to swap.')
    old = before['objects'][index]
    item = replacement(old, choice, before['height'], keep_size)
    room = deepcopy(before)
    room['objects'][index] = item
    children = [o for o in room['objects'] if o.get('support', [-1])[0] == index]
    if children and not surfaces.usable(item):
        raise ValueError('This model has no supporting surface. Move or detach the items on top first.')
    if 'bay' in old and 'bay' not in item:
        raise ValueError('Detach this bay from the bookcase wall before using a freestanding model.')
    # A new finish or bookcase frame doesn't move an attachment point. Leave
    # hand-placed contents exactly where they were, including custom offsets.
    geometry_changed = any(old.get(key)!=item.get(key) for key in
                           ('w','d','h','z','incline','tilt','sofa_front','seat_height'))
    if geometry_changed or (old['kind'] != item['kind'] and item['kind'] not in data.SHELVES):
        if 'support' in item:
            surfaces.attach(room, item, *item['support'], item['x'], item['y'], fit=True)
        room_arrange.fit_runs(room, before)
        surfaces.follow(room, before)
    if 'rug' in data.DECOR:
        import room_rugs
        if item['kind']=='rug' and 'w' in choice[2] and 'support' not in item and not item['z']:
            if keep_size:
                room_rugs.check_position(room, item)
            else:
                room_rugs.fit_new(room, item)
        room_rugs.settle(room, before)
    return data.validate(room)
