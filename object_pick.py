"""Hit-testing shared by the viewer and the layer editor.

Coordinates are fractions of the visible picture, excluding the viewer bars.
The stack is drawn in clip order, so the last opaque hit wins.
"""
from functools import lru_cache
from math import degrees, pi, sin
from pathlib import Path
from stat import S_ISREG

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QImageIOHandler, QImageReader, QTransform

import behavior
import engine
import firelight
import flight
import nature


def alpha(c, seconds):
    phase = c.get('phase', 0)
    span = max(c['duration'] + phase, c.get('phase_length', 0))
    fade = min(c.get('fade', 0), span / 2)
    elapsed = seconds - c['start'] + phase
    return c.get('opacity', 1) * (min(1, max(0, min(elapsed, span - elapsed) / fade)) if fade else 1)


def geometry(c, seconds, frame, size, pose=None):
    """Keep the transform around the object's own pivot, like engine.overlay."""
    x, y, fraction, angle = pose or (c.get('x', .5), c.get('y', .5),
                                    c.get('w', .25), c.get('rotation', 0))
    width = frame.width() * fraction
    height = width * size.height() / max(1, size.width())
    center = QPointF(frame.left() + x * frame.width(), frame.top() + y * frame.height())
    if pose is None and c.get('program'):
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


def _candidates(project, seconds, frame, indices):
    if project.get('mix', {}).get('T1', {}).get('off'):
        return
    for i in indices:
        c = project['clips'][i]
        if (c.get('track') != 'T1' or c.get('layer') not in ('image', 'text', 'prop')
                or c.get('hidden') or not c['start'] <= seconds < c['start'] + c['duration']
                or alpha(c, seconds) <= 0):
            continue
        pose = None
        if flight.enabled(c):
            pose = _flight_pose(c, seconds, frame)
            if not pose:
                continue
        if nature.placeable(c):
            art = nature.poster(c, seconds)
            tx, rect = geometry(c, seconds, frame, art.size())
            yield i, c, tx, rect, (art,)
            continue
        files = tuple(_files(c, seconds))
        if not files:
            continue
        tx, rect = geometry(c, seconds, frame, _size(*files[0]), pose)
        yield i, c, tx, rect, (_mask(*file) for file in files)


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
        if nature.glass(nature.picture(project,seconds)) and pick_window(project,seconds,x,y)<0:
            order = [i for i in order if not nature.outside(project['clips'][i])]
    return pick_stack(point, _candidates(project, seconds, frame, order))


def layer_outline(project, seconds, idx):
    """The selected layer's four normalized corners, or () when not visible."""
    if not 0 <= idx < len(project['clips']):
        return ()
    frame = QRectF(0, 0, *engine.dimensions(project))
    for _, _, tx, rect, _ in _candidates(project, seconds, frame, [idx]):
        corners = (rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft())
        return tuple((p.x()/frame.width(), p.y()/frame.height()) for p in map(tx.map, corners))
    return ()
