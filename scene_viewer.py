"""Direct selection in the editor's preview. Overlays never enter the video frame."""
from PySide6.QtCore import QPointF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

import fire_fit
import motion
from hearth_pick import hearth_target
from object_pick import layer_outline, pick_layer
from player import Monitor
import rug_ui
from style import ACCENT, Job
from util import mixed
from window_pick import pick_window, top_picture


class FireDrag:
    """Move only the live insert. Deltas refer to the original camera frame."""
    def __init__(self, project, seconds, index, mode, frame, start):
        self.clip = project['clips'][index]
        self.aspect = project['width']/project['height']
        self.mode, self.start, self.value = mode, start, None
        top = top_picture(project, seconds)
        linked = index in motion.camera_members(project['clips']).get(top, ())

        def uv(pos):
            x = (pos.x()-frame.x())/frame.width()
            y = (pos.y()-frame.y())/frame.height()
            if linked:
                return motion.camera_point(project, project['clips'][top], seconds, x, y)
            return x, y
        self.uv = uv

    def update(self, event, threshold):
        pos = event.position()
        if self.value is None and (pos-self.start).manhattanLength() < threshold:
            return
        u, v = self.uv(self.start)
        x, y = self.uv(pos)
        value = fire_fit.moved(self.clip, self.aspect, x-u, y-v)
        if value != self.value:
            self.value = value
            return value


