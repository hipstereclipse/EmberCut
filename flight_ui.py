"""Audition a sky prop and its visits on a disposable copy of the scene."""
from bisect import bisect_left
from math import ceil
from random import SystemRandom

from PySide6.QtCore import QRectF, QSignalBlocker, QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QHBoxLayout,
                               QScrollArea, QSizePolicy, QSlider, QVBoxLayout, QWidget)

import flight
import player
import style
import util


def _row(layout, title=''):
    widget, bar = style.box(True)
    layout.addWidget(widget)
    if title:
        label = style.label(title, 'muted')
        label.setFixedWidth(94)
        bar.addWidget(label)
    return bar


class _Visits(QWidget):
    """Map the entire clip to a strip, even when previewing only one visit."""
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.spans = []
        self.setFixedHeight(29)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName('Visit schedule')
        self.setToolTip('Click to replay the nearest visit.')

    def x(self, t):
        d = self.dialog
        return round((t-d.start) * (self.width()-1) / (d.end-d.start))

    def rebuild(self):
        # Collapse consecutive visits in the same pixel on very long clips.
        self.spans = {(self.x(a), self.x(b)) for a, b in self.dialog.visits}
        self.update()

    def resizeEvent(self, event):
        self.rebuild()

    def paintEvent(self, event):
        d = self.dialog
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#101115'))
        p.drawRoundedRect(QRectF(0, 4, self.width(), 21), 4, 4)
        p.setBrush(QColor('#946348'))
        for a, b in self.spans:
            p.drawRoundedRect(QRectF(a, 7, max(1, b-a), 15), 2, 2)
        if d.visits:
            a, b = map(self.x, d.visits[d.selected])
            p.setBrush(QColor(style.ACCENT))
            p.drawRoundedRect(QRectF(a, 6, max(2, b-a), 17), 2, 2)
        p.setPen(QPen(QColor('#fff5ed'), 2))
        x = self.x(d.seconds)
        p.drawLine(x, 2, x, 27)
        p.end()

    def mousePressEvent(self, event):
        d = self.dialog
        if d.visits and event.button() == Qt.LeftButton:
            t = d.start + event.position().x() * (d.end-d.start) / self.width()
            n = bisect_left(d.visits, (t,))
            if n and (n == len(d.visits) or t-d.visits[n-1][1] <= d.visits[n][0]-t):
                n -= 1
            d.jump(n)


