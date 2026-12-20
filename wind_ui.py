"""Scene-wide wind with a signed, smooth envelope on the project clock."""
from copy import deepcopy

from PySide6.QtCore import QEvent, QPointF, QRectF, QSignalBlocker, QTime, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSlider, QTimeEdit, QVBoxLayout, QWidget

import style


PRESETS = {
    'Still': (0, 0, 4),
    '← Breeze': (-.25, .12, 5),
    'Breeze →': (.25, .12, 5),
    'Squall': (.53, .76, 1.7),
}
MAX_KEYS = 32


def strength_at(data, t):
    keys = data['keys']
    if not keys:
        return data['strength']
    if t <= keys[0][0]:
        return keys[0][1]
    for (a, v), (b, w) in zip(keys, keys[1:]):
        if t < b:
            u = (t-a)/(b-a)
            return v + (w-v)*u*u*(3-2*u)
    return keys[-1][1]


class _Curve(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.drag = None
        self.setFixedHeight(108)
        self.setAccessibleName('Wind direction over time')
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip('Click to seek. Drag a point to change its time and strength. '
                        'The blue band shows the range of gusts around the orange curve.')

    def plot(self):
        return QRectF(self.rect()).adjusted(41, 11, -12, -26)

    def point(self, t, strength):
        r = self.plot()
        return QPointF(r.left() + r.width()*t/self.editor.duration,
                       r.center().y() - r.height()*strength*.5)

    def paintEvent(self, event):
        e, r = self.editor, self.plot()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#111318'))
        p.drawRoundedRect(self.rect(), 6, 6)
        font = p.font()
        font.setPixelSize(11)
        p.setFont(font)
        for i in range(5):
            t = e.duration * i/4
            x = self.point(t, 0).x()
            p.setPen(QColor('#2c3039'))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            if i % 2 == 0:
                if e.duration < 10:
                    text = f'{t:.2f}s'
                else:
                    text = style.stamp(round(t))[3 if e.duration < 3600 else 0:]
                width = p.fontMetrics().horizontalAdvance(text)
                p.setPen(QColor('#9aa0ac'))
                p.drawText(QPointF(min(x-width/2, self.width()-width-6), self.height()-6), text)
        for value, text in [(1, 'Right'), (0, 'Still'), (-1, 'Left')]:
            y = self.point(0, value).y()
            p.setPen(QColor('#afb4c2'))
            p.drawText(QPointF(6, y+4), text)
            p.setPen(QColor('#454955' if value == 0 else '#2c3039'))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))

        # Horizontal Bezier tangents at thirds give the renderer's smoothstep.
        points = [self.point(*key) for key in e.keys]
        path = QPainterPath(self.point(0, strength_at(e.data, 0)))
        for pt in points:
            prev = path.currentPosition()
            delta = QPointF((pt.x()-prev.x())/3, 0)
            path.cubicTo(prev+delta, pt-delta, pt)
        path.lineTo(self.point(e.duration, strength_at(e.data, e.duration)))
        fill = QPainterPath(path)
        fill.lineTo(self.point(e.duration, 0))
        fill.lineTo(self.point(0, 0))
        shade = QLinearGradient(r.topLeft(), r.bottomLeft())
        shade.setColorAt(0, QColor('#70e8c495'))
        shade.setColorAt(.5, QColor('#14e8c495'))
        shade.setColorAt(1, QColor('#70e8c495'))
        p.fillPath(fill, shade)
        if e.data['gust']:
            half = e.data['gust']*r.height()/2
            band = path.translated(0, -half)
            band.connectPath(path.toReversed().translated(0, half))
            p.save()
            p.setClipRect(r)
            p.fillPath(band, QColor('#305dbee4'))
            p.restore()
        p.strokePath(path, QPen(QColor(style.ACCENT), 2))
        cursor = self.point(e.seconds, e.strength)
        p.setPen(QPen(QColor('#d9deeb'), 1))
        p.drawLine(QPointF(cursor.x(), r.top()-5), QPointF(cursor.x(), r.bottom()+5))
        p.setBrush(QColor('#f2d1a8'))
        p.setPen(QPen(QColor('#221b19'), 1.5))
        for pt in points:
            p.drawEllipse(pt, 4, 4)
        p.setBrush(QColor(style.ACCENT))
        p.setPen(QPen(QColor('white'), 1.5))
        radius = 5 if e.selected is not None else 3
        p.drawEllipse(cursor, radius, radius)
        p.end()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = event.position()
        distances = [(self.point(*key) - pos).manhattanLength() for key in self.editor.keys]
        if distances and min(distances) <= 10:
            index = distances.index(min(distances))
            self.drag = index
            self.editor.jump(self.editor.keys[index][0])
        else:
            self.drag = None
            self.scrub(pos)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.scrub(event.position())

    def scrub(self, pos):
        r = self.plot()
        t = self.editor.duration*(pos.x()-r.left())/r.width()
        if self.drag is None:
            self.editor.jump(t)
        else:
            strength = round(2*(r.center().y()-pos.y())/r.height(), 2)
            self.editor.move_key(self.drag, t, min(1, max(-1, strength)))


