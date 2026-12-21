"""Drawn screen-space paths for props, images, titles and sky props.

A path stores waypoints as [x, y, size] in picture fractions; points may sit in
the side margins so a layer can enter or leave the frame. ``behind`` holds one
flag per waypoint: from that point on, the layer passes behind the shot's
foreground masks (True) or in front of them (False). Depth only matters for
Outside layers, since masks only cover those.

Timed layers use the layer clock including phase, like keyframes, so cuts and
trims keep the path where it was. Sky props follow the path once per visit
instead, so ``start``, ``duration`` and ``finish`` are unused for them.
"""
from bisect import bisect_right
from copy import deepcopy
from functools import lru_cache
from math import asin, atan2, cos, degrees, hypot, pi, sin, sqrt

import animal_routes
import behavior
import firelight
import flight
import nature

FINISH = animal_routes.FINISH
EASE = ('Steady', 'Ease in & out', 'Ease in', 'Ease out')
FACING = ('Keep upright', 'Face direction', 'Follow the curve')
PRESETS = ('Fly across', 'Fly across, right to left', 'Swoop', 'Arc over', 'Rise up',
           'Arrive and land', 'Into the distance', 'Circle', 'Figure eight')
MAX_POINTS = 24
# Upper bound on spline knots before easing subdivision. Every knot becomes a
# leaf in the FFmpeg expression of x, y, scale and possibly rotation.
_KNOTS = 96
_EASE_STEPS = 32


def available(c):
    """Movable layers whose pixels are positioned by the overlay or sky renderer."""
    if c.get('track') != 'T1' or c.get('layer') not in ('image', 'prop', 'text'):
        return False
    if nature.placeable(c) or c.get('fire_fit') or c.get('burn') or c.get('decoration'):
        return False
    # Lights and fireplaces also drive native room lighting from their placed position.
    return c.get('prop') not in firelight.SOURCES


def active(c):
    return bool(c.get('motion_path')) and available(c)


def sky(c):
    return flight.enabled(c)


def validate(c):
    track = c.get('motion_path')
    if track is None:
        return

    def number(n, lo, hi):
        return type(n) in (int, float) and lo <= n <= hi

    if (not available(c) or not isinstance(track, dict) or track.get('finish') not in FINISH
            or track.get('ease') not in EASE or track.get('facing') not in FACING
            or not number(track.get('start'), 0, 86400) or not number(track.get('duration'), .05, 86400)
            or type(track.get('smooth')) is not bool or type(track.get('mirror')) is not bool
            or not isinstance(track.get('points'), list) or not 2 <= len(track['points']) <= MAX_POINTS):
        raise ValueError('Invalid motion path. Draw a new path.')
    if not number(track.get('aspect', 16/9), .003, 257):
        raise ValueError('Invalid motion path aspect ratio.')
    for row in track['points']:
        if not (isinstance(row, list) and len(row) == 3 and number(row[0], -.5, 1.5)
                and number(row[1], -.5, 1.5) and number(row[2], .01, 2.)):
            raise ValueError('Invalid motion path waypoint.')
    behind = track.get('behind')
    if (not isinstance(behind, list) or len(behind) != len(track['points'])
            or any(type(flag) is not bool for flag in behind)):
        raise ValueError('Each motion path waypoint needs a depth.')


def translate(c, values):
    """Dragging a layer with a path moves the whole path with it."""
    for k, axis in enumerate(('x', 'y')):
        if axis not in values:
            continue
        diff = values[axis]-c.get(axis, .5)
        for point in c['motion_path']['points']:
            point[k] = min(1.5, max(-.5, point[k]+diff))


def _clamp(point):
    x, y, size = point
    return [min(1.5, max(-.5, x)), min(1.5, max(-.5, y)), min(2., max(.01, size))]


