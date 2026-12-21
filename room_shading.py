"""Cycles surfaces. All spatial frequencies are in local metres.

Loaded only by the headless Blender process, never in the Qt editor.
"""
from functools import lru_cache
from pathlib import Path
from math import pi

import bpy
import rug_catalog
from room_data import outdoor_plate, weather_light

SCENES = Path(__file__).resolve().parent / 'scenes'


def rgb(color):
    """Convert an editor sRGB swatch to scene-linear RGB."""
    def linear(c):
        x = c / 255
        return x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4

    return tuple(map(linear, bytes.fromhex(color.lstrip('#'))))


def tint(color, factor=1):
    return (*[c * factor for c in rgb(color)], 1)


class Graph:
    """Small helpers for linking existing shader sockets or constants."""
    def __init__(self, owner):
        if not owner.node_tree:
            owner.use_nodes = True
        self.tree = owner.node_tree
        self.tree.nodes.clear()

    def set(self, node, port, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, node.inputs[port])
        else:
            node.inputs[port].default_value = value

    def node(self, kind, *values, **attributes):
        node = self.tree.nodes.new('ShaderNode' + kind)
        for key, val in attributes.items():
            setattr(node, key, val)
        for i, val in enumerate(values):
            self.set(node, i, val)
        return node

    def math(self, op, *values):
        return self.node('Math', *values, operation=op).outputs[0]

    def vector(self, op, *values):
        return self.node('VectorMath', *values, operation=op).outputs[0]

    def mix(self, factor, low, high, mode='MIX'):
        return self.node('MixRGB', factor, low, high, blend_type=mode).outputs[0]

    def ramp(self, factor, stops):
        node = self.node('ValToRGB', factor)
        colors = node.color_ramp.elements
        colors.remove(colors[1])
        for i, (at, value) in enumerate(stops):
            point = colors.new(at) if i else colors[0]
            point.position = at
            point.color = value
        return node.outputs[0]

    def noise(self, coord, scale, detail=3, distortion=0):
        node = self.node('TexNoise', coord)
        self.set(node, 'Scale', scale)
        self.set(node, 'Detail', detail)
        self.set(node, 'Distortion', distortion)
        return node.outputs['Fac']

    def image(self, stem, uv):
        image = bpy.data.images.load(str(SCENES / (stem + '.png')), check_existing=True)
        return self.node('TexImage', uv, image=image, extension='MIRROR').outputs[0]

    def relief(self, shader, height, strength, depth):
        bump = self.node('Bump')
        self.set(bump, 'Strength', strength)
        self.set(bump, 'Distance', depth)
        self.set(bump, 'Height', height)
        self.set(shader, 'Normal', bump.outputs[0])


def weather(g, direction, color, room):
    """One continuous weather field on the sky, behind all scene geometry.

    Use a unit cylinder instead of angular UVs for the particle coordinates.
    There is no seam to cross when a camera looks past the antimeridian.
    """
    kind = room.get('weather', 'Clear')
    amount = room.get('intensity', .6)
    if kind == 'Clear' or not amount:
        return color
    veil, hue = {'Rain': (.18, '#a7b6ca'), 'Fog': (.92, '#d9dfea'),
                 'Snow': (.16, '#d7e1ef'), 'Storm': (.35, '#68748d')}[kind]
    haze = g.noise(direction, 4.5, 4)
    density = g.math('ADD', .68, g.math('MULTIPLY', haze, .64))
    color = g.mix(g.math('MULTIPLY', density, amount * veil), color, tint(hue))
    if kind == 'Fog':
        return color

    snow = kind == 'Snow'
    storm = kind == 'Storm'
    flat = g.vector('MULTIPLY', direction, (1, 1, 0))
    axis = g.vector('NORMALIZE', flat)
    z = g.node('SeparateXYZ', direction).outputs[2]
    wind = (0., 0., 1.) if snow else ((.38, -.14, .065) if storm else (.11, .08, .09))
    drift = g.vector('MULTIPLY', g.node('CombineXYZ', z, z, z).outputs[0], wind)
    field = g.vector('ADD', axis, drift)
    for scale, radius, opacity in ((34, .133, .97), (87, .114, .65)):
        drops = g.node('TexVoronoi', field)
        g.set(drops, 'Scale', scale if snow else scale * 1.63)
        r = radius if snow else radius * .88
        mask = g.ramp(drops.outputs['Distance'],
                      [(r*.39, tint('#ffffff')), (r, tint('#000000'))])
        color = g.mix(g.math('MULTIPLY', mask, amount * opacity), color,
                      tint('#eef7ff', 2.1 if snow else 1.48))
    return color


def outside(world, room):
    """Wrap the landscape around the horizon. Adjacent openings share the view.

    Sky fill comes from sized area sources on the outside of the openings.
    Keep the image out of diffuse bounces and shadow rays to avoid double
    counting it and wasting samples on a tiny fraction of the environment.
    """
    g = Graph(world)
    direction = g.node('TexCoord').outputs['Generated']
    x, y, z = g.node('SeparateXYZ', direction).outputs
    angle = g.math('ARCTAN2', y, x)
    # Keep the horizon level and avoid a repeated horizon above tall windows.
    u = g.math('ADD', .28, g.math('MULTIPLY', angle, 2/pi))
    altitude = g.math('ARCTANGENT', g.math('MULTIPLY', z, 2.9))
    v = g.math('ADD', .48, g.math('MULTIPLY', altitude, .38))
    uv = g.node('CombineXYZ', u, v).outputs[0]
    if outdoor_plate(room):
        # Camera rays see transparent film. Curved and glossy surfaces
        # sample the same landscape and sky at the start of the shot.
        u = g.math('ADD', .5, g.math('MULTIPLY', angle, .5/pi))
        v = g.math('ADD', .5, g.math('MULTIPLY', g.math('ARCSINE', z), 1/pi))
        coords = g.node('CombineXYZ', u, v).outputs[0]
        env = bpy.data.images.load(str(Path.cwd()/'outside.png'))
        color = g.node('TexImage', coords, image=env, extension='REPEAT').outputs[0]
    else:
        color = weather(g, direction, g.image(room['outside'], uv), room)
    path = g.node('LightPath').outputs
    visible = g.math('MAXIMUM', path['Is Camera Ray'], path['Is Glossy Ray'])
    visible = g.math('MAXIMUM', visible, path['Is Transmission Ray'])
    _, fill = weather_light(room)
    strength = 3.2 * room['daylight'] * fill
    from room_life import MODELS, outside as is_exterior
    if any(obj['kind'] in MODELS and is_exterior(room,obj) for obj in room['objects']):
        # Open-air subjects need a diffuse hemisphere even on overcast days.
        # Shadow rays see a soft sky, glossy reflections keep the panorama.
        fill_color=tint('#dfebff',.32*room['daylight']*fill)
        background=g.node('Background',g.mix(visible,fill_color,g.vector('MULTIPLY',color,(strength,)*3)),1.)
        world.cycles.sampling_method='AUTOMATIC'
        g.node('OutputWorld',background.outputs[0])
        return
    background = g.node('Background', color, g.math('MULTIPLY', visible, strength))
    g.node('OutputWorld', background.outputs[0])
    world.cycles.sampling_method = 'NONE'


