"""Hit-testing shared by the viewer and the layer editor.

Coordinates are fractions of the visible picture, excluding the viewer bars.
The stack is drawn in clip order, so the last opaque hit wins.
"""
from functools import lru_cache
from math import degrees, pi, sin
from pathlib import Path
from stat import S_ISREG

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QImageIOHandler, QImageReader, QPolygonF, QTransform

import behavior
import engine
import fire_fit
import mantel
import firelight
import flight
import nature
import motion as automation


def alpha(c, seconds):
    phase = c.get('phase', 0)
    span = max(c['duration'] + phase, c.get('phase_length', 0))
    fade = min(c.get('fade', 0), span / 2)
    elapsed = seconds - c['start'] + phase
    opacity=c.get('opacity',1)
    if c.get('animal_path'):
        import animal_routes
        opacity*=animal_routes.visibility(c,elapsed)
    elif c.get('motion_path') and not flight.enabled(c):
        import motion_path
        opacity*=motion_path.visibility(c,seconds)
    if c.get('keyframes'):
        opacity*=automation.sample(c['keyframes'].get('opacity'),elapsed,1)
    return opacity * (min(1, max(0, min(elapsed, span - elapsed) / fade)) if fade else 1)


def geometry(c, seconds, frame, size, pose=None):
    """Keep the transform around the object's own pivot, like engine.overlay."""
    x, y, fraction, angle = pose or (c.get('x', .5), c.get('y', .5),
                                    c.get('w', .25), c.get('rotation', 0))
    if pose is None and c.get('keyframes') and not flight.enabled(c):
        t=seconds-c['start']+c.get('phase',0)
        keys=c['keyframes']
        x=automation.sample(keys.get('x'),t,x)
        y=automation.sample(keys.get('y'),t,y)
        fraction*=automation.sample(keys.get('scale'),t,1)
        angle=automation.sample(keys.get('rotation'),t,angle)
    mirrored = False
    if c.get('animal_path'):
        import animal_routes
        x,y,fraction=animal_routes.pose(c,seconds,frame.width()/max(1,frame.height()))
    elif pose is None and c.get('motion_path') and not flight.enabled(c):
        import motion_path
        aspect = frame.width()/max(1,frame.height())
        x,y,fraction,angle=motion_path.pose(c,seconds,aspect)
        mirrored=motion_path.flipped(c,seconds,aspect)
    width = frame.width() * fraction
    height = width * size.height() / max(1, size.width())
    center = QPointF(frame.left() + x * frame.width(), frame.top() + y * frame.height())
    if pose is None and c.get('program') and not c.get('animal_path'):
        action = behavior.action_at(c, seconds)
        motion = action['effect']
        strength = action['amount'] / 100
        phase = pi * behavior.time_in(c, seconds) / 6
        if motion in ('sway', 'drift'):
            center.setX(center.x() + strength * width * .08 * sin(2 * phase))
        if motion in ('float', 'lift', 'drift'):
            distance = .26 if motion == 'lift' else .07
            center.setY(center.y() - strength * height * distance * sin(phase)**2)
    tx = QTransform().translate(center.x(), center.y()).rotate(angle)
    if mirrored:
        tx = QTransform.fromScale(-1, 1) * tx
    skew = engine.layer_skew(c)
    if skew and min(width, height) >= 8:
        tx = QTransform(1, 0, 2*skew/width, 0, 1, 0, 0, 0, 1) * tx
    return tx, QRectF(-width/2, -height/2, width, height)


def pick_stack(point, candidates):
    """Test masks only after passing the much cheaper transformed bounds test."""
    title = -1
    for index, clip, transform, rect, images in candidates:
        local = transform.inverted()[0].map(point)
        if rect.isEmpty() or not rect.contains(local):
            continue
        u = (local.x() - rect.left()) / rect.width()
        v = (local.y() - rect.top()) / rect.height()
        for image in images:
            x, y = int(u * image.width()), int(v * image.height())
            if image.valid(x, y) and image.pixelColor(x, y).alpha() > 12:
                return index
        # Allow picking between letters without blocking real objects below.
        if clip['layer'] == 'text' and title < 0:
            title = index
    return title


