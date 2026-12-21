"""Parametric furniture in local metres, shared by the planner and Cycles.

Models rest on z=0, face -Y, and are centred in X and Y. The original gallery
and exterior balcony put the walking surface at z=0, with supports below. Door and
window origins sit on the interior face of the wall, at the cutout base.
The placement view uses a reduced parts list. Small details and trims are
reserved for the final render.
"""
from functools import lru_cache
from math import asin, atan2, cos, degrees, exp, hypot, radians, sin, sqrt, tau
from random import Random

import room_balconies
import room_chandelier
import room_heritage
import room_holidays
import room_stairs
import room_shelving
import room_pillows
import room_throws
import room_sofas
import room_mantels
import room_tree
import room_rugs
import room_life


# Label, group, width, depth, height and editable finish.
MODELS = {
    'window': ('Casement', 'Structure', 2.2, .16, 1.8, '#eee6d7'),
    'door': ('Panel door', 'Structure', 1., .16, 2.2, '#7e4a31'),
    'glassdoor': ('French doors', 'Structure', 1.8, .16, 2.46, '#664637'),
    'opening': ('Open doorway', 'Structure', 1.4, .16, 2.4, '#eadcca'),
    'gallery': ('Library gallery', 'Structure', 3.6, 1.22, 1.22, '#6f432c'),
    'balcony': ('Balcony', 'Structure', 3.6, 1.55, 1.22, '#74503c'),
    'curtains': ('Linen curtains', 'Structure', 4.02, .4, 2.82, '#d8cabc'),
    'blinds': ('Venetian blinds', 'Structure', 2.2, .1, 1.8, '#ae8053'),
    'fireplace': ('Marble hearth', 'Structure', 1.86, .76, 1.34, room_mantels.STYLES['Marble hearth'][0]),
    'stove': ('Wood stove', 'Structure', .86, .82, 2.8, '#545c5d'),
    'sofa': ('Cove sofa', 'Seating', 2.36, .96, .89, '#d6c5ad'),
    'loveseat': ('Elm loveseat', 'Seating', 1.61, .94, .89, '#758774'),
    'loft': ('Loft sofa', 'Seating', 2.47, .98, .83, '#475365'),
    'chair': ('Club chair', 'Seating', .94, .94, .88, '#a65a35'),
    'bench': ('Channel bench', 'Seating', 1.42, .51, .46, '#809185'),
    'stool': ('Drum pouf', 'Seating', .55, .55, .4, '#bc764c'),
    'diningchair': ('Spindle chair', 'Seating', .51, .54, .88, '#a97849'),
    'table': ('Oval coffee table', 'Tables', 1.26, .69, .39, '#855334'),
    'side': ('Fluted pedestal', 'Tables', .5, .5, .51, '#977050'),
    'dining': ('Dining table', 'Tables', 1.9, .9, .76, '#a97849'),
    'desk': ('Writing desk', 'Tables', 1.36, .64, .75, '#75452e'),
    'island': ('Kitchen island', 'Tables', 2.08, .95, .92, '#52695f'),
    'shelf': ('Home library', 'Storage', 1.32, .38, 2.24, '#73462f'),
    'ladder': ('Rail ladder', 'Storage', .55, .72, 3.35, '#a86936'),
    'globe': ('Antique globe', 'Study', .41, .38, .54, '#537d78'),
    'blackboard': ('Blackboard', 'Study', 1.74, .105, 1.16, '#855638'),
    'atlas': ('Open atlas', 'Study', .43, .29, .047, '#875033'),
    'inkwell': ('Quill & ink', 'Study', .23, .145, .306, '#76482b'),
    'console': ('Tambour console', 'Storage', 1.74, .45, .73, '#9a6342'),
    'chest': ('Linen chest', 'Storage', 1.06, .49, .94, '#4f635e'),
    'bed': ('Linen bed', 'Bedroom', 1.88, 2.19, 1.15, '#53736f'),
    'lamp': ('Reading lamp', 'Lighting', .47, .47, 1.68, '#f7d693'),
    'tablelamp': ('Ceramic lamp', 'Lighting', .34, .34, .53, '#488481'),
    'pendant': ('Opal pendant', 'Lighting', .43, .43, .82, '#bea062'),
    'candle': ('Pillar candle', 'Lighting', .16, .16, .24, '#f2d49a'),
    'rug': ('Area rug', 'Décor', 2.85, 1.96, .018, '#c6aa87'),
    'plant': ('Bird of paradise', 'Décor', 1.02, .96, 1.57, '#ae633e'),
    'pillow': ('Throw pillow', 'Décor', .48, .46, .181, '#b36449'),
    'vase': ('Stoneware vase', 'Décor', .24, .24, .35, '#cdc19c'),
    'books': ('Collected volumes', 'Décor', .31, .23, .12, '#9f4d36'),
    'art': ('Framed landscape', 'Décor', 1.14, .055, .78, '#693f2c'),
    'mirror': ('Round mirror', 'Décor', .87, .055, .87, '#cfa359'),
    'screen': ('Folding screen', 'Décor', 1.59, .29, 1.86, '#895434'),
}

# Usable tops in local coordinates. Multiply by the instance's vertical scale.
SURFACES = {key: MODELS[key][4] for key in (
    'table', 'side', 'desk', 'dining', 'island', 'console', 'chest', 'shelf',
    'books', 'fireplace', 'bench', 'stool',
)}
SURFACES.update(gallery=0., balcony=0., diningchair=.46)
MODELS.update(room_stairs.MODELS)
MODELS.update(room_balconies.MODELS)
MODELS.update(room_chandelier.MODELS)
SURFACES.update(dict.fromkeys(room_balconies.MODELS,room_balconies.DECK))
MODELS.update(room_shelving.MODELS)
MODELS.update(room_heritage.MODELS)
MODELS.update(room_sofas.MODELS)
MODELS.update(room_tree.MODELS)
MODELS.update(room_holidays.MODELS)
MODELS.update(room_life.MODELS)
SURFACES.update(room_heritage.SURFACES)
SHELVES = ('shelf', *room_shelving.MODELS)
UPHOLSTERED = (*room_pillows.SEATS, 'pillow', 'bench', 'stool')
FABRICS = {'fabric': 'Linen', 'velvet': 'Velvet', 'leather': 'Leather', 'boucle': 'Bouclé'}
WINDOW_STYLES = ('Casement', 'Picture', 'Double-hung', 'Georgian', 'Prairie', 'Fanlight', 'Diamond lattice')
HEARTH_COLORS = {name: style[0] for name, style in room_mantels.STYLES.items()}
HEARTH_STYLES = tuple(HEARTH_COLORS)
DECOR = dict.fromkeys(room_throws.SOFAS, room_throws.OPTIONS)
DECOR['window'] = {'window_style': ('Window style', WINDOW_STYLES)}
DECOR.update(glb=room_throws.IMPORTED, tree=room_tree.OPTIONS, rug=room_rugs.OPTIONS)
DECOR['fireplace'] = {'hearth_style': ('Surround', HEARTH_STYLES),
                      'hearth_shelf': ('Shelf', room_mantels.shelves.SHELVES),
                      'hearth_base': ('Hearth', tuple(room_mantels.BASES)),
                      'hearth_lining': ('Firebox lining', room_mantels.linings.LININGS),
                      'hearth_grate': ('Grate', room_mantels.GRATES)}
DECOR.update(room_stairs.OPTIONS)
DECOR.update(dict.fromkeys(room_balconies.MODELS,room_balconies.OPTIONS))


def local_dimensions(obj):
    """Unscaled geometry dimensions, including models cut to fit the instance."""
    kind = obj['kind']
    if kind in ('pillow', 'glb'):
        return tuple(obj[k] for k in 'wdh')
    w,d,h = MODELS[kind][2:5]
    if kind=='chandelier':
        return w,d,max(room_chandelier.MIN_DROP,obj['h'])
    return w,d,obj['h'] if kind in room_stairs.MODELS else h


def decor_options(obj):
    """Stable, hashable settings for both renderers, including older documents."""
    kind = obj['kind']
    settings = {k:obj.get(k,choices[0]) for k,(_,choices) in DECOR.get(kind,{}).items()}
    if kind=='fireplace':
        settings.update({k:obj[k] for k in room_mantels.TINTS if k in obj})
    if kind in ('fireplace','stove') and obj.get('live_grate'):
        settings['live_grate'] = True
    if kind in room_stairs.MODELS:
        rise = obj['h']-room_stairs.GUARD
        settings.update(rise=rise,steps=obj.get('steps',room_stairs.automatic_steps(rise)))
        settings.update({k:obj.get(k,v) for k,v in room_stairs.COLORS.items()})
    if kind=='chandelier':
        settings['drop'] = local_dimensions(obj)[2]
    if room_throws.sofa(obj):
        settings.update({k:obj.get(k,v) for k,v in room_throws.COLORS.items()})
    if kind == 'rug':
        settings['rug_trim']=obj.get('rug_trim',room_rugs.TRIM)
        if 'rug_outline' in obj:
            settings['rug_outline']=tuple(map(tuple,obj['rug_outline']))
    if kind == 'pillow':
        settings.update(cut=room_pillows.settings(obj), trim=obj.get('trim',room_pillows.TRIM))
    if kind in UPHOLSTERED and obj.get('textile','fabric')!='fabric':
        settings['textile']=obj['textile']
    return tuple(settings.items())


def shelf_levels(count):
    """Local shelf-top elevations. Keep the original six-row bookcase by default."""
    if type(count) is not int or not 0 <= count <= 24:
        raise ValueError('Choose 1 to 24 shelves or 0 for the default.')
    count = count or 6
    pitch = (2.071 + min(.029, .21/count))/count
    return tuple(.109+i*pitch for i in range(count))


# Position, radiant power in watts, tint and radius in metres.
LIGHTS = {
    **room_chandelier.LIGHTS,
    **room_tree.LIGHTS,
    **room_holidays.LIGHTS,
    'fireplace': ((0, -.17, .53), 56, '#ff8033', .21),
    'stove': ((0, -.148, .512), 22, '#ff8d38', .103),
    'lamp': ((0, 0, 1.475), 36, '#ffdb9b', .135),
    'tablelamp': ((0, 0, .415), 18, '#ffcc8e', .09),
    'pendant': ((0, 0, .18), 48, '#ffe4b9', .135),
    'candle': ((0, 0, .215), 2.2, '#ffae55', .021),
}


BRASS = '#bc9053'
IRON = '#302c2c'
WALNUT = '#633e2b'
LINEN = '#ebe1ce'
INK = '#343739'
PINE = '#3b5551'
CLAY = '#b36040'
BOOK_CLOTH = (PINE, CLAY, '#635452', LINEN, '#414859', '#ad854d', '#6a3235')


