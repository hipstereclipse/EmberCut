"""Photographed fireplace swaps, shared by the editor and the video graph."""
from functools import lru_cache

import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QImage, QPainter, QPolygonF, QTransform

try:
    from . import rug, behavior, scenery
    from .mantel_profiles import PROFILES
except ImportError:
    import rug, behavior, scenery
    from mantel_profiles import PROFILES


# Opaque part of the replacement in the original, unmirrored 640 x 360 room.
# Leave a little wall and floor for the new stone's contact shadows. Feather
# beyond these bounds on matched surfaces, never at the edge of the carving.
BOUNDS = {
    'chalet': (0, 70, 404, 335),
    'noel': (148, 71, 498, 303),
    'study': (362, 94, 640, 306),
    'adobe': (58, 83, 318, 333),
    'nordic': (346, 54, 640, 303),
    'inn': (121, 25, 510, 310),
    'coast': (45, 58, 346, 301),
    'manor': (294, 101, 596, 327),
    'tea': (73, 65, 397, 303),
    'loft': (30, 52, 341, 330),
    'keep': (0, 0, 249, 360),
    'tower': (424, 15, 640, 360),
    'shire': (329, 53, 585, 298),
    'elven': (33, 88, 239, 325),
    'penthouse': (465, 108, 640, 300),
    'brownstone': (0, 94, 225, 360),
    'executive': (390, 93, 640, 302),
    'studio': (0, 55, 196, 308),
    'captain': (415, 94, 640, 350),
    'winterhall': (176, 90, 461, 301),
    'conservatory': (0, 53, 262, 357),
    'crofter': (0, 0, 424, 360),
    'linen': (380, 45, 640, 353),
    'ryokan': (0, 52, 198, 342),
    'mariner': (274, 0, 604, 360),
    'piano': (348, 53, 640, 354),
    'newsroom': (0, 0, 292, 360),
    'chapel': (273, 37, 640, 350),
    'dungeon': (0, 17, 415, 344),
    'observatory': (337, 6, 640, 348),
    'jardin': (0, 0, 256, 360),
    'desert': (312, 0, 640, 347),
    'bakery': (0, 0, 383, 332),
    'bedchamber': (367, 0, 640, 360),
    'atrium': (181, 194, 269, 267),
    'libraryhall': (431, 148, 548, 275),
    'fjordlodge': (120, 179, 215, 250),
    'palazzo': (374, 174, 477, 256),
    'aerie': (427, 166, 538, 252),
    'kyotohall': (135, 181, 237, 257),
    'hacienda': (361, 148, 488, 238),
    'longhall': (195, 170, 309, 256),
    'boathouse': (102, 122, 238, 243),
    'musicroom': (503, 164, 590, 259),
    'riad': (158, 144, 287, 250),
    'snowbarn': (358, 136, 542, 233),
}


def view_for(layer, clips, seconds, width, height):
    """Only replace masonry for a registered layer on its own visible room."""
    tag = layer.get('scene_id')
    prop = layer.get('prop')
    if (not tag or prop == 'inset' or prop not in behavior.HEARTHS
            or abs(height - width*9/16) > 1.6):
        return
    base = next((c for track in ('V2', 'V1') for c in reversed(clips)
                 if c.get('track') == track and not c.get('hidden')
                 and c['start'] <= seconds < c['start']+c['duration']), None)
    if (not base or base.get('scene_id') != tag or base.get('zoom', 1) != 1
            or base.get('motion') in ('Push in', 'Pull out', 'Drift')):
        return
    # The fireplace dialog reuses an already decoded, mirrored backdrop.
    key = base.get('scene') or base.get('_mantel_scene')
    if not isinstance(key, str) or not scenery.variant(key, prop):
        return
    mirror = bool(base.get('mirror'))
    if scenery._matches_pose(layer, scenery.placement(dict(scene=key, mirror=mirror), prop)):
        return key, prop, mirror


