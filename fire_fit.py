"""Non-destructive adjustments to the live insert, separate from the masonry.

Distances are fractions of the original square hearth plate. The clipping
outline stays attached to the opening when the user moves or resizes the fuel.
This module is also imported by Blender, so keep it independent of Qt.
"""
import math

MAX_POINTS = 48
MAX_OFFSET = 64
MIN_SCALE, MAX_SCALE = .2, 2.
BASELINE = .30


def validate(fit):
    if not isinstance(fit, dict) or fit.keys() - {'dx', 'dy', 'scale', 'cutoff', 'feather'}:
        raise ValueError('Invalid fire placement.')
    for key, low, high in (('dx', -MAX_OFFSET, MAX_OFFSET), ('dy', -MAX_OFFSET, MAX_OFFSET),
                           ('scale', MIN_SCALE, MAX_SCALE), ('feather', 0, 60)):
        if key in fit and (type(fit[key]) not in (float, int) or not low <= fit[key] <= high):
            raise ValueError('Invalid fire placement or edge softness.')
    if 'cutoff' not in fit:
        if 'feather' in fit:
            raise ValueError('Draw a fire outline before softening its edges.')
        return
    points = fit['cutoff']
    if not isinstance(points, list) or not 3 <= len(points) <= MAX_POINTS:
        raise ValueError(f'Use 3 to {MAX_POINTS} corners for the fire outline.')
    for p in points:
        if (not isinstance(p, list) or len(p) != 2 or
                any(type(x) not in (float, int) or not -128 <= x <= 128 for x in p)):
            raise ValueError('Invalid fire outline point.')
    # Use the rug editor's simple polygon check. Either winding is valid
    # in the image plane, including after a room is mirrored.
    from room_rugs import triangles
    area = sum(x*v - y*u for (x,y),(u,v) in zip(points, points[1:]+points[:1]))
    if abs(area) < 1.e-7:
        raise ValueError('Leave some space inside the fire outline.')
    try:
        triangles(points if area > 0 else points[::-1])
    except ValueError:
        raise ValueError('Keep corners apart and edges from crossing.') from None


def mirrored(fit):
    result = dict(fit)
    if 'dx' in fit:
        result['dx'] = -fit['dx']
    if 'cutoff' in fit:
        result['cutoff'] = [[-x, y] for x, y in fit['cutoff']]
    return result


def _rotate(clip, x, y, inverse=False):
    angle = math.radians(clip.get('rotation', 0))
    a, b = math.cos(angle), math.sin(-angle if inverse else angle)
    return a*x - b*y, b*x + a*y


def local_delta(clip, aspect, du, dv):
    w = clip.get('w', .25)
    return _rotate(clip, du/w, dv/(aspect*w), inverse=True)


def moved(clip, aspect, du, dv):
    """Translate from the starting pose. Keep the control pivot reachable."""
    fit = dict(clip.get('fire_fit', {}))
    pose = placed(clip, aspect)
    du = min(1-pose['x'], max(-pose['x'], du))
    dv = min(1-pose['y'], max(-pose['y'], dv))
    dx, dy = local_delta(clip, aspect, du, dv)
    for key, delta in (('dx', dx), ('dy', dy)):
        value = min(MAX_OFFSET, max(-MAX_OFFSET, fit.get(key, 0) + delta))
        if abs(value) < 1.e-9:
            fit.pop(key, None)
        else:
            fit[key] = value
    return fit


def placed(clip, aspect):
    """Resolve the insert for the renderer, leaving the saved layer intact."""
    fit = clip.get('fire_fit', {})
    scale = fit.get('scale', 1.)
    w = clip.get('w', .25)
    # Scale about the log bed, rather than the center of the padded texture.
    dx, dy = _rotate(clip, fit.get('dx', 0), fit.get('dy', 0) + BASELINE*(1-scale))
    result = dict(clip, w=w*scale)
    keys = clip.get('keyframes', {})
    for axis, delta in (('x', w*dx), ('y', w*aspect*dy)):
        result[axis] = max(0., min(1., clip.get(axis, .5) + delta))
        if keys.get(axis) and delta:
            result['keyframes'] = dict(result['keyframes'])
            result['keyframes'][axis] = [dict(key, value=max(-.5, min(1.5, key['value']+delta)))
                                         for key in keys[axis]]
    return result


def _skew(clip):
    return max(-.12, min(.12, clip.get('skew', 0))) / .22


def project(clip, aspect, x, y):
    # Near the firebox use the same perspective as the renderer. Continue
    # at a fixed depth past the plate to avoid a horizon in wide rooms.
    depth = 1 + _skew(clip)*max(-.5, min(.5, x))
    u, v = _rotate(clip, x/depth, y/depth)
    w = clip.get('w', .25)
    return [clip.get('x', .5) + u*w, clip.get('y', .5) + v*w*aspect]


def unproject(clip, aspect, u, v):
    x, y = local_delta(clip, aspect, u-clip.get('x', .5), v-clip.get('y', .5))
    k = _skew(clip)
    depth = max(1-abs(k)*.5, min(1+abs(k)*.5, 1/max(.001, 1-k*x)))
    return [x*depth, y*depth]


def region(clip, aspect):
    """The same normalized matte drives the editor, hit testing and export."""
    fit = clip.get('fire_fit', {})
    if fit.get('cutoff'):
        points = [project(clip, aspect, x, y) for x,y in fit['cutoff']]
        return dict(polygons=[points], feather=fit.get('feather', 0))