def boards(g, coord, family):
    """Return a plank pattern and a unique grain coordinate per board."""
    parquet, aged = family == 'parquet', family == 'aged'
    length, width = (.48, .12) if parquet else (2.35, .245) if aged else (1.86, .18)
    x, y, _ = g.node('SeparateXYZ', coord).outputs
    if parquet:
        # Rotate the grain and the joints together in a basketweave pattern.
        ix, iy = (g.math('FLOOR', g.math('DIVIDE', v, length)) for v in (x, y))
        odd = g.math('FLOORED_MODULO', g.math('ADD', ix, iy), 2)
        swapped = g.node('CombineXYZ', y, x).outputs[0]
        x, y, _ = g.node('SeparateXYZ', g.mix(odd, coord, swapped)).outputs
    row = g.math('FLOOR', g.math('DIVIDE', y, width))
    if not parquet:
        x = g.math('ADD', x, g.math('MULTIPLY', row, length*.37))
    col = g.math('FLOOR', g.math('DIVIDE', x, length))
    uv = g.node('CombineXYZ', x, y).outputs[0]
    planks = g.node('TexBrick', uv, offset=0)
    for key, value in {'Scale': 1, 'Brick Width': length, 'Row Height': width,
                       'Mortar Size': .003 if aged else .0019, 'Mortar Smooth': .69,
                       'Mortar': tint('#18120f'), 'Color1': tint('#ffffff'),
                       'Color2': tint('#b5a99f')}.items():
        g.set(planks, key, value)
    seed = g.math('ADD', g.math('MULTIPLY', row, 3.17), g.math('MULTIPLY', col, 2.43))
    return planks, g.node('CombineXYZ', x, y, seed).outputs[0]


def wood(g, coord, shader, color, axis, family):
    """Undulating annular rings, open grain and fine pores at different scales."""
    aged = family == 'aged'
    if family != 'wood':
        planks, coord = boards(g, coord, family)
    else:
        # Cut each component from a different part of the timber. Local
        # coordinates keep the figure stable as a model moves or rotates.
        seed = g.node('ObjectInfo').outputs['Random']
        coord = g.vector('ADD', coord, g.vector('MULTIPLY', seed, (1.74, 2.91, 1.26)))
    scale = [9, 9, 9]
    scale[axis] = 1.3
    fibre = g.vector('MULTIPLY', coord, scale)
    band = g.noise(fibre, 1.8, 4, .36)
    grain = g.noise(fibre, 13, 2.5, .16)
    pores = g.noise(fibre, 53, 2)
    rings = g.node('TexWave', fibre, wave_type='RINGS', rings_direction='XYZ'[axis])
    for port, value in [('Scale', 1.64), ('Distortion', 5.7), ('Detail', 3.6)]:
        g.set(rings, port, value)
    dark = g.math('POWER', rings.outputs['Fac'], 3.7)
    body = g.ramp(band, [(.14, tint(color, .34)), (.40, tint(color, .78)),
                         (.59, tint(color, 1.21)), (.64, tint(color, .83)),
                         (.73, tint(color, 1.33)), (.91, tint(color, .68))])
    body = g.mix(dark, body, tint(color, .65 if family == 'wood' else .29 if aged else .51))
    pigment = g.mix(.34, body, grain, 'MULTIPLY')
    h = g.math('SUBTRACT', g.math('ADD', grain, pores), g.math('MULTIPLY', dark, .32))
    if family != 'wood':
        pigment = g.mix(1, pigment, planks.outputs['Color'], 'MULTIPLY')
        h = g.math('SUBTRACT', h, g.math('MULTIPLY', planks.outputs['Fac'], 5))
    g.set(shader, 'Base Color', pigment)
    g.set(shader, 'Roughness', g.math('ADD', .33 if aged else .18,
                                     g.math('MULTIPLY', grain, .37)))
    g.set(shader, 'Coat Weight', .08 if aged else .21)
    g.set(shader, 'Coat Roughness', .36 if aged else .22)
    g.relief(shader, h, .62, .0021 if aged else .00095)


# Ring spacing and figure amplitude in mm, latewood contrast, pore relief,
# knot radius in cell units, base roughness, and thickness of clear finish.
_TIMBER = {
    'oak':       (12, 26, .45, .80, .14, .38, .19),
    'walnut':    (15, 46, .47, .53, .18, .32, .29),
    'ash':       (17, 25, .48, .82, .13, .43, .12),
    'ebony':     ( 7, 11, .31, .15,   0, .23, .47),
    'rosewood':  (14, 43, .68, .27, .10, .27, .40),
    'mahogany':  ( 9, 23, .43, .47, .08, .31, .32),
    'driftwood': (16, 35, .57, 1.5, .24, .78,   0),
    'cherry':    (11, 33, .41, .35, .14, .33, .23),
    'lacquer':   (10, 20, .12, .03,   0, .18, .96),
    'pine':      (20, 24, .52, .68, .29, .45, .11),
    'maple':     ( 8, 14, .24, .22, .07, .33, .22),
}


def timber(g, coord, shader, color, axis, finish):
    """Saw each component through a solid growth field along its long axis.

    A change in cutting depth exposes arches on wide faces and rings at the
    ends. Local coordinates keep the grain fixed during rotation/placement.
    """
    spacing, warp, contrast, relief, knot_radius, roughness, coat = _TIMBER[finish]
    m = g.math
    xyz = g.node('SeparateXYZ', coord).outputs
    seed = g.node('ObjectInfo').outputs['Random']
    length = m('ADD', xyz[axis], m('MULTIPLY', seed, 7.3))
    width = xyz[(axis+1) % 3]
    depth = xyz[(axis+2) % 3]
    p = g.node('CombineXYZ', length, width, depth).outputs[0]
    figure = g.noise(g.vector('MULTIPLY', p, (1., 1.8, 1.8)), 2.2, 4, .35)
    drift = m('MULTIPLY', m('SUBTRACT', figure, .5), warp * .001)
    # The pith wanders along the tree and rarely passes through the centre
    # of a board. Offset the cut and vary ring spacing with the fibre field.
    axis_drift = g.noise(p, 1.34, 3, .49)
    centre = m('MULTIPLY_ADD', seed, .162, -.081)
    width = m('ADD', width, m('MULTIPLY_ADD', m('SUBTRACT', axis_drift, .5), .081, centre))
    cross = m('ADD', depth, m('MULTIPLY_ADD', seed, .14, .055))
    fibre = g.vector('MULTIPLY', p, (1., 14., 14.))
    grain = g.noise(fibre, 3.2, 4, .36)
    if knot_radius:
        # Elliptical branches locally displace the surrounding growth rings.
        cells = g.node('TexVoronoi', g.vector('MULTIPLY', p, (2.9, 5., 4.)))
        g.set(cells, 'Scale', 1.)
        core = m('MAXIMUM', 0., m('SUBTRACT', 1., m('DIVIDE', cells.outputs['Distance'], knot_radius)))
        knot = m('MULTIPLY', core, core)
        drift = m('MULTIPLY_ADD', knot, .041, drift)
    cross = m('ADD', cross, drift)
    radius = m('SQRT', m('ADD', m('MULTIPLY', width, width), m('MULTIPLY', cross, cross)))
    phase = m('MULTIPLY_ADD', radius, 2000*pi/spacing, m('MULTIPLY', grain, 1.57))
    band = m('MULTIPLY_ADD', m('SINE', phase), .5, .5)
    latewood = m('POWER', band, 2.1 if finish in ('ash', 'pine') else 4.6)

    pores = g.noise(fibre, 24, 2)
    dye = g.mix(figure, tint(color, 1.-contrast*.74), tint(color, 1.+contrast))
    dye = g.mix(latewood, dye, tint(color, 1.-contrast))
    if knot_radius:
        dye = g.mix(knot, dye, tint(color, .08))
    if finish in ('rosewood', 'mahogany', 'ebony'):
        ribbon = g.noise(g.vector('MULTIPLY', p, (1., 8., 8.)), 4., 3, .89)
        accent = {'rosewood': '#331518', 'mahogany': '#d67a42', 'ebony': '#745037'}[finish]
        stripe = g.ramp(ribbon, [(.51, tint('#000000')), (.67, tint('#a1a1a1'))])
        dye = g.mix(stripe, dye, tint(accent))
    elif finish == 'driftwood':
        bleached = g.ramp(grain, [(.27, tint('#241912')), (.46, tint(color)),
                                   (.59, tint('#bdb7ac')), (.77, tint('#e0d8c8'))])
        dye = g.mix(.58, dye, bleached)
    elif finish in ('oak', 'ash'):
        flecks = g.noise(g.vector('MULTIPLY', p, (2., 1., 7.)), 63, 2)
        rays = g.ramp(flecks, [(.63, tint('#000000')), (.8, tint('#c4c4c4'))])
        dye = g.mix(rays, dye, tint(color, 1.51))

    # Cut ends absorb more stain and scatter more light than polished faces.
    normal = g.node('VectorTransform', g.node('NewGeometry').outputs['Normal'],
                    vector_type='NORMAL', convert_from='WORLD', convert_to='OBJECT')
    across = g.node('SeparateXYZ', normal.outputs[0]).outputs[axis]
    ends = m('POWER', m('ABSOLUTE', across), 5.)
    pigment = g.mix(.31*contrast, dye, grain, 'MULTIPLY')
    g.set(shader, 'Base Color', g.mix(ends, pigment, tint('#d8c5ae'), 'MULTIPLY'))
    gloss = m('MULTIPLY_ADD', m('SUBTRACT', pores, .5), .27*relief, roughness)
    g.set(shader, 'Roughness', m('MULTIPLY_ADD', ends, .11, gloss))
    g.set(shader, 'Coat Weight', coat)
    g.set(shader, 'Coat Roughness', .054 if finish == 'lacquer' else roughness*.67)
    height = m('MULTIPLY_ADD', latewood, -.24, m('ADD', grain, pores))
    g.relief(shader, height, .57, .00149*relief)