class SceneMonitor(Monitor):
    objectClicked = Signal(int)
    windowClicked = Signal(int)
    hearthClicked = Signal(int, str)
    fireChanged = Signal(int, object)
    rugClicked = Signal(int)
    rugChanged = Signal(int, object)

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setAccessibleName('Scene preview')
        self.setAccessibleDescription('Click a window, mantel, fire or rug to edit it. Drag a fire or rug to move it.')
        self.drag = self.drag_job = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.hover = (-1, '')
        self.check = QTimer(self, interval=33, singleShot=True)
        self.check.timeout.connect(self.update_hover)

    @staticmethod
    def room_draft(project, seconds):
        """Draw one registered room on the still worker, without touching widgets."""
        from pathlib import Path
        import scenery
        if project.get('atmosphere') or project.get('adjustments') or any(
                c.get('keyframes') or c.get('framing') or c.get('color_grade') or c.get('animal_path')
                or c.get('motion_path') for c in project['clips']):
            return
        if project['width']*9 != project['height']*16:
            return
        active = [c for c in project['clips'] if not c.get('hidden') and
                  c['start'] <= seconds < c['start']+c['duration']]
        pictures = [c for c in active if c['track'].startswith('V')]
        if len(pictures) != 1:
            return
        base, = pictures
        scene = scenery.spec_for(base)
        if (not scene or not scene.fireplace or Path(base['path']) != scene.path
                or base.get('transition') or base.get('zoom', 1) != 1
                or base.get('motion') not in (None, 'None') or base.get('effect') not in (None, 'None')):
            return
        from scene_ui import _plate
        from scene_overlay import paint_layers
        data = scenery.settings(base)
        image = _plate(scene.path, 576)
        if (data['view'] != 'original' or scenery.weather_active(data)
                or data.get('aurora') and data['aurora_strength']):
            import scenery_native
            clock = base.get('offset', 0) + (seconds-base['start'])*base.get('speed', 1)
            motion = scenery_native.Preview(image, scene.index, data['seed'], data['view'])
            image = motion.frame(clock, data['strength'], data['atmosphere'], data['mode'],
                                 data['weather'], data['intensity'], data.get('aurora',0),
                                 data.get('aurora_strength',.72), framing=data,
                                 foreground_masks=base.get('foreground_masks'), mirror=bool(base.get('mirror')))
        if base.get('mirror'):
            image = image.mirrored(True, False)
        image = paint_layers(image, active, seconds, project.get('wind'),base)
        if project.get('color_grade'):
            import color_grade
            return color_grade.apply(image, project['color_grade'])
        return image

    def hit(self, position):
        frame = self.picture_rect()
        if self.frame.isNull() or frame.isEmpty():
            return -1, ''
        x = (position.x()-frame.x()) / frame.width()
        y = (position.y()-frame.y()) / frame.height()
        if not (0 <= x < 1 and 0 <= y < 1):
            return -1, ''
        project, seconds = self.studio.p, self.studio.t
        layer = pick_layer(project, seconds, x, y)
        if layer < 0:
            index = rug_ui.room_at(project, seconds)
            if index >= 0 and self.rug_mode(index, position) is not None:
                return index, 'rug'
        target = hearth_target(project, seconds, x, y, layer)
        if target[0] >= 0:
            return target
        if layer >= 0:
            return layer, 'object'
        window = pick_window(project, seconds, x, y)
        return (window, 'window') if window >= 0 else (-1, '')

    def rug_placement(self, index, value=None):
        model = self.studio.p
        clip = model['clips'][index]
        if value is not None:
            clip = dict(clip, rug=value)
        return rug_ui.Placement(clip, self.picture_rect(), model, self.studio.t)

    def rug_mode(self, index, position):
        return self.rug_placement(index).hit(position, self.hover == (index, 'rug'))

    def preview_drag(self):
        # The normal seek timer waits for the pointer to settle. Instead,
        # feed the shared room renderer one replaceable drag snapshot at a
        # time and leave the final full-resolution seek to the undo commit.
        if self.drag_job or not self.drag:
            return
        index, key, drag, project, seconds = self.drag
        if drag.value is None or self.studio.p is not project or self.studio.t != seconds:
            return
        draft = mixed(project)
        draft['clips'][index][key] = drag.value
        self.drag_request = self.drag, draft
        self.studio.previewing = True
        self.drag_job = Job(lambda _: SceneMonitor.room_draft(draft, seconds))
        self.drag_job.start(self.drag_ready, self.drag_ready)

    def drag_ready(self, image):
        request, draft = self.drag_request
        self.drag_job = self.drag_request = None
        index, key, drag, project, seconds = request
        if request is self.drag and self.studio.p is project and self.studio.t == seconds:
            if image is None or isinstance(image, str):
                # Crops, transitions and effects need the full player graph.
                self.studio.preview_edit(key, drag.value, index)
                return
            self.draw(image)
            if draft['clips'][index][key] == drag.value:
                return
        self.preview_drag()

    def clear_hover(self):
        self.check.stop()
        self.hover = (-1, '')
        self.setToolTip('')
        self.unsetCursor()
        self.update()

    def leaveEvent(self, event):
        self.clear_hover()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag:
            index, key, drag, project, seconds = self.drag
            if self.studio.p is not project or seconds != self.studio.t:
                self.drag = None
                self.clear_hover()
                return
            value = drag.update(event, self.drag_threshold(drag))
            if value is not None:
                self.preview_drag()
                self.update()
            return
        self.position = event.position()
        if not self.check.isActive():
            self.check.start()

    def update_hover(self):
        target = self.hit(self.position)
        if target[1] == 'rug':
            place = self.rug_placement(target[0])
            self.setCursor(place.cursor(place.hit(self.position)))
        if self.hover != target:
            self.hover = target
            if target[1] != 'rug':
                self.setCursor(Qt.PointingHandCursor if target[0] >= 0 else Qt.ArrowCursor)
            self.setToolTip({'rug': 'Drag to move · Click for rug designs and placement',
                             'fire': 'Drag to move the fire · Click to edit its edges and sound',
                             'logs': 'Drag to move the fire · Click to change logs'}.get(target[1], ''))
            self.update()

    @staticmethod
    def drag_threshold(drag):
        return QApplication.startDragDistance() if drag.mode in ('move', 'fire', 'logs') else 1

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        index, mode = self.hit(event.position())
        if mode in ('rug', 'fire', 'logs'):
            self.studio.stop()
            project, seconds = self.studio.p, self.studio.t
            if mode == 'rug':
                key = 'rug'
                grip = self.rug_mode(index, event.position())
                drag = rug_ui.Drag(self.rug_placement(index), grip, event.position())
                cursor = drag.placement.cursor(grip)
            else:
                key = 'fire_fit'
                drag = FireDrag(project, seconds, index, mode, self.picture_rect(), event.position())
                cursor = Qt.ClosedHandCursor
            self.drag = index, key, drag, project, seconds
            self.clear_hover()
            self.setCursor(cursor)
            return
        self.clear_hover()
        if mode == 'object':
            self.objectClicked.emit(index)
        elif mode == 'window':
            self.windowClicked.emit(index)
        elif mode:
            self.hearthClicked.emit(index, mode)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or not self.drag:
            return super().mouseReleaseEvent(event)
        index, key, drag, project, seconds = self.drag
        self.drag = None
        self.clear_hover()
        if self.studio.p is not project or seconds != self.studio.t:
            return
        drag.update(event, self.drag_threshold(drag))
        if key == 'fire_fit':
            if drag.value is None:
                self.hearthClicked.emit(index, drag.mode)
            elif drag.value == drag.clip.get('fire_fit', {}):
                self.studio.seek(seconds)
            else:
                self.fireChanged.emit(index, drag.value)
        elif drag.value is not None:
            self.rugChanged.emit(index, drag.value)
        elif drag.mode == 'move':
            self.rugClicked.emit(index)

    def keyPressEvent(self, event):
        if self.drag and event.key() == Qt.Key_Escape:
            _, _, drag, project, seconds = self.drag
            self.drag = None
            self.clear_hover()
            if drag.value is not None and self.studio.p is project and seconds == self.studio.t:
                self.studio.seek(seconds)
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.frame.isNull() or self.studio.player.stream:
            return
        index, mode = self.hover
        if self.drag:
            index, key, drag, project, seconds = self.drag
            if key == 'rug' and self.studio.p is project and seconds == self.studio.t:
                self.rug_placement(index, drag.value).draw(self)
            return
        if mode == 'rug':
            self.rug_placement(index).draw(self)
            return
        idx = index if mode else self.studio.idx
        caption = {'window':'Change outside view', 'fire':'Drag to move · Click for fire settings', 'logs':'Drag to move · Click for logs',
                   'mantel':'Change mantel'}.get(mode)
        outline = () if caption else layer_outline(self.studio.p, self.studio.t, idx)
        if not outline and not caption:
            return
        rect = self.picture_rect()
        with QPainter(self) as painter:
            painter.setClipRect(rect)
            if outline:
                shape = QPolygonF([QPointF(rect.x()+x*rect.width(), rect.y()+y*rect.height())
                                   for x, y in outline])
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(QPen(QColor(0, 0, 0, 140), 3))
                painter.drawPolygon(shape)
                color = ACCENT if idx == self.studio.idx else '#fff0df'
                painter.setPen(QPen(QColor(color), 1.5))
                painter.drawPolygon(shape)
            if caption:
                pill = painter.fontMetrics().boundingRect(caption).adjusted(-11, -5, 11, 5)
                pill.moveCenter(rect.center())
                pill.moveBottom(rect.bottom()-10)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(20, 21, 25, 225))
                painter.drawRoundedRect(pill, 6, 6)
                painter.setPen(QColor(ACCENT))
                painter.drawText(pill, Qt.AlignCenter, caption)


