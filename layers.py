"""Edit the timeline's T1 stack. Only Apply writes new title assets."""
from copy import deepcopy
from functools import lru_cache
from math import atan2, ceil, degrees, hypot
from pathlib import Path
import tempfile
import time

from PySide6.QtCore import QPointF, QRectF, QSize, QTemporaryDir, QTimer, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QImageReader,
                           QKeySequence, QIcon, QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QFileDialog,
                               QFontComboBox, QGridLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QScrollArea,
                               QSizePolicy, QSlider, QSplitter, QVBoxLayout, QWidget)

import atelier
import nature
from catalog_ui import Catalog, PROP_MIME
import prop_cues
import engine
import firelight
import flight
import props
import rug_ui
import scenery
import mantel
import style
import util
import behavior
import weather
from object_pick import alpha, fire_candidates, geometry, pick_layer, pick_stack
from prop_preview import Thumbnails
from prop_preview import MenuPreview, show_pairing, steam_duration, wood_picker

PRESETS = {
    'Cinema': dict(font='DejaVu Serif', bold=False, italic=False, color='#fff0ce',
                   shadow=True, outline=False, background=False, align='Center', back_color='#12151b'),
    'Subtitles': dict(font='Noto Sans', bold=True, italic=False, color='#ffffff',
                      shadow=False, outline=False, background=True, align='Center', back_color='#0f1117'),
    'Storybook': dict(font='C059', bold=False, italic=True, color='#ffe2ac',
                      shadow=True, outline=True, background=False, align='Center', back_color='#281c1b'),
    'Modern': dict(font='Fira Sans', bold=True, italic=False, color='#ffffff',
                   shadow=True, outline=False, background=False, align='Left', back_color='#122736'),
}
TEXT_KEYS = ('text', *PRESETS['Cinema'])
IMAGE_TYPES = ('.jpg', '.jpeg', '.png', '.webp', '.bmp')


@lru_cache(maxsize=10)
def prop_art(path):
    """Reuse decoded plates while smoke, wood or the playhead changes."""
    return QImage(path).convertToFormat(QImage.Format_ARGB32_Premultiplied)


def draw_hearth(c, action, stage, wind):
    """Render into a private raster. No widgets or GUI resources in this worker."""
    project = {'wind': wind}
    wood = behavior.fire_state(c, action['state'])
    if not c.get('burn'):
        still = firelight.poster(dict(c, wood=wood), stage, project)
        if still is not None:
            return still
    art = QImage(960, 960, QImage.Format_ARGB32_Premultiplied)
    art.fill(Qt.transparent)
    with QPainter(art) as brush:
        brush.setRenderHint(QPainter.SmoothPixmapTransform)
        if c.get('burn'):
            from burn_ui import draw_fire
            draw_fire(brush, QRectF(art.rect()), c['prop'], c['burn'], stage, c, project)
        else:
            for file, fx in behavior.files(c, action):
                brush.setOpacity(fx.get('gain', 1))
                brush.drawImage(art.rect(), prop_art(str(Path(file).with_suffix('.png'))))
    return art


def clamp(n, lo, hi):
    return min(hi, max(lo, n))


def text_art(c):
    """Return a vector outline and padded bounds in typographic units."""
    font = QFont(c.get('font', 'Noto Sans'))
    font.setPixelSize(120)
    font.setBold(c.get('bold', False))
    font.setItalic(c.get('italic', False))
    font.setHintingPreference(QFont.PreferNoHinting)
    fm = QFontMetricsF(font)
    lines = (c.get('text') or ' ').replace('\t', '    ').split('\n')
    advances = [fm.horizontalAdvance(row) for row in lines]
    width = max(advances)
    spacing = max(fm.height(), fm.lineSpacing())
    factor = {'Left': 0, 'Right': 1}.get(c.get('align'), .5)
    path = QPainterPath()
    for i, (row, advance) in enumerate(zip(lines, advances)):
        path.addText(QPointF((width - advance) * factor, fm.ascent() + spacing * i), font, row)
    box = QRectF(0, 0, max(1, width), spacing * len(lines)).united(path.boundingRect())
    pad = 36 if c.get('background') else 18
    return path, box.adjusted(-pad, -18, pad, 18)


