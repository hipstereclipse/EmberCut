"""A dressed fir in local metres. Each layer can be changed independently."""
from math import atan2, cos, degrees, hypot, sin, sqrt, tau
from random import Random

MODELS = {'tree': ('Christmas tree', 'Christmas', 1.46, 1.46, 2.42, '#265540')}
LIGHTS = {'tree': ((0, -.43, 1.25), 6, '#ffd292', .46)}

_GOLD = '#efb94c'
_SILVER = '#d6e6f0'
_RED = '#b81830'
_CREAM = '#ffebc2'
_PALETTES = {
    'Ruby & gold': (_RED, _GOLD, '#df302f', _CREAM),
    'Frost & silver': ('#5889c3', _SILVER, '#9cdbe8', '#eeeef9'),
    'Woodland': ('#975131', '#d79752', '#83944a', _CREAM),
    'Rose & copper': ('#e79889', '#c26542', '#f5d6bb', '#bc5165'),
    'Jewel tones': ('#692d97', '#d21666', '#149b9d', '#2d5acc'),
}
_BULBS = {
    'Warm white': ('#fff0bc',),
    'Candlelight': ('#ffb445',),
    'Ice blue': ('#99eaff',),
    'Multicolor': ('#ff413c', '#52de88', '#ffca46', '#4d98ff', '#fe7ac4'),
}
OPTIONS = {
    'ornaments': ('Ornaments', (*_PALETTES, 'None')),
    'lights': ('Lights', (*_BULBS, 'Off')),
    'garland': ('Garland', ('Gold beads', 'Silver beads', 'Velvet ribbon', 'Popcorn', 'None')),
    'topper': ('Topper', ('Gold star', 'Silver star', 'Bow', 'Finial', 'None')),
    'skirt': ('Tree skirt', ('Crimson', 'Ivory', 'Tartan', 'None')),
    'gifts': ('Gifts', ('Wrapped', 'Kraft paper', 'None')),
}


def _branches(m, color, top):
    """Stagger the whorls and retain their tips for hanging baubles."""
    rng = Random(83)
    rgb = bytes.fromhex(color[1:])
    tones = ['#' + bytes(min(255, round(c*s)) for c in rgb).hex()
             for s in (.61, .82, 1., 1.22, 1.43)]
    m.drum(0, 0, .54, .093, .093, 1.08, '#6c4128', taper=.65)
    m.drum(0, 0, (top+.415)/2, .72, .72, top-.415, tones[0], 'leaf', .012, 0.)
    for level in range(11):
        t = level/10
        r = .663-.587*t
        z = .421+(top-.571)*t
        count = 16-level
        twist = 2.2*level
        tips = []
        for i in range(count):
            a = twist + tau*(i+rng.uniform(-.12,.12))/count
            dx, dy = cos(a), sin(a)
            height = z+rng.uniform(-.034,.034)
            radius = r*rng.uniform(.94,1.02)
            slope = .04+.32*r
            length = hypot(radius, slope)
            tint = rng.choice(tones[1:4])
            # Sweep the sprays along the same descending axis as their tip,
            # so ornaments and garlands continue to meet the branch ends.
            centre = (dx*radius/2, dy*radius/2, height+slope/2)
            size = (.103+.297*r, .09+.62*r, length)
            angles = (0, degrees(atan2(radius,-slope)), degrees(a))
            m.items.append(('bough',centre,size,tint,'leaf',angles,0.,1.))
            tips.append((dx*radius, dy*radius, height))
        yield level, r, z, tips