def flagstone(g, coord, shader, color):
    # Slightly eroded joints between differently coloured, uneven pieces.
    wobble = g.noise(coord, 12, 4)
    patch = g.vector('MULTIPLY', coord, (.87, 1.32, 1))
    patch = g.vector('ADD', patch, g.math('MULTIPLY', wobble, .048))
    edges = g.node('TexVoronoi', patch, feature='DISTANCE_TO_EDGE')
    slab = g.node('TexVoronoi', patch)
    for node in (edges, slab):
        node.voronoi_dimensions = '2D'
        g.set(node, 'Scale', 1.62)
        g.set(node, 'Randomness', .66)
    mask = g.ramp(edges.outputs['Distance'], [(.007, tint('#000000')), (.018, tint('#ffffff'))])
    vein = g.noise(coord, 4, 6, .48)
    dye = g.mix(slab.outputs['Color'], tint(color, .54), tint(color, 1.24))
    dye = g.mix(.57, dye, vein, 'MULTIPLY')
    g.set(shader, 'Base Color', g.mix(mask, tint('#554d41'), dye))
    g.set(shader, 'Roughness', .73)
    pits = g.noise(coord, 145)
    height = g.math('ADD', mask, g.math('MULTIPLY', g.math('ADD', wobble, pits), .21))
    g.relief(shader, height, .73, .012)


def weave(g, coord, shader, color):
    # Crossed yarns remain stable in object space as each part is rotated.
    fibres = g.noise(coord, 238, 2)
    weave_coord = g.vector('ADD', coord, g.math('MULTIPLY', fibres, .00075))
    x, y, z = g.node('SeparateXYZ', weave_coord).outputs
    def yarn(a, b, frequency):
        phase = g.math('ADD', a, g.math('MULTIPLY', b, .77))
        return g.math('SINE', g.math('MULTIPLY', phase, frequency))
    threads = g.math('MULTIPLY', yarn(x, z, 2760.), yarn(y, z, 2480.))
    slubs = g.noise(g.vector('MULTIPLY', coord, (1., 6., 2.)), 8.8, 3, .88)
    stripe = g.math('ABSOLUTE', g.math('SUBTRACT', slubs, .42))
    gather = g.ramp(stripe, [(0, tint('#080808')), (.072, tint('#ffffff'))])
    cloth = g.mix(fibres, tint(color, .38), tint(color, 1.42))
    g.set(shader, 'Base Color', g.mix(.15, cloth, gather, 'MULTIPLY'))
    g.set(shader, 'Roughness', .79)
    g.set(shader, 'Sheen Weight', .33)
    g.set(shader, 'Sheen Roughness', .61)
    height = g.math('ADD', g.math('MULTIPLY', threads, .21), g.math('ADD', fibres, gather))
    g.relief(shader, height, .61, .0017)


def _rug_distance(g, u, v, outline, sx, sy, fringe):
    """Distance to finite edges, including re-entrant corners of a custom cut."""
    m = g.math
    point = g.node('CombineXYZ',u,v,0.).outputs[0]
    points = [(x*2.85*sx,y*1.96*sy,0.) for x,y in outline]
    sides,ends = [],[]
    for i,b in enumerate(points):
        a = points[i-1]
        dx,dy = b[0]-a[0],b[1]-a[1]
        ray = (dx,dy,0.)
        offset = g.vector('SUBTRACT',point,a)
        dot = g.node('VectorMath',offset,ray,operation='DOT_PRODUCT').outputs['Value']
        project = g.node('MapRange',dot,0.,dx*dx+dy*dy,0.,1.,clamp=True).outputs[0]
        foot = g.vector('MULTIPLY',ray,project)
        dist = g.node('VectorMath',offset,foot,operation='DISTANCE').outputs['Value']
        (ends if abs(dy)>=abs(dx) else sides).append(dist)

    def nearest(values):
        # Balanced reductions keep the shader depth small for many handles.
        while len(values)>1:
            pairs = [m('MINIMUM',a,b) for a,b in zip(values[::2],values[1::2])]
            values = pairs + (values[-1:] if len(values)%2 else [])
        return values[0] if values else 1.e4

    side,end = nearest(sides),nearest(ends)
    vertical = m('LESS_THAN',end,side)
    edge = m('MINIMUM',side,end)
    return (m('MULTIPLY_ADD',vertical,-.037,edge) if fringe else edge),vertical