@lru_cache(maxsize=128)
def parts(kind, color=None, detail=False, shelves=0, stocked=True, spin=0, empty=(), rows=(), seed=0,
          decor=()):
    """Return immutable (shape, centre, dimensions, tint, material, XYZ
    rotation in degrees, edge radius, top/base radius ratio) records.
    Dimensions are full extents before rotation and taper.
    """
    color = color or MODELS[kind][-1]
    if kind in room_life.MODELS:
        w,d,h=MODELS[kind][2:5]
        return ((kind,(0,0,h*.5),(w,d,h),color,'organic',(0,0,0),0.,1.),)
    model = _Model(detail)
    if kind in SHELVES:
        room_shelving.build(model, kind, color, shelves, stocked, empty, rows, seed)
    elif kind == 'window':
        _opening(model, kind, color, dict(decor).get('window_style', WINDOW_STYLES[0]))
    elif kind in room_stairs.MODELS:
        room_stairs.build(model,kind,color,dict(decor))
    elif kind in room_balconies.MODELS:
        room_balconies.build(model,kind,color,dict(decor))
    elif kind=='chandelier':
        room_chandelier.build(model,kind,color,dict(decor))
    elif kind == 'rug':
        _rug(model,color,dict(decor))
    elif kind == 'tree':
        room_tree.build(model, kind, color, dict(decor))
    elif kind in room_holidays.MODELS:
        room_holidays.build(model, kind, color)
    elif kind in room_sofas.MODELS:
        room_sofas.build(model,kind,color)
    elif kind in room_pillows.SEATS:
        _lounge(model, kind, color)
    elif kind in room_heritage.MODELS:
        room_heritage.build(model, kind, color)
    elif kind == 'fireplace':
        _hearth(model, color, dict(decor))
    elif kind == 'stove':
        _stove(model, color, dict(decor).get('live_grate', False))
    elif kind == 'globe':
        _globe(model, color, spin)
    else:
        _BUILD[kind](model, kind, color)
    if kind in UPHOLSTERED and decor:
        textile = dict(decor).get('textile', 'fabric')
        if textile != 'fabric':
            for i, part in enumerate(model.items):
                if part[4] == 'fabric':
                    model.items[i] = (*part[:4], textile, *part[5:])
    return tuple(model.items)


class _Model:
    def __init__(self, detail):
        self.detail = detail
        self.items = []

    def box(self, x, y, z, w, d, h, color, surface='wood', bevel=.004, rot=(0, 0, 0)):
        self.items.append(('box', (x, y, z), (w, d, h), color, surface, rot,
                           min(bevel, .48 * min(w, d, h)), 1.))

    def oval(self, x, y, z, w, d, h, color, surface, rot=(0, 0, 0)):
        self.items.append(('sphere', (x, y, z), (w, d, h), color, surface, rot, 0., 1.))

    def drum(self, x, y, z, w, d, h, color, surface='wood', taper=1., bevel=.002,
             rot=(0, 0, 0)):
        self.items.append(('cylinder', (x, y, z), (w, d, h), color, surface, rot,
                           min(bevel, .42 * min(w, d, h)), taper))

    def rod(self, start, end, diameter, color, surface='wood', taper=1.):
        """A turned spindle between any two points, tapered at the end."""
        dx, dy, dz = (b - a for a, b in zip(start, end))
        centre = [(a + b) / 2 for a, b in zip(start, end)]
        length = hypot(dx, dy, dz)
        angles = (0, degrees(atan2(hypot(dx, dy), dz)), degrees(atan2(dy, dx)))
        self.drum(*centre, diameter, diameter, length, color, surface, taper, rot=angles)

    def feet(self, x, y, height, color=WALNUT, splay=.025, width=.043):
        for side in (-1, 1):
            for front in (-1, 1):
                start = (side * x, front * y, .012 if self.detail else 0)
                end = (side * (x - splay), front * (y - splay), height)
                self.rod(start, end, width, color, taper=1.42)
                if self.detail:
                    self.drum(*start[:2], .012, width * 1.1, width * 1.1, .024, BRASS, 'metal')

    def pull(self, x, y, z, width):
        self.rod((x - width/2, y, z), (x + width/2, y, z), .014, BRASS, 'metal')
        if self.detail:
            for side in (-1, 1):
                self.drum(x + side * width * .36, y + .017, z,
                          .01, .01, .04, BRASS, 'metal', rot=(90, 0, 0))

    def cushion(self, x, y, z, w, d, h, color, rot=(0,0,0)):
        self.items.append(('cushion', (x,y,z), (w,d,h), color, 'fabric', rot, 0., 1.))
        if d < h and h > .47 and w > .56:
            # Upholstered button heads sit in the pulled recesses.
            angle = radians(rot[0])
            thread = '#' + ''.join(f'{round(c*.84):02x}' for c in bytes.fromhex(color[1:]))
            for sign in (-1, 1):
                self.drum(x+sign*w*.21, y-.091*cos(angle), z-.091*sin(angle), .031, .031, .015,
                          thread, 'fabric', bevel=.006, rot=(90+rot[0], 0, 0))

    def piping(self, x, y, z, width, depth, radius, color, pitch=0):
        """Follow the radiused outer seam of an upholstered cushion."""
        if not self.detail:
            return
        pitch = radians(pitch)
        ring = []
        for corner, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            for step in range(6):
                theta = (corner + step/5) * tau/4
                u = sx*(width/2-radius) + radius*cos(theta)
                v = sy*(depth/2-radius) + radius*sin(theta)
                ring.append((x+u, y+v*cos(pitch), z+v*sin(pitch)))
        for start, end in zip(ring, ring[1:] + ring[:1]):
            self.rod(start, end, .007, color, 'fabric')