def insert(layer):
    """Keep all live settings, resolving a style's default fuel before detaching it."""
    def resolve(state):
        fuel = behavior.fire_state(layer, state)
        return behavior.INSET_WOOD if fuel == 'default' else fuel
    result = dict(layer, prop='inset', wood=resolve(layer.get('wood', 'default')))
    if layer.get('program'):
        result['program'] = [dict(row, state=resolve(row['state'])) for row in behavior.program(layer)]
    return result


@lru_cache(maxsize=20)
def _foreground(key):
    return tuple(QPolygonF([QPointF(x, y) for x, y in outline])
                 for outline in PROFILES.get(key, ()))


def occluded(view, u, v):
    if view:
        key, _, mirror = view
        point = QPointF((1-u if mirror else u)*640, v*360)
        return any(p.containsPoint(point, Qt.WindingFill) for p in _foreground(key))
    return False


def _ramp(points, start, stop, feather):
    t = np.clip(1 + np.minimum(points-start, stop-points)/feather, 0, 1)
    return t*t*(3-2*t)


# These two close views have a pronounced change in scale from one jamb
# to the other. Register the verticals and the line of contact on the floor,
# measured in the same 640 x 360 space as the fire and the room's floor.
# Prague: y at x=357 and x=611. Marrakesh: y at x=10 and x=244 and the
# far end of the slab (the earlier views have a wider, shallower surround).
_PLINTH = {
    'observatory': {
        'stone': (278,354), 'gothic': (285,339), 'lodge': (280,352),
        'timber': (277,352), 'marble': (278.5,353.5), 'walnut': (280,352.5),
        'verdigris': (275,348), 'rocaille': (279.5,354), 'dragonoak': (283,337),
        'artdeco': (278,354), 'delft': (285,341), 'alhambra': (280,339),
    },
    'jardin': {
        'stone': (357.5,307,241), 'gothic': (358.5,306,241), 'lodge': (358.5,306,241),
        'timber': (360,306,244), 'marble': (359,307,241), 'walnut': (359,306,241),
        'verdigris': (359,316,260), 'rocaille': (357,308.5,240), 'dragonoak': (360.5,315.5,270),
        'artdeco': (361.5,316,270), 'delft': (359,316,274), 'alhambra': (358,316,264),
    },
}


# Some designs have a slab projecting beyond the jamb at floor level.
# Keep the jamb at the end of the tiled skirting and include its overhang.
_SLAB = {
    'verdigris': (249, 289), 'dragonoak': (254, 288), 'artdeco': (255, 289),
    'delft': (258, 288), 'alhambra': (251, 288), 'marble': (249, 292),
}


def _register(image, key, prop):
    def face(x0, x1, y0, y1, top0=0, top1=0):
        return QPolygonF([QPointF(x0, top0), QPointF(x1, top1),
                          QPointF(x1, y1), QPointF(x0, y0)])

    if key == 'observatory':
        left, right = _PLINTH[key][prop]
        before = face(357, 640, left, right+(right-left)*29/254)
        pitch = 17 if right < 345 else 0
        after = face(357, 640, 277, 352+75*29/254, -pitch*.23, -pitch)
    else:
        left, right, end = _PLINTH[key][prop]
        before = face(0, end, left+(left-right)*10/234, right+(right-left)*(end-244)/234)
        pitch = 9 if end > 250 else 0
        extent, _ = _SLAB.get(prop, (244, 0))
        after = face(0, extent, 360, 360-extent*55/244, -pitch, -pitch*.18)

    result = QImage(image.size(), QImage.Format_RGBA8888)
    result.fill(Qt.transparent)
    with QPainter(result) as painter:
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.scale(image.width()/640, image.height()/360)
        painter.setTransform(QTransform.quadToQuad(before, after), True)
        painter.scale(640/image.width(), 360/image.height())
        painter.drawImage(0, 0, image)
    return result


def panel(view):
    info = scenery.variant(*view[:2]).stat()
    return _panel(view, (info.st_ino,info.st_size,info.st_mtime_ns))