def preset(c, aspect, kind):
    """Shapes anchored at the layer's current position, scaled to its width."""
    x = max(.05, min(.95, c.get('x', .5)))
    y = max(.05, min(.95, c.get('y', .5)))
    w = c.get('w', .2)
    # Far enough into the margin that the whole object is off screen.
    m = min(.45, w*.6+.03)
    lift = min(.22, .5*w+.05)
    if kind == 'Fly across':
        points = [[-m, y+.03, 1.], [.5, y-.05, 1.], [1+m, y+.02, 1.]]
    elif kind == 'Fly across, right to left':
        points = [[1+m, y+.03, 1.], [.5, y-.05, 1.], [-m, y+.02, 1.]]
    elif kind == 'Swoop':
        points = [[-m, y-2*lift, .75], [x-.18, y+.35*lift, 1.], [x+.12, y+.4*lift, 1.08], [1+m, y-1.8*lift, .8]]
    elif kind == 'Arc over':
        points = [[-m, y+lift, 1.], [.25, y-.6*lift, 1.], [.75, y-.6*lift, 1.], [1+m, y+lift, 1.]]
    elif kind == 'Rise up':
        points = [[x, 1+m*aspect, 1.], [x+.04, y, .95], [x-.03, -m*aspect, .8]]
    elif kind == 'Arrive and land':
        points = [[-m, y-2.2*lift, .65], [x-.2, y-1.1*lift, .82], [x-.05, y-.15*lift, .97], [x, y, 1.]]
    elif kind == 'Into the distance':
        far = [max(.1, min(.9, x+(.22 if x < .5 else -.22))), max(.05, y-.3), .14]
        points = [[x, y, 1.], [.55*x+.45*far[0], .5*y+.5*far[1], .5], far]
    elif kind == 'Circle':
        rx, ry = min(.22, .45-abs(x-.5)+.05), min(.16, .45-abs(y-.5)+.05)
        points = [[x+rx*cos(a), y+ry*sin(a), 1.] for a in (2*pi*i/8 for i in range(9))]
    else:
        rx, ry = min(.24, .45-abs(x-.5)+.05), min(.14, .45-abs(y-.5)+.05)
        points = [[x+rx*sin(a), y+ry*sin(2*a), 1.] for a in (2*pi*i/12 for i in range(13))]
    points = [_clamp(p) for p in points]
    loop = kind in ('Circle', 'Figure eight')
    finish = 'Repeat' if loop else 'Fade away' if kind == 'Into the distance' else 'Hold'
    track = dict(points=points, behind=[nature.outside(c)]*len(points), smooth=True,
                 ease='Steady' if loop else 'Ease in & out', finish=finish,
                 facing='Keep upright', mirror=False, aspect=aspect,
                 start=c.get('phase', 0.), duration=1.)
    # About five seconds to cross the frame at the default prop size.
    length = knots(track, aspect)[1]
    track['duration'] = max(.5, min(c.get('duration', 6.), max(2., min(16., length/max(.05, w)*.8))))
    return track