def _ornaments(m, tips, level, palette):
    """Hang painted and mirrored ornaments by their caps."""
    cap = _SILVER if _SILVER in palette else _GOLD
    for i in range((level//2)%2, len(tips), 2):
        x, y, z = tips[i]
        # Bend the hook out past the sprays on the next tier down.
        hook = x, y, z
        length = hypot(x, y)
        x += .034*x/length
        y += .034*y/length
        index = level+i//2
        w = (.112, .094, .101, .087)[index%4] * (1 if level < 6 else .78)
        h = w*(1.4 if index%5 == 0 else 1.)
        center = z-.022-h/2
        m.oval(x, y, center, w, w, h, palette[index%4],
               'metal' if index%4 == 1 else 'ceramic')
        m.rod(hook, (x, y, z), .005, cap, 'metal')
        m.drum(x, y, z-.012, .024, .024, .03, cap, 'metal')
        if m.detail and index%3 == 0:
            m.drum(x, y, center, w*1.012, w*1.012, .009, cap, 'metal')


def _swag(m, level, radius, height, garland, lights):
    """Run a scalloped string around alternate tiers, with or without lights."""
    if garland == 'None' and lights == 'Off':
        return
    ribbon = garland == 'Velvet ribbon'
    color = {'Gold beads': _GOLD, 'Silver beads': _SILVER, 'Velvet ribbon': _RED,
             'Popcorn': _CREAM, 'None': '#203628'}[garland]
    bulbs = _BULBS.get(lights)
    loops = round(4+radius*6)
    steps = loops*(12 if m.detail else 6)
    last = None
    for i in range(steps+1):
        t = i/steps
        a = tau*t+.83*level
        sag = .5-.5*cos(loops*t*tau)
        r = radius*(.914+.096*sag)
        point = r*cos(a), r*sin(a), height+.054-(.061+.07*r)*sag
        if last is not None:
            x,y,z = point
            if ribbon or not m.detail:
                dx,dy,dz = (u-v for u,v in zip(point,last))
                width = .045 if ribbon else .005 if garland == 'None' else .012
                m.box(*[(u+v)/2 for u,v in zip(point,last)], hypot(dx,dy,dz)+.003, min(width,.009),
                      width, color, 'fabric', .002,
                      (0, -degrees(atan2(dz,hypot(dx,dy))), degrees(atan2(dy,dx))))
            else:
                m.rod(last, point, .005 if garland=='None' else .011, color,
                      'fabric' if garland in ('Popcorn', 'None') else 'metal')
            if bulbs and i % (6 if m.detail else 3) == 0:
                tint = bulbs[(level+2*i*loops//steps)%len(bulbs)]
                m.oval(x, y, z-.018, .038, .038, .047, tint, 'shade')
            elif garland not in ('None', 'Velvet ribbon') and (m.detail or i%3==1):
                size = .035 if garland=='Popcorn' else .024
                m.oval(x, y, z, size, size, size, color, 'fabric' if garland=='Popcorn' else 'metal')
        last = point


def _topper(m, style):
    if style == 'None':
        return
    tint = _SILVER if style == 'Silver star' else _GOLD
    m.drum(0,0,2.184,.037,.037,.13,tint,'metal',.7)
    if style == 'Bow':
        for side in (-1,1):
            m.oval(.084*side, 0, 2.332, .19, .081, .149, _RED, 'fabric', (0,-22*side,0))
            m.box(.059*side, -.007, 2.212, .093, .033, .207, _RED, 'fabric', .012, (0,-27*side,0))
        m.oval(0,-.025,2.302,.092,.111,.099,_GOLD,'metal')
    elif style == 'Finial':
        m.oval(0,0,2.241,.146,.146,.153,_RED,'ceramic')
        m.drum(0,0,2.241,.148,.148,.016,tint,'metal')
        m.drum(0,0,2.347,.073,.073,.146,tint,'metal',.027)
        m.oval(0,0,2.325,.06,.06,.051,tint,'metal')
    else:
        for i in range(5):
            a = tau*i/5
            m.drum(.086*sin(a), 0, 2.248+.086*cos(a), .131,.062,.172,tint,'metal',
                   .026, .002, (0,72*i,0))
        m.oval(0,0,2.248,.137,.079,.137,tint,'metal')


def _base(m, skirt, gifts, palette):
    m.drum(0,0,.123,.26,.26,.246,'#695037','wood',1.25)
    for z in (.043,.192):
        m.drum(0,0,z,.27+.27*z,.27+.27*z,.018,'#403730','metal')
    if skirt != 'None':
        tint = _CREAM if skirt == 'Ivory' else '#992338'
        m.drum(0,0,.005,1.44,1.44,.01,palette[1],'fabric')
        m.drum(0,0,.012,1.39,1.39,.006,tint,'fabric')
        if skirt == 'Tartan':
            for i in range(-4,5):
                p = .14*i
                span = 2*sqrt(.69**2-(abs(p)+.024)**2)
                for angle in (0,90):
                    x,y = (p,0) if not angle else (0,p)
                    for z,w,c in ((.016,.048,'#1f4942'),(.018,.006,_GOLD)):
                        m.box(x,y,z+angle*.00001,w,span,.001,c,'fabric',0,(0,0,angle))
    if gifts == 'None':
        return
    bottom = .02 if skirt == 'Tartan' else .015 if skirt != 'None' else 0
    for i,(x,y,w,d,h,a) in enumerate(((-.33,-.39,.305,.232,.18,-12),
                                       (.024,-.487,.281,.252,.26,6),
                                       (.371,-.334,.236,.217,.145,23),
                                       (.177,.447,.331,.242,.219,14))):
        paint = '#b88c59' if gifts == 'Kraft paper' else palette[i]
        ribbon = palette[0] if i%2 else palette[1]
        center = bottom+h/2
        rot = (0,0,a)
        m.box(x,y,center,w,d,h,paint,'fabric',.004,rot)
        m.box(x,y,center+.002,w+.004,.036,h+.004,ribbon,'fabric',.002,rot)
        m.box(x,y,center+.0035,.036,d+.004,h+.007,ribbon,'fabric',.002,rot)
        for sign in (-1,1):
            m.oval(x+.027*sign,y,bottom+h+.018,.073,.036,.032,ribbon,'fabric',(0,-22*sign,0))


def build(m, kind, color, options):
    settings = {key: options.get(key, values[0]) for key, (_, values) in OPTIONS.items()}
    palette = _PALETTES.get(settings['ornaments'])
    _base(m, settings['skirt'], settings['gifts'], palette or _PALETTES['Ruby & gold'])
    _topper(m, settings['topper'])
    top = 2.42 if settings['topper'] == 'None' else 2.148
    for level, radius, height, tips in _branches(m, color, top):
        if level%2 == 0:
            _swag(m, level, radius, height, settings['garland'], settings['lights'])
        elif palette:
            _ornaments(m, tips, level, palette)