def rug_material(g, coord, shader, color, options):
    """Match the draft's metric repeats while resolving individual knots in Cycles."""
    pattern = options.get('rug_pattern','Berber')
    fibre = options.get('rug_fibre','Knotted wool')
    sx,sy = options.get('rug_scale',(1.,1.))
    m = g.math
    local = coord
    coord = g.vector('MULTIPLY',coord,(sx,sy,1.))
    fibres = g.noise(coord, 310, 3)
    knots = g.noise(coord, 96, 3, .4)
    irregular = m('MULTIPLY_ADD', knots, .016, -.008)
    u,v,_ = g.node('SeparateXYZ', coord).outputs
    a,b = m('ADD',u,irregular),m('SUBTRACT',v,irregular)
    x,y = m('ABSOLUTE',a),m('ABSOLUTE',b)
    outline = options.get('rug_outline')

    def distance(a,b):
        return m('ABSOLUTE', m('SUBTRACT',a,b))

    def band(field, centre, width):
        return m('LESS_THAN',distance(field,centre),width*.5)

    def repeat(value, pitch):
        return distance(m('FLOORED_MODULO',m('ADD',value,pitch/2),pitch), pitch/2)

    trim = tint(options.get('rug_trim','#ebe1ce'))
    umber, clay = tint('#633e2b'), tint('#b36040')
    if pattern=='Berber':
        x,y = m('DIVIDE',x,sx), m('DIVIDE',y,sy)
        if outline:
            a,b = m('DIVIDE',a,sx),m('DIVIDE',b,sy)
        sx=sy=1.
    if outline:
        edge,vertical = _rug_distance(g,a,b,outline,sx,sy,options.get('rug_edge')=='Fringe')
    else:
        edge = m('MINIMUM', m('SUBTRACT',1.375*sx,x), m('SUBTRACT',.98*sy,y))
    dye = tint(color)
    if pattern in rug_catalog.DESIGNS:
        # Generated coordinates span exactly one bevelled rug, before the
        # parent object's independent width, depth and rotation transforms.
        path = rug_catalog.texture_path(pattern)
        image = bpy.data.images.load(str(path), check_existing=True)
        uv = g.node('TexCoord').outputs['Generated']
        ink = g.node('TexImage', uv, image=image, extension='EXTEND').outputs[0]
        dye = g.mix(1., ink, dye, 'MULTIPLY')
    elif pattern!='Solid':
        for offset,width,pigment in ((.022,.018,tint(color,.5)),(.062,.027,trim),
                                     (.11,.014,umber if pattern=='Berber' else trim),
                                     (.148,.01,tint(color,.28))):
            dye = g.mix(band(edge,offset,width),dye,pigment)
    if pattern=='Berber':
        border = dye
        # Three lozenges and the alternating stitches along both long edges.
        dx = m('MINIMUM',x,distance(x,.728))
        diamond = m('MULTIPLY_ADD',dx,.866,m('MULTIPLY',y,.5))
        for offset,width,pigment in ((.315,.026,trim),(.258,.015,umber),(.102,.024,clay)):
            dye = g.mix(band(diamond,offset,width),dye,pigment)
        stitch = m('GREATER_THAN',m('SINE',m('MULTIPLY',dx,146.)),.06)
        dye = g.mix(m('MULTIPLY',band(diamond,.189,.013),stitch),dye,trim)
        dye = g.mix(m('LESS_THAN',m('ADD',dx,y),.052),dye,umber)
        repeat = m('MODULO',m('ADD',x,.06),.12)
        dot = m('ADD',distance(repeat,.06),distance(y,.741))
        dots = m('MULTIPLY',m('LESS_THAN',dot,.033),m('LESS_THAN',x,1.13))
        dark = m('LESS_THAN',m('COSINE',m('MULTIPLY',x,pi/.12)),0.)
        dye = g.mix(dots,dye,g.mix(dark,trim,clay))
        if outline:
            dye = g.mix(m('GREATER_THAN',edge,.15),border,dye)
    elif pattern in ('Kilim','Trellis','Pinstripe'):
        field = dye
        if pattern=='Kilim':
            a,b = repeat(x,.57), repeat(y,.41)
            diamond = m('ADD',a,m('MULTIPLY',b,.285/.205))
            field = g.mix(m('LESS_THAN',diamond,.231),field,tint(color,.4))
            for offset,width,pigment in ((.228,.039,trim),(.139,.019,clay),(.068,.06,trim)):
                field = g.mix(band(diamond,offset,width),field,pigment)
            field = g.mix(band(b,0,.01),field,trim)
        elif pattern=='Trellis':
            a,b = repeat(m('ADD',x,y),.38), repeat(m('SUBTRACT',x,y),.38)
            field = g.mix(band(m('MINIMUM',a,b),.024,.012),field,trim)
            field = g.mix(m('LESS_THAN',m('ADD',a,b),.06),field,trim)
        else:
            stripe = repeat(x,.23)
            field = g.mix(band(stripe,0,.037),field,trim)
            field = g.mix(band(stripe,.045,.007),field,trim)
        dye = g.mix(m('GREATER_THAN',edge,.15),dye,field)
    # Keep thread size and bump depth independent of the dimensions of the rug.
    relief = m('ADD',fibres,knots)
    sheen, rough, depth, scale = .37,.93,.004,(1.,4.,1.)
    if fibre=='Flatweave':
        warp = m('SINE',m('MULTIPLY',u,1970))
        weft = m('SINE',m('MULTIPLY',v,1740))
        relief = m('MULTIPLY_ADD',warp,weft,fibres)
        sheen, rough, depth, scale = .18,.84,.0012,(1.,10.,1.)
    elif fibre=='Silk':
        sheen, rough, depth, scale = .62,.41,.0008,(7.,1.,1.)
        g.set(shader, 'Sheen Roughness', .34)
    elif fibre=='Bouclé':
        relief = m('ADD',relief,g.noise(coord,145,2,1.5))
        sheen, rough, depth, scale = .46,.97,.006,(2.,2.,1.)
        dye = g.mix(.48,dye,knots,'MULTIPLY')
    if outline and options.get('rug_edge')=='Fringe':
        # Strand relief stays inside the editable boundary, even in narrow notches.
        strands = m('SINE',m('MULTIPLY_ADD',v,493.,knots))
        fringe = m('LESS_THAN',edge,0.)
        dye = g.mix(fringe,dye,g.mix(.46,trim,m('MULTIPLY_ADD',strands,.35,.65),'MULTIPLY'))
        relief = m('MULTIPLY_ADD',fringe,strands,relief)
    # Twist along the exposed pile. Break up the cut tips independently of
    # the longer brushed patches, so even flat colours catch grazing light.
    tufts = g.noise(g.vector('MULTIPLY',coord,(1.,.68,1.)), 202., 3, .38)
    tips = g.noise(g.vector('MULTIPLY',coord,(.72,1.,1.)), 615., 2)
    relief = m('MULTIPLY_ADD',tufts,.68,m('MULTIPLY_ADD',tips,.42,relief))
    if pattern in rug_catalog.DESIGNS:
        relief = m('MULTIPLY_ADD',g.node('RGBToBW',ink).outputs[0],.26,relief)
    nap = g.noise(g.vector('MULTIPLY',coord,scale), 7., 3)
    dye = g.mix(.28,dye,nap,'MULTIPLY')
    dye = g.mix(.37,dye,tufts,'MULTIPLY')
    dye = g.mix(.25,dye,tips,'MULTIPLY')
    # A continuous overcast stitch follows the roll and the inset seam of
    # the pile mesh. Use the local profile but count stitches in metres.
    a,b,z = g.node('SeparateXYZ',local).outputs
    if outline:
        hem = m('ADD',edge,m('LESS_THAN',edge,0.))
    else:
        dx = m('SUBTRACT',1.375,m('ABSOLUTE',a))
        dy = m('SUBTRACT',.98,m('ABSOLUTE',b))
        hem = m('MINIMUM',dx,dy)
        vertical = m('LESS_THAN',dx,dy)
    along = m('MULTIPLY_ADD',vertical,m('SUBTRACT',v,u),u)
    phase = m('MULTIPLY_ADD',.24,hem,m('MULTIPLY_ADD',.18,z,along))
    wrap = m('SINE',m('MULTIPLY_ADD',1610.,phase,m('MULTIPLY',.75,knots)))
    cord = m('LESS_THAN',hem,.012)
    shadow = g.ramp(hem,[(.010,(1,1,1,1)),(.0135,(.4,.4,.4,1)),(.017,(1,1,1,1))])
    thread = m('MULTIPLY_ADD',.34,wrap,.84)
    dye = g.mix(1.,g.mix(cord,dye,thread,'MULTIPLY'),shadow,'MULTIPLY')
    relief = m('MULTIPLY_ADD',m('MULTIPLY',cord,wrap),.27,relief)
    g.set(shader, 'Base Color', dye)
    g.set(shader, 'Sheen Weight', .46*sheen)
    g.set(shader, 'Roughness', rough)
    g.relief(shader, relief, .77, depth)


