"""Draw the visible T1 stack on a room draft in the preview worker."""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter

import atelier
import nature
import behavior
import fire_fit
import mantel
import rug
import firelight
import flight
import props
from object_pick import alpha, geometry


@lru_cache(maxsize=8)
def _image(path, version):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if max(size.width(), size.height()) > 1024:
        reader.setScaledSize(size.scaled(1024, 1024, Qt.KeepAspectRatio))
    return reader.read()


def _art(c, seconds, wind):
    return props.relight(_plain_art(c, seconds, wind), props.gain(c))


def _plain_art(c, seconds, wind):
    if c['layer'] == 'prop':
        from layers import draw_hearth, prop_art
        if nature.placeable(c):
            return nature.lit(c, seconds)
        if atelier.enabled(c) and firelight.poster_ready():
            return atelier.poster(c, seconds)
        action = behavior.action_at(c, seconds)
        if c.get('prop') in behavior.HEARTHS:
            return draw_hearth(c, action, behavior.time_in(c, seconds), wind)
        path = Path(next(behavior.files(c, action))[0])
        return prop_art(str(path.with_suffix('.png') if path.suffix.lower() == '.mov' else path))
    if c['layer'] == 'text' and not c.get('path'):
        from layers import text_raster
        return text_raster(c, 800)
    path = Path(c.get('path', ''))
    try:
        info = path.stat()
    except OSError:
        return QImage()
    return _image(path, (info.st_ino, info.st_mtime_ns, info.st_size))


def paint_fire(image, clip, seconds, wind=None, *, surround=False, art=None):
    """Composite an adjustable insert without clipping or moving the masonry."""
    if image.isNull():
        return
    frame = QRectF(image.rect())
    aspect = frame.width()/frame.height()
    opacity = alpha(clip, seconds)

    def draw(target, pose, plate):
        if plate.isNull():
            return
        tx, rect = geometry(pose, seconds, frame, plate.size())
        with QPainter(target) as brush:
            brush.setRenderHint(QPainter.SmoothPixmapTransform)
            brush.setTransform(tx)
            brush.setOpacity(opacity)
            brush.drawImage(rect, plate)

    if surround and clip['prop'] != 'inset':
        from layers import prop_art
        draw(image, clip, props.relight(prop_art(str(behavior.surround(clip['prop']))), props.gain(clip)))
    insert = mantel.insert(clip)
    if art is None:
        art = _art(insert, seconds, wind)
    pose = fire_fit.placed(insert, aspect)
    region = fire_fit.region(clip, aspect)
    if not region:
        draw(image, pose, art)
        return
    # Apply the same antialiased, feathered matte as the video graph, in
    # picture coordinates. The cut stays in place while the fire moves.
    import occlusion
    layer = QImage(image.size(), QImage.Format_ARGB32_Premultiplied)
    layer.fill(Qt.transparent)
    draw(layer, pose, art)
    with QPainter(layer) as brush:
        brush.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        brush.drawImage(0, 0, occlusion.mask(region, image.width(), image.height()))
    with QPainter(image) as brush:
        brush.drawImage(0, 0, layer)


def paint_layers(image, clips, seconds=0, wind=None, base=None, *, prepared=False):
    """Composite once in stack order, leaving the source frame and clips untouched."""
    if image.isNull() or not clips:
        return image
    from layers import active
    result = QImage(image)
    frame = QRectF(result.rect())
    from window_pick import top_picture
    i = top_picture(dict(clips=clips), seconds)
    base = clips[i] if i >= 0 else base
    if not prepared:
        room = base
        if room and rug.available(room) and (room.get('scene') or 'rug' in room):
            rug.paint(result,room)
    fitted = mantel.paint_rooms(result, clips, clips, seconds)
    for c in sorted(clips,key=lambda obj:not nature.outside(obj)):
        if (c.get('track') != 'T1' or c.get('layer') not in ('prop', 'image', 'text')
                or not active(c, seconds) or not nature.belongs(c,base)):
            continue
        opacity = alpha(c, seconds)
        if opacity <= 0:
            continue
        if flight.enabled(c) and firelight.poster_ready():
            result = result.convertToFormat(QImage.Format_RGBA8888)
            nature.sky(result,c,base,seconds)
            continue
        if c.get('fire_fit') and c.get('prop') in behavior.HEARTHS:
            paint_fire(result, c, seconds, wind, surround=id(c) not in fitted)
            continue
        if id(c) in fitted:
            c = mantel.insert(c)
        art = _art(c, seconds, wind)
        if art.isNull():
            continue
        tx, rect = geometry(c, seconds, frame, art.size())
        if nature.outside(c):
            nature.draw(result,c,base,tx,rect,art,opacity,seconds)
            continue
        with QPainter(result) as brush:
            brush.setRenderHint(QPainter.SmoothPixmapTransform)
            brush.setTransform(tx)
            brush.setOpacity(opacity)
            brush.drawImage(rect, art)
    return result
