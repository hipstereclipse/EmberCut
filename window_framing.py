"""Direct manipulation and precise controls for the view behind a window."""
from math import isfinite

from PySide6.QtCore import QEvent, QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QApplication, QHBoxLayout, QSlider, QWidget

from style import button, label, spin


class Framing(QWidget):
    changed = Signal()
    clicked = Signal(float, float)

    def __init__(self, *, sky=False):
        super().__init__()
        self.sky = sky
        self.keys = ('sky_zoom', 'sky_x', 'sky_y') if sky else ('view_zoom', 'view_x', 'view_y')
        self.start = self.preview = None
        self.dragging = False
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        row.addWidget(label('Sky zoom' if sky else 'View zoom', 'muted'))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName('Outdoor zoom')
        self.slider.setRange(40 if sky else 100, 400)
        self.slider.setMinimumWidth(30)
        self.slider.setValue(100)
        row.addWidget(self.slider, 1)
        self.zoom = spin(self.slider.minimum(), 400, 100, 5, 0, '%')
        self.zoom.setAccessibleName('Outdoor zoom percent')
        self.zoom.setFixedWidth(62)
        self.slider.valueChanged.connect(self.zoom.setValue)
        self.zoom.valueChanged.connect(self._zoom)
        self.slider.sliderReleased.connect(self.changed)
        row.addWidget(self.zoom)
        limit = 200 if sky else 100
        self.x, self.y = [spin(-limit, limit, 0, 1, 1, '%') for _ in range(2)]
        for text, direction, field in [('X', 'right', self.x), ('Y', 'down', self.y)]:
            row.addWidget(label(text, 'muted'))
            field.setFixedWidth(78)
            field.setAccessibleName('Outdoor position ' + text)
            field.setToolTip(f'Positive values move the view {direction}.')
            field.valueChanged.connect(self._offset)
            row.addWidget(field)
        self.reset = button('Reset view', self._reset, 'flat',
                            tip='Restore just the outdoor zoom and position')
        row.addWidget(self.reset)

    def _zoom(self, percent):
        self.slider.setValue(int(percent))
        self.changed.emit()

    def _offset(self, value):
        if value and self.preview and not self.sky and self.zoom.value() == 100:
            dx, dy = self._travel(100)
            if not (dx if self.sender() is self.x else dy):
                self.zoom.setValue(125)
                return
        self.changed.emit()

    def _reset(self):
        self.load({})
        self.changed.emit()

    def load(self, settings):
        """Restore controls silently. Old projects have no framing fields."""
        for field, key, default in zip((self.zoom, self.x, self.y), self.keys, (1, 0, 0)):
            value = settings.get(key, default)
            if type(value) not in (int, float) or (isinstance(value, float) and not isfinite(value)):
                value = default
            with QSignalBlocker(field):
                field.setValue(max(field.minimum(), min(field.maximum(), value * 100)))
        with QSignalBlocker(self.slider):
            self.slider.setValue(int(self.zoom.value()))

    def settings(self):
        return {key: round(field.value()/100, 3)
                for field, key, initial in zip((self.zoom, self.x, self.y), self.keys, (100, 0, 0))
                if field.value() != initial}

    def attach(self, widget, aperture_size=None, *, travel=None):
        """Travel is the signed screen distance per unit of stored pan."""
        self.preview = widget
        self.aperture_size = aperture_size
        self.travel = travel
        widget.installEventFilter(self)
        widget.setToolTip('Drag to move the outside view. Scroll to zoom.')
        self._cursor()

    def _cursor(self):
        if self.preview is not None:
            if self.isEnabled():
                self.preview.setCursor(Qt.ClosedHandCursor if self.start is not None else Qt.OpenHandCursor)
            else:
                self.preview.unsetCursor()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.EnabledChange:
            self.start = None
            self.dragging = False
            self._cursor()

    def _position(self, point):
        w, h = self.aperture_size()
        if w and h:
            x = (point.x() - self.preview.width()/2)/w
            y = (point.y() - self.preview.height()/2)/h
            if max(abs(x), abs(y)) <= .5:
                return x, y

    def _move(self, zoom, x, y):
        values = dict(zip(self.keys, (zoom/100, x/100, y/100)))
        self.load(values)
        self.changed.emit()

    def _travel(self, zoom):
        if self.travel:
            return self.travel(zoom / 100)
        scale = 1 if self.sky else (zoom/100 - 1)/2
        return tuple(size * scale for size in self.aperture_size())

    def eventFilter(self, widget, event):
        if not self.isEnabled() or self.isHidden():
            return False
        kind = event.type()
        if kind == QEvent.Wheel:
            point = self._position(event.position()) if self.sky else None
            if self.sky and point is None:
                return False
            ticks = event.angleDelta().y()/120
            old = self.zoom.value()
            zoom = max(self.slider.minimum(), min(400, round(old * 1.1**max(-30, min(30, ticks)))))
            if point:
                # Keep the sky direction under the pointer still while zooming.
                x, y = point
                self._move(zoom, 100*x + (self.x.value()-100*x)*zoom/old,
                           100*y + (self.y.value()-100*y)*zoom/old)
            else:
                self.zoom.setValue(zoom)
            event.accept()
            return True
        if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            if self.sky and self._position(event.position()) is None:
                return False
            self.start = event.position()
            self.origin = self.x.value(), self.y.value()
            self._cursor()
            return True
        if self.start is None:
            return False
        if kind == QEvent.MouseMove:
            delta = event.position() - self.start
            threshold = QApplication.startDragDistance()
            if not self.dragging and delta.manhattanLength() < threshold:
                return True
            zoom = self.zoom.value()
            dx, dy = self._travel(zoom)
            # A fitted photo cannot move past its edge. Give a first drag
            # some room without ever uncovering an empty strip of window.
            if not self.sky and zoom == 100 and (
                    (not dx and abs(delta.x()) >= threshold) or (not dy and abs(delta.y()) >= threshold)):
                zoom = 125
                dx, dy = self._travel(zoom)
            self.dragging = True
            x, y = self.origin
            self._move(zoom, x + 100*delta.x()/dx if dx else x,
                       y + 100*delta.y()/dy if dy else y)
            return True
        if kind == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            point = self._position(self.start) if self.sky else None
            self.start = None
            self._cursor()
            if self.dragging:
                self.dragging = False
                self.changed.emit()
            elif point:
                self.clicked.emit(*point)
            return True
        return False