def velvet(g, coord, shader, color):
    """Tilt the nap with the upholstered part and the direction of brushing."""
    geometry = g.node('NewGeometry').outputs
    brush = g.noise(g.vector('MULTIPLY', coord, (3., 1., 1.4)), 6., 4, .42)
    fibres = g.noise(g.vector('MULTIPLY', coord, (4., 1., 1.1)), 197., 2)
    # Project the local pile direction into the tangent plane. Viewed against
    # the nap a fold catches more light than the same fold seen from behind.
    local = g.node('CombineXYZ', g.math('SUBTRACT', brush, .5), 1., .71).outputs[0]
    axis = g.node('VectorTransform', local, vector_type='VECTOR',
                  convert_from='OBJECT', convert_to='WORLD').outputs[0]
    normal = geometry['Normal']
    across = g.vector('CROSS_PRODUCT', normal, axis)
    tangent = g.vector('NORMALIZE', g.vector('CROSS_PRODUCT', across, normal))
    view = g.node('VectorMath', tangent, geometry['Incoming'], operation='DOT_PRODUCT')
    nap = g.math('MULTIPLY_ADD', view.outputs['Value'], .42, brush)
    dye = g.mix(nap, tint(color, .36), tint(color, 1.16))
    g.set(shader, 'Base Color', dye)
    g.set(shader, 'Roughness', .68)
    g.set(shader, 'Specular IOR Level', .24)
    g.set(shader, 'Sheen Weight', .87)
    g.set(shader, 'Sheen Tint', g.mix(.26, tint(color, 1.48), tint('#fff4eb')))
    g.set(shader, 'Sheen Roughness', .46)
    g.relief(shader, fibres, .39, .00033)


def masonry(g, coord, shader, color, family, albedo=None, displacement=None):
    """Mineral bands, open pores and grain in local metres, at three scales."""
    def finish(pigment, height, strength, depth):
        if albedo is not None:
            pigment = g.mix(.48 if family=='fieldstone' else .29,pigment,albedo)
            height = g.math('MULTIPLY_ADD',displacement,1.65,height)
        g.set(shader,'Base Color',pigment)
        g.relief(shader,height,strength,depth)

    # Vary the starting point on each brick and turned column.
    seed = g.node('ObjectInfo').outputs['Random']
    p = g.vector('ADD',coord,seed)
    dust = g.noise(p,410.,2)
    clay = family=='fireclay'
    if family=='fieldstone':
        # Split rock exposes pale aggregate, seams and dark open pores.
        bed = g.vector('MULTIPLY',p,(1.,1.,2.6))
        layers = g.noise(bed,8,6,.37)
        grain = g.noise(p,132,4,.26)
        vein = g.ramp(layers,[(.21,tint(color,.54)),(.415,tint(color,.87)),
                       (.49,tint(color,1.07)),(.6,tint(color,.99)),(.73,tint(color,1.26))])
        pigment = g.mix(.32,vein,grain,'MULTIPLY')
        g.set(shader,'Roughness',g.math('MULTIPLY_ADD',dust,.27,.64))
        chip = g.math('MULTIPLY_ADD',grain,.74,g.noise(bed,36,4,.21))
        finish(pigment,g.math('MULTIPLY_ADD',dust,.15,chip),.79,.004)
        return
    if family=='travertine':
        warp = g.math('MULTIPLY',g.noise(p,3.4,5,.33),.038)
        bed = g.vector('MULTIPLY',g.vector('ADD',p,warp),(1.,1.,17.))
        strata = g.noise(bed,4.,5,.21)
        p = g.vector('MULTIPLY',p,(.6,.85,1.9))
    elif clay:
        strata = g.noise(g.vector('MULTIPLY',p,(.72,1.,3.6)),22,5,.46)
    else:
        strata = g.noise(p,8.,5,.12)
    # The worn mortar line catches light. The dark grains have real relief.
    grain = g.noise(p,87,4,.16)
    pits = g.ramp(grain,[(.24,tint('#171717')),(.32,tint('#ededed')),(.76,tint('#ffffff'))])
    contrast = .82 if clay else .44
    mineral = g.mix(strata,tint(color,1-contrast),tint(color,1+contrast))
    stain = g.mix(.52 if clay else .29,mineral,pits,'MULTIPLY')
    pigment = g.mix(.15,stain,dust,'MULTIPLY')
    g.set(shader,'Roughness',g.math('MULTIPLY_ADD',grain,.33,.64 if clay else .43))
    relief = g.math('ADD',g.math('MULTIPLY_ADD',pits,1.3,grain),g.math('MULTIPLY',dust,.31))
    finish(pigment,relief,.76,.0035 if clay else .0011)


def leather(g, coord, shader, color):
    """Full-grain hide with polished high spots and recessed pebble edges."""
    pores = g.noise(coord, 628., 2)
    wrinkles = g.noise(g.vector('MULTIPLY', coord, (1., 5.7, 2.2)), 8.6, 4, .58)
    # A warped three-dimensional field also covers the ends and the welts.
    warp = g.math('MULTIPLY', g.noise(coord, 177., 3), .0015)
    hide = g.vector('ADD', g.vector('MULTIPLY', coord, (1., 1.32, 1.48)), warp)
    grain = g.node('TexVoronoi', hide, feature='DISTANCE_TO_EDGE')
    g.set(grain, 'Scale', 234.)
    pebble = g.ramp(grain.outputs['Distance'], [(0., tint('#181818')),
                    (.052, tint('#b4b4b4')), (.19, tint('#ffffff'))])
    fold = g.math('ABSOLUTE', g.math('SUBTRACT', wrinkles, .48))
    crease = g.ramp(fold, [(0., tint('#414141')), (.059, tint('#ffffff'))])
    patina = g.noise(coord, 5.7, 5, .21)
    r, green, b = rgb(color)
    dye = g.mix(patina, tint(color, .53), (r*1.46, green*1.31, b*1.17, 1.))
    dye = g.mix(.15, g.mix(.21, dye, pebble, 'MULTIPLY'), crease, 'MULTIPLY')
    g.set(shader, 'Base Color', dye)
    g.set(shader, 'Roughness', g.math('MULTIPLY_ADD', patina, -.26, .54))
    g.set(shader, 'Coat Weight', .19)
    g.set(shader, 'Coat Roughness', g.math('MULTIPLY_ADD', pebble, -.18, .44))
    grain = g.math('MULTIPLY_ADD', pores, .39, pebble)
    g.relief(shader, g.math('MULTIPLY_ADD', crease, 1.35, grain), .63, .00039)


def boucle(g, coord, shader, color):
    """Loops of chunky yarn over a darker backing, with a soft fibre halo."""
    fuzz = g.noise(coord, 366, 3)
    yarn = g.noise(coord, 109, 3, .35)
    warp = g.vector('ADD', coord, g.math('MULTIPLY', yarn, .0031))
    tufts = g.node('TexVoronoi', warp)
    g.set(tufts, 'Scale', 155.)
    loops = g.ramp(tufts.outputs['Distance'], [(.08, tint('#545454')),
                   (.29, tint('#ffffff')), (.51, tint('#686868')), (.76, tint('#282828'))])
    height = g.math('MULTIPLY_ADD', loops, .65, g.math('ADD', yarn, fuzz))
    tips = g.mix(.13, tint(color, 1.12), tint('#fff5e1'))
    dye = g.mix(yarn, tint(color, .69), tips)
    g.set(shader, 'Base Color', g.mix(.30, dye, loops, 'MULTIPLY'))
    g.set(shader, 'Roughness', .91)
    g.set(shader, 'Sheen Weight', .44)
    g.set(shader, 'Sheen Tint', g.mix(.25, tint(color), tint('#fff6e9')))
    g.set(shader, 'Sheen Roughness', .77)
    g.relief(shader, height, .86, .0031)