class WindEditor(QWidget):
    changed = Signal()
    seek = Signal(float)

    def __init__(self, settings, duration, seconds):
        super().__init__()
        self.data = deepcopy(settings)
        self.keys = self.data['keys']
        self.duration = max(.001, duration)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        def row():
            widget, bar = style.box(True, gap=5)
            layout.addWidget(widget)
            return bar

        bar = row()
        symbol = style.label('')
        symbol.setPixmap(style.icon('Wind', style.ACCENT).pixmap(18, 18))
        bar.addWidget(symbol)
        bar.addWidget(style.label('Scene wind', 'title'))
        bar.addStretch()
        bar.addWidget(style.label('Shared by all simulated fires', 'hint'))
        bar = row()
        self.presets = {}
        for name, values in PRESETS.items():
            button = style.button(name, lambda v=values: self.preset(*v), 'flat',
                                  tip='Set strength here and gusts for the whole scene.')
            button.setCheckable(True)
            self.presets[name] = button
            bar.addWidget(button, 1)
        bar = row()
        bar.addWidget(style.label('Strength'))
        self.direction = QSlider(Qt.Horizontal)
        self.direction.setRange(-100, 100)
        self.direction.setAccessibleName('Wind strength, left to right')
        self.direction.valueChanged.connect(lambda value: self.set_strength(value/100))
        bar.addWidget(self.direction, 1)
        self.readout = style.label('', 'time')
        self.readout.setFixedWidth(78)
        self.readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        bar.addWidget(self.readout)
        bar = row()
        bar.addWidget(style.label('Gusts'))
        self.gust = QSlider(Qt.Horizontal)
        self.gust.setRange(0, 100)
        self.gust.setAccessibleName('Gust amount')
        self.gust.valueChanged.connect(lambda value: self.adjust('gust', value/100))
        bar.addWidget(self.gust, 1)
        self.amount = style.label('', 'hint')
        self.amount.setFixedWidth(36)
        bar.addWidget(self.amount)
        bar.addWidget(style.label('Interval', 'hint'))
        self.period = style.spin(.5, 30, self.data['period'], .1, 1, ' s')
        self.period.setAccessibleName('Gust interval in seconds')
        self.period.valueChanged.connect(lambda value: self.adjust('period', value))
        bar.addWidget(self.period)
        bar = row()
        self.count = style.label('', 'section')
        bar.addWidget(self.count)
        bar.addStretch()
        bar.addWidget(style.label('Click to seek  ·  Drag points to edit', 'hint'))
        self.curve = _Curve(self)
        layout.addWidget(self.curve)
        bar = row()
        self.previous = style.tool('prev', 'Previous keyframe', lambda: self.jump(self.before[-1]))
        self.next = style.tool('next', 'Next keyframe', lambda: self.jump(self.after[0]))
        self.time = QTimeEdit()
        self.time.setDisplayFormat('HH:mm:ss.zzz')
        self.time.setAccessibleName('Playhead or selected keyframe time')
        self.time.setToolTip('Edit the selected keyframe’s time or seek to a precise moment.')
        self.time.setKeyboardTracking(False)
        self.time.setButtonSymbols(QTimeEdit.NoButtons)
        self.time.setAlignment(Qt.AlignCenter)
        self.time.timeChanged.connect(self.retime)
        self.time.installEventFilter(self)
        self.add = style.button('Add key', self.add_key, 'ai', 'plus',
                                tip='Insert a keyframe at the playhead.')
        self.remove = style.tool('bin', 'Delete selected keyframe', self.delete_key)
        for widget in (self.previous, self.time, self.next, self.add, self.remove):
            bar.addWidget(widget, int(widget is self.time))
        self.tip = style.label('', 'hint')
        self.tip.setWordWrap(True)
        layout.addWidget(self.tip)
        self.set_time(seconds)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.FocusIn and event.reason() in (Qt.MouseFocusReason, Qt.TabFocusReason):
            self.seek.emit(self.seconds)
        return super().eventFilter(obj, event)

    def settings(self):
        return deepcopy(self.data)

    def set_time(self, seconds):
        self.seconds = min(self.duration, max(0, seconds))
        self.strength = strength_at(self.data, self.seconds)
        ms = round(self.seconds*1000)
        self.before = [t for t, _ in self.keys if round(t*1000) < ms]
        self.after = [t for t, _ in self.keys if round(t*1000) > ms]
        self.selected = next((i for i, (t, _) in enumerate(self.keys) if round(t*1000) == ms), None)
        keyed = self.selected is not None
        full = len(self.keys) == MAX_KEYS and not keyed
        self.previous.setEnabled(bool(self.before))
        self.next.setEnabled(bool(self.after))
        self.remove.setEnabled(keyed)
        self.add.setEnabled(not keyed and not full)
        self.direction.setEnabled(not full)
        with (QSignalBlocker(self.time), QSignalBlocker(self.direction),
              QSignalBlocker(self.gust), QSignalBlocker(self.period)):
            self.time.setTime(QTime.fromMSecsSinceStartOfDay(min(ms, 86399999)))
            value = round(self.strength*100)
            self.direction.setValue(value)
            self.gust.setValue(round(self.data['gust']*100))
            self.period.setValue(self.data['period'])
        self.period.setEnabled(bool(self.data['gust']))
        self.amount.setText(f'{self.gust.value()}%')
        direction = 'left' if value < 0 else 'right'
        self.readout.setText(f'{abs(value)}% {direction}' if value else 'Still')
        for name, button in self.presets.items():
            button.setEnabled(not full)
            button.setChecked(PRESETS[name] == (self.strength, self.data['gust'], self.data['period']))
        self.count.setText(f'KEYFRAMES  {len(self.keys)}')
        if keyed:
            hint = f'Key {self.selected+1} of {len(self.keys)} selected. Edit its time or strength.'
        elif full:
            hint = '32 keys used. Select a point to edit or delete it.'
        elif self.keys:
            hint = 'Changing strength adds a key here. Gusts apply throughout.'
        else:
            hint = 'Add keyframes to vary wind strength over time.'
        self.tip.setText(hint)
        self.curve.update()

    def jump(self, seconds):
        self.set_time(seconds)
        self.seek.emit(self.seconds)

    def adjust(self, name, value):
        self.data[name] = value
        self.set_time(self.seconds)
        self.changed.emit()

    def preset(self, value, gust, period):
        self.data.update(gust=gust, period=period)
        self.set_strength(value)

    def set_strength(self, value):
        if self.keys:
            if self.selected is None:
                self.add_key(value)
            else:
                self.move_key(self.selected, self.seconds, value)
        else:
            self.adjust('strength', value)

    def add_key(self, value=None):
        if self.selected is not None or len(self.keys) >= MAX_KEYS:
            return
        t = round(self.seconds, 3)
        self.keys.insert(len(self.before), [t, self.strength if value is None else value])
        self.jump(t)
        self.changed.emit()

    def delete_key(self):
        if self.selected is not None:
            self.keys.pop(self.selected)
            self.jump(self.seconds)
            self.changed.emit()

    def retime(self, time):
        t = time.msecsSinceStartOfDay()/1000
        if self.selected is None:
            self.jump(t)
        else:
            self.move_key(self.selected, t, self.keys[self.selected][1])

    def move_key(self, index, seconds, value):
        # Leave at least one millisecond between adjacent keys during a drag.
        lo = self.keys[index-1][0]+.001 if index else 0
        hi = self.keys[index+1][0]-.001 if index+1 < len(self.keys) else self.duration
        t = round(min(hi, max(lo, seconds)), 3)
        self.keys[index] = [t, value]
        self.jump(t)
        self.changed.emit()
