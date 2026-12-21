"""Interchangeable cap shelves between the 1.258 m bearing and 1.34 m shelf plane."""
from math import cos, pi, sin

from room_mantel_relief import panel, part, shade


WOODS = ('oak_veneer_01','walnut_veneer')
# Named caps keep their own finish when the chimney breast is recoloured.
FINISHES = {
    'Reclaimed oak': ('#826045', 'wood'),
    'Dark walnut': ('#55392b', 'wood'),
    'White millwork': ('#ebe8df', 'paint'),
    'Honed limestone': ('#c8b9a1', 'limestone'),
    'Black steel': ('#373636', 'metal'),
    'Veined marble': ('#d5d2c9', 'marble'),
    'Pale oak': ('#c6a57b', 'wood'),
}
SHELVES = ('As designed', *FINISHES)
SHAPES = ('mantel_hewn', 'mantel_ogee_cap', 'mantel_double_roll', 'mantel_chamfer')
_BACK = .379


def _hewn(w, d, h, draft):
    """An adzed oak beam with a planed top and a shallow check along the grain."""
    rows = [[] for _ in range(10)]
    steps = 72 if draft else 224
    for i in range(steps+1):
        x = w*(i/steps-.5)
        # The two arrises wear independently. Leave the bearing and the top flat.
        bottom = .009 + .003*sin(28*x) + .002*sin(92*x)
        top = .006 + .002*cos(22*x) + .001*cos(121*x)
        y = -d/2 + .009 + .004*sin(8*x) + .0025*cos(31*x) + .0015*sin(111*x)
        fissure = .35 + .032*cos(6*x) + .018*sin(39*x)
        depth = .009*max(0., 1-((x+.486)/.365)**2)
        for row, (t, recess) in zip(rows, (
                (0, bottom), (.063, bottom*.31), (.118, .0008),
                (fissure-.019, .001), (fissure, .001+depth), (fissure+.012, .001),
                (.66, .002+.0015*cos(x*17)), (.901, .001), (.964, top*.54), (1, top))):
            row.append((x, y+recess, (t-.5)*h))
    return panel(rows, d/2)


def _profile(shape, draft):
    """Height above the bearing and setback from the nose, in millimetres."""
    if shape == 'mantel_chamfer':
        # A pencil line above a broad splayed edge on a honed stone slab.
        return [(0,31), (2,29), (20,2), (23,0), (57,0), (59,3), (60,7),
                (64,7), (65,3), (67,0), (78,0), (82,4)]
    n = 12 if draft else 36
    if shape == 'mantel_double_roll':
        profile = []
        for z, r in ((0,14), (30,26)):
            for i in range(n+1):
                a = pi*i/n
                profile.append((z+r*(1-cos(a)), r*(1-sin(a))+(7 if z == 0 else 0)))
        return profile
    # A torus below a cyma reversa, then a narrow quirk and a square top lip.
    profile = [(0,38), (2,34)]
    for i in range(n+1):
        a = i*pi/n
        profile.append((10-7*cos(a), 36-8*sin(a)))
    profile.extend(((18,39), (21,39)))
    for i in range(n+1):
        t = i/n
        profile.append((22+35*t, 39-31*(.5-.5*cos(pi*t))))
    return profile + [(59,8), (60,12), (64,12), (65,3), (68,0), (79,0), (82,3)]


def mesh(shape, size, draft=False):
    w,d,h = size
    if shape == 'mantel_hewn':
        return _hewn(w,d,h,draft)
    # Run the same section around both mitred ends. The back remains flush
    # to the wall. Flat face normals keep the tiny quirks sharp in raking light.
    rows = []
    for height, setback in _profile(shape, draft):
        x = w/2-.00065*setback
        y = -d/2+.001*setback
        z = h*(height/82-.5)
        rows.append([(-x,y,z), (x,y,z)])
    return panel(rows, d/2)


def build(m, shelf, color, mat, tint=None):
    """Change the cap without moving the surround, surface props or fire."""
    if shelf == 'As designed':
        radius = {'wood':.005, 'limestone':.009, 'travertine':.029}.get('wood' if mat in WOODS else mat,.006)
        m.box(0, .031, 1.299, 1.824, .696, .082, tint or color, mat, radius)
        return

    dye, material = FINISHES[shelf]
    dye = tint or dye
    # Bind an explicit veneer to this part, independent of the surround finish.
    if material=='wood':
        material = 'walnut_veneer' if shelf=='Dark walnut' else 'oak_veneer_01'

    def course(low, high, width, depth, bevel, tone=1.):
        m.box(0, _BACK-depth/2, 1.258+(low+high)/2000, width, depth, (high-low)/1000,
              shade(dye,tone), material, bevel)

    if shelf == 'White millwork':
        # Dentils sit tight to the fascia and continue around both returns.
        course(0, 12, 1.82, .714, .003)
        course(12, 39, 1.79, .694, .002, .89)
        for i in range(-18,19):
            m.box(i*.05, -.329, 1.2835, .028, .032, .027, dye, material, .001)
        for side in (-1,1):
            for i in range(13):
                m.box(.9*side, -.282+i*.05, 1.2835, .028, .028, .027, dye, material, .001)
        course(39, 49, 1.835, .73, .002)
        course(49, 82, 1.858, .744, .006)
    elif shelf == 'Black steel':
        # Folded plate over a recessed box section with a narrow lower flange.
        course(0, 8, 1.819, .714, .001)
        course(8, 65, 1.768, .677, .002, .69)
        course(65, 70, 1.794, .696, .001, 1.28)
        course(70, 82, 1.848, .747, .002)
    elif shelf == 'Pale oak':
        # Two eased boards with a recessed spline between them.
        course(0, 27, 1.817, .715, .006, .93)
        course(27, 38, 1.753, .677, .001, .56)
        course(38, 82, 1.844, .738, .009)
    else:
        shape, width, depth = {
            'Reclaimed oak': ('mantel_hewn', 1.832, .742),
            'Dark walnut': ('mantel_ogee_cap', 1.858, .746),
            'Honed limestone': ('mantel_chamfer', 1.85, .738),
            'Veined marble': ('mantel_double_roll', 1.859, .746),
        }[shelf]
        part(m, shape, (0, _BACK-depth/2, 1.299), (width, depth, .082), dye, material)