def globe(g, coord, shader, color):
    # Axis and spin are already in the sphere's rotation. Project its local
    # normal so the map follows the brass gimbal around the tilted pole.
    x, y, z = g.node('SeparateXYZ', g.vector('NORMALIZE', coord)).outputs
    u = g.math('ADD', .5, g.math('MULTIPLY', g.math('ARCTAN2', y, x), .5/pi))
    v = g.math('ADD', .5, g.math('MULTIPLY', g.math('ARCSINE', z), 1/pi))
    ink = g.image('globe', g.node('CombineXYZ', u, v).outputs[0])
    red, green, _ = g.node('SeparateXYZ', ink).outputs
    sea = g.math('GREATER_THAN', green, red)
    g.set(shader, 'Base Color', g.mix(g.math('MULTIPLY', sea, .52), ink, tint(color)))
    g.set(shader, 'Roughness', .39)
    g.set(shader, 'Coat Weight', .13)
    g.relief(shader, g.noise(coord, 130), .38, .00067)


def needlework(g, coord, shader, color, family):
    """Wool, pressed felt and satin at a physical yarn scale."""
    m = g.math
    fuzz = g.noise(coord, 860, 2.5)
    shade = g.noise(coord, 38, 4, .22)
    dye = g.mix(shade, tint(color,.68), tint(color,1.25))
    g.set(shader, 'Sheen Tint', g.mix(.25, tint(color), tint('#fff9ec')))
    if family == 'knit':
        # A pair of inclined yarns dips behind each stitch in the row above.
        # Keep the courses continuous around the sides of the curved ankle.
        x, y, z = g.node('SeparateXYZ', coord).outputs
        drift = m('MULTIPLY_ADD', shade, .0017, -.00085)
        u = m('MULTIPLY_ADD', y, .61, m('ADD', x, drift))
        v = m('ADD', z, drift)
        column = m('MULTIPLY', u, 2*pi/.006)
        leg = m('ABSOLUTE', m('SINE', m('MULTIPLY', .5, column)))
        course = m('MULTIPLY_ADD', v, 2*pi/.0046, m('MULTIPLY',leg,-4.1))
        course = m('MULTIPLY_ADD', m('COSINE',course), .5, .5)
        loop = m('MULTIPLY', m('SINE',m('MULTIPLY',pi,leg)),
                 m('MULTIPLY_ADD',course,.66,.34))
        height = m('MULTIPLY_ADD',fuzz,.26,loop)
        yarn = g.mix(loop, tint(color,.60), tint(color,1.47))
        g.set(shader,'Base Color',g.mix(.2,yarn,dye))
        g.set(shader,'Roughness',.82)
        g.set(shader,'Sheen Weight',.38)
        g.set(shader,'Sheen Roughness',.69)
        g.relief(shader, height, .71, .00145)
    elif family == 'felt':
        nap = g.noise(g.vector('MULTIPLY',coord,(1.,2.1,1.)),210,3,.35)
        g.set(shader,'Base Color',g.mix(.24,dye,nap,'MULTIPLY'))
        g.set(shader,'Roughness',.89)
        g.set(shader,'Sheen Weight',.38)
        g.set(shader,'Sheen Roughness',.72)
        g.relief(shader,m('ADD',nap,fuzz),.53,.00039)
    else:
        # Fine weft, with a second broad highlight running along the ribbon.
        fibre = g.noise(g.vector('MULTIPLY',coord,(1.,12.,7.)),126,2)
        g.set(shader,'Base Color',dye)
        g.set(shader,'Roughness',m('MULTIPLY_ADD',fibre,.19,.22))
        g.set(shader,'Sheen Weight',.46)
        g.set(shader,'Sheen Roughness',.34)
        for port in ('Anisotropic', 'Anisotropic IOR Level'):
            if port in shader.inputs:
                g.set(shader,port,.58)
                break
        g.set(shader,'Tangent',g.node('VectorTransform',(1.,0.,0.),vector_type='VECTOR',
                                      convert_from='OBJECT',convert_to='WORLD').outputs[0])
        g.relief(shader,fibre,.28,.00013)


def squash(g, coord, shader, color):
    """Axial striations under a wax bloom with isolated rough russet flecks."""
    m = g.math
    veil = g.noise(coord, 13, 4, .36)
    p = g.vector('MULTIPLY',coord,(1.,1.,.125))
    streak = g.noise(p, 88, 3, .15)
    grain = g.noise(coord, 420, 3, .48)
    pores = g.noise(coord, 151, 3)
    freckle = g.ramp(pores,[(.665,tint('#000000')),(.755,tint('#ffffff'))])
    shade = m('MULTIPLY_ADD',veil,.49,m('MULTIPLY',streak,.51))
    skin = g.ramp(shade,[(.19,tint(color,.38)),(.38,tint(color,.72)),
                          (.57,tint(color,1.05)),(.74,tint(color,1.37))])
    amber = g.mix(.48,skin,tint('#f9bf61'))
    skin = g.mix(m('POWER',streak,4), skin, amber)
    g.set(shader,'Base Color',g.mix(freckle,skin,g.mix(grain,tint('#773d13'),tint('#dda868'))))
    rough = m('MULTIPLY_ADD',pores,.22,.265)
    g.set(shader,'Roughness',m('MULTIPLY_ADD',freckle,.24,rough))
    g.set(shader,'Subsurface Weight',.135)
    g.set(shader,'Subsurface Scale',.0046)
    g.set(shader,'Coat Weight',.14)
    g.set(shader,'Coat Roughness',.24)
    peel = m('MULTIPLY_ADD',grain,.28,m('ADD',streak,freckle))
    g.relief(shader,peel,.54,.00125)


def ornament(g, coord, shader, family, color, power):
    if family == 'lacquer':
        # The grain of the turned blank just reads under the enamel.
        grain = g.noise(g.vector('MULTIPLY',coord,(1.,1.,.096)),248,3,.18)
        wear = g.noise(coord,74,4,.17)
        dye = g.mix(grain,tint(color,.77),tint(color,1.19))
        exposed = g.ramp(wear,[(.72,tint('#000000')),(.84,tint('#999999'))])
        g.set(shader,'Base Color',g.mix(exposed,dye,tint('#b07d50')))
        g.set(shader,'Roughness',g.math('MULTIPLY_ADD',wear,.31,.18))
        g.set(shader,'Coat Weight',.44)
        g.set(shader,'Coat Roughness',.185)
        g.relief(shader,grain,.27,.00028)
    elif family == 'bauble':
        # Silvered blown glass. Leave the clear outer reflection untinted.
        silver = g.noise(coord,71,3)
        g.set(shader,'Metallic',.71)
        g.set(shader,'Coat Weight',.91)
        g.set(shader,'Coat Roughness',.065)
        g.set(shader,'Base Color',g.mix(silver,tint(color,.76),tint(color,1.23)))
        g.set(shader,'Roughness',g.math('MULTIPLY_ADD',silver,.12,.093))
        g.relief(shader,g.noise(coord,29,3),.23,.00055)
    else:
        bulb = family == 'fairy_light'
        g.set(shader,'Base Color',tint(color,.49 if bulb else .14))
        g.set(shader,'Roughness',.125 if bulb else .81)
        g.set(shader,'Coat Weight',.76 if bulb else .02)
        g.set(shader,'Emission Color',tint(color))
        g.set(shader,'Emission Strength',(15 if bulb else 5.6)*power)


def flame(g, coord, color, power):
    # Noise-cut edges and cooler tips on a cluster of tapered flame meshes.
    h = g.node('SeparateXYZ', g.node('TexCoord').outputs['Generated']).outputs[2]
    field = g.vector('MULTIPLY', coord, (4, 4, 1.2))
    f = g.noise(field, 6.7, 4, .68)
    streak = g.noise(g.vector('MULTIPLY', field, (2.8, 2.8, .63)), 8.9, 3, .44)
    heat = g.math('SUBTRACT', g.mix(.31, f, streak), g.math('MULTIPLY', h, .315))
    fire = g.ramp(heat, [(.05, tint('#af2307')), (.25, tint('#f8540e')),
                         (.39, tint(color)), (.54, tint('#ffbb47')), (.68, tint('#fff4c9'))])
    alpha = g.ramp(heat, [(.14, tint('#000000')), (.32, tint('#959595')), (.56, tint('#f1f1f1'))])
    strength = g.math('MULTIPLY_ADD', heat, 13*power, 2.2*power)
    light = g.node('Emission', fire, g.math('MAXIMUM',0.,strength))
    clear = g.node('BsdfTransparent')
    return g.node('MixShader', alpha, clear.outputs[0], light.outputs[0])


