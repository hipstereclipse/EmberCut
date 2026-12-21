"""Screen-space foreground mattes shared by the scene editor and renderer."""
from collections import OrderedDict
from functools import lru_cache
from math import ceil
from threading import Lock

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage, QPainter, QPolygonF

if __package__:
    from . import animal_routes, nature
else:
    import animal_routes, nature


MAX_MASKS = 32
MAX_SHAPES = 64
MAX_POINTS = 512
MAX_VERTICES = 8192
_MAX_BYTES = 96 * 1024 * 1024
_images = OrderedDict()
_image_bytes = 0
_lock = Lock()


def _number(value, high=1.):
    return type(value) in (float, int) and 0 <= value <= high


def _label(value):
    return isinstance(value, str) and 0 < len(value) <= 128 and value.strip() and '\0' not in value


def _polygon(points, name):
    if not isinstance(points, list) or not 3 <= len(points) <= MAX_POINTS:
        raise ValueError(f'{name} needs 3 to {MAX_POINTS} points.')
    for p in points:
        if not isinstance(p, list) or len(p) != 2 or not all(_number(n) for n in p):
            raise ValueError(f'{name} needs x and y coordinates between 0 and 1.')
    x, y = points[0]
    dx = dy = 0.
    for u, v in points[1:]:
        if not dx and not dy:
            dx, dy = u-x, v-y
        elif abs(dx*(v-y)-dy*(u-x)) > 1e-12:
            return
    raise ValueError(f'{name} needs three distinct points that form an area.')


def validate(base):
    """Check both video plate geometry and per-object depth overrides."""
    if not isinstance(base, dict):
        raise ValueError('Choose a picture or a layer for foreground editing.')
    if type(base.get('in_front', False)) is not bool:
        raise ValueError('The foreground override must be on or off.')
    ignored = base.get('foreground_ignore', [])
    if not isinstance(ignored, list) or len(ignored) > MAX_MASKS or not all(_label(k) for k in ignored):
        raise ValueError(f'Choose up to {MAX_MASKS} foreground masks to ignore.')
    masks = base.get('foreground_masks', [])
    if not isinstance(masks, list) or len(masks) > MAX_MASKS:
        raise ValueError(f'A shot can contain up to {MAX_MASKS} foreground masks.')
    ids = set()
    for n, region in enumerate(masks, 1):
        label = f'Foreground mask {n}'
        if not isinstance(region, dict) or not _label(region.get('id')):
            raise ValueError(f'{label} needs an ID of 1 to 128 characters.')
        if region['id'] in ids:
            raise ValueError(f'{label} needs a unique ID.')
        ids.add(region['id'])
        if not _label(region.get('name')):
            raise ValueError(f'{label} needs a name of 1 to 128 characters.')
        if type(region.get('enabled', True)) is not bool:
            raise ValueError(f'{label} must be enabled or disabled.')
        if not _number(region.get('feather', 0), 60):
            raise ValueError(f'{label} needs a feather between 0 and 60 pixels.')
        if region.get('ground') is not None and not _number(region['ground']):
            raise ValueError(f'{label} needs a ground height between 0 and 1.')
        solids, holes = region.get('polygons'), region.get('holes', [])
        if not isinstance(solids, list) or not solids:
            raise ValueError(f'{label} needs at least one polygon.')
        if not isinstance(holes, list) or len(solids)+len(holes) > MAX_SHAPES:
            raise ValueError(f'{label} can contain up to {MAX_SHAPES} polygons and holes in total.')
        count = 0
        for kind, shapes in (('polygon', solids), ('hole', holes)):
            for i, points in enumerate(shapes, 1):
                _polygon(points, f'{label}, {kind} {i}')
                count += len(points)
                if count > MAX_VERTICES:
                    raise ValueError(f'{label} can contain up to {MAX_VERTICES} points in total.')


def _shapes(region, key):
    return tuple(tuple((x, y) for x, y in ring)
                 for ring in region.get(key, []) if len(ring) >= 3)


@lru_cache(maxsize=512)
def _shape(ring):
    return QPolygonF([QPointF(x, y) for x, y in ring])