def _sources(c, seconds):
    if c['layer'] == 'prop':
        for path, options in behavior.files(c, behavior.action_at(c, seconds)):
            if options.get('gain', 1) > 0:
                file = Path(path)
                yield file.with_suffix('.png') if file.suffix.lower() == '.mov' else file
    else:
        yield Path(c.get('path', ''))


@lru_cache(maxsize=128)
def _size(path, version):
    reader = QImageReader(str(path))
    size = reader.size()
    if reader.transformation() & QImageIOHandler.TransformationRotate90:
        return size.transposed()
    return size


@lru_cache(maxsize=24)
def _mask(path, version):
    # Keep a bounded set of alpha-only images. Neither video decoding nor
    # native filter compilation belongs on the mouse event path.
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if max(size.width(), size.height()) > 640:
        reader.setScaledSize(size.scaled(640, 640, Qt.KeepAspectRatio))
    return reader.read().convertToFormat(QImage.Format_Alpha8)


def _files(c, seconds):
    for file in _sources(c, seconds):
        try:
            stat = file.stat()
        except OSError:
            continue
        version = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
        if S_ISREG(stat.st_mode) and not _size(file, version).isEmpty():
            yield file, version


def _file_candidate(i, c, seconds, frame, projection, pose=None):
    files = tuple(_files(c, seconds))
    if files:
        tx, rect = geometry(c, seconds, frame, _size(*files[0]), pose)
        yield i, c, tx * projection if projection else tx, rect, (_mask(*file) for file in files)


def fire_contains(c, aspect, x, y):
    """Use the editable edge for hit testing without building a full-frame matte."""
    region = fire_fit.region(c, aspect)
    return not region or any(QPolygonF([QPointF(*p) for p in ring]).containsPoint(
        QPointF(x, y), Qt.OddEvenFill) for ring in region['polygons'])


def fire_candidates(i, c, seconds, frame, point, projection=None):
    """The moved insert and the fixed surround share one layer index."""
    aspect = frame.width()/frame.height()
    if point is None or fire_contains(c, aspect, *point):
        insert = fire_fit.placed(mantel.insert(c), aspect)
        yield from _file_candidate(i, insert, seconds, frame, projection)
    if c['prop'] != 'inset':
        masonry = dict(c, layer='image', path=str(behavior.surround(c['prop'])))
        yield from _file_candidate(i, masonry, seconds, frame, projection)


def _flight_pose(c, seconds, frame):
    settings = flight.settings(c)
    visit = flight._at(c, settings, seconds)
    if not visit:
        return None
    local = seconds - c['start'] + c.get('phase', 0)
    if settings['mode'] != 'whole' and settings['fade'] and local <= visit[1][0]:
        return None
    if not firelight.poster_ready():
        # Matches the stationary poster while the first build is in progress.
        return c.get('x', .5), c.get('y', .5), c.get('w', .15), c.get('rotation', 0)
    # Ask the same native renderer for its pose only. Zero opacity skips
    # rendering the sky object, its lights, particles and reflections.
    factor = 320 / max(frame.width(), frame.height())
    image = QImage(max(1, round(frame.width()*factor)), max(1, round(frame.height()*factor)),
                   QImage.Format_RGBA8888)
    try:
        pose = flight.paint(image, dict(c, opacity=0), seconds)
    except (OSError, RuntimeError):
        return None
    if pose:
        x, y, width, angle = pose
        return x, y, width, degrees(angle)


