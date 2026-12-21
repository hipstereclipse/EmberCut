"""Editable cuts and coordinated textiles, measured in metres at placement."""
from math import cos, sin, tau
from typing import NamedTuple


class Design(NamedTuple):
    w: float
    d: float
    h: float
    pattern: str
    fibre: str
    edge: str
    color: str
    trim: str
    outline: tuple = ()


def _fit(points):
    """Save each die in the same local coordinates as hand-cut rugs."""
    axes = []
    for values in zip(*points):
        start = min(values)
        span = max(values)-start
        axes.append([round((v-start)/span-.5,7) for v in values])
    return tuple(zip(*axes))


def _oval(lobes=0):
    count = 6*lobes if lobes else 40
    points = []
    for i in range(count):
        a = tau*i/count
        radius = .9+.1*abs(cos(a*lobes/2))**.62
        points.append((radius*cos(a),radius*sin(a)))
    return _fit(points)


def _pebble():
    # An asymmetric kidney with one shallow concave side.
    return _fit([(cos(a)+.14*cos(2*a+.6)+.08*sin(3*a),
                  sin(a)+.17*sin(2*a+.5)-.13*cos(3*a-.5))
                 for a in (i*tau/40 for i in range(40))])


def _hide():
    # Nape, flared shoulders, waist and hindquarters. Offset the second
    # flank so the legs lie independently.
    flank = [(-1,0),(-.99,-.17),(-.95,-.26),(-.89,-.295),(-.765,-.27),
             (-.704,-.32),(-.716,-.453),(-.777,-.74),(-.846,-.89),
             (-.82,-.98),(-.70,-1),(-.597,-.965),(-.468,-.85),(-.298,-.69),
             (-.127,-.64),(.054,-.661),(.22,-.717),(.413,-.89),(.604,-.99),
             (.829,-.959),(.949,-.817),(.846,-.59),(.843,-.37),(.903,-.23),(.904,0)]
    other = [(x+.035*sin(4*y+2*x),-y*(1+.055*cos(5*x+1))) for x,y in flank[-2:0:-1]]
    return _fit(flank+other)


def _rounded(rx,ry,steps=5):
    # Radii are fractions of the width and depth. One step cuts a chamfer.
    points = []
    for i,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
        for j in range(steps+1):
            a = (i+j/steps)*tau/4
            points.append((sx*(.5-rx)+rx*cos(a),sy*(.5-ry)+ry*sin(a)))
    return _fit(points)


def _arch():
    cap = [(cos(a),.54+sin(a)) for a in (i*tau/48 for i in range(25))]
    return _fit([(-1,-1.54),(1,-1.54)]+cap)


def _stepped():
    corner = ((5,2),(4,2),(4,3),(3,3),(3,4))
    return _fit(list(corner) +
                [(-x,y) for x,y in reversed(corner)] +
                [(-x,-y) for x,y in corner] + [(x,-y) for x,y in reversed(corner)])


# Photograph keys refer to rug_catalog. The other patterns repeat at their
# native weave pitch. Keep rectangular ends for the free-standing tassels.
DESIGNS = {
    'Garnet round': Design(2.18,2.18,.016,'scene_libraryhall','Silk','Bound',
                            '#fff9f0','#d6ac74',_oval()),
    'Braided oval': Design(2.65,1.59,.019,'sisal','Flatweave','Bound',
                           '#fff9ef','#b28c59',_oval()),
    'Juniper scallop': Design(2.16,2.16,.024,'Double border','Knotted wool','Bound',
                              '#174e46','#d5b679',_oval(8)),
    'Fawn hide': Design(2.34,1.78,.013,'scene_penthouse','Knotted wool','Bound',
                        '#fff2d9','#755139',_hide()),
    'Garnet runner': Design(3.18,.92,.012,'tabriz','Knotted wool','Fringe',
                            '#ffedda','#eccda9'),
    'Harbour linen': Design(2.32,1.56,.006,'Pinstripe','Flatweave','Fringe',
                            '#eadaae','#346270'),
    'Midnight silk': Design(2.72,1.92,.009,'scene_tower','Silk','Bound',
                            '#f5f3ff','#bd8b58',_rounded(.105,.15,1)),
    'Cloud bouclé': Design(2.38,1.78,.036,'Solid','Bouclé','Bound',
                           '#f6ebd5','#d5be9d',_pebble()),
    'Saffron kilim': Design(2.64,1.73,.008,'indigo','Flatweave','Fringe',
                            '#ffe9cf','#c8864c'),
    'Rose arch': Design(1.22,1.88,.011,'Double border','Silk','Bound',
                         '#a45347','#f2cd95',_arch()),
    'Highland wool': Design(2.26,1.58,.021,'tartan','Knotted wool','Bound',
                             '#fff6e5','#ceb690',_rounded(.13,.19)),
    'Lagoon lattice': Design(2.54,1.92,.014,'Trellis','Silk','Bound',
                              '#213e59','#9cbeb2',_stepped()),
}


def dress(obj, label):
    """Apply a new cut, material and pile without moving or resizing the footprint."""
    from room_models import MODELS
    style = DESIGNS[label]
    if obj.get('name') in DESIGNS or obj.get('name') in ('Rug',MODELS['rug'][0]):
        obj['name'] = label
    obj.update(h=style.h, rug_pattern=style.pattern, rug_fibre=style.fibre,
               rug_edge=style.edge, color=style.color, rug_trim=style.trim)
    if style.outline:
        obj['rug_outline'] = [list(p) for p in style.outline]
    else:
        obj.pop('rug_outline',None)


def make(label,x=0,y=0):
    from room_data import model
    style = DESIGNS[label]
    rug = model('rug',x,y,name=label,w=style.w,d=style.d)
    dress(rug,label)
    return rug
