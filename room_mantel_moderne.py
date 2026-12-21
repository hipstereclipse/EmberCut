"""A carved travertine portal, split slate and a stepped Deco chimneypiece."""
from math import cos, pi, sin
from random import Random

from room_mantel_relief import panel as _panel, part as _part, shade as _shade

SHAPES = ('mantel_reeds', 'mantel_cleft', 'mantel_rays', 'mantel_halo', 'mantel_sun')
GOLD, ONYX = '#bd9a6a', '#1d2424'


def _reeds(w, d, h, draft):
    # Sweep five graduated bullnoses around both quarter turns. Their crests
    # return all the way to the floor without a seam across the mitres.
    bend, thickness = .333*h, .183*w
    centre, spring = w/2-bend, h/2-bend
    steps = 24 if draft else 56
    path = [(-centre, -h/2, -pi/2)]
    for x, first in ((-centre, -pi/2), (centre, 0)):
        for i in range(steps+1):
            path.append((x, spring, first + i*pi/(2*steps)))
    path.append((centre, -h/2, pi/2))

    profile = []
    radius = bend
    samples = 6 if draft else 16
    for width in (.244, .219, .197, .179, .161):
        half = width*thickness/2
        for i in range(samples):
            a = i*pi/samples
            profile.append((radius - half*(1-cos(a)), -.5*d + .13*thickness - half*sin(a)))
        radius -= 2*half
    profile.append((radius, -.5*d + .13*thickness))
    return _panel([[(x+r*sin(a), y, z+r*cos(a)) for r, y in profile]
                   for x, z, a in path], d/2, True)


def _cleft(w, d, h, draft):
    # A fractured lamination along the split face and two chipped arrises.
    # The individual stone dimensions seed the break, independent of LOD.
    rng = Random(round((w+2*d+h)*1e6))
    n = max(4, round(w/(.044 if draft else .022)))
    phase, tilt = rng.uniform(0, 6), rng.uniform(-.012, .012)
    rows = [[] for _ in range(6)]
    for i in range(n+1):
        t = i/n-.5
        x = w*t
        y = -.5*d + .012 + t*tilt + .0028*sin(21*t+phase) + rng.uniform(-.002,.002)
        if i in (0, n):
            y += .0035
        fracture = rng.uniform(-.25, .21)
        for j, (z, depth) in enumerate(((-.5,.006),(-.398,0), (fracture,.001),
                                         (fracture+.071,.005),(.405,.004),(.5,.011))):
            # Carry the break around the end of the stone.
            edge = 2*t*depth*.6 if i in (0, n) else 0
            rows[j].append((x-edge, y+depth+rng.uniform(-.001,.001), z*h))
    return _panel(rows, d/2)


def _fan(shape, w, d, h, draft):
    # Polar sectors share one origin on the sill. Fold each ray along a ridge
    # for a fan that catches alternating reflections as the camera moves.
    if shape == 'mantel_rays':
        def row(k, r, half):
            points = []
            for u in (-1, 0, 1):
                a = (k+half*u)*pi/17
                y = d*(.21 if u else -.5)
                points.append((w*r*sin(a)/2, y, h*(r*cos(a)-.5)))
            return points

        v, f, flags = [], [], []
        for k in range(-8, 9):
            reach = .99 if k%2 == 0 else .85
            vertices, faces, smooth = _panel([row(k, .155, .33), row(k, reach, .148)], d/2)
            f.extend(tuple(p+len(v) for p in face) for face in faces)
            v.extend(vertices)
            flags.extend(smooth)
        return v, f, flags

    # A narrow arch and a repoussé half-disc with a rounded rim.
    steps = 40 if draft else 112
    profile = ((.964,.13),(.977,-.38),(.993,-.5),(1,.06))
    if shape == 'mantel_sun':
        profile = ((.013,-.5),(.54,-.415),(.78,-.32),(.91,-.18),(.98,-.04),(1,.24))
    rows = []
    for r, depth in profile:
        rows.append([(w*r*sin(a)/2, d*depth, h*(r*cos(a)-.5))
                     for a in ((i/steps-.5)*pi for i in range(steps+1))])
    return _panel(rows, d/2, True)


def mesh(shape, size, draft=False):
    if shape == 'mantel_reeds':
        return _reeds(*size, draft)
    if shape == 'mantel_cleft':
        return _cleft(*size, draft)
    return _fan(shape, *size, draft)


def travertine(m, c):
    bronze = '#795d46'
    _part(m, 'mantel_reeds', (0, .037, .685), (1.701, .678, 1.11), c, 'travertine')
    # The shallow bronze reveal recesses the rectangular liner behind the sweep.
    for side in (-1, 1):
        m.box(side*.545, .085, .517, .043, .548, .852, bronze, 'metal')
        m.box(side*.687, .052, .107, .305, .646, .034, bronze, 'metal', .004)
        m.box(side*.69, .046, .126, .32, .657, .01, '#9c8769', 'metal', .002)
    m.box(0, .091, .921, 1.126, .567, .079, bronze, 'metal', .005)
    m.box(0, .069, 1.237, 1.073, .61, .042, bronze, 'metal', .009)
    return c, 'travertine'


