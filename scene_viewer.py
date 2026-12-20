"""Direct selection in the editor's preview. Overlays never enter the video frame."""
from PySide6.QtCore import QPointF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF

from hearth_pick import hearth_target
from object_pick import layer_outline, pick_layer
from player import Monitor
from style import ACCENT
from window_pick import pick_window


class SceneMonitor(Monitor):
    objectClicked = Signal(int)
    windowClicked = Signal(int)
    hearthClicked = Signal(int, str)

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setAccessibleName('Scene preview')
        self.setAccessibleDescription('Click an object to select it. Click a window, mantel or fire to preview changes.')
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
        if data['view'] != 'original':
            import scenery_native
            clock = base.get('offset', 0) + (seconds-base['start'])*base.get('speed', 1)
            motion = scenery_native.Preview(image, scene.index, data['seed'], data['view'])
            image = motion.frame(clock, data['strength'], data['atmosphere'], data['mode'],
                                 data['weather'], data['intensity'], data.get('aurora',0),
                                 data.get('aurora_strength',.72))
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
        target = hearth_target(project, seconds, x, y, layer)
        if target[0] >= 0:
            return target
        if layer >= 0:
            return layer, 'object'
        window = pick_window(project, seconds, x, y)
        return (window, 'window') if window >= 0 else (-1, '')

    def clear_hover(self):
        self.check.stop()
        self.hover = (-1, '')
        self.unsetCursor()
        self.update()

    def leaveEvent(self, event):
        self.clear_hover()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        self.position = event.position()
        if not self.check.isActive():
            self.check.start()

    def update_hover(self):
        target = self.hit(self.position)
        if self.hover != target:
            self.hover = target
            self.setCursor(Qt.PointingHandCursor if target[0] >= 0 else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        index, mode = self.hit(event.position())
        self.clear_hover()
        if mode == 'object':
            self.objectClicked.emit(index)
        elif mode == 'window':
            self.windowClicked.emit(index)
        elif mode:
            self.hearthClicked.emit(index, mode)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.frame.isNull() or self.studio.player.stream:
            return
        index, mode = self.hover
        idx = index if mode else self.studio.idx
        caption = {'window':'Change outside view', 'fire':'Adjust fire and sound', 'logs':'Change logs',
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