def mantel_finish(g,coord,shader,color,family,axis,scan):
    """Calibrate the measured albedo to the user's swatch in linear light.
    Cut each piece at a different offset. Coordinates stay attached to the
    part, even when a room is rotated, scaled or animated.
    """
    from room_mantels import MAP_DIR
    seed = g.node('ObjectInfo').outputs['Random']
    p = g.vector('ADD',coord,g.vector('MULTIPLY',seed,(.87,1.61,2.35)))
    wood = family=='wood'
    if wood:
        x,y,z = g.node('SeparateXYZ',p).outputs
        u,v = (g.math('ADD',y,z),x) if axis==0 else (g.math('ADD',x,y),z)
        p = g.node('CombineXYZ',u,v,0.).outputs[0]
    scale = 1.4 if scan=='white_marble' else 1.8 if wood else .96
    uv = g.vector('MULTIPLY',p,(1/scale,)*3)

    def sample(name):
        image = bpy.data.images.load(str(MAP_DIR/(name+'.jpg')),check_existing=True)
        if name.endswith('_disp'):
            image.colorspace_settings.name = 'Non-Color'
        return g.node('TexImage',uv,image=image,extension='REPEAT',
                      projection='FLAT' if wood else 'BOX',projection_blend=.23).outputs[0]

    means = {'rock_01':'#756a5d','white_marble':'#d5cdc8',
             'oak_veneer_01':'#a17e57','walnut_veneer':'#8a6951'}
    raw = sample(scan)
    factor = tuple(c/base for c,base in zip(rgb(color),rgb(means[scan])))
    dye = g.vector('MULTIPLY',raw,factor)
    amount = {'fieldstone':.79,'fireclay':.52,'marble':.91,'wood':.98,
              'limestone':.25,'slate':.43,'travertine':.27}[family]
    base = g.mix(amount,tint(color),dye)
    if wood:
        grain = g.noise(g.vector('MULTIPLY',p,(21.,1.,1.)),19,3,.42)
        base = g.mix(.21,base,grain,'MULTIPLY')
        g.set(shader,'Roughness',g.math('MULTIPLY_ADD',grain,.25,.28))
        g.set(shader,'Coat Weight',.12)
        g.set(shader,'Coat Roughness',.29)
        g.relief(shader,g.math('MULTIPLY_ADD',grain,.18,raw),.52,.0013)
    elif family=='marble':
        g.set(shader,'Roughness',g.math('MULTIPLY_ADD',g.noise(p,31,4),.14,.185))
        g.relief(shader,g.noise(coord,410,3),.29,.00023)
    else:
        # Use the photographed mineral relief alongside the different
        # bedding, sand and pores of each class of masonry.
        masonry(g,coord,shader,color,family,base,sample('rock_01_disp'))
        return
    g.set(shader,'Base Color',base)