def text_raster(c, width=1100):
    """Draw the same paths in the preview and in the exported transparent PNG."""
    path, box = text_art(c)
    scale = min(width / box.width(), 4096 / box.height(), 6144 / box.width())
    image = QImage(max(1, round(box.width() * scale)), max(1, round(box.height() * scale)),
                   QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(scale, scale)
    p.translate(-box.topLeft())
    p.setPen(Qt.NoPen)
    if c.get('background'):
        color = QColor(c.get('back_color', '#101219'))
        color.setAlpha(199)
        p.setBrush(color)
        p.drawRoundedRect(box, 18, 18)
    if c.get('shadow'):
        p.save()
        p.translate(2, 7)
        for radius, alpha in [(15, 28), (9, 48), (4, 103)]:
            color = QColor(0, 0, 0, alpha)
            p.setPen(QPen(color, radius, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(color)
            p.drawPath(path)
        p.restore()
    if c.get('outline'):
        p.setPen(QPen(QColor(0, 0, 0, 213), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    p.fillPath(path, QColor(c.get('color', '#ffffff')))
    p.end()
    return image


def legacy_title(c, aspect):
    c = dict(PRESETS['Modern'], **{**c, 'layer': 'text', 'font': 'Noto Sans',
                                  'outline': True, 'align': 'Center', 'x': .5})
    _, box = text_art(c)
    width = min(.98, box.width() / 120 * c.get('size', 6) / 100 / aspect)
    y = .09 + width * aspect * box.height() / box.width() / 2
    c['w'] = max(.01, width)
    c['y'] = clamp({'Top': y, 'Center': .5}.get(c.get('position'), 1-y), 0, 1)
    return c


def active(c, t):
    return (not c.get('hidden') and c['start'] <= t < c['start'] + c['duration']
            and (not flight.enabled(c) or flight.visible(c, t)))


def title(c):
    if c['layer'] == 'text':
        return ' '.join(c.get('text', '').split())[:60] or 'Empty text'
    return c.get('name') or Path(c['path']).stem


def row(*widgets):
    widget, layout = style.box(True, gap=5)
    for w in widgets:
        if w is None:
            layout.addStretch()
        else:
            layout.addWidget(w, int(w.sizePolicy().horizontalPolicy() == QSizePolicy.Ignored))
    return widget


class Canvas(QWidget):
    """Direct manipulation in project coordinates, with a fixed-pixel hit radius."""
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.frame = QImage()
        self.playback = QImage()
        self.poses = {}
        self.drop_point = self.drop_prop = None
        self.setAcceptDrops(True)
        self.sky_ready = self.sky_loading = False
        self.drag = self.hearth_click = None
        self.rug_drag = None
        self.rug_hover = -1
        self.setMinimumSize(270, 185)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName('Overlay canvas')

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(PROP_MIME):
            key = bytes(event.mimeData().data(PROP_MIME)).decode('utf-8', errors='replace')
            self.drop_prop = self.editor.by_id.get(key)
            if self.drop_prop is None:
                return
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(PROP_MIME) and self.stage().contains(event.position()):
            self.drop_point = event.position()
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            self.drop_point = None
            event.ignore()
        self.update()

    def dragLeaveEvent(self, event):
        self.drop_point = self.drop_prop = None
        self.update()

    def dropEvent(self, event):
        self.drop_point = self.drop_prop = None
        self.update()
        if not self.stage().contains(event.position()):
            return
        key = bytes(event.mimeData().data(PROP_MIME)).decode('utf-8', errors='replace')
        for i, p in enumerate(self.editor.catalog):
            if p['id'] == key:
                self.editor.quick_add(i, self.normalized(event.position()))
                event.setDropAction(Qt.CopyAction)
                event.accept()
                break

    def draw(self, image):
        self.playback = image
        self.update()

    def stage(self):
        width = min(self.width() - 32, (self.height() - 32) * self.editor.aspect)
        height = width / self.editor.aspect
        return QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def geometry_for(self, c):
        ed = self.editor
        return geometry(c, ed.seconds, self.stage(), ed.art(c).size(), self.poses.get(id(c)))

    @staticmethod
    def handles(rect):
        return [rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft(),
                QPointF(0, rect.top() - 21)]

    def prepare_sky(self):
        # Do not block the UI while the native filter builds on first use.
        if self.sky_loading or self.sky_ready:
            return
        self.sky_loading = True
        def ready(_):
            if not self.editor.closed:
                self.sky_ready = True
                self.update()
        def failed(message):
            if not self.editor.closed:
                self.editor.hint.setText(message)
        self.build_job = style.Job(lambda _: flight.renderer()).start(ready, failed)

    def composite(self, stage):
        """Draw up to each sky object before sampling the scene for its light."""
        ed = self.editor
        self.poses.clear()
        image = QImage(stage.size().toSize(), QImage.Format_RGBA8888)
        image.fill(Qt.black)
        if not self.frame.isNull():
            with QPainter(image) as brush:
                brush.setRenderHint(QPainter.SmoothPixmapTransform)
                brush.drawImage(image.rect(), self.frame)
        fitted = mantel.paint_rooms(image, ed.base, ed.layers, ed.seconds)
        for c in sorted(ed.layers, key=lambda c: not nature.outside(c)):
            if not active(c, ed.seconds) or not nature.belongs(c,ed.current_picture()):
                continue
            if flight.enabled(c):
                self.prepare_sky()
                if self.sky_ready:
                    pose = nature.sky(image,c,ed.current_picture(),ed.seconds)
                    if pose:
                        x, y, w, angle = pose
                        self.poses[id(c)] = (x, y, w, degrees(angle))
                    continue
            if atelier.enabled(c) and not firelight.poster_ready():
                self.prepare_sky()
            if c.get('fire_fit') and c.get('prop') in behavior.HEARTHS:
                from scene_overlay import paint_fire
                paint_fire(image, c, ed.seconds, surround=id(c) not in fitted, art=ed.art(mantel.insert(c)))
                continue
            if id(c) in fitted:
                c = mantel.insert(c)
            tx, rect = self.geometry_for(c)
            if nature.outside(c):
                from PySide6.QtGui import QTransform
                base = ed.current_picture()
                transform = tx * QTransform.fromTranslate(-stage.left(),-stage.top())
                nature.draw(image, c, base, transform, rect, ed.art(c), alpha(c, ed.seconds),ed.seconds)
                continue
            with QPainter(image) as brush:
                brush.setRenderHint(QPainter.SmoothPixmapTransform)
                brush.translate(-stage.topLeft())
                brush.setTransform(tx, True)
                brush.setOpacity(alpha(c, ed.seconds))
                brush.drawImage(rect, ed.art(c))
        return image

    def paintEvent(self, event):
        ed, stage = self.editor, self.stage()
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(style.CANVAS))
        p.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        if not self.playback.isNull():
            p.drawImage(stage, self.playback)
            p.end()
            return
        p.save()
        p.setClipRect(stage)
        p.drawImage(stage, self.composite(stage))
        if not ed.layers and not ed.play.isEnabled():
            p.setPen(QColor('#acb3c2'))
            p.drawText(stage, Qt.AlignCenter | Qt.TextWordWrap,
                       'Choose an object from the catalog or drop an image here')
        if self.drop_point is not None:
            # Preview the object's actual footprint in picture coordinates,
            # keeping the provisional placement out of undo and the project.
            prop = self.drop_prop
            if prop is not None:
                artwork = prop_art(prop.get('thumbnail', prop['preview']))
                width = stage.width()*prop['w']
                bounds = QRectF(0, 0, width, width*artwork.height()/max(1, artwork.width()))
                bounds.moveCenter(self.drop_point)
                p.setOpacity(.85)
                p.drawImage(bounds, artwork)
                p.setOpacity(1)
                p.setPen(QPen(QColor(style.ACCENT), 1., Qt.DashLine))
                p.drawRect(bounds)
            p.setPen(QPen(QColor(style.ACCENT), 1.5))
            p.drawEllipse(self.drop_point, 8, 8)
            for offset in (QPointF(14, 0), QPointF(0, 14)):
                p.drawLine(self.drop_point - offset, self.drop_point + offset)
        if ed.guides.isChecked():
            p.setPen(QPen(QColor(255, 255, 255, 90), 1, Qt.DashLine))
            dx, dy = stage.width() * .05, stage.height() * .05
            p.drawRect(stage.adjusted(dx, dy, -dx, -dy))
            p.drawLine(QPointF(stage.center().x(), stage.top()), QPointF(stage.center().x(), stage.bottom()))
            p.drawLine(QPointF(stage.left(), stage.center().y()), QPointF(stage.right(), stage.center().y()))
        p.restore()
        c = ed.current() if not self.rug_drag else None
        if c and active(c, ed.seconds):
            tx, rect = self.geometry_for(c)
            p.setTransform(tx)
            p.setPen(QPen(QColor(style.ACCENT), 1.4))
            p.drawRect(rect)
            handles = self.handles(rect)
            p.drawLine(QPointF(0, rect.top()), handles[-1])
            p.setBrush(QColor('#fff8f4'))
            for point in handles:
                p.drawEllipse(point, 4.1, 4.1)
        p.end()
        index = self.rug_drag[0] if self.rug_drag else self.rug_hover
        if index >= 0:
            view = dict(ed.project, clips=ed.base)
            if rug_ui.room_at(view, ed.seconds) == index:
                rug_ui.Placement(ed.base[index], stage, view, ed.seconds).draw(self)

    def hit(self, pos):
        ed = self.editor
        c = ed.current()
        if c and active(c, ed.seconds):
            tx, rect = self.geometry_for(c)
            local = tx.inverted()[0].map(pos)
            for i, handle in enumerate(self.handles(rect)):
                if (local - handle).manhattanLength() <= 11:
                    return ed.selected, 'rotate' if i == 4 else 'size'
        if self.stage().contains(pos):
            def candidates():
                for i in sorted(reversed(range(len(ed.layers))),key=lambda i:nature.outside(ed.layers[i])):
                    clip = ed.layers[i]
                    if nature.outside(clip) and (not nature.belongs(clip,ed.current_picture()) or
                            not nature.contains(ed.current_picture(),*self.normalized(pos))):
                        continue
                    if nature.outside(clip) and (ed.current_picture() or {}).get('foreground_masks'):
                        import occlusion
                        if not occlusion.visible(ed.current_picture(),clip,ed.seconds,*self.normalized(pos),ed.aspect):continue
                    if active(clip, ed.seconds) and alpha(clip, ed.seconds) > 0:
                        stage = self.stage()
                        view = mantel.view_for(clip, ed.base, ed.seconds, stage.width(), stage.height())
                        if not mantel.occluded(view, *self.normalized(pos)):
                            if clip.get('fire_fit') and clip.get('prop') in behavior.HEARTHS:
                                yield from fire_candidates(i, clip, ed.seconds, stage, self.normalized(pos))
                            else:
                                yield i, clip, *self.geometry_for(clip), (ed.art(clip),)
            idx = pick_stack(pos, candidates())
            if idx >= 0:
                return idx, 'move'
        return -1, ''

    def normalized(self, pos):
        frame = self.stage()
        return (pos.x() - frame.left()) / frame.width(), (pos.y() - frame.top()) / frame.height()

    def window_at(self, pos, seconds):
        ed = self.editor
        if not self.stage().contains(pos) or not ed.base:
            return -1
        from window_pick import pick_window
        return pick_window(dict(ed.project, clips=ed.base), seconds, *self.normalized(pos))

    def hearth_at(self, pos, seconds, idx):
        if not self.stage().contains(pos):
            return -1, ''
        from hearth_pick import hearth_target
        ed = self.editor
        view = dict(ed.project, clips=ed.base + ed.layers)
        index = len(ed.base) + idx if idx >= 0 else -1
        return hearth_target(view, seconds, *self.normalized(pos), index)

    def rug_at(self, pos, seconds):
        ed = self.editor
        view = dict(ed.project, clips=ed.base)
        index = rug_ui.room_at(view, seconds)
        if index >= 0:
            place = rug_ui.Placement(ed.base[index], self.stage(), view, seconds)
            if place.hit(pos, handles=self.rug_hover == index) is not None:
                return index, place
        return -1, None

    def leaveEvent(self, event):
        self.rug_hover = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        ed, pos = self.editor, event.position()
        self.drag = self.hearth_click = self.rug_drag = None
        if not self.playback.isNull():
            # Hit the frame the user saw, including moving props and draft
            # titles, before releasing the temporary preview artwork.
            when = ed.preview_seconds
            idx = pick_layer(ed.preview_view, when, *self.normalized(pos))
            target, mode = self.hearth_at(pos, when, idx)
            ed.stop_preview()
            if idx < 0 and (room := self.rug_at(pos, when)[0]) >= 0:
                ed.seek(when, now=True)
                ed.change_rug(room)
            elif target >= 0:
                self.hearth_click = pos, idx, target, mode, when
            elif idx >= 0:
                ed.seek(when, now=True)
                ed.select(idx, reveal=False)
            else:
                room = self.window_at(pos, when)
                if room >= 0:
                    ed.seek(when, now=True)
                    ed.change_weather(ed.base[room])
            return
        idx, op = self.hit(pos)
        if idx < 0:
            room, place = self.rug_at(pos, ed.seconds)
            if room >= 0:
                mode = place.hit(pos, self.rug_hover == room)
                self.rug_drag = room, rug_ui.Drag(place, mode, pos), ed.seconds
                ed.group = None
                return
        if op in ('', 'move'):
            target, mode = self.hearth_at(pos, ed.seconds, idx)
            if target >= 0:
                # Wait for release to distinguish comparing a hearth from
                # dragging it. Cancelling also preserves the prior selection.
                self.hearth_click = pos, idx, target, mode, ed.seconds
                if idx >= 0:
                    c = ed.layers[idx]
                    center = self.geometry_for(c)[0].map(QPointF())
                    self.drag = op, pos, center, c.copy()
                return
        if idx < 0:
            room = self.window_at(pos, ed.seconds)
            if room >= 0:
                ed.change_weather(ed.base[room])
                return
        ed.select(idx, reveal=False)
        if idx >= 0:
            c = ed.current()
            center = self.geometry_for(c)[0].map(QPointF())
            self.drag = op, pos, center, c.copy()
            ed.group = None

    def mouseMoveEvent(self, event):
        ed, pos, stage = self.editor, event.position(), self.stage()
        if self.rug_drag:
            room, drag, seconds = self.rug_drag
            if seconds == ed.seconds:
                value = drag.update(event, QApplication.startDragDistance() if drag.mode == 'move' else 1)
                if value is not None:
                    ed.set_rug(room, value, 'drag')
            return
        if self.hearth_click:
            start, idx, *_ = self.hearth_click
            if (pos - start).manhattanLength() < QApplication.startDragDistance():
                return
            self.hearth_click = None
            if self.drag:
                ed.select(idx, reveal=False)
        if not self.drag:
            if not self.playback.isNull():
                self.setCursor(Qt.PointingHandCursor)
                return
            idx, op = self.hit(pos)
            room, place = self.rug_at(pos, ed.seconds) if idx < 0 else (-1, None)
            if self.rug_hover != room:
                self.rug_hover = room
                self.update()
            if room >= 0:
                self.setToolTip('Drag to move · Click to change design, size or rotation')
                self.setCursor(place.cursor(place.hit(pos)))
                return
            if op in ('', 'move'):
                target, mode = self.hearth_at(pos, ed.seconds, idx)
                if target >= 0:
                    tip = {'mantel':'Compare mantels', 'fire':'Adjust fire and sound', 'logs':'Change logs'}[mode]
                    self.setToolTip(tip + (' · Drag to move' if idx >= 0 else ''))
                    self.setCursor(Qt.PointingHandCursor)
                    return
            self.setToolTip('')
            if not op and ed.outside.isEnabled() and self.window_at(pos, ed.seconds) >= 0:
                self.setCursor(Qt.PointingHandCursor)
                return
            self.setCursor({'rotate': Qt.CrossCursor, 'size': Qt.SizeFDiagCursor,
                            'move': Qt.SizeAllCursor}.get(op, Qt.ArrowCursor))
            return
        op, start, center, original = self.drag
        v, v0 = pos - center, start - center
        if op == 'move':
            x = original['x'] + (pos.x() - start.x()) / stage.width()
            y = original['y'] + (pos.y() - start.y()) / stage.height()
            if not event.modifiers() & Qt.AltModifier:
                if abs(x - .5) * stage.width() < 4:
                    x = .5
                if abs(y - .5) * stage.height() < 4:
                    y = .5
            ed.change('drag', x=clamp(x, 0, 1), y=clamp(y, 0, 1))
        elif op == 'size':
            width = original['w'] * hypot(v.x(), v.y()) / max(1, hypot(v0.x(), v0.y()))
            ed.change('drag', w=clamp(width, .01, 2))
        else:
            turn = original['rotation'] + degrees(atan2(v.y(), v.x()) - atan2(v0.y(), v0.x()))
            if event.modifiers() & Qt.ShiftModifier:
                turn = round(turn / 15) * 15
            ed.change('drag', rotation=(turn + 180) % 360 - 180)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        if self.rug_drag:
            room, drag, seconds = self.rug_drag
            self.mouseMoveEvent(event)
            self.rug_drag = self.editor.group = None
            self.update()
            if seconds == self.editor.seconds and drag.value is None and drag.mode == 'move':
                self.editor.change_rug(room)
            return
        click = self.hearth_click
        self.drag = self.hearth_click = None
        self.editor.group = None
        if click:
            start, _, target, mode, when = click
            if (event.position() - start).manhattanLength() < QApplication.startDragDistance():
                self.editor.change_hearth(target, mode, when)

    def keyPressEvent(self, event):
        ed, c = self.editor, self.editor.current()
        directions = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
        if c and event.key() in directions:
            x, y = directions[event.key()]
            step = 10 if event.modifiers() & Qt.ShiftModifier else 1
            ed.change('nudge', x=clamp(c['x'] + x * step / ed.project['width'], 0, 1),
                      y=clamp(c['y'] + y * step / ed.project['height'], 0, 1))
        elif c and event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            ed.delete()
        else:
            super().keyPressEvent(event)


class LayerEditor(QDialog):
    def __init__(self, parent, project, seconds, mode='text', idx=-1):
        super().__init__(parent)
        self.setWindowTitle('Scene layers  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.setAcceptDrops(True)
        self.project = deepcopy(project)
        self.idx = self.selected = -1
        self.fps = int(project['fps'])
        self.aspect = project['width'] / project['height']
        self.base, self.layers, self.catalog = [], [], props.catalog()
        self.by_id = {p['id']: p for p in self.catalog}
        self.cache, self.history, self.future = {}, [], []
        self.lit = {}
        self.group, self.loading, self.closed, self.job = None, False, False, None
        self.generation = 0
        self.background = None
        self.player = self.preview_dir = None
        self.hearth_job = None
        self.last_plate = {}
        self.type_timer = QTimer(self, interval=180, singleShot=True)
        self.frame_timer = QTimer(self, interval=135, singleShot=True)
        self.frame_timer.timeout.connect(self.load_frame)
        self.length = engine.length(project) or 10
        self.seconds = clamp(round(seconds * self.fps), 0, ceil(self.length * self.fps) - 1) / self.fps
        selected = -1
        for i, c in enumerate(self.project['clips']):
            if c.get('track') != 'T1' or c.get('subtitle'):
                self.base.append(c)
                continue
            if i == idx:
                selected = len(self.layers)
            if not c.get('layer'):
                c = legacy_title(c, self.aspect)
            layer = dict(x=.5, y=.5, w=.35, opacity=1., rotation=0., fade=0.)
            layer.update(c)
            self.layers.append(layer)
        self.build()
        self.type_timer.timeout.connect(self.canvas.update)
        self.relist()
        if mode == 'text':
            self.add_text()
        elif mode == 'prop' and self.catalog:
            self.add_prop()
        elif mode == 'image':
            QTimer.singleShot(0, self, self.add_image)
        else:
            if selected < 0:
                selected = next((i for i in reversed(range(len(self.layers)))
                                 if active(self.layers[i], self.seconds)), len(self.layers) - 1)
            self.select(selected, reveal=mode != 'browse')
        self.seek(self.seconds, now=True)
        if mode == 'browse' and self.catalog:
            self.search.setFocus()
            self.hint.setText('Drag an object onto the scene or click to add it at the playhead.')
        area = self.screen().availableGeometry()
        self.resize(min(area.width()-24, 1480), min(area.height()-62, 930))

    def showEvent(self, event):
        super().showEvent(event)
        self.thumbnails.start()
        if not self.job and self.canvas.frame.isNull():
            self.load_frame()

    def build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 12)
        root.setSpacing(10)
        self.undo_button = style.tool('undo', 'Undo edit', self.undo)
        self.redo_button = style.tool('redo', 'Redo edit', self.redo)
        self.guides = QCheckBox('Guides')
        self.guides.setToolTip('Show the center and 5% safe margins')
        self.outside=style.button('Window && weather',self.change_weather,'ai','Wind')
        self.outside.setToolTip('Choose the view through the window, weather and intensity in a built-in room.')
        self.rugs = style.button('Rugs…', self.change_rug, 'ai', 'rug',
                                 tip='Change the rug design, size and placement on this floor')
        self.show_catalog = style.button('Objects', style='flat', symbol='layers',
                                         tip='Show or hide the object catalog')
        self.show_catalog.setCheckable(True)
        self.show_catalog.setChecked(True)
        root.addWidget(row(style.label('Scene layers', 'head'), None,
                           self.show_catalog,
                           self.outside,
                           self.rugs,
                           style.button('Text', self.add_text, symbol='type'),
                           style.button('Image…', self.add_image, symbol='image'),
                           style.button('Preview props', lambda: self.browse_prop(max(0, self.shelf.selected_index())), symbol='Fire'),
                           None, self.undo_button, self.redo_button))
        columns = QHBoxLayout()
        columns.setSpacing(9)
        root.addLayout(columns, 1)
        split = QSplitter(Qt.Vertical)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(7)
        columns.addWidget(split, 1)
        upper, body = style.box(True, gap=9)
        split.addWidget(upper)
        sidebar, left = style.box(margin=10, gap=7, style='panel')
        sidebar.setFixedWidth(202)
        body.addWidget(sidebar)
        self.count = style.label('', 'badge')
        left.addWidget(row(style.label('LAYER STACK', 'section'), None, self.count))
        self.layer_list = QListWidget()
        self.layer_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.layer_list.setIconSize(QSize(24, 24))
        self.layer_list.setTextElideMode(Qt.ElideRight)
        self.layer_list.currentRowChanged.connect(self.row_changed)
        self.layer_list.itemClicked.connect(lambda _: self.reveal())
        self.layer_list.setAccessibleName('Scene layers, front to back')
        left.addWidget(self.layer_list, 2)
        self.visible_button = style.tool('eye', 'Hide or show selected layer', self.visibility)
        self.up_button = style.button('↑', lambda: self.move_layer(1), 'flat', tip='Bring forward')
        self.down_button = style.button('↓', lambda: self.move_layer(-1), 'flat', tip='Send backward')
        for button in [self.up_button, self.down_button]:
            button.setStyleSheet('font-size:17px')
            button.setFixedSize(30, 30)
        self.copy_button = style.tool('copy', 'Duplicate layer', self.duplicate)
        self.delete_button = style.tool('bin', 'Remove layer', self.delete)
        left.addWidget(row(self.visible_button, self.up_button, self.down_button, None,
                           self.copy_button, self.delete_button))
        self.shelf = Catalog(self, self.catalog)
        split.addWidget(self.shelf)
        split.setSizes([410, 290])
        self.show_catalog.toggled.connect(self.shelf.setVisible)
        self.search, self.prop_list, self.no_matches = self.shelf.search, self.shelf.grid, self.shelf.no_matches
        self.shelf.added.connect(self.quick_add)
        self.shelf.preview.connect(self.browse_prop)
        center, mid = style.box(gap=6)
        body.addWidget(center, 1)
        self.status = style.label('Loading background…', 'hint')
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.canvas = Canvas(self)
        self.guides.toggled.connect(self.canvas.update)
        self.clock = style.label('', 'time')
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName('Preview time')
        self.slider.valueChanged.connect(lambda f: self.seek(f / self.fps))
        self.slider.sliderPressed.connect(self.stop_preview)
        self.slider.sliderReleased.connect(lambda: self.seek(self.seconds, now=True))
        self.play = style.button('Play scene', self.toggle_preview, 'ai', 'play',
                                 tip='Preview your edits without sound. Stop to return to this frame.')
        self.play.setEnabled(False)
        mid.addWidget(row(self.play, self.status, self.guides))
        mid.addWidget(self.canvas, 1)
        mid.addWidget(row(self.clock, self.slider))
        self.build_inspector(columns)
        self.thumbnails = Thumbnails(self, self.catalog, None, self.prop_choice)
        self.thumbnails.ready.connect(self.update_rows)
        self.hint = style.label('Drag to move  ·  Corners resize  ·  Top handle rotates', 'hint')
        if self.project.get('mix', {}).get('T1', {}).get('off'):
            self.hint.setText('T1 is hidden on the timeline. Show T1 before rendering.')
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        root.addWidget(row(self.hint, style.button('Cancel', self.reject, 'flat'),
                           style.button('Apply layers', self.accept, 'accent')))

    def build_inspector(self, body):
        panel, panel_layout = style.box(margin=(10, 11, 3, 8), gap=8, style='panel')
        panel.setFixedWidth(276)
        body.addWidget(panel)
        self.heading = style.label('Inspector', 'title')
        self.heading.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        panel_layout.addWidget(self.heading)
        self.empty = style.label('Choose an object, add text or drop an image. Select a layer to adjust its look and timing.', 'muted')
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignTop)
        panel_layout.addWidget(self.empty)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel_layout.addWidget(self.scroll, 1)
        panel_layout.setAlignment(Qt.AlignTop)
        content, form = style.box(margin=(0, 0, 6, 0), gap=8)
        self.scroll.setWidget(content)
        self.typography, typ = style.box(gap=6)
        form.addWidget(self.typography)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText('Type your title')
        self.text.setFixedHeight(64)
        self.text.setTabChangesFocus(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.textChanged.connect(lambda: self.change('typing', text=self.text.toPlainText()))
        typ.addWidget(self.text)
        self.preset = style.combo(['Custom style', *PRESETS.keys()])
        self.preset.activated.connect(self.preset_changed)
        self.align = style.combo(['Left', 'Center', 'Right'])
        self.align.activated.connect(lambda _: self.change(align=self.align.currentText()))
        self.align.setFixedWidth(96)
        typ.addWidget(row(self.preset, self.align))
        self.font_box = QFontComboBox()
        self.font_box.setMinimumContentsLength(1)
        self.font_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.font_box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.font_box.currentFontChanged.connect(lambda f: self.change(font=f.family()))
        self.toggles = {}
        for key, label in [('bold', 'B'), ('italic', 'I')]:
            b = style.button(label, style='flat', tip=key.capitalize())
            b.setCheckable(True)
            b.setFixedSize(30, 29)
            b.setStyleSheet('font-weight:800;' if key == 'bold' else 'font-style:italic;')
            b.clicked.connect(lambda checked, k=key: self.change(**{k: checked}))
            self.toggles[key] = b
        typ.addWidget(row(self.font_box, self.toggles['bold'], self.toggles['italic']))
        for key in ('shadow', 'outline', 'background'):
            b = QCheckBox(key.capitalize())
            b.clicked.connect(lambda checked, k=key: self.change(**{k: checked}))
            self.toggles[key] = b
        self.color = style.button('', lambda: self.pick('color'), tip='Text color')
        self.back_color = style.button('', lambda: self.pick('back_color'), tip='Background color')
        for b in [self.color, self.back_color]:
            b.setFixedSize(38, 23)
        typ.addWidget(row(self.color, None, self.toggles['shadow'], self.toggles['outline']))
        typ.addWidget(row(self.back_color, self.toggles['background'], None))
        self.prop_box, choices = style.box()
        self.prop_choice = style.combo([])
        self.prop_choice.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.prop_choice.setMaxVisibleItems(12)
        self.prop_choice.setIconSize(QSize(36, 30))
        for prop in self.catalog:
            self.prop_choice.addItem(prop['name'], prop['id'])
        self.prop_choice.activated.connect(self.swap_prop)
        choices.addWidget(self.prop_choice)
        self.nature_row, nature_controls = style.box(True, gap=6)
        self.placement = style.combo(['Scene object','Outside'])
        self.placement.setAccessibleName('Nature placement')
        self.placement.setToolTip('Outside places the layer behind objects and shows it through the glass in windowed scenes.')
        self.placement.activated.connect(self.place_nature)
        nature_controls.addWidget(self.placement,1)
        self.season = style.combo(list(nature.SEASONS.values()))
        self.season.setAccessibleName('Season')
        self.season.activated.connect(lambda i:self.change(season=list(nature.SEASONS)[i]))
        nature_controls.addWidget(self.season,1)
        choices.addWidget(self.nature_row)
        self.nature_light = style.spin(0,150,90,5,0,'%')
        self.nature_light.setAccessibleName('Nature brightness')
        self.nature_light.valueChanged.connect(lambda v:self.change('exposure',exposure=v/100))
        self.auto_light = style.button('Match light', self.match_light, 'flat',
                                       tip='Set brightness from the picture behind this object')
        self.flip_subject = style.button('Flip', self.flip_nature, 'flat', tip='Flip horizontally')
        self.nature_brightness = row(style.label('Light','hint'),self.nature_light,
                                     self.auto_light, self.flip_subject)
        choices.addWidget(self.nature_brightness)
        self.route_button=style.button('Animal path…',self.animal_path,'ai','controls',
            tip='Draw a walking route or choose an entrance, exit or horizon path')
        choices.addWidget(self.route_button)
        self.flight = style.button('Flight && timing…', self.set_flight, 'ai', 'spark',
                                   tip='Choose a flight path, a single appearance or random visits')
        choices.addWidget(self.flight)
        self.visit_info = style.label('', 'hint')
        self.visit_info.setWordWrap(True)
        choices.addWidget(self.visit_info)
        self.firelight = style.button('Firelight && wind…', self.set_firelight, 'ai', 'Wind')
        choices.addWidget(self.firelight)
        self.hearth,fire=style.box()
        fire.addWidget(style.button('Mantel, fire && sound…', self.compare_hearth, 'ai', 'Fire',
                                    tip='Compare mantels, logs, fire settings and recordings in this scene'))
        self.schedule=style.button('Burn schedule…',self.set_burn,'ai','Fire')
        fire.addWidget(self.schedule)

        def fire_row(title, picker):
            label = style.label(title, 'hint')
            label.setMinimumWidth(70)
            picker.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            return row(label, picker)

        self.wood=wood_picker()
        self.wood.activated.connect(lambda i:self.change(wood=self.wood.itemData(i),program=[]))
        fire.addWidget(fire_row('Wood', self.wood))
        from burn_ui import flame_picker
        self.flame_color = flame_picker({})
        self.flame_color.activated.connect(lambda i: self.change(flame_color=self.flame_color.itemData(i)))
        self.color_row = fire_row('Flame color', self.flame_color)
        fire.addWidget(self.color_row)
        self.smoke=style.combo(list(behavior.SMOKE.values()))
        self.smoke.activated.connect(lambda i:self.change(smoke=list(behavior.SMOKE)[i]))
        self.smoke_row = fire_row('Smoke', self.smoke)
        fire.addWidget(self.smoke_row)
        self.density=QSlider(Qt.Horizontal)
        self.density.setRange(0,100)
        self.density.valueChanged.connect(lambda v:self.change('smoke',density=v/100))
        self.density_label=style.label('','hint')
        self.density_row = row(style.label('Density','hint'),self.density,self.density_label)
        fire.addWidget(self.density_row)
        air = lambda: self.project.get('wind')
        MenuPreview(self.prop_choice, self.canvas, self.prop_candidate, air)
        MenuPreview(self.wood, self.canvas,
                    lambda i: dict(self.current(), wood=self.wood.itemData(i), program=[]), air)
        MenuPreview(self.flame_color, self.canvas,
                    lambda i: dict(self.current(), flame_color=self.flame_color.itemData(i)), air)
        MenuPreview(self.smoke, self.canvas,
                    lambda i: dict(self.current(), smoke=list(behavior.SMOKE)[i]), air)
        choices.addWidget(self.hearth)
        choices.addWidget(style.button('Reset to preset position', self.reset_prop, 'flat'))
        form.addWidget(self.prop_box)
        self.replace_btn = style.button('Replace image…', lambda: self.add_image(replace=True), symbol='image')
        form.addWidget(self.replace_btn)
        self.cues=style.button('Animation sequence…',self.set_program,'','list')
        form.addWidget(self.cues)
        self.path_button = style.button('Motion path…', self.motion_path, 'ai', 'controls',
                                        tip='Drag waypoints across the screen and choose where it passes behind scenery')
        form.addWidget(self.path_button)
        self.schedule_cues = style.button('Schedule cues…', self.set_cues, 'ai', 'marker',
                                          tip='Trigger animations at precise times in the scene')
        form.addWidget(self.schedule_cues)
        self.lighting_box, lights = style.box(gap=5)
        self.exposure = style.spin(0, 150, 90, 5, 0, '%')
        self.exposure.setAccessibleName('Object brightness')
        self.exposure.valueChanged.connect(lambda v: self.change('exposure', exposure=v/100))
        self.contact = style.spin(0, 100, 70, 5, 0, '%')
        self.contact.setAccessibleName('Ground shadow')
        self.contact.valueChanged.connect(lambda v: self.change('contact', contact=v/100))
        self.light_match = style.button('Match light', self.match_light, 'flat',
                                        tip='Set brightness from the picture behind this object')
        self.shadow_label = style.label('Shadow', 'hint')
        # A grid like TRANSFORM: one row with Match light was wider than the inspector.
        for spin in (self.exposure, self.contact):
            spin.setMinimumWidth(60)
            spin.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        light_grid = QGridLayout()
        light_grid.setContentsMargins(0, 0, 0, 0)
        light_grid.setColumnStretch(1, 1)
        light_grid.setColumnStretch(3, 1)
        light_grid.addWidget(style.label('Light', 'hint'), 0, 0)
        light_grid.addWidget(self.exposure, 0, 1)
        light_grid.addWidget(self.shadow_label, 0, 2)
        light_grid.addWidget(self.contact, 0, 3)
        lights.addLayout(light_grid)
        lights.addWidget(self.light_match)
        self.steam_box, steam = style.box(gap=5)
        self.steam_strength = style.spin(0, 150, 100, 5, 0, '%')
        self.steam_strength.setButtonSymbols(self.steam_strength.ButtonSymbols.UpDownArrows)
        self.steam_strength.setAccessibleName('Steam')
        self.steam_strength.setToolTip('Adjust the plume during steam animations. Set zero to turn it off.')
        self.steam_strength.valueChanged.connect(lambda v: self.change('steam_strength', steam_strength=v/100))
        self.steam_seconds = steam_duration()
        self.steam_seconds.valueChanged.connect(lambda v: self.change('steam_seconds', steam_seconds=v))
        steam.addWidget(row(style.label('Steam', 'hint'), None, self.steam_strength))
        steam.addWidget(row(style.label('Steam duration', 'hint'), None, self.steam_seconds))
        lights.addWidget(self.steam_box)
        form.addWidget(self.lighting_box)
        form.addWidget(style.line())
        form.addWidget(row(style.label('TRANSFORM', 'section'), None,
                           style.button('Center', lambda: self.change(x=.5, y=.5), 'flat')))
        self.fields = {}
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        form.addLayout(grid)
        for i, (key, label, lo, hi, step, suffix) in enumerate([
                ('x', 'X', 0, 100, .5, '%'), ('y', 'Y', 0, 100, .5, '%'),
                ('w', 'Size', 1, 200, 1, '%'), ('rotation', 'Turn', -360, 360, 1, '°')]):
            inp = style.spin(lo, hi, lo, step, 1, suffix)
            inp.setMinimumWidth(60)
            inp.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            inp.setAccessibleName(key)
            inp.valueChanged.connect(lambda val, k=key: self.field_changed(k, val))
            self.fields[key] = inp
            grid.addWidget(style.label(label, 'hint'), i // 2, 2 * (i % 2))
            grid.addWidget(inp, i // 2, 2 * (i % 2) + 1)
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setAccessibleName('Opacity')
        self.opacity.setRange(0, 100)
        self.opacity.valueChanged.connect(lambda val: self.change('opacity', opacity=val / 100))
        self.opacity_label = style.label('', 'hint')
        self.opacity_label.setFixedWidth(39)
        form.addWidget(row(style.label('Opacity', 'hint'), self.opacity, self.opacity_label))
        form.addWidget(style.line())
        form.addWidget(row(style.label('TIMING', 'section'), None, style.button('Fill to end', self.fill, 'flat')))
        timing = QGridLayout()
        timing.setContentsMargins(0, 0, 0, 0)
        form.addLayout(timing)
        for i, (key, label) in enumerate([('start', 'Start'), ('duration', 'Length'), ('fade', 'Fade in / out')]):
            inp = style.spin(.02 if key == 'duration' else 0, 43200, 0, .1, 3, ' s')
            inp.setAccessibleName(label)
            inp.valueChanged.connect(lambda val, k=key: self.field_changed(k, val))
            self.fields[key] = inp
            timing.addWidget(style.label(label, 'hint'), i, 0)
            timing.addWidget(inp, i, 1)
        form.addWidget(style.button('Use full timeline', lambda: self.fill(True)))
        form.addStretch(1)

    def current(self):
        return self.layers[self.selected] if 0 <= self.selected < len(self.layers) else None

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Undo):
            self.undo()
        elif event.matches(QKeySequence.Redo):
            self.redo()
        elif self.current() and event.key() == Qt.Key_Delete and self.layer_list.hasFocus():
            self.delete()
        else:
            super().keyPressEvent(event)

    def hearth_image(self, c, action, stage, key):
        # Only one poster is in flight. Its completion schedules a paint
        # which requests the latest state and skips intervening slider ticks.
        if self.hearth_job is None:
            clip = deepcopy(c)
            wind = deepcopy(self.project.get('wind'))
            self.plate_key = key
            self.hearth_job = style.Job(lambda _: draw_hearth(clip, action, stage, wind))
            self.hearth_job.start(self.plate_done, self.plate_failed)
        return self.last_plate.get(c['prop']) or prop_art(self.by_id[c['prop']]['preview'])

    def plate_done(self, image):
        self.hearth_job = None
        if not self.closed:
            self.cache[self.plate_key] = image
            while len(self.cache) > max(20, len(self.layers)+1):
                del self.cache[next(iter(self.cache))]
            self.canvas.update()

    def plate_failed(self, message):
        if not self.closed:
            self.hint.setText(message)
            self.plate_done(prop_art(self.by_id[self.plate_key[0]]['preview']))

    def art(self, c):
        image = self.plain_art(c)
        level = props.gain(c)
        if level is None or image.isNull():
            return image
        key = (image.cacheKey(), level)
        if key not in self.lit:
            while len(self.lit) >= max(20, len(self.layers)+1):
                del self.lit[next(iter(self.lit))]
            self.lit[key] = props.relight(image, level)
        return self.lit[key]

    def plain_art(self, c):
        if c['layer'] == 'text':
            # Avoid expensive text strokes on every keystroke. Restore the
            # full drawing as soon as the user pauses typing.
            draft = self.type_timer.isActive() and c is self.current()
            key = (draft, *(c.get(k) for k in TEXT_KEYS))
            if key not in self.cache:
                self.cache[key] = (text_raster(dict(c, shadow=False, outline=False), 560)
                                   if draft else text_raster(c))
        elif nature.placeable(c):
            return nature.lit(c, self.seconds)
        elif atelier.enabled(c) and firelight.poster_ready():
            return atelier.poster(c, self.seconds)
        elif c['layer']=='prop' and c.get('prop') in self.by_id:
            action=behavior.action_at(c,self.seconds)
            wood=behavior.fire_state(c,action['state'])
            fuel=c['prop'] in behavior.HEARTHS and (c.get('burn') or wood in behavior.FUEL)
            native = bool(fuel and firelight.poster_ready())
            stage=behavior.time_in(c,self.seconds) if native or c.get('burn') else -1
            key=(c['prop'],action['state'],c.get('wood'),c.get('smoke'),c.get('density'),stage,
                 str(c.get('burn')),str(c.get('firelight')),behavior.flame_color(c),native)
            if native:
                key+=(self.seconds, c.get('speed'), firelight.number(c.get('color_strength'), 1, 0, 1),
                      str(self.project.get('wind')))
            if key not in self.cache:
                if c['prop'] in behavior.HEARTHS:
                    if self.isVisible():
                        return self.hearth_image(c, action, stage, key)
                    self.cache[key] = draw_hearth(c, action, stage, self.project.get('wind'))
                else:
                    file=behavior.select_file(c['prop'],action['state'])
                    file=str(file.with_suffix('.png')) if file else self.by_id[c['prop']]['preview']
                    self.cache[key]=prop_art(file)
        else:
            key = self.by_id.get(c.get('prop'), {}).get('preview', c.get('path', ''))
            if key not in self.cache:
                reader = QImageReader(key)
                reader.setAutoTransform(True)
                size = reader.size()
                if max(size.width(), size.height()) > 1920:
                    reader.setScaledSize(size.scaled(1920, 1920, Qt.KeepAspectRatio))
                self.cache[key] = reader.read()
        if c.get('prop') in behavior.HEARTHS:
            self.last_plate[c['prop']] = self.cache[key]
        # Keep active art hot, even when an old title goes through many edits.
        image = self.cache.pop(key)
        while len(self.cache) >= max(20, len(self.layers)+1):
            del self.cache[next(iter(self.cache))]
        self.cache[key] = image
        return image

    def toggle_preview(self):
        if self.preview_dir is not None:
            self.stop_preview()
            return
        # The timeline remains unchanged. New titles live only in this preview,
        # and no audio tracks or playlists are sent through the preview graph.
        from player import Transport
        if self.player is None:
            self.player = Transport(self.canvas, silent=True)
            self.player.stopped.connect(self.stop_preview)
            self.player.position.connect(self.preview_time)
            self.player.error.connect(self.preview_error)
        self.preview_dir = QTemporaryDir()
        self.type_timer.stop()
        view = util.mixed(dict(self.project, clips=self.base + self.layers))
        view['clips'] = [dict(c, muted=True) for c in view['clips'] if not c['track'].startswith('A')]
        if self.seconds >= engine.length(view):
            self.preview_error('Move the preview time inside a picture or a layer.')
            return
        for i, c in enumerate(view['clips']):
            if c.get('layer') == 'text' and not c.get('path'):
                path = self.preview_dir.filePath(f'title-{i}.png')
                if not self.preview_dir.isValid() or not self.art(c).save(path):
                    self.preview_error('Could not preview the title.')
                    return
                c['path'] = path
        scale = min(1., 800 / max(view['width'], view['height']))
        for key in ('width', 'height'):
            view[key] = max(2, round(scale * view[key] / 2) * 2)
        self.play.setText('Stop')
        self.play.setIcon(style.icon('pause', style.ACCENT))
        self.status.setText('Starting preview…')
        self.preview_view = dict(view, clips=[c for c in view['clips'] if c['track'] == 'T1' and not c.get('subtitle')]
                                 +[c for c in view['clips'] if c['track'].startswith('V')])
        self.preview_seconds = self.seconds
        self.player.play(view, self.seconds)
        # Deleting a parent window can bypass the normal done() path.
        self.preview_cancel = self.player.stream.cancel.set
        self.destroyed.connect(self.preview_cancel)

    def preview_time(self, seconds):
        self.preview_seconds = seconds
        self.status.setText('Silent preview')
        self.clock.setText(style.stamp(seconds, self.fps))
        self.slider.blockSignals(True)
        self.slider.setValue(round(seconds * self.fps))
        self.slider.blockSignals(False)

    def preview_error(self, message):
        self.stop_preview()
        self.hint.setText(message)
        self.hint.setToolTip(message)

    def stop_preview(self):
        if self.preview_dir is None:
            return
        if getattr(self, "preview_cancel", None):
            self.destroyed.disconnect(self.preview_cancel)
            self.preview_cancel = None
        self.player.stop()
        self.preview_dir = self.preview_view = None
        self.canvas.draw(QImage())
        self.play.setText('Play scene')
        self.play.setIcon(style.icon('play', style.ACCENT))
        self.clock.setText(style.stamp(self.seconds, self.fps))
        self.slider.blockSignals(True)
        self.slider.setValue(round(self.seconds * self.fps))
        self.slider.blockSignals(False)
        self.status.setText('Refreshing frame…' if self.job else '')

    def seek(self, seconds, now=False):
        self.stop_preview()
        if self.closed:
            return
        self.seconds = clamp(round(seconds * self.fps), 0, self.slider.maximum()) / self.fps
        has_room = self.current_room() is not None
        self.outside.setEnabled(has_room)
        self.outside.setVisible(has_room)
        self.rugs.setVisible(rug_ui.room_at(dict(self.project, clips=self.base), self.seconds) >= 0)
        frame = round(self.seconds * self.fps)
        self.slider.blockSignals(True)
        self.slider.setValue(frame)
        self.slider.blockSignals(False)
        self.clock.setText(style.stamp(self.seconds, self.fps))
        # Undoing or reordering an overlay does not change the background.
        # Include the base clips so weather edits at the same time still reload.
        pictures = [c for c in self.base if c['track'].startswith('V')]
        state = (frame, pictures)
        self.canvas.update()
        self.update_rows()
        if state == self.background:
            if now and self.frame_timer.isActive():
                self.frame_timer.stop()
                self.load_frame()
            return
        self.background = (frame, deepcopy(pictures))
        self.generation += 1
        self.frame_timer.stop()
        if self.job:
            self.job.cancel = True
            self.job = None
        if self.isVisible():
            if now:
                self.load_frame()
            else:
                self.frame_timer.start()

    def load_frame(self):
        if self.closed:
            return
        when, ticket = self.seconds, self.generation
        pictures = [c for c in self.base if c['track'].startswith('V')]
        project = util.mixed({**self.project, 'clips': pictures})
        if when >= engine.length(project):
            self.canvas.frame = QImage()
            if self.preview_dir is None:
                self.status.setText('No background')
            self.canvas.update()
            return
        if self.preview_dir is None:
            self.status.setText('Refreshing frame…')

        def render(job):
            with tempfile.TemporaryDirectory(prefix='embercut-scene-') as d:
                path = str(Path(d) / 'frame.jpg')
                from player import preview
                if job.cancel:
                    return QImage()
                engine.still(preview(project), when, path, cancelled=lambda: job.cancel)
                return QImage(path)

        def done(image, error=''):
            if self.closed or ticket != self.generation:
                return
            self.canvas.frame = image
            if error:
                self.background = None
            if self.preview_dir is None:
                self.status.setText('Background unavailable' if error else '')
            self.status.setToolTip(error)
            self.canvas.update()
            self.job = None
        self.job = style.Job(render).start(done, lambda msg: done(QImage(), msg))

    def reveal(self):
        c = self.current()
        if c and flight.enabled(c):
            when = flight.reveal_time(c, self.seconds)
            if when != self.seconds:
                self.seek(when)
            return
        if c and (not c['start'] <= self.seconds < c['start'] + c['duration'] or alpha(c, self.seconds) < .01):
            self.seek(c['start'] + min(c['duration'] / 2, max(1 / self.fps, c.get('fade', 0))))

    def update_rows(self):
        for i, c in enumerate(self.layers):
            item = self.layer_list.item(len(self.layers) - 1 - i)
            if item is None:
                continue
            visible = active(c, self.seconds)
            item.setForeground(QColor('#f3f4f7' if visible else '#8a909e'))
            icon = 'spark' if flight.enabled(c) else {'prop': 'Fire', 'text': 'type', 'image': 'image'}[c['layer']]
            symbol = style.icon('hide' if c.get('hidden') else icon,
                                style.ACCENT if visible else '#8a909e')
            if visible and c.get('prop') in self.by_id:
                position = self.prop_choice.findData(c['prop'])
                thumb = self.prop_choice.itemIcon(position)
                if thumb.isNull() and (atelier.enabled(c) or nature.enabled(c)):
                    thumb = QIcon(self.by_id[c['prop']]['thumbnail'])
                    self.prop_choice.setItemIcon(position, thumb)
                if not thumb.isNull():
                    symbol = thumb
            item.setIcon(symbol)
            item.setText(title(c))
            item.setToolTip(f"{title(c)}\n{style.stamp(c['start'])}  –  {style.stamp(c['start']+c['duration'])}")

    def extent(self):
        return engine.length({'clips': self.base + self.layers}) or 10

    def refresh_timing(self):
        self.slider.blockSignals(True)
        self.slider.setMaximum(ceil(self.extent() * self.fps - 1e-7) - 1)
        self.slider.blockSignals(False)
        if self.seconds * self.fps > self.slider.maximum():
            self.seek(self.slider.maximum() / self.fps)

    def relist(self):
        self.layer_list.blockSignals(True)
        self.layer_list.clear()
        for _ in self.layers:
            item = QListWidgetItem()
            item.setSizeHint(QSize(150, 35))
            self.layer_list.addItem(item)
        self.layer_list.blockSignals(False)
        self.count.setText(str(len(self.layers)))
        self.update_rows()
        self.refresh_timing()
        self.update_buttons()

    def update_buttons(self):
        c = self.current()
        self.play.setEnabled(bool(self.layers) or any(c['track'].startswith('V') for c in self.base))
        self.undo_button.setEnabled(bool(self.history))
        self.redo_button.setEnabled(bool(self.future))
        self.up_button.setEnabled(c is not None and self.selected < len(self.layers)-1)
        self.down_button.setEnabled(self.selected > 0)
        self.visible_button.setIcon(style.icon('hide' if c and c.get('hidden') else 'eye'))
        for button in [self.copy_button, self.delete_button, self.visible_button]:
            button.setEnabled(c is not None)
        self.empty.setVisible(not c)
        self.scroll.setVisible(bool(c))

    def row_changed(self, n):
        self.select(len(self.layers) - 1 - n if n >= 0 else -1)

    def select(self, i, reveal=True):
        self.stop_preview()
        self.group = None
        self.selected = i if 0 <= i < len(self.layers) else -1
        self.layer_list.blockSignals(True)
        self.layer_list.setCurrentRow(len(self.layers) - 1 - self.selected if self.selected >= 0 else -1)
        self.layer_list.blockSignals(False)
        self.update_buttons()
        c = self.current()
        if not c:
            self.heading.setText('Inspector')
            self.canvas.update()
            return
        if reveal:
            self.reveal()
        self.typography.setVisible(c['layer'] == 'text')
        self.prop_box.setVisible(c['layer'] == 'prop')
        self.replace_btn.setVisible(c['layer'] == 'image')
        self.heading.setText({'text': 'Text', 'prop': 'Scene prop', 'image': 'Image'}[c['layer']])
        self.sync()
        self.scroll.verticalScrollBar().setValue(0)
        self.canvas.update()

    def sync(self):
        c = self.current()
        if not c:
            return
        self.loading = True
        try:
            for key, field in self.fields.items():
                if key == 'fade':
                    field.setMaximum(max(c.get('fade', 0), c['duration'] / 2))
                field.setValue(c.get(key, 0) * (100 if key in ('x', 'y', 'w') else 1))
            self.opacity.setValue(round(c.get('opacity', 1) * 100))
            self.opacity_label.setText(f'{self.opacity.value()}%')
            scheduled=bool(c.get('burn'))
            self.cues.setVisible(not scheduled and not flight.enabled(c))
            self.schedule_cues.setVisible(atelier.enabled(c))
            self.lighting_box.setVisible(atelier.enabled(c) or props.relightable(c))
            self.steam_box.setVisible(atelier.has_steam(c))
            if atelier.has_steam(c):
                strength, seconds = atelier.steam_settings(c)
                self.steam_strength.setValue(strength*100)
                self.steam_seconds.setValue(seconds)
            if atelier.enabled(c) or props.relightable(c):
                self.exposure.setValue(props.exposure(c)*100)
            self.shadow_label.setVisible(atelier.enabled(c))
            self.contact.setVisible(atelier.enabled(c))
            if atelier.enabled(c):
                item = atelier.ITEMS[c['prop']]
                self.contact.setValue(firelight.number(c.get('contact'), .7, 0, 1)*100)
                self.contact.setEnabled(atelier.on_floor(item))
            count = len(prop_cues.cues(c))
            self.schedule_cues.setText(f'Schedule cues…  ·  {count}' if count else 'Schedule cues…')
            self.cues.setText(f"Animation  ·  {len(c['program'])} actions" if c.get('program') else 'Animation sequence…')
            import motion_path
            self.path_button.setVisible(motion_path.available(c))
            if flight.enabled(c):
                self.path_button.setText('Edit flight path…' if c.get('motion_path') else 'Draw flight path…')
            else:
                self.path_button.setText('Edit motion path…' if c.get('motion_path') else 'Motion path…')
            if (atelier.enabled(c) or nature.placeable(c)) and len(c.get('program', [])) == 1:
                state = behavior.program(c)[0]['state']
                self.cues.setText('Loop  ·  ' + behavior.states(c)[state].replace('&', '&&') + '…')
            if c['layer'] == 'prop':
                fireplace = c.get('prop') in behavior.HEARTHS
                title = 'Firebox insert' if c.get('prop') == 'inset' else 'Fireplace mantel'
                self.heading.setText(title if fireplace else 'Scene prop')
                self.prop_choice.setAccessibleName('Mantel' if fireplace else 'Scene prop')
                self.prop_choice.setToolTip('Choose a mantel or use Firebox insert for the room’s own surround.'
                                            if fireplace else '')
                self.prop_choice.setCurrentIndex(self.prop_choice.findData(c.get('prop')))
                self.nature_row.setVisible(nature.placeable(c))
                self.route_button.setVisible(nature.placeable(c) and not nature.seasonal(c.get('prop')))
                self.route_button.setText('Edit animal path…' if c.get('animal_path') else 'Animal path…')
                self.nature_brightness.setVisible(nature.placeable(c))
                if nature.placeable(c):
                    self.placement.setCurrentIndex(int(nature.outside(c)))
                    self.season.setVisible(nature.seasonal(c['prop']))
                    self.season.setCurrentText(nature.SEASONS.get(c.get('season'),'Summer'))
                    self.nature_light.setValue(100*max(nature.tint(c)))
                self.flight.setVisible(flight.enabled(c))
                self.visit_info.setVisible(flight.enabled(c))
                if flight.enabled(c):
                    self.visit_info.setText(flight.description(c))
                simulated = firelight.enabled(c)
                self.firelight.setVisible(c.get('prop') in firelight.SOURCES)
                self.firelight.setText('Edit firelight && wind…' if simulated else 'Firelight && wind…')
                self.smoke_row.setVisible(not simulated)
                self.density_row.setVisible(not simulated)
                self.hearth.setVisible(fireplace)
                settings=c.get('burn') or c
                self.schedule.setText('Edit burn schedule…' if scheduled else 'Burn schedule…')
                show_pairing(self.wood, c.get('prop'))
                self.wood.setCurrentIndex(max(0, self.wood.findData(settings.get('wood'))))
                self.flame_color.setCurrentIndex(self.flame_color.findData(behavior.flame_color(c)))
                self.color_row.setVisible(not scheduled and any(
                    behavior.fire_state(c,action['state']) in behavior.FUEL for action in behavior.program(c)))
                self.smoke.setCurrentText(behavior.SMOKE.get(settings.get('smoke'),'Off'))
                self.density.setValue(round(settings.get('density',.55)*100))
                self.density_label.setText(f'{self.density.value()}%')
                self.wood.setEnabled(not scheduled)
                self.smoke.setEnabled(not scheduled)
                self.density.setEnabled(not scheduled and settings.get('smoke','none')!='none')
            if c['layer'] == 'text':
                if self.text.toPlainText() != c.get('text', ''):
                    self.text.setPlainText(c.get('text', ''))
                self.font_box.setCurrentFont(QFont(c.get('font', 'Noto Sans')))
                self.align.setCurrentText(c.get('align', 'Center'))
                preset = next((k for k, v in PRESETS.items() if all(c.get(a) == b for a, b in v.items())),
                              'Custom style')
                self.preset.setCurrentText(preset)
                for key, button in self.toggles.items():
                    button.setChecked(c.get(key, False))
                for key, button in [('color', self.color), ('back_color', self.back_color)]:
                    color = QColor(c.get(key, '#ffffff')).name()
                    button.setStyleSheet('background-color:' + color + ';border:1px solid #626773;')
        finally:
            self.loading = False

    def field_changed(self, key, value):
        if self.loading:
            return
        if key in ('x', 'y', 'w'):
            value /= 100
        fields = {key: value}
        if key == 'duration':
            fields['fade'] = min(self.current().get('fade', 0), value / 2)
        self.change(key, **fields)
        if key in ('start', 'duration', 'fade'):
            self.reveal()

    def fill(self, full=False):
        start = 0 if full else self.current()['start']
        duration = max(1 / self.fps, (engine.length({'clips': self.base}) or self.length) - start)
        self.change(start=start, duration=duration, fade=min(self.current()['fade'], duration / 2))
        self.reveal()

    def preset_changed(self, i):
        if i:
            self.change(**PRESETS[self.preset.itemText(i)])
        else:
            self.sync()

    def pick(self, key):
        self.stop_preview()
        color = QColorDialog.getColor(QColor(self.current().get(key, '#ffffff')), self, 'Choose color')
        if color.isValid():
            self.change(**{key: color.name()})

    def snapshot(self):
        return deepcopy(self.layers), self.selected, deepcopy(self.base), deepcopy(self.project.get('wind'))

    def checkpoint(self, group=None):
        self.stop_preview()
        now = time.monotonic()
        if not group or group != self.group or (group != 'drag' and now - self.last > 1.1):
            self.history.append(self.snapshot())
            del self.history[:-80]
        self.group, self.last = group, now
        self.future.clear()

    def restore(self, source, target):
        self.stop_preview()
        if source:
            target.append(self.snapshot())
            self.layers, i, self.base, wind = source.pop()
            if wind is None:
                self.project.pop('wind', None)
            else:
                self.project['wind'] = wind
            self.relist()
            self.select(i)
            self.seek(self.seconds,now=True)

    def undo(self):
        self.restore(self.history, self.future)

    def redo(self):
        self.restore(self.future, self.history)

    def change(self, group=None, **fields):
        c = self.current()
        if self.loading or c is None or all(c.get(k) == v for k, v in fields.items()):
            return
        self.checkpoint(group)
        if c.get('animal_path') and ('x' in fields or 'y' in fields):
            import animal_routes
            animal_routes.translate(c,fields)
        if c.get('motion_path') and ('x' in fields or 'y' in fields):
            import motion_path
            motion_path.translate(c,fields)
        if 'w' in fields and 'y' not in fields and nature.placeable(c) and 'prop' not in fields and not c.get('animal_path'):
            fields.update(nature.resize(c, fields['w'], self.aspect))
        if fields.get('prop') in behavior.HEARTHS and c.get('prop') in behavior.HEARTHS:
            scenery.fit_mantel(self.linked_room(c), c, fields['prop'], self.layers)
        if ('duration' in fields or 'fade' in fields) and not flight.enabled(c):
            c.pop('phase_length', None)
            c.pop('phase', None)
        if c['layer'] == 'text' and set(fields).intersection(TEXT_KEYS):
            c.pop('path', None)
            if set(fields).intersection(('text', 'font', 'bold', 'italic', 'background')):
                # Keep the apparent font size stable as the user types, until
                # the title would run outside the frame. Resizing overrides it.
                em = c.get('em') or c['w'] * 120 / text_art(c)[1].width()
                after = text_art({**c, **fields})[1]
                fields['em'] = em
                fields['w'] = max(.01, min(em * after.width() / 120, .95,
                                            .95 * after.width() / after.height() / self.aspect))
        elif c['layer'] == 'text' and 'w' in fields:
            c.pop('em', None)
        c.update(fields)
        if not c.get('fire_fit') or c.get('prop') not in behavior.HEARTHS:
            c.pop('fire_fit', None)
        if c.get('animal_path') and (not nature.placeable(c) or nature.seasonal(c.get('prop'))):
            c.pop('animal_path',None)
        if c.get('motion_path'):
            import motion_path
            if not motion_path.available(c):
                c.pop('motion_path',None)
        if 'text' in fields:
            c['name'] = title(c)
            if group == 'typing':
                self.type_timer.start()
        if 'duration' in fields or 'start' in fields:
            self.refresh_timing()
        if set(fields).intersection(('hidden', 'text', 'name', 'start', 'duration', 'flight')):
            self.update_rows()
        if fields.keys() <= {'x', 'y', 'w', 'rotation', 'opacity'}:
            # Updating the whole inspector during a drag re-polishes fonts,
            # color swatches, menus and control sizes on every mouse event.
            self.loading = True
            try:
                for key, value in fields.items():
                    if key == 'opacity':
                        self.opacity.setValue(round(value * 100))
                        self.opacity_label.setText(f'{self.opacity.value()}%')
                    else:
                        self.fields[key].setValue(value * (1 if key == 'rotation' else 100))
            finally:
                self.loading = False
            self.undo_button.setEnabled(True)
            self.redo_button.setEnabled(False)
        else:
            self.update_buttons()
            self.sync()
        self.canvas.update()

    def insert(self, layer, at=None):
        self.checkpoint()
        i = len(self.layers) if at is None else at
        self.layers.insert(i, layer)
        self.relist()
        self.select(i)

    def new(self, kind, **fields):
        duration = max(1 / self.fps, self.extent() - self.seconds)
        if kind == 'text':
            duration = min(duration, 5)
        layer = dict(track='T1', layer=kind, start=self.seconds, duration=duration,
                     x=.5, y=.5, w=.4, opacity=1., rotation=0., fade=0.)
        layer.update(fields)
        self.insert(layer)

    def add_text(self):
        self.new('text', text='Your title', name='Your title', w=.38, **PRESETS['Cinema'])
        self.text.setFocus()
        self.text.selectAll()

    def add_image(self, path=None, replace=False):
        self.stop_preview()
        if self.closed:
            return
        if path is None:
            path = QFileDialog.getOpenFileName(self, 'Choose an image', '',
                                               'Images (*.png *.jpg *.jpeg *.webp *.bmp)')[0]
        if not path:
            return
        path = str(Path(path).resolve())
        fields = dict(path=path, name=Path(path).stem, layer='image')
        self.cache.pop(path, None)
        image = self.art(fields)
        if Path(path).suffix.lower() not in IMAGE_TYPES or image.isNull():
            QMessageBox.warning(self, 'Image unavailable', 'Choose a readable PNG, JPEG, WebP or BMP image.')
            return
        if replace:
            self.change(**fields)
        else:
            self.new('image', w=max(.01, min(.4, .6 * image.width() / image.height() / self.aspect)), **fields)

    def dragEnterEvent(self, event):
        if any(Path(url.toLocalFile()).suffix.lower() in IMAGE_TYPES for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            if Path(url.toLocalFile()).suffix.lower() in IMAGE_TYPES:
                self.add_image(url.toLocalFile())
        event.acceptProposedAction()

    def quick_add(self, index, position=None):
        if not 0 <= index < len(self.catalog):
            return
        prop = self.catalog[index]
        self.add_prop(index, simulated=prop['id'] in firelight.SOURCES, position=position)
        self.canvas.setFocus()
        self.hint.setText(f"{prop['name']} added. Drag to move it or use the corners to resize.")

    def current_picture(self):
        return nature.picture(dict(self.project, clips=self.base),self.seconds)

    def animal_path(self):
        from route_ui import RouteDialog
        self.stop_preview()
        view=dict(self.project,clips=self.base+self.layers)
        dlg=RouteDialog(self,view,len(self.base)+self.selected,self.seconds)
        try:
            if dlg.exec():
                self.checkpoint()
                dlg.apply(self.current())
                self.seek(dlg.seconds(),now=True)
                self.sync()
                self.update_buttons()
                self.hint.setText('Use Play scene to preview the full path with the background and other objects.')
        finally:dlg.deleteLater()

    def motion_path(self):
        from path_ui import PathDialog
        self.stop_preview()
        view=dict(self.project,clips=self.base+self.layers)
        dlg=PathDialog(self,view,len(self.base)+self.selected,self.seconds,art=self.art)
        try:
            if dlg.exec():
                self.checkpoint()
                dlg.apply(self.current())
                self.seek(dlg.seconds(),now=True)
                self.sync()
                self.update_buttons()
                self.hint.setText('Path updated. Use Play scene to preview it, then Apply layers to keep it.')
        finally:dlg.deleteLater()

    def match_light(self):
        c = self.current()
        if c and c['layer'] == 'prop' and not flight.enabled(c) and not self.canvas.frame.isNull():
            self.change(exposure=props.match_light(c, self.canvas.frame))

    def flip_nature(self):
        if self.current():
            self.change(flip_subject=not self.current().get('flip_subject'))

    def place_nature(self,index):
        c = self.current()
        if c and nature.placeable(c):
            fields = nature.placement(c,self.current_picture(),bool(index))
            if not self.canvas.frame.isNull():
                fields['exposure'] = nature.match_light(dict(c,**fields),self.canvas.frame)
            self.change(**fields)
            self.hint.setText('Drag into position. The window frame will hide anything beyond the glass.'
                              if index and nature.glass(self.current_picture()) else
                              'Drag to move the layer or use its corners to resize.')

    def browse_prop(self, index=0):
        self.stop_preview()
        from prop_preview import PropChooser
        dlg = PropChooser(self, self.catalog, index, self.project.get('wind'))
        if dlg.exec():
            self.add_prop(dlg.index, dlg.simulated, dlg.selected_wood, state=dlg.selected_state,
                          season=dlg.selected_season, outdoors=dlg.selected_outside)
        dlg.deleteLater()

    def placed_prop(self, prop):
        """Fit a firebox insert to the active room without modifying the palette."""
        if prop['id'] == 'inset':
            for track in ('V2', 'V1'):
                if self.project.get('mix', {}).get(track, {}).get('off'):
                    continue
                for c in reversed(self.base):
                    if c['track'] == track and c.get('scene') and active(c, self.seconds):
                        return {**prop, **scenery.placement(c)}
        return prop

    def add_prop(self, index=0, simulated=False, wood=None, position=None, state=None,
                 season=None, outdoors=False):
        if self.catalog:
            p = self.placed_prop(self.catalog[index])
            if position is not None:
                p = dict(p, x=position[0], y=position[1])
            settings = {'firelight': {'enabled': True}} if simulated else {}
            if p['id'] in behavior.HEARTHS and wood and wood != 'default':
                settings['wood'] = wood
            if p['id'] == 'inset':
                settings.update(rotation=p.get('rotation', 0), skew=p.get('skew', 0))
            if p['id'] in flight.MOTIONS:
                settings['flight'] = flight.new_settings(p['id'])
            program = props.default_actions(p['id'])
            if p['id'] in nature.ITEMS or p['id']=='cat':
                if state in behavior.states(dict(prop=p['id'])):
                    program[0]['state'] = state
                if nature.seasonal(p['id']):
                    settings['season'] = season or 'summer'
                if outdoors:
                    settings['outside'] = True
                    p = dict(p,**nature.place(dict(prop=p['id']),self.current_picture()))
                self.hint.setText('Choose Scene object or Outside. Use Animation to combine movements.')
            if p['id'] in atelier.ITEMS and state in atelier.states(p['id']):
                program[0]['state'] = state
            settings.update(atelier.new_drink(p['id']))
            if p['id'] not in flight.MOTIONS and not self.canvas.frame.isNull():
                # Every new prop starts at the light of the picture behind it.
                probe = dict(p, layer='prop', prop=p['id'], **settings)
                settings['exposure'] = props.match_light(probe, self.canvas.frame)
            self.new('prop', prop=p['id'], path=p['path'], name=p['name'], w=p['w'], x=p['x'], y=p['y'],
                     program=program, **settings)
            self.shelf.record_add(index)

    def prop_candidate(self, index):
        p = self.placed_prop(self.catalog[index])
        old = self.by_id.get(self.current().get('prop'))
        geometry = {} if old and p['group'] == old['group'] else dict(
            x=p['x'],y=p['y'],w=p['w'],program=props.default_actions(p['id']),wood='default',burn={},smoke='none',speed=1,offset=0,firelight={})
        if (p['id'] != self.current().get('prop') and
                (p['id'] in atelier.ITEMS or atelier.enabled(self.current()))):
            # Keep position, loop and cues when switching compatible designs.
            if not old or old.get('kind') != p.get('kind'):
                geometry.update(program=props.default_actions(p['id']), cues=[])
                geometry.update(atelier.new_drink(p['id']))
        if geometry and p['id'] == 'inset':
            geometry.update(rotation=p.get('rotation', 0), skew=p.get('skew', 0))
        if p['id'] in flight.MOTIONS and p['id'] != self.current().get('prop'):
            geometry.update(w=p['w'], phase=0., phase_length=0., offset=0.,
                            flight=flight.settings(dict(prop=p['id'])))
        elif flight.enabled(self.current()) and p['id'] not in flight.MOTIONS:
            geometry.update(phase=0., phase_length=0., flight={})
        candidate = dict(self.current(), **geometry)
        if p['id'] != self.current().get('prop') and (p['id'] in nature.ITEMS or nature.enabled(self.current())):
            candidate.update(program=props.default_actions(p['id']),cues=[])
            if p['id'] not in nature.ITEMS and p['id']!='cat':
                candidate['outside']=False
        if old and old['id'] in behavior.HEARTHS and p['id'] in behavior.HEARTHS:
            scenery.fit_mantel(self.linked_room(candidate), candidate, p['id'])
        candidate.update(prop=p['id'], path=p['path'], name=p['name'])
        return candidate

    def linked_room(self, fire):
        tag = fire.get('scene_id')
        return next((c for c in self.base if tag and c.get('scene_id') == tag
                     and scenery.spec_for(c) and active(c, self.seconds)), None)

    def swap_prop(self, index):
        self.change(**{k: v for k, v in self.prop_candidate(index).items() if self.current().get(k) != v})
        if flight.enabled(self.current()):
            self.reveal()

    def current_room(self):
        return next((c for c in reversed(self.base) if active(c,self.seconds) and (weather.room_for(c) or scenery.spec_for(c))),None)

    def compare_hearth(self):
        if self.current() and self.current().get('prop') in behavior.HEARTHS:
            self.change_hearth(len(self.base) + self.selected, 'mantel', self.seconds)

    def change_hearth(self, index, mode, when):
        """Keep the preview, including any garland, in the Layers transaction."""
        from hearth_ui import HearthDialog
        self.stop_preview()
        view = deepcopy(dict(self.project, clips=self.base + self.layers))
        dialog = HearthDialog(self, view, index, when, mode)
        try:
            if not dialog.exec():
                return
            clips = dialog.project['clips']
            target = clips[dialog.index]
            base = [clip for clip in clips if clip['track'] != 'T1' or clip.get('subtitle')]
            layers = [clip for clip in clips if clip['track'] == 'T1' and not clip.get('subtitle')]
            selected = next(i for i, clip in enumerate(layers) if clip is target)
            for clip in layers:
                clip.setdefault('fade', 0.)
            if layers != self.layers or base != self.base:
                self.checkpoint()
                self.base, self.layers = base, layers
                self.relist()
                self.hint.setText('Fireplace updated. Choose Apply layers to keep the changes.')
            if when != self.seconds:
                self.seek(when, now=True)
            self.select(selected, reveal=False)
        finally:
            dialog.deleteLater()

    def set_rug(self, index, value, group=None):
        if self.base[index].get('rug') == value:
            return
        self.checkpoint(group)
        self.base[index] = dict(self.base[index], rug=value)
        self.seek(self.seconds, now=not group)
        self.update_buttons()
        self.hint.setText('Rug updated. Choose Apply layers to keep the changes.')

    def change_rug(self, index=None):
        self.stop_preview()
        view = dict(self.project, clips=self.base+self.layers)
        if index is None:
            index = rug_ui.room_at(view, self.seconds)
        if index >= 0:
            value = rug_ui.edit_rug(self, view, index, self.seconds)
            if value is not None:
                self.set_rug(index, value)

    def change_weather(self, clip=None):
        self.stop_preview()
        if clip is None:
            clip = self.current_room()
        if not clip:return
        scene = scenery.spec_for(clip)
        if scene:
            from scene_ui import SceneDialog
            dlg = SceneDialog(self,scene,clip=clip,layers=self.base+self.layers)
        else:
            dlg=weather.WeatherDialog(self, clip, project=dict(self.project, clips=self.layers),
                                      seconds=self.seconds)
        if dlg.exec():
            self.checkpoint()
            clip.update(dlg.clip)
            if scene:
                dlg.decorate(clip,self.layers)
                self.relist()
                self.select(min(self.selected,len(self.layers)-1))
            self.seek(self.seconds,now=True)
        dlg.deleteLater()

    def set_flight(self):
        self.stop_preview()
        from flight_ui import FlightDialog
        view = dict(self.project, clips=self.base + self.layers)
        dialog = FlightDialog(self, view, len(self.base) + self.selected, self.seconds)
        if dialog.exec():
            self.change(flight=dialog.settings())
            self.reveal()
            self.hint.setText('Flight updated. Apply layers to keep the changes.')
        dialog.deleteLater()

    def set_firelight(self):
        self.stop_preview()
        from firelight_ui import FirelightDialog
        view = dict(self.project, clips=self.base + self.layers)
        dialog = FirelightDialog(self, view, len(self.base) + self.selected, self.seconds)
        if dialog.exec():
            self.checkpoint()
            dialog.edit(view)
            self.project['wind'] = view['wind']
            self.sync()
            self.update_buttons()
            self.canvas.update()
            self.hint.setText('Firelight updated. Apply layers to play the full scene on the timeline.')
        dialog.deleteLater()

    def run_action(self, action):
        """Apply one Inspector action without showing a second confirmation."""
        c = self.current()
        if action == 'burn' and c and c.get('prop') in behavior.HEARTHS:
            self.set_burn()
        elif action == 'actions' and c and not c.get('burn'):
            self.set_program()
        if not self.history:
            self.reject()
            return False
        # A single action can lengthen several clips or add an audio bed.
        # Keep the original interleaving and leave unrelated titles untouched.
        clips = self.project['clips']
        indices = [i for i, clip in enumerate(clips) if clip.get('track') == 'T1' and not clip.get('subtitle')]
        before = self.history[0][0]
        for i, index in enumerate(indices):
            if self.layers[i] != before[i]:
                clips[index] = self.layers[i]
        for clip in self.base[len(clips) - len(indices):]:
            clips.append(clip)
            if clip['path'] not in self.project['media']:
                self.project['media'].append(clip['path'])
        self.idx = indices[self.selected]
        super().accept()
        return True

    def set_cues(self):
        self.stop_preview()
        c = self.current()
        if c and atelier.enabled(c):
            rows = prop_cues.edit(self, c, self.seconds, self.fps)
            if rows is not None:
                self.change(cues=rows)

    def set_program(self):
        self.stop_preview()
        from actions import Actions
        c=self.current()
        if not c:return
        dlg=Actions(self,c)
        if dlg.exec():
            self.change(program=dlg.program,speed=dlg.speed)
            self.hint.setText('Animation updated. Apply layers to keep the sequence.')
        dlg.deleteLater()

    def set_burn(self):
        self.stop_preview()
        from burn_ui import BurnDialog
        c=self.current()
        dlg=BurnDialog(self,c)
        if dlg.exec():
            burn=dlg.burn
            if not burn:
                self.change(burn={})
            else:
                length=behavior.burn_times(burn)[-1]
                end=c['start']+length
                old=self.extent()
                grow=burn.get('extend') and end>old+.001
                duration=max(c['duration'],length) if burn.get('extend') else c['duration']
                bed=dlg.new_bed(duration)
                fields=dict(burn=burn,program=[],speed=1,offset=0,duration=duration)
                if grow:
                    room=self.current_room()
                    if room and room['start']+room['duration']<old-.04:
                        QMessageBox.warning(self,'Burn schedule','This room has another scene after it. Use Fit to clip or turn off extension.')
                        dlg.deleteLater()
                        return
                changed=any(c.get(k) != v for k,v in fields.items())
                if bed or changed:
                    self.checkpoint()
                    if grow:
                        for part in self.base+self.layers:
                            if (part['track'].startswith('V') or part.get('bed') or part.get('layer')=='prop' or part.get('decoration')) and abs(part['start']+part['duration']-old)<.04:
                                part['duration']=end-part['start']
                    if bed:
                        from fire_editor import link_bed
                        link_bed(c, bed)
                        self.base.append(bed)
                    if changed:
                        c.update(fields)
                        c.pop('phase',None);c.pop('phase_length',None)
                    self.refresh_timing()
                    self.sync();self.update_rows();self.update_buttons();self.canvas.update()
                if bed:
                    self.hint.setText(f"Quiet Hearth added on {bed['track']}. Apply layers to keep the sound and burn.")
                else:
                    self.hint.setText('The schedule runs once. Export Timeline only to avoid restarting it.')
        dlg.deleteLater()

    def reset_prop(self):
        p = self.by_id.get(self.current().get('prop'))
        if p:
            p = self.placed_prop(p)
            fields = dict(w=p['w'], x=p['x'], y=p['y'], rotation=p.get('rotation', 0))
            if nature.outside(self.current()):
                fields.update(nature.place(self.current(), self.current_picture()))
            if p['id'] in behavior.HEARTHS:
                fields['skew'] = p.get('skew', 0)
                if self.current().get('fire_fit'):
                    fields['fire_fit'] = None
                base = self.linked_room(self.current())
                if base:
                    fields.update(scenery.placement(base, p['id']))
            self.change(**fields)

    def visibility(self):
        self.change(hidden=not self.current().get('hidden'))
        self.reveal()

    def duplicate(self):
        c = deepcopy(self.current())
        c.pop('scene_id', None)
        c.pop('fire_id', None)
        c.update(x=(c['x'] + (.035 if c['x'] <= .96 else -.035)),
                 y=(c['y'] + (.035 if c['y'] <= .96 else -.035)))
        self.insert(c, self.selected + 1)

    def delete(self):
        self.checkpoint()
        self.layers.pop(self.selected)
        self.relist()
        self.select(min(self.selected, len(self.layers) - 1))

    def move_layer(self, delta):
        target = self.selected + delta
        if self.current() and 0 <= target < len(self.layers):
            self.checkpoint()
            self.layers.insert(target, self.layers.pop(self.selected))
            self.relist()
            self.select(target)

    def accept(self):
        layers = deepcopy(self.layers)
        for i, c in enumerate(layers):
            if c['layer'] == 'text':
                if not c.get('text', '').strip():
                    self.select(i)
                    self.text.setFocus()
                    self.hint.setText('Enter some text or remove this empty layer.')
                    return
            elif not Path(c.get('path', '')).is_file():
                self.select(i)
                QMessageBox.warning(self, 'Missing file', f'Please replace or remove “{title(c)}” to continue.')
                return
        try:
            for c in layers:
                if c['layer'] == 'text' and not Path(c.get('path', '')).is_file():
                    path = util.fresh('Title', 'png')
                    width = max(1800, round(self.project['width'] * c['w'] * 1.5))
                    if not text_raster(c, width).save(path):
                        raise OSError('Unable to save the title image.')
                    c['path'] = path
        except OSError as exc:
            QMessageBox.warning(self, 'Title unavailable', str(exc))
            return
        self.project['clips'] = self.base + layers
        for c in self.base:
            if (c.get('window') or c.get('bed')) and c['path'] not in self.project['media']:
                self.project['media'].append(c['path'])
        self.idx = len(self.base) + self.selected if self.current() else -1
        for c in layers:
            if c['layer'] == 'image' and c['path'] not in self.project['media']:
                self.project['media'].append(c['path'])
        super().accept()

    def done(self, result):
        self.stop_preview()
        self.closed = True
        self.type_timer.stop()
        self.frame_timer.stop()
        if self.job:
            self.job.cancel = True
        super().done(result)
