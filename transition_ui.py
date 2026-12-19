"""Preview an edit around a single cut before committing it to the timeline."""
from math import ceil, sqrt
from queue import Empty

from PySide6.QtCore import QPointF, QRectF, QSize, QSignalBlocker, QTimer, Qt
from PySide6.QtGui import (QColor, QIcon, QImage, QLinearGradient, QPainter, QPen,
                           QPixmap, QPolygonF, QRadialGradient, QShortcut)
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QSizePolicy, QSlider,
                               QVBoxLayout, QWidget)

import player
import style
import transition_fx as fx
import transitions
import util
from controls import clip_title


def _swatch(kind):
    """Use the same two shot colours as the preview strip."""
    a, b = '#ffad73', '#73b6ff'
    stops = {
        'dissolve': (a, '#e0c0cf', b),
        'dip': (a, '#100e14', b),
        'burn': (a, '#ce4021', '#ff8d28', '#fffbba', b),
        'luma': (a, '#ffeedc', '#455473', b),
        'focus': (a, '#dc83aa', '#ffdabe', '#8599cf', b),
        'whip': (a, '#ea915e', a, b, '#4b76a6', b),
        'zoom': (a, '#de8783', '#74527e', b),
        'push': (a, b),
        'wipe': (a, a, '#eacbcf', b, b),
        'iris': (b, b, '#ffeedc', a, a),
        'prism': (a, '#ff8684', '#fff6c1', '#95eddf', b),
        'ripple': (b, '#9c94bc', b, '#ffeedc', a, '#bf7371', a),
    }[kind]
    paint = (QRadialGradient(22, 12, 21) if kind in ('zoom', 'focus', 'iris', 'ripple')
             else QLinearGradient(0, 0, 44, 20 if kind in ('luma', 'burn', 'prism') else 0))
    for i, color in enumerate(stops):
        position = (.499, .501)[i] if kind == 'push' else i/(len(stops)-1)
        paint.setColorAt(position, QColor(color))
    pixmap = QPixmap(96, 48)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(paint)
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(QRectF(0, 0, 44, 24), 4, 4)
    painter.end()
    return QIcon(pixmap)


class _Strip(QSlider):
    """Show the two shots and the exact overlap inside the preview loop."""
    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.setFixedHeight(30)
        self.setAccessibleName('Preview frame')
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip('Drag to inspect a frame. Use the arrow keys to step.')
        self.edges = (.5, .5)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        x, y = (u*w for u in self.edges)
        p.fillRect(0, 5, w, 20, QColor('#3a6291'))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#995634'))
        p.drawPolygon(QPolygonF([QPointF(0, 5), QPointF(y, 5), QPointF(x, 25), QPointF(0, 25)]))
        p.setPen(QPen(QColor('#ffdbba'), 1.2))
        p.drawLine(QPointF(x, 25), QPointF(y, 5))
        p.drawLine(QPointF(x, 5), QPointF(y, 25))
        p.setPen(QPen(QColor('#fff9f6'), 2))
        pos = 1 + round((w-2)*self.value()/max(1, self.maximum()))
        p.drawLine(pos, 2, pos, 28)
        p.end()

    def mousePressEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.setFocus()
            self.setValue(round(event.position().x()/max(1, self.width()-1)*self.maximum()))

    mouseMoveEvent = mousePressEvent