@lru_cache(maxsize=None)
def material(family, color, axis=0, power=1., wet=0., finish='original', rug=(), scan=''):
    mat = bpy.data.materials.new(family)
    g = Graph(mat)
    shader = g.node('BsdfPrincipled')
    g.set(shader, 'Base Color', tint(color))
    coord = g.node('TexCoord').outputs['Object']
    if scan:
        mantel_finish(g,coord,shader,color,family,axis,scan)
    elif family == 'wood' and finish != 'original':
        timber(g, coord, shader, color, axis, finish)
    elif family in ('wood', 'oak', 'walnut', 'aged', 'parquet'):
        wood(g, coord, shader, color, axis, family)
    elif family == 'flagstone':
        flagstone(g, coord, shader, color)
    elif family == 'weave':
        weave(g, coord, shader, color)
    elif family in ('knit', 'satin', 'felt'):
        needlework(g, coord, shader, color, family)
    elif family == 'rind':
        squash(g, coord, shader, color)
    elif family in ('bauble', 'lacquer', 'fairy_light', 'lantern_glow'):
        ornament(g, coord, shader, family, color, power)
        if family in ('fairy_light', 'lantern_glow'):
            mat.cycles.emission_sampling = 'NONE'
    elif family == 'rug':
        rug_material(g, coord, shader, color, dict(rug))
    elif family == 'velvet':
        velvet(g, coord, shader, color)
    elif family == 'leather':
        leather(g, coord, shader, color)
    elif family == 'boucle':
        boucle(g, coord, shader, color)
    elif family == 'globe':
        globe(g, coord, shader, color)
    elif family in ('chart_west', 'chart_east'):
        x, y, _ = g.node('SeparateXYZ', g.node('TexCoord').outputs['Generated']).outputs
        u = g.math('ADD', .5 if family == 'chart_east' else 0, g.math('MULTIPLY', x, .5))
        chart = g.image('globe', g.node('CombineXYZ', u, y).outputs[0])
        g.set(shader, 'Base Color', g.mix(.18, chart, tint(color)))
        g.set(shader, 'Roughness', .88)
        g.relief(shader, g.noise(coord, 275), .24, .0003)
    elif family == 'slate':
        marks = g.noise(g.vector('MULTIPLY', coord, (1.2, 1., 9.)), 3.7, 4, .53)
        g.set(shader, 'Base Color', g.mix(marks, tint(color, .38), tint(color, 1.78)))
        g.set(shader, 'Roughness', .94)
        g.relief(shader, g.noise(coord, 248), .51, .00068)
    elif family == 'wax':
        # Diffuse light within the wax near the melted edge and drips.
        cloud = g.noise(coord, 28, 4, .17)
        g.set(shader, 'Base Color', g.mix(cloud, tint(color,.79), tint(color,1.08)))
        g.set(shader, 'Roughness', .44)
        g.set(shader, 'Subsurface Weight', .28)
        g.set(shader, 'Subsurface Scale', .012)
        g.set(shader, 'Coat Weight', .11)
        g.relief(shader, g.noise(coord, 340), .19, .00015)
    elif family == 'paint':
        # Slight orange peel in the lacquer on small painted ornaments.
        grain = g.noise(coord, 187, 3.5)
        g.set(shader, 'Roughness', g.math('MULTIPLY_ADD',grain,.24,.28))
        g.set(shader, 'Coat Weight', .14)
        g.relief(shader, grain, .24, .00021)
    elif family in ('giftwrap','kraft'):
        coated = family == 'giftwrap'
        fleck = g.noise(coord,427,3)
        fibre = g.noise(g.vector('MULTIPLY',coord,(4.,4.,1.)),116,2.5,.27)
        g.set(shader,'Base Color',g.mix(fibre, tint(color,.88 if coated else .63),
                                       tint(color,1.11 if coated else 1.29)))
        g.set(shader,'Roughness',g.math('MULTIPLY_ADD',fleck,.22,.25 if coated else .61))
        g.set(shader,'Coat Weight',.24 if coated else 0)
        g.relief(shader,g.math('ADD',fleck,fibre),.32,.00011 if coated else .00028)
    elif family == 'paper':
        fibres = g.noise(coord, 265, 3)
        # Cut signatures. Books on a shelf have their thickness along X.
        direction = (86.,1.,1.) if axis == 0 else (1.,1.,86.)
        sheets = g.noise(g.vector('MULTIPLY', coord, direction), 17, 2)
        lines = g.mix(sheets, tint(color,.61), tint(color,1.13))
        g.set(shader, 'Base Color', g.mix(.17, lines, fibres, 'MULTIPLY'))
        g.set(shader, 'Roughness', .86)
        g.relief(shader, g.math('ADD', sheets, fibres), .34, .00032)
    elif family == 'ember':
        heat = g.noise(coord,87,4,.36)
        crust = g.ramp(heat,[(.28,tint('#181513')),(.39,tint('#421805')),
                             (.48,tint(color)),(.71,tint('#ff9c32'))])
        g.set(shader,'Base Color',tint('#35271c'))
        g.set(shader,'Roughness',.92)
        g.set(shader,'Emission Color',crust)
        g.set(shader,'Emission Strength',3.5*power)
        g.relief(shader,heat,.63,.003)
        mat.cycles.emission_sampling = 'NONE'
    elif family == 'charcoal':
        # Split along the local grain, with rough grey ash on the ridges.
        cut = g.vector('MULTIPLY', coord, (1.,1.,.37))
        char = g.noise(cut, 19, 5, .67)
        cracks = g.node('TexVoronoi', cut, feature='DISTANCE_TO_EDGE')
        g.set(cracks, 'Scale', 43.)
        depth = g.math('MINIMUM', 1., g.math('MULTIPLY', cracks.outputs[0], 18.))
        body = g.ramp(char, [(.24, tint('#130f0c')), (.45, tint(color)), (.61,tint('#50453f')),
                             (.76,tint('#b7aca1'))])
        g.set(shader, 'Base Color', g.mix(depth, tint('#171010'), body))
        g.set(shader, 'Roughness', .89)
        g.relief(shader, g.math('ADD',depth,char), .74, .003)
    elif family in ('limestone','travertine','fireclay','fieldstone'):
        masonry(g,coord,shader,color,family)
    elif family in ('marble', 'stone'):
        f = g.noise(coord, 2.1, 5.5, 1.1)
        pattern = g.ramp(f, [(.28, tint(color, .68)), (.4, tint(color)),
                             (.455, tint(color, .91)), (.468, tint(color, .45)),
                             (.475, tint(color, .87)), (.54, tint(color, 1.1)),
                             (.665, tint(color, .69)), (.72, tint(color))])
        g.set(shader, 'Base Color', pattern)
        g.set(shader, 'Roughness', .26 if family == 'marble' else .36)
        g.relief(shader, g.noise(coord, 112), .33, .0007)
    elif family in ('plaster', 'concrete'):
        concrete = family == 'concrete'
        cloud = g.noise(coord, 3, 6)
        variation = .39 if concrete else .095
        g.set(shader, 'Base Color', g.mix(cloud, tint(color, 1-variation), tint(color, 1+variation)))
        g.set(shader, 'Roughness', .50 if concrete else .84)
        g.relief(shader, g.noise(coord, 162), .65, .0016 if concrete else .00081)
    elif family == 'leaf':
        # A thin cuticle and a subtle change of dye across each shoot.
        pigment = g.noise(coord, 14, 3)
        pore = g.noise(coord, 320, 2)
        g.set(shader, 'Base Color', g.mix(pigment, tint(color,.57), tint(color,1.36)))
        g.set(shader, 'Roughness', g.math('MULTIPLY_ADD',pore,.27,.25))
        g.set(shader, 'Coat Weight', .09)
        g.set(shader, 'Coat Roughness', .26)
        g.relief(shader, pore, .31, .00016)
        # Transmit a little window light through single-sided needles.
        through = g.node('BsdfTranslucent', tint(color, 1.45))
        shader = g.node('MixShader', .14, shader.outputs[0], through.outputs[0])
    elif family in ('fabric', 'shade'):
        f = g.noise(coord, 210, 2.5)
        dye = g.mix(f, tint(color, .48), tint(color, 1.27))
        g.set(shader, 'Base Color', dye)
        g.set(shader, 'Roughness', .78)
        g.set(shader, 'Sheen Weight', .27)
        g.relief(shader, f, .75, .0018)
        if family == 'shade':
            g.set(shader, 'Emission Color', dye)
            g.set(shader, 'Emission Strength', 2.35 * power)
            mat.cycles.emission_sampling = 'NONE'
    elif family in ('metal', 'mirror'):
        g.set(shader, 'Metallic', 1.)
        if family == 'metal':
            # Fine directional brushing under a less uniform burnish.
            brush = g.noise(g.vector('MULTIPLY', coord, (1., 1., 19.)), 138, 2)
            polish = g.noise(coord, 10.5, 4, .28)
            g.set(shader, 'Base Color', g.mix(polish, tint(color, .72), tint(color, 1.08)))
            g.set(shader, 'Roughness', g.math('ADD', .123, g.math('MULTIPLY', polish, .266)))
            g.relief(shader, brush, .17, .000065)
        else:
            g.set(shader, 'Roughness', .012)
    elif family == 'ceramic':
        glaze = g.noise(coord, 13., 5, .49)
        grains = g.noise(coord, 335, 2)
        flecks = g.ramp(grains, [(.235,tint(color,.31)), (.291,tint(color)), (.795,tint(color,1.12))])
        g.set(shader, 'Base Color', g.mix(glaze, flecks, tint(color,.73)))
        g.set(shader, 'Roughness', g.math('ADD', .12, g.math('MULTIPLY', glaze, .27)))
        g.set(shader, 'Coat Weight', .36)
        g.relief(shader, grains, .4, .00038)
    elif family == 'art':
        x, _, z = g.node('SeparateXYZ', g.node('TexCoord').outputs['Generated']).outputs
        # Crop the landscape to the print opening. A varnished canvas
        # picks up light from the weave at grazing angles.
        u = g.math('ADD', .05, g.math('MULTIPLY', .90, x))
        uv = g.node('CombineXYZ', u, z).outputs[0]
        g.set(shader, 'Base Color', g.image('highlands', uv))
        g.set(shader, 'Roughness', .61)
        g.set(shader, 'Coat Weight', .12)
        g.set(shader, 'Coat Roughness', .29)
        g.relief(shader, g.noise(coord, 418., 2), .28, .00028)
    elif family == 'ceiling':
        g.set(shader, 'Roughness', .94)
        g.set(shader, 'Emission Color', tint(color))
        g.set(shader, 'Emission Strength', power * .25)
    elif family == 'glass':
        # Thin pane. Preserve sharp transmitted sunlight, including the
        # window's dimmer, and Fresnel reflections at grazing angles.
        clear = g.node('BsdfTransparent', (power, power, power, 1.))
        fresnel = g.node('Fresnel', 1.42)
        g.set(shader, 'Metallic', 1.)
        g.set(shader, 'Roughness', .021)
        shader = g.node('MixShader', fresnel.outputs[0], clear.outputs[0], shader.outputs[0])
        if wet:
            # Millimetre-scale beads on glass only. World coordinates keep
            # droplets the same size on tall French doors and small panes.
            pos = g.node('NewGeometry').outputs['Position']
            bead = g.node('TexVoronoi', g.vector('MULTIPLY', pos, (1, 1, .76)))
            g.set(bead, 'Scale', 21.)
            dome = g.ramp(bead.outputs['Distance'], [(.02, tint('#ffffff')), (.165, tint('#000000'))])
            water = g.node('BsdfGlass')
            g.set(water, 'IOR', 1.333)
            g.set(water, 'Roughness', .018)
            g.set(water, 'Color', (power, power, power, 1.))
            g.relief(water, dome, .93, .008)
            shader = g.node('MixShader', g.math('MULTIPLY', dome, wet),
                            shader.outputs[0], water.outputs[0])
    elif family == 'flame':
        shader = flame(g, coord, color, power)
        mat.cycles.emission_sampling = 'NONE'
    g.node('OutputMaterial', shader.outputs[0])
    return mat