def _projection(project, base, seconds, frame):
    """Map the pre-camera canvas into the monitor's cropped and rolled view."""
    def point(u, v):
        x, y = automation.camera_point(project, base, seconds, u, v)
        return QPointF(x * frame.width(), y * frame.height())
    origin = point(0,0)
    right = (point(1,0)-origin) / frame.width()
    down = (point(0,1)-origin) / frame.height()
    return QTransform(right.x(),right.y(),down.x(),down.y(),origin.x(),origin.y()).inverted()[0]


def _candidates(project, seconds, frame, indices, x=None, y=None):
    if project.get('mix', {}).get('T1', {}).get('off'):
        return
    from window_pick import top_picture
    top = top_picture(project, seconds)
    base = project['clips'][top] if top >= 0 else None
    framed = ()
    camera = None
    if base and (base.get('framing') or base.get('keyframes') or base.get('zoom',1)!=1
                 or base.get('motion') in ('Push in','Pull out','Drift')):
        framed = automation.camera_members(project['clips']).get(top, ())
        camera = _projection(project, base, seconds, frame)
    for i in indices:
        c = project['clips'][i]
        if (c.get('track') != 'T1' or c.get('layer') not in ('image', 'text', 'prop')
                or c.get('hidden') or not c['start'] <= seconds < c['start'] + c['duration']
                or alpha(c, seconds) <= 0):
            continue
        if c.get('outside_scene') and not nature.belongs(c,base):
            continue
        projection = camera if i in framed or nature.outside(c) else None
        view = mantel.view_for(c, project['clips'], seconds, frame.width(), frame.height())
        if x is not None:
            u, v = automation.camera_point(project,base,seconds,x,y) if projection else (x,y)
            if nature.outside(c) and base and base.get('foreground_masks'):
                import occlusion
                if not occlusion.visible(base,c,seconds,u,v,frame.width()/frame.height()):continue
            if mantel.occluded(view, u, v):
                continue
        if c.get('fire_fit') and c.get('prop') in behavior.HEARTHS:
            point = (u, v) if x is not None else None
            yield from fire_candidates(i, c, seconds, frame, point, projection)
            continue
        pose = None
        if flight.enabled(c):
            pose = _flight_pose(c, seconds, frame)
            if not pose:
                continue
        if nature.placeable(c):
            art = nature.poster(c, seconds)
            tx, rect = geometry(c, seconds, frame, art.size())
            yield i, c, tx * projection if projection else tx, rect, (art,)
            continue
        yield from _file_candidate(i, c, seconds, frame, projection, pose)


def pick_layer(project, seconds, x, y):
    """Return the topmost visible T1 clip index, or -1 on empty space."""
    if not (0 <= x < 1 and 0 <= y < 1):
        return -1
    frame = QRectF(0, 0, *engine.dimensions(project))
    point = QPointF(x * frame.width(), y * frame.height())
    order = sorted(reversed(range(len(project['clips']))),
                   key=lambda i:nature.outside(project['clips'][i]))
    if any(nature.outside(c) for c in project['clips']):
        from window_pick import pick_window
        base=nature.picture(project,seconds)
        order=[i for i in order if nature.belongs(project['clips'][i],base)]
        if base and base.get('window_panes'):
            u,v=automation.camera_point(project,base,seconds,x,y)
            inside=nature.contains(base,u,v)
        else:
            inside=not nature.glass(base) or pick_window(project,seconds,x,y)>=0
        if not inside:
            order = [i for i in order if not nature.outside(project['clips'][i])]
    return pick_stack(point, _candidates(project, seconds, frame, order, x, y))


def layer_outline(project, seconds, idx):
    """The selected layer's four normalized corners, or () when not visible."""
    if not 0 <= idx < len(project['clips']):
        return ()
    frame = QRectF(0, 0, *engine.dimensions(project))
    for _, _, tx, rect, _ in _candidates(project, seconds, frame, [idx]):
        corners = (rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft())
        return tuple((p.x()/frame.width(), p.y()/frame.height()) for p in map(tx.map, corners))
    return ()