def _window_sash(m, style, color):
    """Fit alternate sashes inside the same reveal, leaving the glass plane clear."""
    # The clear pane spans x = ±.99 and z = .10 to 1.69.
    for side in (-1, 1):
        m.box(side*1.01, .072, .895, .042, .09, 1.60, color)
        m.box(0, .072, .895+side*.815, 2.06, .09, .042, color)
        if m.detail:
            m.box(side*.993, .031, .895, .016, .023, 1.59, color)
            m.box(0, .031, .895+side*.798, 1.99, .023, .016, color)

    if style in ('Double-hung', 'Georgian'):
        m.box(0, .066, .895, 1.99, .098, .078, color)
        m.box(0, .017, .925, 1.99, .026, .024, color)
        m.box(0, .006, .887, .11, .024, .041, BRASS, 'metal')
        m.drum(0, -.012, .887, .026, .026, .028, BRASS, 'metal', rot=(90,0,0))
        m.rod((0, -.026, .887), (.072, -.026, .893), .015, BRASS, 'metal')
        if style == 'Georgian':
            for side in (-1, 1):
                m.box(side*.33, .071, .895, .032, .062, 1.59, color)
                m.box(0, .071, .895+side*.416, 1.99, .054, .032, color)
    elif style == 'Prairie':
        for side in (-1, 1):
            for inset in (.19, .25):
                m.box(side*(.99-inset), .07, .895, .025, .052, 1.59, color)
                m.box(0, .07, .895+side*(.795-inset), 1.99, .044, .025, color)
            for end in (-1, 1):
                m.box(side*.77, .057, .895+end*.575, .061, .042, .061, BRASS, 'metal')
    elif style == 'Fanlight':
        m.box(0, .07, 1.12, 1.99, .086, .063, color)
        for side in (-1, 1):
            m.box(side*.56, .07, .61, .056, .081, 1.02, color)
        # Elliptical arch with a central boss and seven radiating glazing bars.
        count = 48 if m.detail else 24
        for i in range(count+1):
            angle = i*tau/(2*count)
            point = (.98*cos(angle), .07, 1.12+.56*sin(angle))
            if i:
                m.rod(previous, point, .04, color)
            if 0 < i < count and i % (count//8) == 0:
                m.rod((0, .07, 1.12), point, .028, color)
            previous = point
        m.drum(0, .057, 1.12, .18, .18, .078, color, rot=(90,0,0))
        m.drum(0, .014, 1.12, .098, .098, .022, BRASS, 'metal', rot=(90,0,0))
    elif style == 'Diamond lattice':
        # Clip each continuous strip of lead to an eight-by-six grid.
        for side in (-1, 1):
            for diagonal in range(1, 14, 2):
                ends = [(side*(i/8-.5)*1.98, .07, .10+(diagonal-i)*1.59/6)
                        for i in (max(0, diagonal-6), min(8, diagonal))]
                m.rod(*ends, .018, IRON, 'metal')
        m.box(0, .071, .895, .062, .094, 1.59, color)


def _opening(m, kind, color, window_style='Casement'):
    """Recessed reveals, interior casings, sash or raised door panels."""
    _, _, w, d, h, _ = MODELS[kind]
    window = kind == 'window'
    m.box(0, .08, h-.035, w, d, .07, color)
    m.box(0, -.016, h+.025, w+.14, .035, .08, color)
    for side in (-1, 1):
        m.box(side*(w/2-.035), .08, h/2, .07, d, h, color)
        m.box(side*(w/2+.025), -.016, h/2, .08, .035, h, color)
        if m.detail:
            for offset in (-.005, .052):
                m.box(side*(w/2+offset), -.036, h/2, .013, .012, h, color)
    # A stepped architrave with bead, shadow line and a capped head.
    m.box(0, -.036, h+.052, w+.12, .012, .013, color)
    m.box(0, -.024, h+.069, w+.16, .053, .013, color)
    for side in (-1,1):
        m.box(side*(w/2+.061), -.03, h/2+.008, .013, .02, h+.016, color)
        m.box(side*(w/2-.023), .009, h/2, .019, .028, h, _tone(color,.83))
        if not window:
            m.box(side*(w/2+.023), -.022, .074, .092, .048, .148, color)
    if kind == 'opening':
        # The second casing finishes the reveal on the adjoining room's side.
        m.box(0, .175, h+.025, w+.14, .03, .08, color)
        for side in (-1, 1):
            m.box(side*(w/2+.025), .175, h/2, .08, .03, h, color)
        return
    if kind == 'glassdoor':
        m.box(0, .08, .009, w-.14, .16, .018, BRASS, 'metal')
        for side in (-1, 1):
            x = .415*side
            for offset in (-.376, .376):
                m.box(x+offset, .044, 1.204, .076, .066, 2.372, color)
            m.box(x, .044, .109, .762, .064, .182, color)
            m.box(x, .044, 2.339, .762, .064, .102, color)
            m.box(x, .058, 1.242, .024, .038, 2.096, color)
            for z in (.715, 1.241, 1.767):
                m.box(x, .052, z, .681, .044, .026, color)
            m.box(.04*side, .008, 1.04, .046, .018, .176, BRASS, 'metal')
            m.rod((.04*side, .001, 1.08), (.04*side, -.039, 1.08), .019, BRASS, 'metal')
            m.rod((.04*side, -.039, 1.08), (.194*side, -.039, 1.08), .019, BRASS, 'metal')
            if m.detail:
                for z in (.235, 1.176, 2.184):
                    m.drum(.828*side, .013, z, .025, .025, .132, BRASS, 'metal')
                m.box(x, .013, .112, .611, .022, .107, color, bevel=.01)
        return
    if window:
        m.box(0, .08, .03, w, d, .06, color)
        m.box(0, .009, .021, w+.23, .295, .045, color, bevel=.008)
        m.box(0, -.015, -.04, w+.12, .03, .08, color)
        if window_style != 'Casement':
            _window_sash(m, window_style, color)
            return
        for side in (-1, 1):
            x = side * .535
            m.box(x, .073, h/2, .061, .105, h-.13, color)
            m.box(x, .016, h/2, .08, .016, h-.125, color)
            m.box(x, .003, .69, .026, .016, .1, BRASS, 'metal')
            m.drum(x, -.009, .71, .021, .021, .028, BRASS, 'metal',rot=(90,0,0))
            m.rod((x, -.021, .71), (x, -.035, .605), .012, BRASS, 'metal',1.35)
            for offset in (-.044,.044):
                m.box(x+offset,.037,h/2,.009,.025,h-.133,color)
            # Brass keep and screws on the casement latch.
            for z in (.653,.728):
                m.drum(x,-.007,z,.009,.009,.004,BRASS,'metal',rot=(90,0,0))
                m.box(x,-.009,z,.006,.001,.0014,IRON,'metal',rot=(0,32,0))
            for z in (.212,1.175):
                m.drum(side*1.023, .01,z,.018,.018,.101,BRASS,'metal')
        m.box(0, .073, 1.33, w-.14, .078, .052, color)
        m.box(0, .031, 1.33, w-.135, .013, .066, color)
        m.box(0, .07, .085, w-.14, .078, .049, color)
        m.box(0, -.026, -.039,w+.14,.028,.017,color)
        m.box(0, -.018, -.081,w+.112,.023,.009,color)
        if m.detail:
            for side in (-1, 1):
                m.box(side*.79, .079, .71, .018, .026, 1.195, color)
                m.box(side*.79, .079, .706, .44, .026, .018, color)
        return
    m.box(0, .061, 1.064, .855, .052, 2.11, color)
    m.box(0, .08, .006, .88, d, .012, BRASS, 'metal')
    for x in (-.178, .178):
        for z, height in ((.49, .69), (1.525, .925)):
            m.box(x, .024, z, .285, .028, height, _tone(color,.82), bevel=.009)
            m.box(x, .012, z, .254, .022, height-.039, color, bevel=.009)
            for side in (-1,1):
                m.box(x+side*.146, .017, z, .014,.024,height+.028,color)
                m.box(x, .017, z+side*(height/2+.007), .279,.024,.014,color)
            if m.detail:
                for side in (-1, 1):
                    m.box(x+side*.149, .027, z, .012, .024, height+.03, color)
                    m.box(x, .027, z+side*(height/2+.009), .29, .024, .012, color)
    m.box(.353, .021, .96, .054, .027, .177, BRASS, 'metal', .012)
    m.drum(.353, -.012, 1., .033, .033, .057, BRASS, 'metal', rot=(90, 0, 0))
    m.rod((.217, -.039, 1.), (.363, -.039, 1.), .021, BRASS, 'metal')
    if m.detail:
        # Pierced escutcheon, slotted brass screws and hinge knuckles.
        _form(m,'patera',(.353,.006,.92),(.045,.012,.045),BRASS,'metal')
        m.drum(.353,-.002,.924,.011,.011,.006,IRON,'metal',rot=(90,0,0))
        m.box(.353,-.002,.915,.006,.006,.014,IRON,'metal',.001)
        for z in (.884,1.036):
            m.drum(.353,.006,z,.007,.007,.005,BRASS,'metal',rot=(90,0,0))
            m.box(.353,.003,z,.005,.001,.001,IRON,'metal',rot=(0,z*92,0))
        for z in (.22, 1., 1.9):
            m.drum(-.433, .02, z, .018, .018, .118, BRASS, 'metal')
            for j in range(-2,3):
                m.drum(-.433,.02,z+j*.021,.024,.024,.019,BRASS,'metal',bevel=.0015)
            for side in (-1,1):
                m.oval(-.433,.02,z+side*.058,.026,.026,.016,BRASS,'metal')


@lru_cache(maxsize=4)
def drape(size, draft=False):
    """Pleated cloth in local coordinates. Face normals point towards -Y."""
    w, d, h = size
    vertices, faces = [], []
    cols, rows = (60, 16) if draft else (192, 94)
    for row in range(rows + 1):
        height = row/rows
        fall = 1 - height
        for col in range(cols + 1):
            u = col/cols
            # The upper tape gathers six pleats onto the rings. Long, shallow
            # ripples break up the folds as the cloth relaxes towards the hem.
            phase = tau*(6*u + .053*sin(17*u+fall*3.2) + .069*fall*sin(9*u+fall))
            x = (u-.5)*w*(.879+.121*fall)
            x += .012*sin(tau*u)*sin(3.2*fall) + .007*sin(phase)*height
            y = d*(.38*sin(phase) + .055*sin(3*phase+.1) + .054*sin(19*u+fall*4))
            # Turned hems and the stitched header compress the pleats.
            y -= .0025*exp(-((height*h-.066)/.008)**2)
            y += .0028*exp(-((fall*h-.088)/.009)**2)
            if not draft:
                # Twin side hems and a slight diagonal pull at each heading tape.
                hem = min(u,1.-u)*w
                y += .0028*exp(-((hem-.019)/.005)**2)
                y += .0021*cos(3*phase+fall*17)*exp(-fall*6)
            z = (height-.5)*h + (.004*sin(15*u)+.003*cos(phase))*fall**5
            vertices.append((x,y,z))
            if col and row:
                i = len(vertices)-1
                faces.append((i-cols-2, i-cols-1, i, i-1))
    return vertices, faces


def _curtains(m, kind, color):
    m.rod((-1.959, 0, 2.761), (1.959, 0, 2.761), .033, BRASS, 'metal')
    for side in (-1, 1):
        _form(m,'andirons',(side*1.964,0,2.761),(.084,.084,.116),BRASS,'metal',(0,90*side,0))
        m.rod((side*1.882, .19, 2.761), (side*1.882, 0, 2.761), .026, BRASS, 'metal')
        x = side*1.675
        _form(m, 'drape' if m.detail else 'curtain', (x,0,1.363),
              (.53,.112,2.726), color, 'weave')
        for i in range(-3, 4):
            _form(m,'curtain_ring',(x+i*.078,0,2.758),(.061,.061,.007),BRASS,'metal',(0,90,0))
            m.box(x+i*.078, .002, 2.722, .017, .016, .03, color, 'fabric')
        m.drum(side*1.882, .19, 2.761, .096, .096, .017, BRASS, 'metal', rot=(90, 0, 0))
        for delta in (.013,.029):
            m.drum(side*(1.903+delta), 0, 2.761, .046,.046,.008,BRASS,'metal',rot=(0,90,0))


def _blinds(m, kind, color):
    m.box(0, 0, 1.766, 2.2, .076, .068, color, bevel=.008)
    m.box(0, 0, .017, 2.195, .067, .034, color)
    for i in range(28):
        m.box(0, 0, .055+i*.061, 2.187, .084, .005, color, rot=(-34, 0, 0))
    for x in (-.838, -.289, .289, .838):
        for y in (-.038, .038):
            m.box(x, y, .88, .012, .003, 1.718, LINEN, 'fabric')
        if m.detail:
            for i in range(28):
                m.box(x,0,.05+i*.061,.009,.092,.002,LINEN,'fabric',rot=(-34,0,0))
    if m.detail:
        m.drum(.997, -.04, 1.766, .018, .018, .027, BRASS, 'metal', rot=(90, 0, 0))
        m.drum(.997, -.048, 1.233, .003, .003, 1.067, LINEN, 'fabric')
        m.drum(.997, -.048, .679, .021, .021, .067, color, taper=.5)


def _hearth(m, color, options):
    style = options.get('hearth_style', HEARTH_STYLES[0])
    room_mantels.build(m, style, color, options.get('hearth_base','As designed'),
                       shelf=options.get('hearth_shelf','As designed'),
                       lining=options.get('hearth_lining','As designed'),
                       shelf_color=options.get('hearth_shelf_color'),
                       base_color=options.get('hearth_base_color'))
    grate = room_mantels.grate_type(style,options.get('hearth_grate','As designed'))
    _fire(m, options.get('live_grate', False), grate, HEARTH_STYLES.index(style))


def _fire(m, live=False, grate='Brass andirons', seed=0):
    """Andirons, ember bed and stacked timber shared by both fireboxes."""
    if grate!='Brass andirons':
        room_mantels.basket(m, simple=grate=='Low basket')
    else:
        # Blackened iron grate and hot coals remain legible in the placement view.
        for x in (-.352, .352):
            m.drum(x, -.149, .24, .028, .028, .285, IRON, 'metal')
            _form(m,'andirons',(x,-.149,.381),(.061,.061,.108),BRASS,'metal')
            m.drum(x,-.149,.195,.048,.048,.038,IRON,'metal',.81,.004)
            m.drum(x,-.149,.253,.042,.042,.016,BRASS,'metal',.87)
            m.rod((x,-.149,.196),(x,-.23,.103),.024,IRON,'metal',1.32)
            m.drum(x,-.232,.107,.051,.042,.019,IRON,'metal',.92,.004)
            m.box(x, .011, .184, .026, .334, .038, IRON, 'metal')
            m.drum(x,-.149,.345,.041,.041,.016,BRASS,'metal')
        m.box(0, -.135, .175, .726, .03, .049, IRON, 'metal')
    if live:
        return
    room_mantels.fuel(m)
    rng = Random(109+17*seed)
    for i in range(34 if m.detail else 21):
        x = rng.uniform(-.315, .315)
        # Seat the root inside the timber, then curl forward over its edge.
        front = i%3==0
        y = rng.uniform(-.119,-.091) if front else rng.uniform(-.082,.11)
        base = .231 if front else .332
        height = rng.uniform(.085, .326 if front else .486) * (1 - abs(x)*1.15)
        _form(m, 'fire_tongue', (x,y,base+height/2), (rng.uniform(.041,.133),.055,height),
              rng.choice(('#ff942b','#ff6320','#ffb23c')), 'flame',
              (rng.uniform(5,18) if front else rng.uniform(-9,9),
               rng.uniform(-17,17),rng.uniform(-28,28)))


def _stove(m, color, live=False):
    m.box(0, 0, .022, .86, .82, .044, '#383739', 'stone', .012)
    for side in (-1, 1):
        for front in (-1, 1):
            m.rod((side*.255, front*.19, .04), (side*.212, front*.147, .237),
                  .041, color, 'metal', 1.64)
        m.box(side*.269, 0, .502, .078, .441, .554, color, 'metal', .016)
        m.box(side*.229, -.225, .505, .037, .035, .389, color, 'metal')
    m.box(0, .187, .49, .539, .067, .516, IRON, 'metal')
    m.box(0, 0, .273, .639, .471, .118, color, 'metal', .016)
    m.box(0, 0, .747, .636, .47, .115, color, 'metal', .015)
    m.box(0, 0, .813, .669, .5, .04, color, 'metal', .011)
    m.drum(0, .084, 1.803, .166, .166, 1.99, color, 'metal')
    m.drum(0, .084, 2.774, .241, .241, .052, color, 'metal')
    for side in (-1,1):
        m.box(side*.211,-.24,.505,.015,.02,.386,IRON,'metal')
        m.drum(-.264,-.239,.51+side*.136,.024,.024,.093,IRON,'metal')
        m.box(0,-.237,.505+side*.185,.415,.019,.015,IRON,'metal')
    if m.detail:
        m.box(0, -.22, .51, .427, .004, .386, '#f0eeee', 'glass')
    m.box(0, -.231, .263, .526, .035, .071, color, 'metal', .008)
    m.pull(0, -.271, .263, .14)
    for i in range(-5, 6):
        m.box(i*.03, -.237, .732, .017, .011, .041, INK, 'metal')
    m.drum(.271, -.241, .5, .032, .032, .062, BRASS, 'metal', rot=(90, 0, 0))
    m.drum(.271, -.271, .47, .025, .025, .119, WALNUT)
    for z in (.858, 1.776):
        m.drum(0, .084, z, .182, .182, .043, color, 'metal')
    insert = _Model(m.detail)
    _fire(insert, live)
    for shape, (x,y,z), size, tint, mat, angles, bevel, taper in insert.items:
        m.items.append((shape, (x*.5, y*.5-.057, z*.5+.282), tuple(v*.5 for v in size),
                        tint, mat, angles, bevel*.5, taper))


def _welt(vertices, faces, edge, radius):
    """Sweep a round cord along the sewn edge, including its puckers."""
    path = [vertices[i] for i in edge]
    base = len(vertices)
    sides = 7
    for i, (x,y,z) in enumerate(path):
        dx, dy, _ = (a-b for a,b in zip(path[(i+1)%len(path)], path[i-1]))
        length = max(1e-9, hypot(dx,dy))
        for j in range(sides):
            alpha = tau*j/sides
            offset = radius*(.33+cos(alpha))
            vertices.append((x+dy*offset/length, y-dx*offset/length, z+radius*sin(alpha)))
            a = base+i*sides
            b = base+((i+1)%len(path))*sides
            k = (j+1)%sides
            faces.append((a+j,b+j,b+k,a+k))


def _boxing(vertices, faces, upper, lower, draft):
    """Join the raised seat and bottom panel with a slightly bowed side band."""
    count = len(upper)
    previous = upper
    steps = 2 if draft else 6
    for i in range(1, steps+1):
        t = i/steps
        bulge = .004*sin(t*tau/2)
        if i == steps:
            ring = lower
        else:
            ring = []
            for j, (a,b) in enumerate(zip(upper,lower)):
                x, y, z = vertices[a]
                dx,dy,_ = (u-v for u,v in zip(vertices[upper[(j+1)%count]], vertices[upper[j-1]]))
                bias = bulge*(.82+.18*sin(83*x+65*y+1.6*t))/max(hypot(dx,dy), 1.e-9)
                ring.append(len(vertices))
                vertices.append((x+dy*bias, y-dx*bias, z*(1-t)+vertices[b][2]*t))
        for j in range(count):
            faces.append((previous[j], previous[j-1], ring[j-1], ring[j]))
        previous = ring


def _gather(u, v, phase):
    """One family of folds converging from a pair of opposite seams."""
    # The cloth puckers in narrow troughs with broader crests to either side.
    depth = 1-abs(u)
    if depth > .67:
        return 0.
    along = v + depth*(.18*sin(7*v+phase)-.24*v)
    ripple = 29*along + phase + 1.1*sin(11*along+phase) + 2.3*u
    crease = max(0., cos(ripple))**4
    envelope = (.52+.48*cos(9*along-2*u+phase))*(1-depth/.67)**2
    return envelope*(.26*cos(.49*ripple)-crease)


@lru_cache(maxsize=32)
def cushion(size, draft=False):
    """Build a loose pillow or a boxed pad from two sewn fabric panels.

    Use the same pattern at reduced resolution for hit testing. In close-up
    the seam, folds and welting follow the actual shape of each panel.
    """
    w,d,h = size
    upright = d < h
    depth, thickness = (h,d) if upright else (d,h)
    padded = thickness > .19 and upright and depth > .47 and w > .56
    loose = max(w,depth) < .55 and min(w,depth) > .2
    n = (16 if loose or padded else 10) if draft else 96 if loose or padded else 64
    phase = 157*w + 59*depth + 87*thickness
    vertices, faces = [], []

    def fabric(u, v, side):
        a, b = abs(u), abs(v)
        fold = 0.
        if not draft:
            fold = _gather(u, v, phase+side) + _gather(v, u, phase+1.9*side)
        if loose:
            # Outward tips, inward drawn edges. Keep the two sides coincident
            # on the seam while allowing its line to undulate in three axes.
            x = u*(.891+.141*b*b-.058*b**10)
            y = v*(.892+.139*a*a-.059*a**10)
            x += .025*sin(6*v+phase)*u*u
            y += .021*sin(8*u-phase)*v*v
            if upright:
                # A dent at the top and a broad contact patch at the bottom.
                centre = .17*sin(phase)
                y -= .113*exp(-((u-centre)/.23)**2)*max(0.,v)**4
                y -= .094*(1-u*u)*max(0.,-v)**5
            rise = ((1-u*u)*(1-v*v))**.5
            puff = .5*thickness*rise
            if not upright and side<0:
                puff = min(.5*thickness, puff*1.16)
            z = puff + min(.032, thickness*.17)*fold*min(1.,rise*3.4)
            curl = (.011*sin(5*u+4*v+phase)*(a**4+b**4) +
                    .022*sin(phase+2*u-2*v)*a**3*b**3)
            ripple = curl + .004*sin(9*u-3*v)*max(a,b)**2
        else:
            # A rounded rectangle with enough fill to form a boxing panel.
            a, b = a**9, b**9
            x = u*(1-.51*b)**(1/9)
            y = v*(1-.51*a)**(1/9)
            edge = max(a,b)
            rise = ((1-a)*(1-b))**.39
            crown = 1-.18*(x*x+y*y)
            z = thickness*(.244+.256*rise*crown)
            if not draft:
                x *= 1+.004*sin(17*v+phase)*a
                y *= 1+.005*sin(19*u-phase)*b
                inset = exp(-((edge-.46)/.16)**2)
                z += rise*(.017*fold-.0042*inset)
                z += .0018*rise*sin(11*u+phase)*cos(9*v)
            if side<0 and not upright:
                z = thickness*(.437-.155*edge**2)
            if side>0 and padded:
                for centre in (-.42,.42):
                    dx,dy = (x-centre)*w/2, y*depth/2
                    radius = hypot(dx,dy)
                    z -= .027*exp(-(radius/.046)**2)
                    if not draft:
                        # Loose radial pleats pulled into the button thread.
                        angle = atan2(dy,dx)
                        ray = cos(6*angle+phase+.65*sin(3*angle)+9*radius)
                        z -= .012*max(0.,ray)**3*exp(-((radius-.058)/.045)**2)
            ripple = .003*sin(7*x+3*y+phase)*edge
        return x*w/2, y*depth/2, side*z+ripple

    boundary = ([(i,0) for i in range(n)] + [(n,i) for i in range(n)] +
                [(n-i,n) for i in range(n)] + [(0,n-i) for i in range(n)])
    seams = []
    stitch = {}
    for side in (1,-1):
        rows = []
        for j in range(n+1):
            row = []
            for i in range(n+1):
                if (i,j) in stitch:
                    index = stitch[i,j]
                else:
                    index = len(vertices)
                    vertices.append(fabric(2*i/n-1, 2*j/n-1, side))
                    if loose and (i in (0,n) or j in (0,n)):
                        stitch[i,j] = index
                row.append(index)
                if i and j:
                    quad = (rows[-1][i-1], rows[-1][i], row[i], row[i-1])
                    faces.append(quad if side>0 else quad[::-1])
            rows.append(row)
        seams.append([rows[j][i] for i,j in boundary])

    if not loose:
        _boxing(vertices, faces, *seams, draft)
    if not draft:
        _welt(vertices, faces, seams[0], .0024 if loose else .0042)
        if not loose:
            _welt(vertices, faces, seams[1], .0036)
    if upright:
        vertices = [(x,-z,y) for x,y,z in vertices]
    return vertices, faces


def _pillow(m, kind, color):
    m.cushion(0, 0, .0905, .48, .46, .181, color)


def _lounge(m, kind, color):
    """Keep the fixed pads in the frame. Loose pillows are separate room objects."""
    _, _, w, d, _, _ = MODELS[kind]
    count, arm = room_pillows.SEATS[kind]
    pitch = (w-2*arm)/count
    if kind == 'loveseat':
        # Open walnut frame with raked uprights, brass pegs and a recessed stretcher.
        m.feet(w/2-.073, d/2-.075, .29, splay=.038, width=.037)
        m.box(0, .006, .278, w-.056, d-.055, .077, WALNUT, bevel=.014)
        m.box(0, .352, .531, w-.124, .061, .542, WALNUT, bevel=.018, rot=(-10,0,0))
        for side in (-1,1):
            x = side*(w-arm)/2
            for y in (-.316,.299):
                m.box(x, y, .437, .052, .056, .371, WALNUT, bevel=.009, rot=(-9,0,0))
                if m.detail:
                    m.drum(x+side*.026,y-.025,.28,.013,.013,.004,BRASS,'metal',rot=(0,90,0))
            m.box(x,-.036,.627,arm,d-.119,.046,WALNUT,bevel=.021,rot=(3,0,0))
    elif kind == 'loft':
        # Deep channelled back over a recessed, brass-edged plinth.
        m.box(0,0,.053,w-.192,d-.174,.106,IRON,'metal',.012)
        m.box(0,0,.087,w-.164,d-.148,.012,BRASS,'metal')
        m.box(0,0,.205,w,d,.222,color,'fabric',.058)
        m.box(0,d/2-.084,.522,w,.168,.563,color,'fabric',.055)
        for side in (-1,1):
            x = side*(w-arm)/2
            m.box(x,-.057,.463,arm,d-.12,.531,color,'fabric',.057)
            m.cushion(x,-.056,.722,arm,d-.123,.113,color)
        step = (w-2*arm)/14
        for i in range(14):
            m.cushion((i-6.5)*step,.213,.621,step+.001,.206,.403,color,(-6,0,0))
    else:
        m.feet(w/2-.102, d/2-.098, .153, splay=.013, width=.052)
        m.box(0,0,.166,w-.074,d-.068,.052,WALNUT,bevel=.016)
        m.box(0,0,.249,w,d,.139,color,'fabric',.049)
        m.box(0,d/2-.077,.525,w,.154,.537,color,'fabric',.061)
        m.piping(0,0,.218,w,d,.053,color)
        # Individually domed upholstery tacks follow the timber rail.
        _form(m,'nailheads',(0,-d/2+.034,.16),(w-.143,.009,.017),BRASS,'metal')
        for side in (-1,1):
            _form(m,'nailheads',(side*(w/2-.037),0,.16),(d-.133,.009,.017),BRASS,'metal',(0,0,90))
            m.piping(side*(w-arm)/2,-.037,.546,arm,d-.104,.05,_tone(color,.81))
        for side in (-1,1):
            x = side*(w-arm)/2
            m.box(x,-.037,.415,arm,d-.104,.32,color,'fabric',.048)
            m.cushion(x,-.047,.617,arm,d-.112,.108,color)
    for i in range(count):
        x = (i-(count-1)/2)*pitch
        m.cushion(x,-.164,.391,pitch-.009,d-.331,.166+i*.002,color)
        if kind != 'loft':
            m.cushion(x,.212,.645,pitch-.009,.218+.003*i,.476,color,(-10+i*.7,0,0))


def _seat(m, kind, color):
    if kind == 'bench':
        m.feet(.65, .2, .31)
        m.box(0, 0, .303, 1.387, .476, .064, WALNUT, bevel=.011)
        for i in range(9):
            m.cushion((i-4)*.158, 0, .392, .149, .51, .136, color)
        for side in (-1, 1):
            m.rod((-.64, side*.19, .133), (.64, side*.19, .133), .029, WALNUT)
            m.rod((side*.64, -.19, .133), (side*.64, .19, .133), .027, WALNUT)
            m.box(0,side*.236,.299,1.36,.006,.005,BRASS,'metal')
    elif kind == 'stool':
        m.drum(0, 0, .023, .478, .478, .046, WALNUT, bevel=.012)
        m.drum(0, 0, .171, .543, .543, .281, color, 'fabric', bevel=.041)
        _form(m,'pouf_top',(0,0,.344),(.55,.55,.112),color,'fabric')
        _form(m,'binding',(0,0,.319),(.55,.55,.008),_tone(color,.86),'fabric')
        if m.detail:
            for i in range(32):
                theta = i*tau/32
                m.drum(.241*sin(theta), .241*cos(theta), .176, .062, .062, .267,
                       color, 'fabric', bevel=.024)
            m.drum(0, 0, .3, .541, .541, .009, color, 'fabric')
            # Turned welt where the upper cushion meets the channelled sides.
            m.drum(0, 0, .34, .557, .557, .008, color, 'fabric', bevel=.003)
    else:
        m.feet(.217, .22, .429, color, .044, .033)
        _form(m,'saddle',(0,-.019,.439),(.51,.486,.067),color,'wood')
        _form(m,'crest',(0,.228,.831),(.495,.068,.092),color,'wood',(-8,0,0))
        for k in range(-3, 4):
            bottom = (.057*k,.166-.003*k*k,.449)
            top = (.068*k,.225-.0038*k*k,.817-.002*k*k)
            m.rod(bottom, top, .034 if abs(k)==3 else .024, color, taper=.74)
            if m.detail:
                m.drum(*bottom[:2],.473,.038,.038,.014,color,bevel=.004)
        for side in (-1, 1):
            m.rod((side*.203, -.204, .157), (side*.203, .204, .157), .027, color)
        m.rod((-.202, 0, .157), (.202, 0, .157), .025, color)


def _table(m, kind, color):
    from room_table_mesh import profile

    _, _, w, d, h, _ = MODELS[kind]
    if kind == 'table':
        # A continuous reverse bevel leads into the inset mounting plates.
        profile(m, 'oval_top', 0, 0, h-.021, w, d, .042, color)
        _form(m,'stringing',(0,0,h-.013),(w,d,.006),BRASS,'metal')
        for x in (-.332, .332):
            m.drum(x, 0, .34, .226, .38, .017, color, bevel=.003)
            profile(m, 'fluted_post', x, 0, .173, .184, .312, .318, color)
            m.drum(x, 0, .011, .183, .312, .008, BRASS, 'metal')
            m.drum(x, 0, .004, .151, .29, .008, IRON, 'metal')
            if m.detail:
                m.drum(x, 0, .33, .173, .291, .01, color)
    elif kind == 'side':
        profile(m, 'round_top', 0, 0, h-.012, w, d, .024, '#dfd6c8', surface='marble')
        m.drum(0, 0, .482, .46, .46, .008, BRASS, 'metal', bevel=.002)
        m.drum(0, 0, .464, .272, .272, .028, color, taper=1.43, bevel=.006)
        profile(m, 'fluted_post', 0, 0, .243, .269, .269, .416, color)
        m.drum(0, 0, .023, .32, .32, .026, color, taper=.89, bevel=.005)
        m.drum(0, 0, .006, .3, .3, .012, BRASS, 'metal')
        if m.detail:
            for z, width in ((.038,.271), (.449,.25)):
                m.drum(0, 0, z, width, width, .007, color, bevel=.002)
    elif kind == 'dining':
        # A planked top, a recessed apron and straight joinery at
        # each corner. The square legs taper below the apron.
        for i, scale in enumerate((1., .973, 1.016, .988, 1.025)):
            tint = '#' + ''.join(f'{min(255, round(c*scale)):02x}' for c in bytes.fromhex(color[1:]))
            m.box(0, (i-2)*d/5, h-.019, w, d/5, .038, tint, bevel=.0014)
        x, y = w/2-.109, d/2-.096
        for end in (-1, 1):
            m.box(0, end*y, h-.08, 2*x-.074, .035, .085, color, bevel=.002)
            m.box(end*x, 0, h-.08, .035, 2*y-.074, .085, color, bevel=.002)
            for side in (-1, 1):
                profile(m, 'taper_leg', end*x, side*y, (h-.038)/2,
                        .079, .079, h-.038, color)
                if m.detail:
                    for level in (h-.064, h-.101):
                        m.drum(end*x, side*(y+.038), level, .009, .009, .004,
                               WALNUT, rot=(90,0,0))
            if m.detail:
                m.box(end*.44, 0, h-.052, .053, 2*y-.034, .028, color)
                m.box(0, end*y, h-.122, 2*x-.079, .038, .008, color, bevel=.003)
    else:
        # Twin drawers sit between the legs, with a shadow gap around
        # each drawer front and a satin brass edge pull.
        m.box(0, 0, h-.015, w, d, .03, color, bevel=.005)
        m.box(0, .017, h-.079, w-.155, d-.147, .099, color)
        m.box(0, -.237, h-.079, 1.156, .023, .097, '#30251d')
        for sign in (-1, 1):
            for side in (-1, 1):
                x, y = sign*.588, side*.223
                m.rod((x+sign*.036, y+side*.037, .027),
                      (x, y, h-.054), .037, color, taper=2.14)
                m.drum(x+sign*.036, y+side*.037, .017, .037, .037, .034, BRASS, 'metal')
                if m.detail:
                    m.box(x, y, h-.098, .081, .08, .128, color, bevel=.009)
            x = sign*.273
            m.box(x, -.257, h-.079, .541, .021, .086, color, bevel=.003)
            m.box(x, -.283, h-.066, .154, .023, .007, BRASS, 'metal', .002)
            m.box(x, -.271, h-.074, .154, .009, .022, BRASS, 'metal', .002)
            if m.detail:
                m.box(x, -.253, h-.127, .545, .026, .008, color, bevel=.002)


def _island(m, kind, color):
    # A stone worktop with a small undercut, recessed kickboard,
    # framed drawer fronts and matching end panels.
    _, _, w, d, h, _ = MODELS[kind]
    m.box(0, -.027, .055, 1.835, .585, .11, INK)
    m.box(0, -.045, .49, 1.945, .696, .785, color)
    m.box(0, 0, h-.017, w, d, .034, '#ded7c9', 'stone', .004)
    m.box(0, -.04, h-.036, 2.02, .835, .01, '#ded7c9', 'stone', .002)
    m.box(0, -.402, .49, 1.914, .022, .78, '#28302b')
    for x in (-.636, 0, .636):
        for z in (.297, .684):
            m.box(x, -.42, z, .63, .02, .381, color, bevel=.002)
            for s in (-1, 1):
                m.box(x+s*.285, -.434, z, .059, .01, .38, color, bevel=.002)
                m.box(x, -.434, z+s*.16, .511, .01, .06, color, bevel=.002)
                m.drum(x+s*.081, -.452, z+.16, .011, .011, .027,
                       BRASS, 'metal', rot=(90,0,0))
            m.rod((x-.105,-.465,z+.16), (x+.105,-.465,z+.16), .012, BRASS, 'metal')
        if m.detail:
            m.box(x, .307, .487, .631, .017, .765, color)
            m.box(x, .317, .487, .516, .015, .65, color)
    for side in (-1, 1):
        m.box(side*.979, -.056, .493, .023, .753, .79, color)
        if m.detail:
            for s in (-1, 1):
                m.box(side*.995, -.056+s*.34, .493, .013, .072, .79, color)
                m.box(side*.995, -.056, .493+s*.359, .013, .608, .072, color)


def _library(m, color, shelves, stocked, empty):
    # Reuse the original row seeds and random draws for older saved libraries.
    # The draft now matches the final books, including the ceramic and folio bays.
    levels = shelf_levels(shelves)
    scale = min(1., 6/len(levels))
    room_shelving._frame(m,'shelf',color,levels,scale)
    for row,z in enumerate(levels):
        if not stocked or row in empty:
            continue
        rng = Random(f'{color}/{len(levels)}/{row}')
        for sign in (-1, 1):
            b = room_shelving._Bay(m,sign*.311,z,scale)
            index = rng.randrange(7)
            decor = rng.random()
            if decor < .16 and len(levels) <= 6:
                b.vessel('shelf_vase',0,-.027,0,.225,.248,(LINEN, CLAY, PINE)[index%3])
            elif decor < .13:
                for i in range(rng.randint(3, 5)):
                    x = rng.uniform(-.034,.034)
                    w = .29+.018*rng.randrange(6)
                    b.book(x,-.009,.048,.231,w,rng.choice(BOOK_CLOTH),'spine_star',
                           stack=(i*.048,rng.uniform(-7,7)))
            else:
                offset = -.285
                while offset < .194:
                    w = rng.choice((.026, .033, .046, .052))
                    h = rng.choice((.191,.219,.242,.271,.295))
                    y = rng.uniform(-.013, .029)
                    if rng.random() < .13 and offset > .005:
                        break
                    cover = rng.choice(BOOK_CLOTH)
                    design = 'spine_gilt' if rng.random()>.57 else ('spine_star','spine_lozenge',None)[index%3]
                    b.book(offset+w/2,y,w-.001,.242,h,cover,design)
                    offset += w
                    index += 1


def _tone(color, fraction):
    return '#' + bytes(round(v*fraction) for v in bytes.fromhex(color[1:])).hex()


def _cabinet(m, kind, color):
    _, _, w, d, h, _ = MODELS[kind]
    console = kind == 'console'
    foot = .165 if console else .093
    m.feet(w/2-.078, d/2-.072, foot+.012, splay=.018, width=.036 if console else .045)
    # A recessed case leaves room for the doors, drawer fronts and hardware.
    m.box(0, .023, (h+foot-.034)/2, w-.044, d-.064, h-foot-.034, color, bevel=.008)
    m.box(0, 0, h-.015, w, d, .03, color, bevel=.006)
    m.box(0, 0, h-.034, w-.058, d-.043, .01, WALNUT, bevel=.002)
    m.box(0, .006, foot+.012, w-.028, d-.024, .024, color, bevel=.005)
    front = -d/2
    low, high = foot+.024, h-.039
    mid, span = (low+high)/2, high-low
    m.box(0, front+.052, mid, w-.079, .01, span, '#37291f', 'aged')
    for sign in (-1, 1):
        m.box(sign*(w/2-.029), front+.041, mid, .026, .06, span, color)
    if console:
        # Reeds close onto vertical stiles. Their reveal stays visible when
        # the finish of the whole cabinet is changed in the object palette.
        pitch = (w/2-.102)/34
        for sign in (-1, 1):
            m.box(sign*.029, front+.035, mid, .051, .025, span-.009, color)
            for i in range(34):
                x = sign*(.056+(i+.5)*pitch)
                tint = _tone(color, (.95, 1., .98, .91, .96, .99, .93)[i%7])
                m.box(x, front+.036, mid, pitch-.0018, .024, span-.009, tint, bevel=.008)
            x = sign*.028
            m.drum(x, front+.006, mid, .012, .012, .207, BRASS, 'metal')
            for z in (mid-.084, mid+.084):
                m.drum(x, front+.017, z, .01, .01, .024, BRASS, 'metal', rot=(90,0,0))
    else:
        # Graduated drawers with inset fronts and brass pull mounts.
        z = low
        for fraction in (.295, .267, .235, .203):
            height = span*fraction
            mid = z+height/2
            m.box(0, front+.038, mid, w-.093, .023, height-.006, _tone(color,.84))
            m.box(0, front+.026, mid, w-.132, .009, height-.037, color)
            for x in (-.257, .257):
                m.pull(x, front+.007, mid, .119)
                for s in (-1, 1):
                    if m.detail:
                        m.drum(x+s*.043, front+.021, mid, .026, .026, .005,
                               BRASS, 'metal', rot=(90,0,0))
                    else:
                        m.box(x+s*.043, front+.016, mid, .011, .022, .011, BRASS, 'metal')
            z += height


def _form(m, shape, centre, size, color, family, rot=(0,0,0)):
    """A custom mesh in the part's local coordinate frame."""
    m.items.append((shape, centre, size, color, family, rot, 0., 1.))


def _bed(m, kind, color):
    m.box(0, 0, .093, 1.645, 1.984, .186, WALNUT, bevel=.015)
    m.box(0, .005, .25, 1.88, 2.179, .202, color, 'fabric', .046)
    m.piping(0, .005, .326, 1.86, 2.159, .051, color)
    m.box(0, 1.035, .697, 1.873, .12, .906, color, 'fabric', .051)
    for i in range(-4, 5):
        m.box(.205*i, .972, .746, .201, .111, .798, color, 'fabric', .046)
    m.box(0, -.042, .451, 1.662, 1.904, .228, LINEN, 'fabric', .073)
    m.piping(0, -.042, .53, 1.647, 1.884, .084, LINEN)
    # The two upper layers turn over the sides of the same mattress.
    _form(m, 'duvet', (0,-.312,.513), (1.805,1.515,.242), LINEN, 'fabric')
    _form(m, 'fold', (0,.273,.536), (1.856,.327,.28), '#f1eadc', 'fabric')
    _form(m, 'coverlet', (0,-.642,.519), (1.871,.526,.28), color, 'fabric')
    for sign in (-1, 1):
        m.cushion(sign*.419, .699, .762, .799, .203, .447, LINEN, (-41, 0, sign*3))
        m.cushion(sign*.398, .495, .79, .658, .177, .352, color, (-28, 0, -sign*4))


def _light(m, kind, color):
    if kind == 'candle':
        m.drum(0, 0, .003, .12, .12, .006, BRASS, 'metal')
        m.drum(0, 0, .009, .128, .128, .009, BRASS, 'metal', 1.25)
        _form(m, 'binding', (0,0,.016), (.16,.16,.009), BRASS, 'metal')
        _form(m, 'wax', (0,0,.0985), (.095,.095,.17), color, 'wax')
        m.drum(0,0,.165,.059,.059,.0017,_tone(color,.89),'wax')
        _form(m,'wax_lace',(0,0,.134),(.095,.095,.092),color,'wax')
        _form(m,'fillet',(0,0,.017),(.131,.131,.006),_tone(BRASS,.67),'metal')
        _form(m,'fillet',(0,0,.019),(.109,.109,.011),BRASS,'metal')
        m.drum(0, 0, .174, .0035, .0035, .023, '#392a1e', 'fabric', rot=(0,-7,0))
        _form(m, 'flame_tip', (-.001,0,.208), (.023,.022,.064), '#ffc15b', 'flame')
        return
    if kind == 'pendant':
        _form(m, 'opal', (0,0,.18), (.43,.43,.36), '#f6e3c3', 'shade')
        # A spun-metal fitter clamped on the neck, with strain relief at both ends.
        m.drum(0, 0, .344, .137, .137, .011, color, 'metal')
        m.drum(0, 0, .363, .127, .127, .032, color, 'metal', .62)
        m.drum(0, 0, .381, .079, .079, .008, color, 'metal')
        m.drum(0, 0, .573, .008, .008, .383, IRON, 'fabric')
        for z in (.394, .738):
            m.drum(0, 0, z, .025, .025, .032, color, 'metal')
        m.drum(0, 0, .765, .056, .056, .034, color, 'metal', 2.51)
        m.drum(0, 0, .798, .143, .143, .04, color, 'metal', bevel=.004)
        m.drum(0, 0, .815, .154, .154, .01, color, 'metal')
        for i in range(3):
            a = tau*i/3
            m.rod((.053*cos(a),.053*sin(a),.353),(.075*cos(a),.075*sin(a),.353),
                  .009,color,'metal')
        _form(m,'fillet',(0,0,.164),(.431,.431,.009),color,'metal')
        m.drum(0,0,.005,.066,.066,.009,color,'metal',1.18)
        return
    if kind == 'lamp':
        m.drum(0, 0, .005, .304, .304, .01, BRASS, 'metal')
        m.drum(0, 0, .028, .333, .333, .041, INK, 'stone', .96, .006)
        m.drum(0, 0, .056, .142, .142, .016, BRASS, 'metal', .86)
        m.drum(0, 0, .08, .085, .085, .04, BRASS, 'metal', .64)
        m.drum(0, 0, .736, .022, .022, 1.356, BRASS, 'metal')
        _form(m, 'spindle', (0,0,.34), (.076,.076,.50), WALNUT, 'wood')
        for z in (.096, .587, 1.311):
            m.drum(0, 0, z, .053 if z<.1 else .042, .053 if z<.1 else .042, .014,
                   BRASS, 'metal')
        width, low, high, shade = .47, 1.317, 1.68, color
    else:
        m.drum(0, 0, .008, .145, .145, .016, BRASS, 'metal', bevel=.003)
        _form(m, 'lampbody', (0,0,.16), (.249,.249,.29), color, 'ceramic')
        m.drum(0, 0, .307, .094, .094, .008, BRASS, 'metal')
        m.drum(0, 0, .317, .071, .071, .015, BRASS, 'metal', .55)
        width, low, high, shade = .34, .327, .53, '#e8d6b8'
    # Pleated linen, open on both ends, with a socket and spider supporting
    # the shade. Narrow bindings leave the light path clear.
    _form(m, 'lampshade', (0,0,(low+high)/2), (width,width,high-low), shade, 'shade')
    for diameter, z in ((width, low+.004), (width*.765, high-.004)):
        _form(m, 'binding', (0,0,z), (diameter,diameter,.008), '#c39c69', 'fabric')
    m.drum(0, 0, low+.024, .042, .042, .065, BRASS, 'metal')
    m.oval(0, 0, low+.09, .073, .073, .092, LINEN, 'shade')
    for i in range(3):
        a = tau*i/3
        m.rod((0,0,low+.033), (.482*width*cos(a),.482*width*sin(a),low+.004),
              .003, BRASS, 'metal')
    # The pull must clear the shoulders of the ceramic base.
    x = -.083 if kind == 'lamp' else -.14
    m.rod((0,0,low+.023), (x,0,low+.023), .005, BRASS, 'metal')
    m.drum(x,0,low-.041,.002,.002,.128,BRASS,'metal')
    _form(m,'andirons',(x,0,low-.113),(.016,.016,.031),BRASS,'metal',(180,0,0))
    if m.detail:
        for i in range(17):
            m.oval(x,0,low+.017-i*.007,.004,.004,.004,BRASS,'metal')


def _rug(m, color, options):
    if 'rug_outline' in options:
        _form(m, 'rug_cut', (0.,0.,.009), MODELS['rug'][2:5], color, 'rug')
        return
    trim = options.get('rug_trim',LINEN)
    if m.detail:
        _form(m, 'rug_pile', (0,0,.009), (2.75,1.96,.018), color, 'rug')
        if options.get('rug_edge') != 'Bound':
            for sign in (-1,1):
                _form(m, 'rug_fringe', (sign*1.395,0,.004), (.060,1.94,.008),
                      trim, 'weave', (0,0,180 if sign<0 else 0))
        return
    m.box(0, 0, .007, 2.75, 1.96, .014, color, 'fabric', .007)
    if options.get('rug_edge') == 'Bound':
        return
    # Bound edges, small variations in the length and twist of each tassel.
    rng = Random(48)
    for sign in (-1, 1):
        count = 38
        for i in range(-count,count+1):
            m.box(sign*1.393, .945*i/count, .004, rng.uniform(.046,.064),
                  rng.uniform(.48,.72)/count, .007, trim, 'fabric',
                  rot=(0,0,rng.uniform(-15,15)))
        for inset, width, dye in ((.022,.018,_tone(color,.72)), (.062,.027,LINEN),
                                  (.11,.014,WALNUT), (.148,.01,WALNUT)):
            m.box(sign*(1.375-inset), 0, .015, width, 1.96-2*inset, .004, dye, 'fabric')
            m.box(0, sign*(.98-inset), .015, 2.75-2*inset-width, width, .004, dye, 'fabric')
        for j in range(-9,10):
            m.box(j*.12, sign*.741, .015, .047, .047, .004,
                  CLAY if j%2 else LINEN, 'fabric', rot=(0,0,45))
    for x in (-.728, 0, .728):
        for sx in (-1, 1):
            for sy in (-1, 1):
                angle = sx*sy*-60
                for r, width, dye in ((.182,.026,LINEN),(.149,.015,WALNUT),(.059,.024,CLAY)):
                    m.box(x+r*sx, 1.732*r*sy, .015, 4*r, width, .004, dye, 'fabric',
                          rot=(0, 0, angle))
                for step in (1, 2, 3, 4):
                    m.box(x+.043*sx*step, (.378-step*.074)*sy, .015, .069, .013, .004,
                          LINEN, 'fabric', rot=(0, 0, angle))
        m.box(x, 0, .015, .073, .073, .004, WALNUT, 'fabric', rot=(0,0,45))


def leaf_blade(size, draft=False):
    """Sweep crosswise veins from the midrib to the rippled blade margins."""
    length, width, arch = size
    phase = 237*width + 93*length
    vertices, faces, ribs = [], [], []
    # Cluster samples around the raised midrib and near the curled edges.
    strips = (0, .07, .66, 1.) if draft else (0, .026, .085, .24, .43, .63, .79, .9, .97, 1.)
    cross = tuple(-x for x in reversed(strips[1:])) + strips
    n = len(cross)
    rows = 12 if draft else 96
    for i in range(rows+1):
        t = i/rows
        spread = sin(tau/2*t)
        radius = width*.5 * (.018 + spread**.58 * (1.18-.41*t))
        twist = (.58*t-.12)*sin(phase) + .13*sin(6*t+phase)
        for j, u in enumerate(cross):
            a = abs(u)
            # The veins sweep toward the tip. A few separate at the edges.
            s = t + .125*a*spread
            y = radius*u
            z = arch*4*s*(1-s)*(.63+.8*s)
            z += abs(y)*(.47-.71*a*a) + y*twist
            z += radius*a**3*(.082*sin(26*t+phase+u)+.032*sin(58*t+u))
            z += .003*(1-.83*t)*max(0., 1-a*13)
            z += .0014*sin(24*tau*t)*a*spread
            vertices.append((length*(s-.5), y+.022*spread*t*cos(phase), z))
            if i and j:
                split = 34+int(17*sin(phase)) if u<0 else 62+int(15*cos(phase))
                if not draft and i == split and a > .72+.13*sin(phase) and width > .146:
                    continue
                index = len(vertices)-1
                faces.append((index-n-1, index-1, index, index-n))
                ribs.append(int(j in (n//2, n//2+1)))
    return vertices, faces, ribs


def _plant(m, kind, color):
    # The unglazed clay has a porous, matte surface.
    _form(m,'saucer',(0,0,.017),(.345,.345,.034),_tone(color,.9),'concrete')
    _form(m,'planter',(0,0,.1825),(.381,.381,.341),color,'concrete')
    m.drum(0,0,.323,.343,.343,.025,'#352518','charcoal')
    if m.detail:
        rng = Random(170)
        for _ in range(42):
            r, a = rng.uniform(.048, .152), rng.uniform(0, tau)
            m.oval(r*cos(a), r*sin(a), .338, rng.uniform(.009, .031), .014, .009,
                   rng.choice(('#533b25', '#362418', '#71543b')), 'stone', (0, 0, degrees(a)))
    # Older leaves flare and arch down. The youngest emerge almost rolled.
    # Azimuth, pitch, roll, stem radius and height, blade length and width.
    leaves = (
        (  9,   3, -22, .126, .744, .381, .171),
        (163,  31,  18, .103, .876, .453, .197),
        (258,  46, -17, .081, .776, .491, .226),
        ( 62,  73,   4, .045, 1.063, .530, .176),
        (205,   7,  23, .113, .633, .397, .152),
        (330,  34, -19, .102, .947, .467, .194),
        (122,  56, -26, .069, .946, .509, .209),
        (281, -12,  11, .139, .584, .330, .141),
        ( 85,  13, -28, .124, .723, .348, .160),
        (191,  62,  16, .048, .889, .463, .164),
        (301,  68,  16, .053, 1.033, .473, .128),
        (240,  11,   8, .132, .837, .388, .186),
        (355,  21,  12, .137, .542, .325, .137),
        ( 42,  40,  10, .091, .813, .451, .213),
        (117,  83,  -6, .020, .815, .511, .061),
    )
    for i, (angle, pitch, roll, r, z, span, width) in enumerate(leaves):
        theta, tilt = radians(angle), radians(pitch)
        dx, dy = cos(theta), sin(theta)
        stem = (r*dx, r*dy, z)
        root = (r*.44*dx, r*.44*dy, .33)
        if m.detail:
            joint = (r*.65*dx, r*.65*dy, .346+(z-.346)*.56)
            m.rod(root, joint, .023, '#536c31', 'leaf', .72)
            m.rod(joint, stem, .017, '#638342', 'leaf', .63)
        else:
            m.rod(root, stem, .02, '#597638', 'leaf', .58)
        center = r + span*.5*cos(tilt)
        tint = ('#254f29', '#376332', '#285835', '#547d38', '#234732')[i%5]
        arch = .018 + .065*(1-sin(tilt))
        _form(m, 'leaf_blade', (center*dx,center*dy,z+span*.5*sin(tilt)),
              (span,width,arch), tint, 'leaf', (roll,-pitch,angle))


def _vase(m, kind, color):
    # The glaze ends just short of the unglazed foot. The lip returns down
    # the inside wall, leaving an actual cavity even from an overhead view.
    m.drum(0, 0, .005, .125, .125, .01, '#906445', 'concrete', bevel=.002)
    _form(m, 'stoneware', (0,0,.179), (.24,.24,.342), color, 'ceramic')
    # Two slip-trailed rings on the neck echo the exposed clay at the foot.
    for z, diameter, width in ((.313,.089,.006), (.32,.088,.0025), (.343,.095,.004)):
        _form(m,'binding',(0,0,z),(diameter,diameter,width),_tone(color,.63),'ceramic')


def _books(m, kind, color):
    z = 0
    for i, (cover, w, d, h, angle) in enumerate(((PINE, .294, .203, .036, -3),
                                                (color, .287, .201, .048, 0),
                                                (WALNUT, .235, .17, .036, 9))):
        rot = (0, 0, angle)
        a, b = cos(radians(angle)), sin(radians(angle))
        binding = 'fabric' if i == 0 else 'leather'
        paper = ('#d4b986', '#ebdbba', '#e6d2a6')[i]
        m.box(0, 0, z+h/2, w-.007, d-.008, h-.007, paper, 'paper', .002, rot)
        m.box(0,0,z+.002,w,d,.004,cover,binding,.001,rot)
        board = .00375 if i==2 else .004
        m.box(0,0,z+h-.004+board/2,w,d,board,cover,binding,.001,rot)
        for j in range(1,10 if m.detail else 4):
            f = j/(10 if m.detail else 4)
            m.box(0, 0, z+.004+f*(h-.008), w-.0065, d-.0075, .00047,
                  _tone(paper,.81), 'fabric', .00018, rot)
        # Rounded back with four raised cords, a calfskin ticket and gilt
        # decoration. Positions follow the slight skew of individual books.
        _form(m,'spine',(b*(d/2-.003),-a*(d/2-.003),z+h/2),
              (w,.018,h),cover,binding,rot)
        y = d/2+.0031
        m.box(b*y, -a*y, z+h/2, .48*w, .002, .55*h, '#39261e', 'leather', rot=rot)
        y += .0013
        _form(m,'compass_rose',(b*y,-a*y,z+h/2),(.013,.013,.0007),BRASS,'metal',(90,0,angle))
        for side in (-1,1):
            for x in (side*.44*w,side*.32*w):
                for offset in (-.005,.005):
                    u, v = x+offset, d/2+.0037
                    m.box(a*u+b*v,b*u-a*v,z+h/2,.0017,.0015,.43*h,BRASS,'metal',rot=rot)
            m.box(b*y, -a*y, z+h/2+side*.194*h, .435*w, .0005, .0009, BRASS,'metal',rot=rot)
            u = side*.114*w
            m.box(a*u+b*y,b*u-a*y,z+h/2,.128*w,.0005,.0015,BRASS,'metal',rot=rot)
        z += h
    # Thin foil pressed into the cover stays level with the usable top.
    for diameter in (.052,.082,.087):
        _form(m,'fillet',(0,0,z-.00025),(diameter,diameter,.0005),BRASS,'metal',rot)
    _form(m,'compass_rose',(0,0,z-.00025),(.074,.074,.0005),BRASS,'metal',rot)
    for side in (-1,1):
        for inset in (.013,.017):
            x, y = side*(w/2-inset), side*(d/2-inset)
            m.box(a*x,b*x,z-.00025,.001,d-2*inset,.0005,BRASS,'metal',0.,rot)
            m.box(-b*y,a*y,z-.00025,w-2*inset,.001,.0005,BRASS,'metal',0.,rot)


def _frame(m, kind, color):
    if kind == 'mirror':
        front = (90,0,0)
        m.drum(0, .017, .435, .848, .848, .017, WALNUT, rot=front)
        _form(m, 'mirror_rim', (0,0,.435), (.87,.87,.055), color, 'metal', front)
        _form(m,'pearling',(0,-.016,.435),(.851,.016,.851),_tone(color,.87),'metal')
        # A dark reveal and gilt slip separate the polished bevel from the rim.
        m.drum(0, -.004, .435, .821, .821, .024, _tone(color,.35), 'metal', rot=front)
        m.drum(0, -.015, .435, .812, .812, .005, color, 'metal', rot=front)
        _form(m, 'silvering', (0,-.018,.435), (.805,.805,.006), '#d4dedf', 'mirror', front)
        if m.detail:
            for i in range(4):
                a = i*tau/4 + tau/8
                m.drum(.351*cos(a), .026, .435+.351*sin(a), .035,.035,.003,
                       INK,'fabric', rot=front)
        return
    # A recessed linen mat, dark cut edge and fine gilt rule around the print.
    m.box(0, .009, .39, 1.112, .032, .752, color)
    m.box(0, -.008, .39, 1.05, .008, .69, '#e7dac0', 'weave')
    m.box(0, -.013, .39, .955, .002, .604, '#b49760', 'metal', 0.)
    m.box(0, -.014, .39, .952, .001, .601, LINEN, 'fabric', 0.)
    m.box(0, -.0145, .39, .94, .001, .589, '#5b4935', 'paint', 0.)
    m.box(0, -.015, .39, .936, .001, .585, LINEN, 'art', 0.)
    for i in range(4):
        width, span = (1.14, .78) if i%2==0 else (.78, 1.14)
        sign = 1 if i < 2 else -1
        rot = (0, i*90, 0)
        def point(inset, y):
            r = sign*(span/2-inset)
            return (r,y,.39) if i%2 else (0,y,.39+r)
        _form(m, 'ogee', point(.025,0), (width,.055,.05), color, 'wood', rot)
        m.box(*point(.041,-.020), width-.083, .004,.0034, BRASS, 'metal', rot=rot)
        m.box(*point(.051,-.012), width-.100, .010,.003, '#523823', 'paint', rot=rot)
        if m.detail:
            m.box(*point(.016,-.017), width-.032, .0016,.0013, '#3c2c21','paint',rot=rot)
            m.box(*point(.053,-.015), width-.106, .002,.002, BRASS,'metal',rot=rot)


def _screen(m, kind, color):
    # Build each leaf around its own pivot, including the two faces of the
    # wood lattice, the woven linen and the small raised lower panels.
    for side in (-1, 0, 1):
        rot = (0, 0, -side*25)
        a, b = cos(radians(rot[2])), sin(radians(rot[2]))
        x = side*(.277+.273*a)
        y = .111+side*.273*b

        def rail(u, z, w, d, h, finish=color, material='wood', v=0, tilt=0):
            m.box(x+a*u-b*v, y+b*u+a*v, z, w, d, h, finish, material,
                  bevel=.002, rot=(0,tilt,rot[2]))

        for sign in (-1, 1):
            rail(sign*.255, .944, .036, .038, 1.832)
            rail(sign*.255, .018, .037, .039, .036, BRASS, 'metal')
            rail(sign*.255, .04, .038, .04, .006, IRON, 'metal')
            rail(sign*.079, 1.014, .009, .022, 1.614)
            rail(sign*.224, 1.014, .007, .026, 1.614)
        rail(0, .145, .475, .026, .129)
        rail(0, .145, .419, .035, .071)
        rail(0, 1.839, .475, .035, .042)
        rail(0, 1.014, .475, .006, 1.612, '#eddfc4', 'weave')
        for i in range(6):
            rail(0, .424+i*.234, .475, .026, .010)
        for z in (.085, .205, 1.812):
            rail(0, z, .475, .038, .019)
        # Open diamonds sit in the top and bottom transoms of the lattice.
        for z in (.321,1.698):
            rail(0, z, .475, .017, .006)
            for u in (-.152,0,.152):
                for sx in (-1,1):
                    for sz in (-1,1):
                        rail(u+sx*.036, z+sz*.036, .103, .015, .006, tilt=sx*sz*45)
        if m.detail:
            for z in (.114, .176):
                rail(0, z, .408, .036, .0025, BRASS, 'metal')
            for u in (-.255, .255):
                for z in (.089,.204,1.838):
                    m.drum(x+a*u+.019*b, y+b*u-.019*a, z, .009,.009,.004,
                           BRASS, 'metal', rot=(90,0,rot[2]))
    for sign in (-1,1):
        for z in (.31, .965, 1.62):
            m.drum(sign*.275, .129, z, .016, .016, .084, BRASS, 'metal')
            if m.detail:
                for offset in (-.031,0,.031):
                    m.drum(sign*.275, .129, z+offset, .018,.018,.021, BRASS, 'metal')
                for k in (-1, 1):
                    m.box(sign*(.275+k*.015), .129, z, .029, .004, .064, BRASS, 'metal',
                          rot=(0,0,-sign*25 if k>0 else 0))


def _deck(m, kind, color):
    _, _, w, d, _, _ = MODELS[kind]
    front = -d/2+.061
    m.box(0, 0, -.102, w, d, .135, color, bevel=.009)
    boards = 9
    for i in range(boards):
        m.box(0, d*((i+.5)/boards-.5), -.019, w, d/boards-.001, .038, color)
    for x in (-1.48, 0, 1.48):
        m.box(x, d/2-.072, -.379, .136, .144, .542, color, bevel=.011)
        m.box(x, 0, -.185, .139, d-.095, .126, color, bevel=.009)
        m.rod((x, d/2-.103, -.575), (x, front+.127, -.187), .105, color)
        if m.detail:
            m.box(x, d/2-.084, -.597, .173, .168, .062, color, bevel=.012)
            m.box(x, front+.152, -.184, .163, .189, .184, color, bevel=.016)

    def post(x, y):
        m.box(x, y, .546, .091, .091, 1.092, color, bevel=.009)
        m.box(x, y, 1.095, .117, .117, .056, color, bevel=.009)
        m.oval(x, y, 1.164, .091, .091, .112, BRASS, 'metal')
        if m.detail:
            for z in (.105, .924):
                m.box(x, y, z, .113, .113, .126, color, bevel=.012)
                m.box(x, y, z+.067, .105, .105, .012, BRASS, 'metal')

    def rail(start, end, n):
        dx, dy = (b-a for a,b in zip(start, end))
        def point(t):
            return start[0]+dx*t, start[1]+dy*t
        cx, cy = point(.5)
        m.box(cx, cy, 1.046, abs(dx)+.091, abs(dy)+.091, .078, color, bevel=.023)
        m.box(cx, cy, .101, abs(dx)+.066, abs(dy)+.066, .074, color)
        if m.detail:
            m.box(cx, cy, 1.009, abs(dx)+.083, abs(dy)+.083, .009, BRASS, 'metal')
        for i in range(1, n):
            x, y = point(i/n)
            _form(m,'newel',(x,y,.572),(.074,.074,.898),color,'wood')
            if m.detail:
                m.drum(x, y, .563, .052, .052, .009, BRASS, 'metal')
    # Open ends let gallery modules meet. Exterior balconies return to the wall.
    for x in (-1.739, 0., 1.739):
        post(x, front)
        if x:
            rail((x, front), (0, front), 12)
            if kind == 'balcony':
                post(x, -front)
                rail((x, front), (x, -front), 10)
    if m.detail:
        for z, h in ((-.038, .012), (-.135, .018)):
            m.box(0, -d/2, z, w, .028, h, BRASS, 'metal', .004)


def _ladder(m, kind, color):
    for x in (-.233, .233):
        m.box(x, 0, 1.67, .049, .08, 3.328, color, bevel=.012, rot=(-10.4, 0, 0))
        m.box(x,-.033,1.677,.025,.019,3.303,_tone(color,.88),bevel=.007,rot=(-10.4,0,0))
        for y, z in ((-.3, .054), (.299, 3.296)):
            m.drum(x, y, z, .108, .108, .076, BRASS, 'metal', rot=(0, 90, 0))
            m.drum(x, y, z, .067, .067, .079, _tone(BRASS,.55), 'metal', rot=(0,90,0))
            if m.detail:
                m.drum(x, y, z, .041, .041, .084, INK, 'metal', rot=(0, 90, 0))
    for i in range(11):
        z = .223+i*.285
        y = (z-1.67)*.1835
        m.box(0, y, z, .444, .107, .031, color, bevel=.008)
        m.box(0,y-.039,z+.015,.416,.01,.003,_tone(color,.72))
        if m.detail:
            m.rod((-.261, y, z), (.261, y, z), .014, BRASS, 'metal')


def _globe(m, color, spin):
    z = .344
    tilt, turn = radians(-23.4), radians(spin)
    # Rotate the sphere about its own tilted polar axis, leaving the graduated
    # brass meridian, equatorial band and stand fixed in the room.
    rotation = tuple(map(degrees, (
        atan2(sin(tilt)*sin(turn), cos(tilt)),
        asin(sin(tilt)*cos(turn)),
        atan2(sin(turn), cos(tilt)*cos(turn)),
    )))
    m.oval(0, 0, z, .324, .324, .324, color, 'globe', rotation)
    m.drum(0, 0, .014, .238, .238, .028, WALNUT, taper=.86, bevel=.006)
    m.drum(0, 0, .033, .204, .204, .018, BRASS, 'metal', .87)
    m.drum(0, 0, .055, .157, .157, .027, WALNUT, taper=.49)
    m.drum(0, 0, .117, .063, .063, .113, WALNUT, taper=.67)
    m.oval(0, 0, .104, .084, .084, .079, WALNUT, 'wood')
    m.drum(0, 0, .158, .063, .063, .022, BRASS, 'metal')
    m.rod((-.183*sin(tilt), 0, z-.183*cos(tilt)),
          (.183*sin(tilt), 0, z+.183*cos(tilt)), .013, BRASS, 'metal')
    # Solid rolled rims and graduated faces replace the segmented wire cage.
    # Both rest on the same post as the axle through the sphere.
    _form(m,'gimbal',(0,0,z),(.39,.39,.013),BRASS,'metal',(90,0,0))
    _form(m,'gimbal',(0,0,z),(.39,.378,.015),WALNUT,'wood')
    _form(m,'fillet',(0,0,z),(.392,.38,.005),BRASS,'metal')
    for side in (-1,1):
        m.oval(.191*side, 0, z, .028, .028, .029, BRASS, 'metal')
        m.oval(.189*side*sin(tilt),0,z+.189*side*cos(tilt),.022,.022,.022,BRASS,'metal')
    for i in range(72 if m.detail else 24):
        a = tau*i/(72 if m.detail else 24)
        major = i%(6 if m.detail else 2)==0
        m.box(.186*sin(a),-.0066,z+.186*cos(a),.002,.0006,.012 if major else .006,
              INK,'paint',rot=(0,degrees(a),0))
        if m.detail:
            m.box(.186*sin(a),-.18*cos(a),z+.0076,.002,.012 if major else .006,.0006,
                  BRASS,'metal',rot=(0,0,degrees(a)))


def _blackboard(m, kind, color):
    m.box(0, .028, .58, 1.729, .049, 1.149, color, bevel=.004)
    m.box(0, .001, .58, 1.65, .023, 1.069, '#293735', 'slate')
    _form(m, 'chalk', (0,-.0108,.58), (1.51,.0003,.934), '#b8c2b3', 'paint')
    for sign in (-1, 1):
        _form(m, 'ogee', (.843*sign, .006, .58), (1.16,.055,.054), color, 'wood',
              (0,90*sign,0))
        _form(m, 'ogee', (0, .006, .58+sign*.553), (1.74,.055,.054), color, 'wood',
              (0,0 if sign>0 else 180,0))
        m.box(.813*sign, -.011, .58, .007, .007, 1.052, WALNUT)
        m.box(0, -.011, .58+.523*sign, 1.62, .007, .007, WALNUT)
        for z in (.026,1.134):
            m.drum(.843*sign,-.015,z, .017,.017,.008, BRASS, 'metal', rot=(90,0,0))
            if m.detail:
                m.box(.843*sign,-.019,z, .011,.001,.0013, IRON,'metal',rot=(0,21*sign,0))
    # Shallow tray with a retaining lip, chalk stubs and a felt eraser.
    m.box(0, -.030, .06, 1.53, .045, .019, color)
    m.box(0, -.050, .07, 1.53, .005, .016, color)
    for x, length, chalk in ((.544,.061,LINEN), (.47,.038,'#e4b15e'), (-.55,.066,'#b6cec3')):
        m.rod((x-length/2, -.035, .075), (x+length/2, -.031, .075), .011, chalk, 'paint')
    m.box(-.31, -.03, .081, .14, .031, .023, INK, 'fabric')
    m.box(-.31, -.03, .099, .14, .032, .014, color)
    if m.detail:
        for x in (-.70, .70):
            m.box(x,-.029,.043,.022,.028,.025,color,rot=(38,0,0))
        for z in (.077,.082,.087):
            m.box(-.31,-.03,z,.14,.032,.002,'#4a4e4a','fabric')


def _study(m, kind, color):
    if kind == 'atlas':
        from room_tabletop import page_rise
        # Leather boards, sewn hollow back, curved signatures and an inset map.
        for side in (-1,1):
            m.box(.109*side, 0, .004, .212, .29, .008, color, 'leather', .002)
            for corner in (-1,1):
                m.box(.2*side, .133*corner, .005, .031, .024, .009, BRASS, 'metal')
        m.drum(0, 0, .012, .023, .023, .289, color, 'leather', rot=(90,0,0))
        _form(m,'atlas_leaves',(0,0,.028),(.416,.276,.04),'#e6d4ad','paper')
        _form(m,'atlas_edges',(0,0,.028),(.41636,.27636,.04),'#b09970','paint')
        for sign,chart in ((-1,'chart_west'),(1,'chart_east')):
            _form(m,chart,(.104*sign,0,.041),(.18,.199,.001),'#dfc692',chart)
            # Hairlines printed in the margins. The high points follow the
            # camber rather than cutting through the paper at the gutter.
            for x in (.012, .196):
                m.box(x*sign,0,.0083+page_rise(x),.001,.201,.0006,WALNUT,'paint')
            if m.detail:
                for y in (-.112,.117):
                    for j in range(18):
                        x = .026+.0088*j
                        m.box(x*sign,y,.0083+page_rise(x),.005,.00078,.0005,'#96734f','paint')
        # A satin bookmark leaves the gutter and drops over the front.
        m.box(0,-.096,.0358,.008,.085,.0014,CLAY,'fabric')
        m.box(0,-.14,.023,.008,.029,.0014,CLAY,'fabric',rot=(85,0,0))
        return

    # A fitted pen stand, glassy ceramic well, and a loose brass cap on
    # a baize-lined recess. The quill's shaft runs between the two vanes.
    m.box(0, 0, .009, .23, .145, .018, color, bevel=.008)
    m.box(0, 0, .019, .219, .133, .005, BRASS, 'metal')
    m.box(0, 0, .023, .213, .128, .009, color, bevel=.004)
    m.box(0, 0, .028, .196, .109, .003, PINE, 'velvet')
    m.drum(-.036, 0, .031, .094, .094, .006, BRASS, 'metal')
    _form(m,'ink_bottle',(-.036,0,.059),(.086,.086,.052),'#1d3935','ceramic')
    _form(m,'gimbal',(-.036,0,.084),(.057,.057,.008),BRASS,'metal')
    m.drum(-.036, 0, .081, .037, .037, .002, '#191820', 'paint')
    m.drum(.059, 0, .035, .061, .061, .011, BRASS, 'metal', .86)
    m.oval(.059, 0, .04, .048, .048, .012, BRASS, 'metal')
    m.oval(.059, 0, .048, .014, .014, .014, WALNUT, 'wood')
    m.rod((-.036, 0, .075), (.07, 0, .302), .005, '#c3985e', 'wood', .17)
    _form(m,'quill',(.031,0,.218),(.057,.014,.185),LINEN,'fabric',(0,25,0))
    if m.detail:
        for y in (-.04,.04):
            m.rod((-.089,y,.028),(.086,y,.028),.003,BRASS,'metal')
        for j in range(12):
            a = tau*j/12
            m.oval(.059+.028*cos(a),.028*sin(a),.034,.004,.004,.006,BRASS,'metal')


_BUILD = {
    'gallery': _deck, 'balcony': _deck, 'ladder': _ladder,
    'blackboard': _blackboard, 'inkwell': _study, 'atlas': _study,
    'curtains': _curtains, 'blinds': _blinds, 'island': _island,
    'door': _opening,
    'bench': _seat, 'stool': _seat,
    'diningchair': _seat, 'table': _table, 'side': _table,
    'dining': _table, 'desk': _table, 'console': _cabinet,
    'chest': _cabinet, 'bed': _bed, 'lamp': _light, 'tablelamp': _light,
    'pendant': _light, 'candle': _light, 'plant': _plant,
    'vase': _vase, 'books': _books, 'art': _frame, 'mirror': _frame,
    'pillow': _pillow, 'screen': _screen, 'glassdoor': _opening, 'opening': _opening,
}