def _spline(points, smooth, closed):
    """Centripetal Catmull-Rom through every waypoint; size changes linearly."""
    if not smooth or len(points) == 2:
        return [tuple(p) for p in points], list(range(len(points)))
    n = len(points)
    per = max(2, min(12, _KNOTS//(n-1)))
    ext = ([points[-2]] if closed else [[2*a-b for a, b in zip(points[0], points[1])]]) + list(points) + \
          ([points[1]] if closed else [[2*a-b for a, b in zip(points[-1], points[-2])]])
    coords, owners = [tuple(points[0])], [0]
    for i in range(n-1):
        p0, p1, p2, p3 = ext[i], ext[i+1], ext[i+2], ext[i+3]

        def knot(a, b):
            return max(1e-4, hypot(b[0]-a[0], b[1]-a[1]))**.5
        t1 = knot(p0, p1)
        t2 = t1+knot(p1, p2)
        t3 = t2+knot(p2, p3)
        for k in range(1, per+1):
            t = t1+(t2-t1)*k/per
            xy = []
            for axis in (0, 1):
                a1 = ((t1-t)*p0[axis]+t*p1[axis])/t1
                a2 = ((t2-t)*p1[axis]+(t-t1)*p2[axis])/(t2-t1)
                a3 = ((t3-t)*p2[axis]+(t-t2)*p3[axis])/(t3-t2)
                b1 = ((t2-t)*a1+t*a2)/t2
                b2 = ((t3-t)*a2+(t-t1)*a3)/(t3-t1)
                xy.append(((t2-t)*b1+(t-t1)*b2)/(t2-t1))
            u = k/per
            coords.append((min(1.5, max(-.5, xy[0])), min(1.5, max(-.5, xy[1])), p1[2]+(p2[2]-p1[2])*u))
        owners.append(len(coords)-1)
    return coords, owners


def _inverse(ease, f):
    """Time fraction at which an eased clock reaches distance fraction f."""
    f = min(1., max(0., f))
    if ease == 'Ease in':
        return sqrt(f)
    if ease == 'Ease out':
        return 1-sqrt(1-f)
    if ease == 'Ease in & out':
        return .5-sin(asin(1-2*f)/3)
    return f


def knots(track, aspect):
    """Return [(time, x, y, size)], the path length and each waypoint's time."""
    return _knots(tuple(map(tuple, track['points'])), track['smooth'], track['duration'],
                  track.get('ease', 'Steady'), round(aspect, 5))


@lru_cache(maxsize=192)
def _knots(points, smooth, duration, ease, aspect):
    closed = len(points) > 2 and hypot(points[0][0]-points[-1][0], points[0][1]-points[-1][1]) < 1e-6
    coords, owners = _spline(points, smooth, closed)
    # Like animal routes, a smaller (more distant) object covers less screen
    # distance per second, so depth reads as perspective rather than slowing.
    distances = [0.]
    for a, b in zip(coords, coords[1:]):
        dist = hypot(a[0]-b[0], (a[1]-b[1])/aspect)
        distances.append(distances[-1]+max(1e-4, dist/max(.09, (a[2]+b[2])*.5)))
    total = distances[-1]
    fractions = [d/total for d in distances]
    if ease != 'Steady':
        # Interpolation between knots is linear in time. Subdivide long
        # pieces so the eased speed changes smoothly, even on straight lines.
        fine, fine_fractions, fine_owner = [coords[0]], [0.], {0: 0}
        for i, (a, b) in enumerate(zip(coords, coords[1:])):
            pieces = max(1, int((fractions[i+1]-fractions[i])*_EASE_STEPS+.999))
            for k in range(1, pieces+1):
                u = k/pieces
                fine.append(tuple(p+(q-p)*u for p, q in zip(a, b)))
                fine_fractions.append(fractions[i]+(fractions[i+1]-fractions[i])*u)
            fine_owner[i+1] = len(fine)-1
        owners = [fine_owner[o] for o in owners]
        coords, fractions = fine, fine_fractions
    times = [duration*_inverse(ease, f) for f in fractions]
    times[0], times[-1] = 0., duration
    rows = tuple((t, *pt) for t, pt in zip(times, coords))
    return rows, total, tuple(times[o] for o in owners)


def _times(c):
    """Path knots of a timed layer, or of one visit for sky props (0 to 1)."""
    track = c['motion_path']
    aspect = track.get('aspect', 16/9)
    if sky(c):
        track = dict(track, duration=1.)
    return knots(track, aspect)


def heading(rows, aspect):
    """Per-knot (turned, degrees). The art faces the first leg's direction.

    ``turned`` is True while travelling against that direction, so the art is
    mirrored. The tilt keeps the leading edge pointing along the path and
    never turns the art upside down.
    """
    first = next((b[1]-a[1] for a, b in zip(rows, rows[1:]) if abs(b[1]-a[1]) > 1e-5), 1.)
    start = 1 if first >= 0 else -1
    facing = start
    result = []
    for i in range(len(rows)):
        a, b = (rows[i], rows[i+1]) if i+1 < len(rows) else (rows[i-1], rows[i])
        dx, dy = (b[1]-a[1])*aspect, b[2]-a[2]
        if abs(dx) > 1e-6:
            facing = 1 if dx > 0 else -1
        if abs(dx)+abs(dy) > 1e-7:
            tilt = facing*degrees(atan2(dy, abs(dx)))
        else:
            tilt = result[-1][1] if result else 0.
        result.append((facing != start, tilt))
    return result


def curves(c, aspect):
    """Keyframe-shaped x, y, scale (and rotation) curves on the path clock."""
    track = c['motion_path']
    rows, _, _ = _times(c)
    out = {k: [] for k in ('x', 'y', 'scale')}
    for t, x, y, size in rows:
        for k, value in (('x', x), ('y', y), ('scale', size)):
            out[k].append(dict(time=t, value=value))
    if track['facing'] == 'Follow the curve' and not sky(c):
        base = c.get('rotation', 0)
        out['rotation'] = [dict(time=row[0], value=base+angle)
                           for row, (_, angle) in zip(rows, heading(rows, aspect))]
    return out


def clock(track, t):
    return animal_routes.clock(track, t)


def local_time(c, seconds):
    """Position on the path clock for a timed layer at project seconds."""
    return animal_routes.path_duration(c['motion_path'], seconds-c['start']+c.get('phase', 0))


def progress(c, seconds):
    """Visit progress 0 to 1 for sky props, or None between visits."""
    data = flight.settings(c)
    hit = flight._at(c, data, seconds)
    if not hit:
        return None
    _, (on, off) = hit
    local = seconds-c['start']+flight._times(c)[0]
    return min(1., max(0., (local-on)/max(1e-9, off-on)))


def where(c, seconds):
    """Path time on the knot clock, for either kind of layer."""
    if sky(c):
        return progress(c, seconds)
    return local_time(c, seconds)


def _sample(rows, t, column):
    if t <= rows[0][0]:
        return rows[0][column]
    times = [row[0] for row in rows]
    i = bisect_right(times, t)
    if i >= len(rows):
        return rows[-1][column]
    a, b = rows[i-1], rows[i]
    u = (t-a[0])/max(1e-12, b[0]-a[0])
    return a[column]+(b[column]-a[column])*u


def flipped(c, seconds, aspect):
    track = c['motion_path']
    flip = track['mirror']
    if track['facing'] == 'Keep upright' or sky(c):
        return flip
    rows, _, _ = _times(c)
    t = where(c, seconds) or 0.
    turns = heading(rows, aspect)
    times = [row[0] for row in rows]
    i = max(0, min(len(rows)-1, bisect_right(times, t)-1))
    turned = turns[i][0]
    if track['finish'] == 'Return':
        elapsed = max(0., seconds-c['start']+c.get('phase', 0)-track['start'])
        if elapsed % (2*track['duration']) >= track['duration']:
            turned = not turned
    return flip != turned


def pose(c, seconds, aspect):
    """Center x, y, width fraction and rotation in degrees for timed layers."""
    rows, _, _ = _times(c)
    t = where(c, seconds) or 0.
    x, y, size = (_sample(rows, t, k) for k in (1, 2, 3))
    angle = c.get('rotation', 0)
    if c['motion_path']['facing'] == 'Follow the curve':
        turns = heading(rows, aspect)
        angle += _sample([(row[0], a) for row, (_, a) in zip(rows, turns)], t, 1)
    elif c.get('keyframes', {}).get('rotation'):
        import motion
        angle = motion.sample(c['keyframes']['rotation'], seconds-c['start']+c.get('phase', 0), angle)
    return x, y, c.get('w', .25)*size, angle


def visibility(c, seconds):
    """Fade-away envelope on the layer clock, like animal routes."""
    track = c['motion_path']
    if sky(c) or track['finish'] != 'Fade away':
        return 1.
    t = seconds-c['start']+c.get('phase', 0)
    return max(0., min(1., (track['start']+track['duration']-t)/min(.8, track['duration']*.18)))


def _depth(c, t):
    track = c['motion_path']
    _, _, way = _times(c)
    return track['behind'][max(0, bisect_right(way, t+1e-9)-1)]


def behind(c, seconds):
    """True while the layer passes behind the shot's foreground masks."""
    t = where(c, seconds)
    return True if t is None else _depth(c, t)


def ever_behind(c):
    return any(c['motion_path']['behind'])


def _num(value):
    return f'{value:.9g}'


def _steps(edges, values, clock):
    """Balanced step function: values[i] applies from edges[i-1] to edges[i]."""
    def branch(i, j):
        if i == j:
            return str(int(values[i]))
        mid = (i+j+1)//2
        return f'if(lt({clock},{_num(edges[mid-1])}),{branch(i, mid-1)},{branch(mid, j)})'
    return branch(0, len(values)-1)


def _collapse(edges, values):
    out_e, out_v = [], [values[0]]
    for e, v in zip(edges, values[1:]):
        if v != out_v[-1]:
            out_e.append(e)
            out_v.append(v)
    return out_e, out_v


def gate(c, layer_clock, first, last):
    """FFmpeg enable expression for a foreground mask over this layer.

    ``layer_clock`` evaluates to layer seconds including phase. ``first`` and
    ``last`` bound the rendered span on that clock. Returns None when the
    layer is always behind the masks.
    """
    track = c['motion_path']
    flags = track['behind']
    if all(flags):
        return None
    if not any(flags):
        return '0'
    _, _, way = _times(c)
    if not sky(c):
        edges, values = _collapse(list(way[1:]), list(flags))
        return _steps(edges, values, clock(track, layer_clock))
    edges, values = [], [True]
    for on, off in flight._events(c, flight.settings(c)):
        if off <= first or on >= last:
            continue
        span = off-on
        edges.append(on)
        values.append(flags[0])
        # The last waypoint coincides with the end of the visit.
        for t, flag in zip(way[1:-1], flags[1:-1]):
            edges.append(on+t*span)
            values.append(flag)
        edges.append(off)
        values.append(True)
    if not edges:
        return None
    edges, values = _collapse(edges, values)
    return _steps(edges, values, layer_clock) if edges else str(int(values[0]))


def flip_filter(c, aspect, key_clock):
    """Mirror the art while it travels against the first leg's direction."""
    track = c['motion_path']
    if track['facing'] == 'Keep upright' and not track['mirror'] or sky(c):
        return ''
    rows, _, _ = _times(c)
    pos = clock(track, key_clock)
    spans = []
    if track['facing'] != 'Keep upright':
        for (a, b), (turned, _) in zip(zip(rows, rows[1:]), heading(rows, aspect)):
            if not turned:
                continue
            if spans and abs(spans[-1][1]-a[0]) < 1e-9:
                spans[-1][1] = b[0]
            else:
                spans.append([a[0], b[0]])
    d = track['duration']
    enabled = '+'.join(f'gte({pos},{_num(a)})'+(f'*lt({pos},{_num(b)})' if b < d-1e-6 else '')
                       for a, b in spans) or '0'
    if track['finish'] == 'Return' and track['facing'] != 'Keep upright':
        enabled = f'abs(({enabled})-gte(mod(max(0,{key_clock}-{_num(track["start"])}),{_num(2*d)}),{_num(d)}))'
    if track['mirror']:
        enabled = f'1-({enabled})' if enabled != '0' else '1'
    if enabled == '0':
        return ''
    return f"hflip=enable='{enabled}'"


def native_lines(c):
    """Visit-progress route for the sky renderer: channels -11 to -13."""
    rows, _, _ = _times(c)
    for t, x, y, size in rows:
        for channel, value in ((-11, x), (-12, y), (-13, size)):
            yield f'{channel} {_num(t)} {_num(value)} 0.333333333 0.666666667\n'


def describe(c):
    track = c['motion_path']
    n = len(track['points'])
    if sky(c):
        return f'Drawn flight path  ·  {n} points  ·  each visit follows it'
    text = f'Drawn path  ·  {n} points  ·  {track["duration"]:g} s  ·  {track["finish"]}'
    if any(track['behind']) and not all(track['behind']):
        text += '  ·  passes behind scenery'
    return text


def edit(w):
    if not 0 <= w.idx < len(w.p['clips']) or not available(w.p['clips'][w.idx]):
        return w.note('Select a prop, image, title or sky object on T1 first.')
    from path_ui import PathDialog
    w.stop()
    p = deepcopy(w.p)
    dlg = PathDialog(w, p, w.idx, w.t)
    try:
        if dlg.exec():
            dlg.apply(p['clips'][w.idx])
            w.t = dlg.seconds()
            w.commit(p, w.idx)
            w.note('Motion path updated. Press Space to play it with the scene.')
    finally:
        dlg.deleteLater()