class _Preview(QWidget):
    """Decode the requested range once, then scrub or replay it from memory."""
    def __init__(self):
        super().__init__()
        self.frames = []
        self.stream = None
        self.playing = True
        self.delay = QTimer(self, interval=130, singleShot=True)
        self.delay.timeout.connect(self.start)
        self.timer = QTimer(self, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.screen = player.Monitor()
        self.screen.setMinimumSize(360, 202)
        self.screen.setAccessibleName('Video transition preview')
        v.addWidget(self.screen, 1)
        controls, row = style.box(True, gap=4)
        v.addWidget(controls)
        self.toggle = style.tool('pause', 'Pause preview', lambda: self.play(not self.playing))
        QShortcut(Qt.Key_Space, self, activated=self.toggle.click)
        self.replay = style.tool('loop', 'Replay preview', self.restart)
        row.addWidget(self.toggle)
        row.addWidget(self.replay)
        self.strip = _Strip()
        self.strip.valueChanged.connect(self.scrub)
        row.addWidget(self.strip, 1)
        row.addSpacing(5)
        self.status = style.label('', 'time')
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setMinimumWidth(100)
        row.addWidget(self.status)

    def load(self, draft, join):
        position = self.strip.value()/max(1, self.strip.maximum())
        self.stop()
        fps = draft['fps']
        # Include a little context without crossing another cut. Keep the
        # original frame clock even when the cut is between two frames.
        a, b = (draft['clips'][i] for i in (join.left, join.right))
        radius = join.half + .5
        first = ceil(max(a['start'], join.cut-radius)*fps - 1e-7)
        end = ceil(min(b['start']+b['duration'], join.cut+radius)*fps - 1e-7)
        self.begin, self.duration = first/fps, (end-first)/fps
        self.strip.edges = tuple((join.cut+t-self.begin)/self.duration for t in (-join.half, join.half))
        with QSignalBlocker(self.strip):
            self.strip.setRange(0, end-first-1)
            # A paused preview stays at the same point for comparisons.
            self.cursor = 0 if self.playing else round(position * self.strip.maximum())
            self.strip.setValue(self.cursor)
        self.strip.update()
        # Limit the RGB loop to about 80 MiB, including at 60 fps.
        self.project = util.mixed(draft)
        w, h = draft['width'], draft['height']
        scale = min(1., 704/max(w, h), sqrt(80*1024**2 / (3*w*h*(end-first))))
        self.project.update(width=max(2, 2*round(w*scale/2)), height=max(2, 2*round(h*scale/2)))
        for i in (join.left, join.right):
            self.project['clips'][i]['hidden'] = False
        self.status.setText('Loading…')
        self.status.setToolTip('')
        self.replay.setEnabled(False)
        self.toggle.setEnabled(False)
        self.strip.setEnabled(False)
        if self.isVisible():
            self.delay.start()

    def showEvent(self, event):
        super().showEvent(event)
        self.delay.start()

    def hideEvent(self, event):
        self.stop()
        super().hideEvent(event)

    def start(self):
        self.stream = player.Stream(self.project, self.begin, duration=self.duration, silent=True)
        self.destroyed.connect(self.stream.cancel.set)
        self.stream.start()
        self.timer.start(round(1000/self.project['fps']))

    def stop(self):
        self.delay.stop()
        self.timer.stop()
        if self.stream:
            self.stream.cancel.set()
            self.destroyed.disconnect(self.stream.cancel.set)
            self.stream = None
        self.frames.clear()

    def play(self, enabled):
        self.playing = enabled
        self.toggle.setIcon(style.icon('pause' if enabled else 'play'))
        title = 'Pause preview' if enabled else 'Resume preview'
        self.toggle.setToolTip(title)
        self.toggle.setAccessibleName(title)
        if enabled:
            self.timer.start()
        else:
            self.cursor = self.strip.value()

    def restart(self):
        self.cursor = 0
        self.play(True)

    def scrub(self, frame):
        self.play(False)
        self.cursor = frame
        self.tick()

    def tick(self):
        s = self.stream
        if not s:
            return
        try:
            while True:
                self.frames.append(s.frames.get_nowait())
        except Empty:
            pass
        if s.error or (s.finished and not self.frames):
            self.stop()
            self.status.setText('Preview failed')
            self.status.setToolTip(s.error or 'No frames returned.')
            self.screen.draw(QImage())
            self.toggle.setEnabled(False)
            self.replay.setEnabled(False)
            self.strip.setEnabled(False)
            return
        if self.cursor >= len(self.frames):
            if not s.finished:
                return
            self.cursor = 0
        if not self.toggle.isEnabled():
            self.toggle.setEnabled(True)
            self.replay.setEnabled(True)
            self.strip.setEnabled(True)
        if self.screen.frame is not self.frames[self.cursor]:
            self.screen.draw(self.frames[self.cursor])
        with QSignalBlocker(self.strip):
            self.strip.setValue(self.cursor)
        self.status.setText(style.stamp(self.begin+self.cursor/self.project['fps'], self.project['fps']))
        if self.playing:
            self.cursor += 1
        elif s.finished:
            self.timer.stop()


class TransitionDialog(QDialog):
    def __init__(self, parent, project, index):
        super().__init__(parent)
        self.original, self.index = project, index
        edits = transitions.joins(project)
        self.join = edits[index]
        self.fps = project['fps']
        saved = self.join.settings or dict(kind='dissolve', curve='smooth', direction='left',
                                           duration=min(1., self.join.maximum), audio=True)
        a, b = (project['clips'][i] for i in (index, self.join.right))
        lane = a['track']
        self.setWindowTitle('Video transition  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 15, 18, 15)
        root.setSpacing(12)
        header, row = style.box(True, gap=10)
        root.addWidget(header)
        row.addWidget(style.label('Video transition', 'head'))
        row.addWidget(style.label(lane, 'badge'))
        row.addWidget(style.label('Cut at '+style.stamp(self.join.cut, self.fps), 'muted'))
        row.addStretch()
        row.addWidget(style.label('Silent preview', 'hint'))
        body, columns = style.box(True, gap=14)
        root.addWidget(body, 1)
        effects, stack = style.box(margin=8, gap=2, style='panel')
        columns.addWidget(effects)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for kind, title in fx.STYLES.items():
            button = style.button(title, style='flat')
            button.setCheckable(True)
            button.setChecked(kind == saved['kind'])
            button.setIcon(_swatch(kind))
            button.setIconSize(QSize(48, 24))
            button.setStyleSheet('text-align:left; padding:6px 9px')
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            self.group.addButton(button)
            self.buttons[kind] = button
            stack.addWidget(button, 1)
        controls, v = style.box(gap=9)
        columns.addWidget(controls, 1)
        pair, row = style.box(True, gap=10)
        v.addWidget(pair)
        for clip, color in ((a, '#ffad73'), (b, '#73b6ff')):
            if clip is b:
                row.addWidget(style.label('→', 'title'))
            name = clip_title(dict(name=clip.get('name', 'Untitled'), path=str(clip.get('path', ''))))
            name.setStyleSheet('color:'+color)
            name.setAlignment(Qt.AlignCenter)
            row.addWidget(name, 1)
        self.preview = _Preview()
        v.addWidget(self.preview, 1)
        panel, fields = style.box(margin=12, gap=9, style='panel')
        v.addWidget(panel)
        timing, row = style.box(True, gap=10)
        fields.addWidget(timing)
        row.addWidget(style.label('Duration', 'muted'))
        self.frames = QSlider(Qt.Horizontal)
        self.frames.setAccessibleName('Transition duration in frames')
        self.frames.setRange(2, round(self.fps*self.join.maximum))
        row.addWidget(self.frames, 1)
        self.count = style.label('', 'hint')
        self.count.setMinimumWidth(70)
        row.addWidget(self.count)
        self.seconds = saved['duration']
        self.duration = style.spin(2/self.fps, self.join.maximum, self.seconds, .1, 3, ' s')
        self.duration.setAccessibleName('Transition duration')
        row.addWidget(self.duration)
        options, row = style.box(True, gap=10)
        fields.addWidget(options)
        row.addWidget(style.label('Easing', 'muted'))
        self.curve = style.combo(list(fx.CURVES.values()), fx.CURVES[saved['curve']])
        self.curve.setAccessibleName('Easing')
        row.addWidget(self.curve, 1)
        row.addSpacing(10)
        row.addWidget(style.label('Direction', 'muted'))
        self.direction = style.combo(list(fx.DIRECTIONS.values()), fx.DIRECTIONS[saved['direction']])
        self.direction.setAccessibleName('Direction')
        self.direction.setStyleSheet('QComboBox:disabled {color:#737682; background:#1c1e23;}')
        row.addWidget(self.direction, 1)
        sound, row = style.box(True, gap=10)
        fields.addWidget(sound)
        self.audio = QCheckBox('Crossfade audio')
        self.audio.setChecked(saved['audio'])
        row.addWidget(self.audio)
        row.addWidget(style.label('Clip sound and matching ambience', 'hint'), 1)
        footer, row = style.box(True, gap=9)
        root.addWidget(footer)
        total = sum(project['clips'][i]['track'] == lane for i in edits)
        self.all_on_lane = QCheckBox(f'Apply to all {total} cuts on {lane}')
        self.all_on_lane.setToolTip('Replace transitions on this track. Short clips limit the duration.')
        self.all_on_lane.setVisible(total > 1)
        row.addWidget(self.all_on_lane)
        row.addStretch()
        self.remove = style.button('Remove transition', self.clear, 'flat', 'bin')
        self.remove.setVisible(bool(self.join.settings))
        self.all_on_lane.toggled.connect(lambda all_cuts: self.remove.setText(
            'Remove all on '+lane if all_cuts else 'Remove transition'))
        row.addWidget(self.remove)
        row.addWidget(style.button('Cancel', self.reject))
        self.apply = style.button('Apply transition', self.accept, 'accent')
        row.addWidget(self.apply)
        self.group.buttonToggled.connect(lambda _, checked: self.update_preview() if checked else None)
        self.duration.valueChanged.connect(self.set_duration)
        self.frames.valueChanged.connect(lambda n: self.set_duration(n/self.fps))
        self.curve.currentIndexChanged.connect(self.update_preview)
        self.direction.currentIndexChanged.connect(self.update_preview)
        area = self.screen().availableGeometry()
        self.resize(min(962, area.width()-24), min(660, area.height()-52))
        self.update_preview()

    def set_duration(self, value):
        # The slider sets exact frame times. Round only the spin-box display.
        self.seconds = min(self.join.maximum, max(2/self.fps, value))
        with QSignalBlocker(self.duration):
            self.duration.setValue(self.seconds)
        self.update_preview()

    def settings(self):
        kind = next(k for k, button in self.buttons.items() if button.isChecked())
        return dict(kind=kind, duration=self.seconds,
                    curve=list(fx.CURVES)[self.curve.currentIndex()],
                    direction=list(fx.DIRECTIONS)[self.direction.currentIndex()], audio=self.audio.isChecked())

    def update_preview(self):
        data = self.settings()
        self.direction.setEnabled(data['kind'] in fx.DIRECTIONAL)
        frames = round(data['duration']*self.fps)
        with QSignalBlocker(self.frames):
            self.frames.setValue(frames)
        self.count.setText(f'{frames} frames')
        draft = transitions.apply(self.original, self.index, data)
        self.preview.load(draft, transitions.joins(draft)[self.index])

    def clear(self):
        self.project = transitions.apply(self.original, self.index, None, self.all_on_lane.isChecked())
        super().accept()

    def accept(self):
        self.project = transitions.apply(self.original, self.index, self.settings(), self.all_on_lane.isChecked())
        super().accept()

    def done(self, result):
        self.preview.stop()
        super().done(result)