def slate(m, c):
    # Dark bedding sits behind the split stone. Long and short lengths break
    # the joints on both cheeks, with deep returns to the wall at each end.
    rng = Random(417)
    copper = '#a67556'
    bed = _shade(c, .45)
    for side in (-1, 1):
        m.box(.699*side, .081, .522, .282, .58, .864, bed, 'slate')
        z = .09
        for j, rise in enumerate((46, 29, 72, 27, 42, 63, 31, 37, 74, 34,
                                  55, 26, 69, 44, 35, 57, 25, 41, 57)):
            h = rise/1000
            edges = [.577, .856+rng.uniform(-.005,.004)]
            if (j+side)%4 in (0, 1):
                edges.insert(1, rng.uniform(.659, .79))
            # Stagger the return joints. Stretchers present a fresh cleft
            # face on the flank while headers show the end of the stone.
            joint = .376
            if (j+side)%3:
                joint = rng.uniform(-.146, .128)
                length = .376-joint-.003
                depth = rng.uniform(.281, .309)
                _part(m, 'mantel_cleft', (side*(.579+depth/2), .376-length/2, z+h/2),
                      (length, depth, h-.0028), _shade(c, rng.uniform(.89,1.24)),
                      'slate', (0, 0, 90*side))
            for a, b in zip(edges, edges[1:]):
                depth = joint + rng.uniform(.256, .303)
                _part(m, 'mantel_cleft', (side*(a+b)/2, joint-depth/2, z+h/2),
                      (b-a-.0025, depth, h-.0028), _shade(c, rng.uniform(.81,1.33)), 'slate')
            z += h
        # Folded copper returns into the mouth of the firebox. The narrow
        # bright leading edge stands just proud of the riven stone.
        m.box(.554*side, .046, .491, .053, .648, .802, '#453b33', 'metal', .003)
        m.box(.554*side, -.292, .493, .055, .032, .806, copper, 'metal', .003)
        m.box(.548*side, -.307, .509, .04, .01, .838, '#432f26', 'metal', .002)
    m.box(0, .045, .924, 1.16, .646, .064, '#453b33', 'metal', .003)
    m.box(0, -.292, .924, 1.165, .034, .066, copper, 'metal', .003)
    m.box(0, -.309, .911, 1.137, .009, .04, '#432f26', 'metal')
    m.box(0, .068, .963, 1.664, .611, .038, bed, 'slate')
    m.box(0, .041, 1.076, 1.756, .672, .19, c, 'slate', .008)
    m.box(0, .046, 1.176, 1.702, .657, .01, copper, 'metal', .003)
    m.box(0, .085, 1.2195, 1.585, .583, .077, bed, 'slate', .004)
    return c, 'slate'


def deco(m, c):
    # Black stone steps back behind each vertical break of the green piers.
    jade = _shade(c, 1.29)
    for side in (-1, 1):
        m.box(.654*side, .094, .676, .254, .56, 1.164, ONYX, 'marble', .007)
        m.box(.539*side, -.19, .51, .029, .077, .821, ONYX, 'marble')
        m.box(.536*side, -.227, .51, .012, .009, .826, GOLD, 'metal', .002)
        m.box(.697*side, .0175, .143, .347, .715, .106, ONYX, 'marble', .006)
        m.box(.697*side, .019, .204, .34, .706, .016, GOLD, 'metal')
        # Graduated setbacks inspired by the crown of a 1930s tower.
        for i, height in enumerate((1.21, 1.154, 1.064, .938)):
            x = side*(.591+i*.078)
            front = -.272-.017*i
            z = (height+.202)/2
            m.box(x, (.372+front)/2, z, .077, .372-front, height-.202,
                  jade if i in (0, 3) else c, 'marble', .006)
            m.box(x, front, z, .006, .008, height-.21, GOLD, 'metal', .002)
            m.box(x, (front+.363)/2, height, .08, .379-front, .008, GOLD, 'metal', .002)
            m.box(x, (front+.369)/2, height+.012, .072, .371-front, .017,
                  ONYX, 'marble', .003)
    m.box(0, .095, 1.084, 1.13, .563, .344, ONYX, 'marble', .006)
    m.box(0, -.191, 1.066, 1.114, .047, .309, c, 'marble', .007)
    m.box(0, -.218, .909, 1.109, .069, .04, ONYX, 'marble')
    m.box(0, -.232, .926, 1.111, .068, .014, GOLD, 'metal')
    _part(m, 'mantel_halo', (0, -.218, 1.066), (1.046, .021, .268), GOLD, 'metal')
    _part(m, 'mantel_rays', (0, -.221, 1.06), (1.012, .023, .256), GOLD, 'metal')
    _part(m, 'mantel_sun', (0, -.234, .988), (.232, .05, .116), ONYX, 'marble')
    _part(m, 'mantel_sun', (0, -.249, .975), (.18, .045, .09), GOLD, 'metal')
    m.box(0, .078, 1.217, 1.565, .598, .01, GOLD, 'metal')
    m.box(0, .063, 1.24, 1.66, .63, .036, ONYX, 'marble', .006)
    return c, 'marble'