class ReviewBar(QWidget):
    """A frame-aligned seek strip for reviewing footage with the timeline hidden."""
    seek = Signal(float)
    inset = 7

    def __init__(self):
        super().__init__()
        self.duration = 0
        self.position = 0
        self.fps = 24
        self.setAccessibleName('Review playhead')
        self.setToolTip('Click or drag to seek. Use Left and Right to step a frame.')
        self.setFixedHeight(19)
        self.setCursor(Qt.PointingHandCursor)
        self.hide()

    def load(self, duration, fps, markers):
        self.duration, self.fps = duration, fps
        self.markers = [t for t in markers if 0 <= t <= duration]
        self.setEnabled(duration > 0)
        self.update()

    def playhead(self, seconds):
        self.position = seconds
        if self.isVisible():
            self.update()

    def scrub(self, x):
        from math import ceil
        span = max(1, self.width()-2*self.inset)
        fraction = min(1, max(0, (x-self.inset)/span))
        last = max(0, ceil(self.duration*self.fps-1e-7)-1)
        frame = min(last, round(self.duration*self.fps*fraction))
        if frame != round(self.position*self.fps):
            self.seek.emit(frame/self.fps)

    def mousePressEvent(self, event):
        if event.button()==Qt.LeftButton:
            self.scrub(event.position().x())
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.scrub(event.position().x())

    def paintEvent(self, event):
        span = self.width()-2*self.inset
        mid = self.height()//2
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor('#464955'), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(self.inset, mid, self.width()-self.inset, mid)
            if self.duration <= 0:
                return
            scale = span/self.duration
            x = self.inset+round(min(self.duration, self.position)*scale)
            p.setPen(QPen(QColor(ACCENT), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(self.inset, mid, x, mid)
            p.setPen(QPen(QColor('#fff1ce'), 2))
            for t in self.markers:
                at = self.inset+round(t*scale)
                p.drawLine(at, mid-4, at, mid+4)
            p.setBrush(QColor(ACCENT))
            p.setPen(QColor('#17191e'))
            p.drawEllipse(QPointF(x, mid), 6., 6.)