@lru_cache(maxsize=6)
def _panel(view, stamp):
    """Keep the original windows and furnishings outside the remodelled area."""
    key, prop, mirror = view
    if mirror:
        # Reuse the registered plate, including its foreground and floor cuts.
        return panel((key, prop, False)).mirrored(True, False)
    image = QImage(str(scenery.variant(key, prop))).convertToFormat(QImage.Format_RGBA8888)
    if image.isNull():
        raise ValueError(f'Cannot read the {key} room with the {prop} mantel.')
    if key in _PLINTH:
        image = _register(image, key, prop)
    left, top, right, bottom = BOUNDS[key]
    w, h = image.width(), image.height()
    # The Rocaille plinth is wider than the original mediaeval one.
    # Use its matching copper pot and stand together for this design.
    use_pot = (key, prop) == ('inn', 'rocaille')
    if use_pot:
        left = 92
    # Some materials continue to the ceiling, others run down into a
    # reflection across the floor. Never blend across a chimney breast.
    if scenery.BY_KEY[key].group == 'Wide rooms':
        top = max(0, top-48)
        bottom = min(360, bottom+22)
        left, right = left-6, right+6
    else:
        top, bottom = 0, 360
    feather = min(30, (right-left)*.15)
    u = _ramp((np.arange(w)+.5)*640/w, left, right, feather)
    v = _ramp((np.arange(h)+.5)*360/h, top, bottom, feather)
    pixels = np.frombuffer(image.bits(), np.uint8).reshape(h, w, 4)
    alpha = v[:, None]*u
    if key in _PLINTH:
        # Let the original room supply the floor. The camera in some source
        # images changes the location of the window, the rug or the tea table.
        x = (np.arange(w)+.5)*640/w
        y = (np.arange(h)+.5)[:, None]*360/h
        if key == 'observatory':
            edge = np.minimum(277+(x-357)*75/254, 355)
            side = _ramp(x, 350, 640, 4)
        else:
            edge = 360-x*55/244
            extent, lip = _SLAB.get(prop, (247, 0))
            side = _ramp(x, 0, np.where(y < lip, 244.5, extent), 1)
        blend = _ramp(y, 0, 244, 25)
        alpha = np.minimum(alpha, blend+(1-blend)*side)
        alpha *= _ramp(y, 0, edge+1, 1.5)
    pixels[:, :, 3] = np.rint(pixels[:, :, 3]*alpha)
    if _foreground(key) and not use_pot:
        # Real foreground edges are stable across designs, even when a
        # regenerated room changes the outline of a chair or wooden table.
        with QPainter(image) as brush:
            brush.setRenderHint(QPainter.Antialiasing)
            brush.scale(w/640, h/360)
            brush.setCompositionMode(QPainter.CompositionMode_Clear)
            brush.setBrush(Qt.black)
            brush.setPen(Qt.NoPen)
            for outline in _foreground(key):
                brush.drawPolygon(outline, Qt.WindingFill)
    rug.protect_floor(image,key,prop)
    return image


def paint_rooms(image, bases, layers, seconds):
    """Rebuild the wall before any editable objects are drawn in front of it."""
    from object_pick import alpha
    fitted = set()
    for layer in layers:
        if (layer.get('track') != 'T1' or layer.get('hidden')
                or not layer['start'] <= seconds < layer['start']+layer['duration']):
            continue
        view = view_for(layer, bases, seconds, image.width(), image.height())
        if view:
            paint(image, view, alpha(layer, seconds))
            fitted.add(id(layer))
    return fitted


def room_frame(path, view, opacity, clip=None):
    # The scene renderer applies the camera, weather and colour treatment
    # to the finished room. Its native mirror also mirrors the new masonry.
    image = QImage(str(path)).convertToFormat(QImage.Format_RGBA8888)
    if image.isNull():
        raise ValueError('Cannot open the fireplace room.')
    if clip is not None:
        rug.paint(image, dict(clip, mirror=False))
    if view:
        paint(image, view, opacity)
    return image


def paint(image, view, opacity):
    with QPainter(image) as brush:
        brush.setRenderHint(QPainter.SmoothPixmapTransform)
        brush.setOpacity(opacity)
        brush.drawImage(image.rect(), panel(view))