class FlightDialog(QDialog):
    def __init__(self, parent, project, index, seconds):
        super().__init__(parent)
        self.setWindowTitle('Flight & timing  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.project = util.mixed(project)
        # Keep edits responsive when several procedural layers share the shot.
        scale = min(1., 864 / max(project['width'], project['height']))
        for axis in ('width', 'height'):
            self.project[axis] = max(2, 2*round(scale*project[axis]/2))
        self.clip = self.project['clips'][index]
        for c in self.project['clips']:
            c['muted'] = True
            if c.get('layer') == 'text' and not c.get('path'):
                c['hidden'] = True
        self.values = flight.settings(self.clip)
        self.fps = int(project['fps'])
        self.start = self.clip['start']
        self.end = self.start + self.clip['duration']
        self.zero = self.start - self.clip.get('phase', 0)
        self.seconds = self.playhead = seconds
        self.playing = True
        self.selected, self.visits = 0, []
        self.timer = QTimer(self, interval=130, singleShot=True)
        self.timer.timeout.connect(self.preview)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)
        header = _row(layout)
        header.addWidget(style.label('Flight & timing', 'head'))
        badge = style.label(self.clip.get('name', self.clip['prop']), 'badge')
        badge.setTextFormat(Qt.PlainText)
        header.addWidget(badge)
        header.addStretch()
        body = QHBoxLayout()
        body.setSpacing(12)
        layout.addLayout(body, 1)
        self.build_preview(body)
        self.build_controls(body)
        bar = _row(layout)
        note = 'Silent preview. The same visits play on the timeline and in your export.'
        if self.clip.get('hidden'):
            note = 'This layer is hidden on the timeline. It is visible here for editing.'
            self.clip['hidden'] = False
        bar.addWidget(style.label(note, 'hint'), 1)
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        self.apply = style.button('Apply flight', self.accept, 'accent')
        bar.addWidget(self.apply)
        self.changed()
        area = self.screen().availableGeometry()
        self.resize(min(1150, area.width()-28), min(700, area.height()-58))

    def build_preview(self, body):
        left, layout = style.box(margin=12, gap=7, style='panel')
        body.addWidget(left, 1)
        bar = _row(layout)
        self.status = style.label('Preparing preview…', 'hint')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.status, 1)
        self.gaps = QCheckBox('Include gaps')
        self.gaps.setToolTip('Preview the full layer, including the time between visits.')
        self.gaps.toggled.connect(lambda: self.jump(self.selected, from_start=True))
        bar.addWidget(self.gaps)
        self.monitor = player.Monitor()
        self.monitor.setMinimumSize(290, 165)
        self.monitor.setAccessibleName('Flight preview')
        layout.addWidget(self.monitor, 1)
        self.player = player.Transport(self.monitor, silent=True)
        self.player.position.connect(self.position)
        self.player.error.connect(self.error)
        self.player.stopped.connect(self.loop)
        bar = _row(layout)
        self.play = style.tool('pause', 'Pause preview', lambda: self.seek(self.seconds, not self.playing))
        bar.addWidget(self.play)
        bar.addWidget(style.tool('loop', 'Replay preview', lambda: self.seek(self.begin, True)))
        self.scrub = QSlider(Qt.Horizontal)
        self.scrub.setAccessibleName('Preview time')
        self.scrub.valueChanged.connect(lambda frame: self.seek(self.begin + frame/self.fps, False))
        bar.addWidget(self.scrub, 1)
        self.clock = style.label('', 'time')
        bar.addWidget(self.clock)
        layout.addWidget(style.line())
        bar = _row(layout)
        self.previous = style.tool('prev', 'Previous visit', lambda: self.jump(self.selected-1))
        self.next = style.tool('next', 'Next visit', lambda: self.jump(self.selected+1))
        self.counter = style.label('', 'title')
        self.times = style.label('', 'hint')
        bar.addWidget(self.previous)
        bar.addWidget(self.counter)
        bar.addWidget(self.next)
        bar.addStretch()
        bar.addWidget(self.times)
        self.strip = _Visits(self)
        layout.addWidget(self.strip)
        bar = _row(layout)
        bar.addWidget(style.label(style.stamp(self.start, self.fps), 'hint'))
        bar.addStretch()
        bar.addWidget(style.label('Click a visit to replay it', 'hint'))
        bar.addStretch()
        bar.addWidget(style.label(style.stamp(self.end, self.fps), 'hint'))

    def build_controls(self, body):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedWidth(354)
        body.addWidget(scroll)
        panel, form = style.box(margin=(13, 12, 15, 12), gap=10, style='panel')
        scroll.setWidget(panel)
        form.addWidget(style.label('Flight path', 'title'))
        prop = self.clip['prop']
        self.motion = self.choice(form, 'Motion', 'motion', flight.MOTIONS[prop])
        self.direction = self.choice(form, 'Direction', 'direction', dict(
            right='Left to right', left='Right to left', either='Random per visit'))
        self.travel = self.slider(form, 'Travel', 'travel', 150)
        detail = {'ufo': 'Searchlight', 'meteor': 'Fragments', 'sky-lantern': 'Glow'}
        self.detail = self.slider(form, detail[prop], 'detail', 100)
        self.travel_note = style.label('', 'hint')
        self.travel_note.setWordWrap(True)
        form.addWidget(self.travel_note)
        water = _row(form)
        self.reflect = QCheckBox('Reflect on water')
        self.reflect.setChecked(self.values['reflect'])
        self.waterline = style.spin(0, 100, self.values['waterline']*100, 1, 1, '%')
        self.waterline.setAccessibleName('Waterline from top')
        self.waterline.setToolTip('Height of the far shore, measured from the top of the frame.')
        self.waterline.setEnabled(self.reflect.isChecked())
        self.reflect.toggled.connect(self.waterline.setEnabled)
        self.reflect.toggled.connect(lambda enabled: self.change('reflect', enabled))
        self.waterline.valueChanged.connect(lambda n: self.change('waterline', n/100))
        water.addWidget(self.reflect)
        water.addStretch()
        water.addWidget(style.label('Shore', 'hint'))
        water.addWidget(self.waterline)
        form.addWidget(style.line())
        form.addWidget(style.label('Appearances', 'title'))
        self.modes = {}
        group = QButtonGroup(self)
        bar = _row(form)
        for key, label in [('whole', 'Whole clip'), ('once', 'Once'), ('random', 'Random visits')]:
            button = style.button(label, lambda k=key: self.change('mode', k), 'tab')
            button.setCheckable(True)
            button.setChecked(self.values['mode'] == key)
            group.addButton(button)
            bar.addWidget(button, 1)
            self.modes[key] = button
        self.timing, times = style.box(gap=8)
        form.addWidget(self.timing)
        bar = _row(times, 'Delay')
        self.delay = self.field(bar, 'Delay from layer start', 'delay', 0)
        self.here = style.button('At playhead', lambda: self.delay.setValue(self.playhead-self.zero),
                                 'flat', 'marker', tip='Set the delay to the editor playhead position.')
        self.here.setEnabled(self.start <= self.playhead < self.end)
        bar.addWidget(self.here)
        self.duration = self.field(_row(times, 'Visit length'), 'Visit length', 'duration', .1)
        self.fade = self.field(_row(times, 'Fade in / out'), 'Fade per visit', 'fade', 0)
        self.random, gaps = style.box(gap=8)
        times.addWidget(self.random)
        bar = _row(gaps, 'Gap range')
        self.gap_min = self.field(bar, 'Minimum gap', 'gap_min', .25)
        bar.addWidget(style.label('to', 'hint'))
        self.gap_max = self.field(bar, 'Maximum gap', 'gap_max', .25)
        self.reroll = style.button('Shuffle visits', self.shuffle, 'ai', 'spark')
        gaps.addWidget(self.reroll)
        self.help = style.label('', 'hint')
        self.help.setWordWrap(True)
        form.addWidget(self.help)
        form.addStretch()

    def choice(self, layout, label, key, choices):
        pick = style.combo([])
        for k, text in choices.items():
            pick.addItem(text, k)
        pick.setAccessibleName(label)
        pick.setCurrentIndex(pick.findData(self.values[key]))
        pick.currentIndexChanged.connect(lambda _: self.change(key, pick.currentData()))
        _row(layout, label).addWidget(pick, 1)
        return pick

    def slider(self, layout, label, key, maximum):
        bar = _row(layout, label)
        slider = QSlider(Qt.Horizontal)
        slider.setAccessibleName(label)
        slider.setRange(0, maximum)
        slider.setValue(round(self.values[key]*100))
        bar.addWidget(slider, 1)
        value = style.label(f'{slider.value()}%', 'time')
        value.setFixedWidth(40)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        bar.addWidget(value)
        slider.valueChanged.connect(lambda n: value.setText(f'{n}%'))
        slider.valueChanged.connect(lambda n: self.change(key, n/100))
        return slider

    def field(self, bar, label, key, low):
        field = style.spin(low, 21600 if key == 'fade' else 43200, self.values[key], .1, 3, ' s')
        field.setAccessibleName(label)
        field.setMinimumWidth(76)
        field.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        field.valueChanged.connect(lambda value: self.change(key, value))
        bar.addWidget(field, 1)
        return field

    def shuffle(self):
        self.change('seed', (self.values['seed'] + SystemRandom().randrange(65534)) % 65535 + 1)

    def settings(self):
        return flight.settings(dict(self.clip, flight=self.values))

    def change(self, key, value):
        self.values[key] = value
        if self.values['gap_min'] > self.values['gap_max']:
            other = 'gap_max' if key == 'gap_min' else 'gap_min'
            self.values[other] = value
            with QSignalBlocker(getattr(self, other)):
                getattr(self, other).setValue(value)
        if key in ('direction', 'travel', 'detail', 'reflect', 'waterline'):
            self.clip['flight'] = self.settings()
            self.seek(self.seconds, self.playing)
        else:
            self.changed()

    def changed(self):
        self.clip['flight'] = data = self.settings()
        timed, random = data['mode'] != 'whole', data['mode'] == 'random'
        self.timing.setVisible(timed)
        self.random.setVisible(random)
        self.gaps.setVisible(timed)
        drawn = bool(self.clip.get('motion_path'))
        for widget in (self.motion, self.direction, self.travel):
            widget.setEnabled(not drawn)
        self.travel_note.setText('Each visit follows your drawn flight path. Motion, Direction and Travel '
                                 'return if you remove the path.' if drawn else {
            'hover': 'Travel changes the size of the hovering motion.',
            'rise': 'Travel sets the climb as a percentage of frame height.'
        }.get(data['motion'], 'Travel sets the distance as a percentage of frame width.'))
        self.visits = flight.visits(self.clip)
        hint = 'One continuous flight over the entire layer.'
        if timed:
            hint = 'Delay is measured from the layer start.'
            if self.zero != self.start or self.clip.get('phase_length'):
                hint = f'Delay includes time before the cut ({self.start-self.zero:.3f} s).'
            if random:
                hint += f" The first visit may start up to {data['gap_max']:g} s after the delay."
            if not self.visits:
                hint += ' Adjust the timing to bring a visit into this clip.'
            elif data['delay']+data['duration'] > self.end-self.zero:
                hint += ' The layer ends before the visit finishes.'
            elif random and len(self.visits) == 1:
                hint += ' For more visits, shorten the visit length or reduce the gap range.'
            elif data['fade'] > data['duration']/2:
                hint += ' Each fade stops at half the visit length.'
        self.help.setText(hint)
        self.strip.rebuild()
        self.jump(self.selected, self.playing)

    def select(self, n):
        self.selected = i = min(max(0, n), max(0, len(self.visits)-1))
        self.previous.setEnabled(i > 0)
        self.next.setEnabled(i+1 < len(self.visits))
        if self.visits:
            a, b = self.visits[i]
            self.counter.setText(f'Visit {i+1} of {len(self.visits)}')
            self.times.setText(f'{style.stamp(a, self.fps)}  –  {style.stamp(b, self.fps)}')
        else:
            self.counter.setText('No visits in this clip')
            self.times.setText('')

    def jump(self, n, play=True, from_start=False):
        self.select(n)
        self.begin, self.finish = self.start, self.end
        t = self.start
        if self.visits:
            a, b = self.visits[self.selected]
            lead = max(self.start, a-.2)
            if not self.gaps.isChecked():
                self.begin, self.finish = lead, min(self.end, b+.2)
            t = (self.begin if from_start else lead) if play else (a+b)/2
        with QSignalBlocker(self.scrub):
            self.scrub.setRange(0, max(0, ceil((self.finish-self.begin)*self.fps)-1))
        self.seek(t, play)

    def seek(self, t, play):
        self.player.stop()
        self.timer.stop()
        self.set_playing(play)
        self.position(t)
        if self.isVisible():
            self.timer.start()

    def set_playing(self, play):
        self.playing = play
        self.play.setIcon(style.icon('pause' if play else 'play'))
        label = 'Pause preview' if play else 'Resume preview'
        self.play.setAccessibleName(label)
        self.play.setToolTip(label)

    def preview(self):
        if self.playing:
            self.status.setText('Loading preview…')
            self.player.play(self.project, self.seconds)
        else:
            self.status.setText('Paused')
            self.player.seek(self.project, self.seconds)

    def position(self, t):
        if t >= self.finish and self.playing:
            self.loop()
            return
        self.seconds = t
        if self.gaps.isChecked() and self.visits:
            i = bisect_left(self.visits, (t,))
            if i and t < self.visits[i-1][1]:
                i -= 1
            if i != self.selected and i < len(self.visits):
                self.select(i)
        if self.playing:
            self.status.setText('Playing layer' if self.gaps.isChecked() or not self.visits else 'Looping visit')
        self.clock.setText(style.stamp(t, self.fps))
        with QSignalBlocker(self.scrub):
            self.scrub.setValue(round((t-self.begin)*self.fps))
        self.strip.update()

    def loop(self):
        if self.playing:
            self.seek(self.begin, True)

    def error(self, message):
        self.set_playing(False)
        self.status.setText('Preview unavailable  ·  '+(message or 'Playback failed').splitlines()[-1])
        self.status.setToolTip(message)

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()

    def done(self, result):
        self.timer.stop()
        self.player.stop()
        super().done(result)