def _blur(alpha, radius, solids):
    """Small separable kernels on the affected area. The target variance is
    (radius / 2)² per axis. Replicated edges keep a full-frame matte opaque.
    """
    if not solids:
        return
    w, h = alpha.width(), alpha.height()
    passes = max(1, min(3, ceil(radius*radius/3)))
    side = min(96, round(32*radius*radius/passes))
    if not side:
        return
    data = np.ndarray((h, w), dtype=np.uint8, buffer=alpha.bits(), strides=(alpha.bytesPerLine(), 1))
    xs, ys = zip(*(point for shape in solids for point in shape))
    pad = passes+1
    data = data[max(0, int(h*min(ys))-pad):ceil(h*max(ys))+pad,
                max(0, int(w*min(xs))-pad):ceil(w*max(xs))+pad]
    # Moving a fire layer can carry the entire opening off the canvas.
    if not data.size:
        return
    # Small chunks keep temporaries bounded on long, high-resolution plates.
    for axis in (data, data.T):
        rows = max(1, 131072 // (axis.shape[1]+2))
        for i in range(0, len(axis), rows):
            chunk = axis[i:i+rows]
            buf = np.empty((len(chunk), chunk.shape[1]+2), dtype=np.uint16)
            for _ in range(passes):
                buf[:, 1:-1] = chunk
                buf[:, 0] = chunk[:, 0]
                buf[:, -1] = chunk[:, -1]
                chunk[:] = ((buf[:, :-2]+buf[:, 2:])*side
                            + buf[:, 1:-1]*(256-2*side)+128) >> 8


def _paint(width, height, solids, holes, feather):
    radius = feather*height/1080
    # Rasterizing broad soft edges at a lower resolution both avoids huge
    # convolution buffers and keeps interaction responsive at 4K and 8K.
    factor = max(1., radius/2.5)
    w, h = ceil(width/factor), ceil(height/factor)
    alpha = QImage(w, h, QImage.Format_Grayscale8)
    if alpha.isNull():
        raise MemoryError('Unable to allocate the foreground mask.')
    alpha.fill(0)
    with QPainter(alpha) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.scale(w, h)
        # Draw separately so overlapping shapes form a union irrespective
        # of winding. Hole interiors are then removed from that union.
        for shapes, ink in ((solids, Qt.white), (holes, Qt.black)):
            painter.setBrush(ink)
            for ring in shapes:
                painter.drawPolygon(_shape(ring), Qt.OddEvenFill)
    if radius > 0:
        _blur(alpha, radius/factor, solids)
    if factor > 1:
        alpha = alpha.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    result = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    if result.isNull() or alpha.isNull():
        raise MemoryError('Unable to allocate the foreground mask.')
    result.fill(Qt.white)
    result.setAlphaChannel(alpha)
    return result


def mask(region, width, height):
    """Return a caller-owned, implicitly shared white-on-transparent matte."""
    global _image_bytes
    if not all(type(n) is int and 0 < n <= 8192 for n in (width, height)):
        raise ValueError('Choose a foreground mask size between 1 and 8192 pixels on each axis.')
    key = (width, height, _shapes(region, 'polygons'), _shapes(region, 'holes'), region.get('feather', 0))
    with _lock:
        if key in _images:
            _images.move_to_end(key)
            return QImage(_images[key])
    # Rendering and preview workers can rasterize different shots concurrently.
    result = _paint(*key)
    size = result.sizeInBytes()
    if size <= _MAX_BYTES:
        with _lock:
            if key not in _images:
                while _images and (len(_images) >= 48 or _image_bytes+size > _MAX_BYTES):
                    _image_bytes -= _images.popitem(last=False)[1].sizeInBytes()
                _images[key] = QImage(result)
                _image_bytes += size
    return result


def applies(region, c):
    if c.get('motion_path') and not any(c['motion_path'].get('behind', (True,))):
        return False
    return bool(region.get('enabled', True) and not c.get('in_front') and nature.outside(c)
                and region['id'] not in c.get('foreground_ignore', ()))


def hidden(region, c, seconds, aspect):
    """Depth can change as a moving animal's feet cross the ground line."""
    if not applies(region, c):
        return False
    if c.get('motion_path'):
        # A drawn path sets the depth at each waypoint instead of a ground line.
        if __package__:
            from . import motion_path
        else:
            import motion_path
        return motion_path.behind(c, seconds)
    floor = region.get('ground')
    if floor is None or not animal_routes.active(c):
        return True
    route = c['animal_path']
    t = animal_routes.path_duration(route, seconds-c['start']+c.get('phase', 0))
    knots, _ = animal_routes.knots(route, aspect)
    # The path's Y coordinate is the foot point before center/scale offsets.
    for a, b in zip(knots, knots[1:]):
        if t <= b[0]:
            foot = a[2]+(b[2]-a[2])*(t-a[0])/(b[0]-a[0])
            return foot < floor
    return knots[-1][2] < floor


def visible(base, c, seconds, x, y, aspect):
    """Hit-test at the geometric boundary, without rasterizing a preview."""
    point = QPointF(x, y)
    for region in (base or {}).get('foreground_masks', ()):
        if not hidden(region, c, seconds, aspect):
            continue
        if (any(_shape(p).containsPoint(point, Qt.OddEvenFill) for p in _shapes(region, 'polygons'))
                and not any(_shape(p).containsPoint(point, Qt.OddEvenFill) for p in _shapes(region, 'holes'))):
            return False
    return True
