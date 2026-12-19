"""Edit the five-stage fire schedule attached to a single fireplace clip."""
from math import isfinite
from functools import lru_cache
from pathlib import Path
import behavior
import firelight
import props

from PySide6.QtCore import QPointF, QRectF, QSize, QTime, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QGridLayout, QHBoxLayout,
                               QSizePolicy, QTimeEdit, QSlider, QVBoxLayout, QWidget)

import style
import util

MAXIMUM = 12 * 3600
STAGES = {
    'ignite': ('Ignition', '#ffbd65', 'The flame grows from a small glow.'),
    'blaze': ('Full blaze', '#fa8543', 'The logs sustain the main flame.'),
    'collapse': ('Log collapse', '#e95336', 'Burning logs settle into the grate.'),
    'coals': ('Glowing coals', '#bb4a49', 'The fire settles to a low, steady glow.'),
    'cool': ('Cooling', '#9277b9', 'The fire approaches your chosen finish.'),
}
WOODS = {
    'birch': ([8, 49, 13, 21, 9], 'Birch lights quickly and leaves a moderate bed of coals.'),
    'pine': ([5, 60, 12, 16, 7], 'Pine favors a fast start, lively flames and a short finish.'),
    'oak': ([11, 39, 13, 27, 10], 'Oak builds slowly and keeps the coals glowing longer.'),
}
SMOKE = {'none': 'No smoke', 'wisp': 'Fine wisp', 'billow': 'Rolling billow',
         'draft': 'Side draft', 'updraft': 'Updraft', 'smoulder': 'Smouldering'}
PRESETS = [('30 min', 1800), ('1 hr', 3600), ('4 hr', 14400), ('8 hr', 28800), ('12 hr', 43200)]


def number(value, fallback):
    try:
        value = float(value)
    except (ValueError, TypeError):
        return fallback
    return value if isfinite(value) else fallback


def distribute(seconds, weights):
    """Proportional allocation with at least one second per phase and an exact total."""
    total = round(min(MAXIMUM, max(5., seconds)) * 1000)
    unit = 1 if total % 1000 == 0 else 1000
    total = total * unit // 1000
    normalized = [total * x / sum(weights) for x in weights]
    spans = [max(unit, int(n)) for n in normalized]
    remaining = total - sum(spans)
    if remaining > 0:
        order = sorted(range(5), key=lambda i: normalized[i] - spans[i], reverse=True)
        for i in order[:remaining]:
            spans[i] += 1
    elif remaining < 0:
        for i in sorted(range(5), key=spans.__getitem__, reverse=True):
            take = min(-remaining, spans[i] - unit)
            spans[i] -= take
            remaining += take
            if remaining == 0:
                break
    return {stage: value / unit for stage, value in zip(STAGES, spans)}


def _clock(seconds):
    return QTime.fromMSecsSinceStartOfDay(round(min(MAXIMUM, max(1, seconds))*1000))


def _read(field):
    return field.time().msecsSinceStartOfDay() / 1000


def _stamp(value):
    text = style.stamp(round(value))
    if abs(value - round(value)) >= .0005:
        text = style.stamp(int(value)) + f'.{round(value*1000)%1000:03d}'
    return text


def _time_field(name, minimum=1):
    field = QTimeEdit()
    field.setDisplayFormat('HH:mm:ss')
    field.setTimeRange(_clock(minimum), _clock(MAXIMUM))
    field.setAccessibleName(name)
    field.setToolTip('Hours, minutes and seconds. Select a field to type or use the arrow keys.')
    field.setKeyboardTracking(False)
    field.setFixedWidth(120)
    field.setAlignment(Qt.AlignCenter)
    field.setStyleSheet('font-family:"DejaVu Sans Mono";font-size:13px;')
    return field


class BurnChart(QWidget):
    """Elapsed time, proportional to the schedule. Each segment is selectable."""
    picked = Signal(str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(45)
        self.setMaximumHeight(53)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAccessibleName('Fire schedule')
        self.values = {}
        self.selected = 'blaze'
        self.cursor = None

    def bars(self):
        total = sum(self.values.values()) or 1
        elapsed = 0
        for name, duration in self.values.items():
            left = self.width() * elapsed / total
            width = self.width() * duration / total
            yield name, QRectF(left, 2, width, 21), elapsed
            elapsed += duration

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.save()
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(0, 2, self.width(), 21), 5, 5)
        p.setClipPath(shape)
        for name, rect, _ in self.bars():
            color = QColor(STAGES[name][1])
            p.fillRect(rect, color if name == self.selected else color.darker(113))
            p.setPen(QPen(QColor('#191a1f'), 1.5))
            p.drawLine(rect.topLeft(), rect.bottomLeft())
            if name == self.selected:
                p.fillRect(rect.adjusted(0, 18, 0, 0), QColor('#fff2dc'))
        if self.cursor is not None:
            x = round(self.cursor*(self.width()-1))
            p.setPen(QPen(QColor('#ffffff'),2))
            p.drawLine(x,2,x,23)
        p.restore()
        small = p.font()
        small.setPixelSize(11)
        p.setFont(small)
        p.setPen(QColor('#b2b5c0'))
        total = sum(self.values.values())
        for i in range(5):
            text = _stamp(round(total * i / 4))
            width = p.fontMetrics().horizontalAdvance(text)
            x = min(self.width()-width, max(0, self.width()*i/4-width/2))
            p.drawText(QPointF(x, 40), text)
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for name, rect, _ in self.bars():
                if rect.left() <= event.position().x() < rect.right():
                    self.picked.emit(name)
                    break

    def mouseMoveEvent(self, event):
        for name, rect, start in self.bars():
            if rect.left() <= event.position().x() < rect.right():
                self.setToolTip(f'{STAGES[name][0]}   {_stamp(start)} – {_stamp(start + self.values[name])}')
                break


@lru_cache(maxsize=24)
def _poster(path):
    return QImage(str(path))


def draw_fire(painter, rect, prop, schedule, clock):
    """Preview the same rising and falling light envelopes as the timeline."""
    times = behavior.burn_times(schedule)
    sequence = (0, 17, 50, 137, 143, 143)
    poses = (0, 8, 17, 32, 50, 60, 70, 80, 90, 100, 110, 120, 130, 137, 143)
    position = 0.
    for i, (start, end) in enumerate(zip(times, times[1:])):
        fraction = min(1., max(0., (clock - start)/(end-start)))
        position += (sequence[i+1] - sequence[i])*fraction
    pose = min(poses, key=lambda n: abs(n-position))
    for file, fx in behavior.files(dict(prop=prop, burn=schedule)):
        strength = fx.get('gain', 1.)
        if fx.get('ramp'):
            a,b,d,e = fx['ramp']
            strength *= min(1., max(0., (clock-a)/(b-a)))
            if d is not None:
                strength *= min(1., max(0., (e-clock)/(e-d)))
        if strength <= 0:
            continue
        dest = rect
        path = Path(file).with_suffix('.png')
        if fx.get('retime'):
            path = behavior.ART/'stages'/f"{schedule['wood']}-{pose}.png"
            dest = QRectF(rect.x()+rect.width()*176/960, rect.y()+rect.height()*528/960,
                          rect.width()*608/960, rect.height()*304/960)
            if fx.get('dim'):
                start, end = fx['dim']
                strength *= 1-.86*min(1.,max(0.,(clock-start)/(end-start)))
        painter.save()
        painter.setOpacity(strength)
        if fx.get('secondary'):
            painter.translate(2*rect.center().x(),0)
            painter.scale(-1,1)
        painter.drawImage(dest,_poster(path))
        painter.restore()


class Hearth(QWidget):
    """Illustrate the selected stage using the installed transparent asset plates."""
    def __init__(self, prop):
        super().__init__()
        self.setMinimumSize(190, 148)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName('Fire stage illustration')
        if prop not in behavior.HEARTHS:
            prop = 'stone'
        self.prop = prop
        self.normal = _poster(props.asset(prop).with_suffix('.png'))
        self.frame = None
        self.stage = 'blaze'
        self.schedule = {}

    def draw(self, image):
        self.frame = image
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor('#0d0e12'))
        # The wood plates and smoke share the surround's normalized coordinates.
        width = min(self.width() / .67, self.height() / .56)
        rect = QRectF((self.width()-width)/2, self.height()/2-width*.58, width, width)
        c = self.schedule
        if self.frame is not None:
            size = self.frame.size().scaled(self.size(), Qt.KeepAspectRatio)
            p.drawImage(QRectF((self.width()-size.width())/2, (self.height()-size.height())/2,
                               size.width(),size.height()), self.frame)
        elif not c:
            p.drawImage(rect, self.normal)
        else:
            index = list(STAGES).index(self.stage)
            # Use a representative frame, or the actual ending for Cooling.
            fraction = (0.32, 0.55, 0.6, 0.5, 1.)[index]
            elapsed = behavior.burn_times(c)[index]+fraction*c[self.stage]
            draw_fire(p, rect, self.prop, c, elapsed)
        p.end()


class BurnDialog(QDialog):
    def __init__(self, parent, clip):
        super().__init__(parent)
        self.burn = {}
        self.simulation = firelight.settings(clip)
        self.wind = firelight.wind(getattr(parent, 'project', {}))
        self.start = max(0., number(clip.get('start'), 0))
        self.length = max(0., number(clip.get('duration'), 3600.))
        self.initial = clip.get('burn') if isinstance(clip.get('burn'), dict) else {}
        self.wood = self.initial.get('wood',clip.get('wood'))
        if self.wood not in ('birch', 'pine', 'oak'):
            self.wood = 'oak'
        self.stage = 'blaze'
        self.setting = False
        self.player = None
        self.setWindowTitle('Fire progression  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(16, 14, 16, 14)
        header, bar = style.box(True)
        bar.addWidget(style.label('Fire progression', 'head'))
        bar.addStretch()
        self.enabled = QCheckBox('Use burn schedule')
        self.enabled.setChecked(bool(self.initial.get('enabled', True)))
        bar.addWidget(self.enabled)
        layout.addWidget(header)
        body = QHBoxLayout()
        body.setSpacing(10)
        layout.addLayout(body, 1)
        self.visuals(body, clip)
        self.timing(body)
        self.status = style.label('', 'muted')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(34)
        layout.addWidget(self.status)
        footer, bar = style.box(True, gap=8)
        tip = style.label('Repeating the timeline restarts the fire. For one 12-hour burn, use a 12-hour timeline and Timeline only.', 'hint')
        tip.setWordWrap(True)
        bar.addWidget(tip, 1)
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        self.apply = style.button('Apply schedule', self.accept, 'accent')
        bar.addWidget(self.apply)
        layout.addWidget(footer)
        self.enabled.toggled.connect(self.refresh)
        old = {stage: number(self.initial.get(stage), 0) for stage in STAGES}
        if not all(t >= 1 for t in old.values()):
            old = distribute(self.length, WOODS[self.wood][0])
        self.write_times(old)
        area = self.screen().availableGeometry()
        self.resize(min(area.width()-24, 992), min(area.height()-62, 685))

    def visuals(self, body, clip):
        self.look, form = style.box(margin=12, gap=7, style='panel')
        self.look.setMinimumWidth(272)
        self.look.setMaximumWidth(400)
        body.addWidget(self.look, 4)
        top, bar = style.box(True)
        bar.addWidget(style.label('Stage preview', 'title'))
        bar.addStretch()
        self.stage_label = style.label('', 'badge')
        bar.addWidget(self.stage_label)
        form.addWidget(top)
        self.preview = Hearth(clip.get('prop'))
        self.preview.setToolTip('Select a phase for a still, or preview the entire burn in 30 seconds.')
        form.addWidget(self.preview, 1)
        form.addWidget(style.label('WOOD PRESET', 'section'))
        self.wood_buttons = {}
        group = QButtonGroup(self)
        options, row = style.box(True, gap=4)
        for name in WOODS:
            button = style.button(name.title(), lambda w=name: self.set_wood(w), 'flat',
                                  tip='Apply this wood and its timing proportions, keeping the total length.')
            button.setCheckable(True)
            group.addButton(button)
            self.wood_buttons[name] = button
            row.addWidget(button, 1)
        self.wood_buttons[self.wood].setChecked(True)
        form.addWidget(options)
        self.wood_tip = style.label('', 'hint')
        self.wood_tip.setWordWrap(True)
        self.wood_tip.setMinimumHeight(32)
        form.addWidget(self.wood_tip)
        form.addWidget(style.line())
        self.intensity, self.flame_label = self.slider(form, 'Flame level', 'intensity', 10, 150, 1.)
        row, bar = style.box(True)
        bar.addWidget(style.label('Smoke'))
        self.smoke = style.combo([])
        for name, title in SMOKE.items():
            self.smoke.addItem(title, name)
        self.smoke.setCurrentIndex(max(0, self.smoke.findData(self.initial.get('smoke', 'wisp'))))
        self.smoke.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.smoke, 1)
        form.addWidget(row)
        self.density, self.smoke_label = self.slider(form, 'Density', 'density', 0, 100, .55)
        if self.simulation['enabled']:
            row.hide()
            self.density.parentWidget().hide()
            tip = style.label('Particle smoke is controlled in Firelight & wind.', 'hint')
            tip.setWordWrap(True)
            form.addWidget(tip)
        else:
            from prop_preview import MenuPreview
            MenuPreview(self.smoke, self.preview,
                        lambda i: dict(clip, program=[], speed=1,
                                       burn=dict(self.settings(), smoke=self.smoke.itemData(i))),
                        lambda: self.wind)
        self.sound=QCheckBox('Match fire sound to the burn')
        self.sound.setChecked(self.initial.get('sound',True))
        self.sound.setToolTip('Fade a library fire recording that starts with this fireplace as the fire cools.')
        form.addWidget(self.sound)

    def slider(self, form, title, key, minimum, maximum, default):
        row, line = style.box(True)
        label = style.label(title, 'muted')
        label.setMinimumWidth(78)
        line.addWidget(label)
        slider = QSlider(Qt.Horizontal)
        slider.setAccessibleName(title)
        slider.setRange(minimum, maximum)
        slider.setValue(round(number(self.initial.get(key), default)*100))
        slider.valueChanged.connect(self.refresh)
        line.addWidget(slider, 1)
        value = style.label('', 'hint')
        value.setFixedWidth(40)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        line.addWidget(value)
        form.addWidget(row)
        return slider, value

    def timing(self, body):
        self.timing_panel, form = style.box(margin=12, gap=7, style='panel')
        self.timing_panel.setMinimumWidth(412)
        body.addWidget(self.timing_panel, 6)
        row, bar = style.box(True)
        bar.addWidget(style.label('Total burn time', 'title'))
        bar.addStretch()
        self.total = _time_field('Total burn time', 5)
        self.total.timeChanged.connect(self.retime)
        bar.addWidget(self.total)
        self.fit = style.button('Fit clip', lambda: self.scale(self.length),
                                tip='Scale every phase to fit this fireplace clip')
        self.fit.setEnabled(self.length >= 5)
        bar.addWidget(self.fit)
        form.addWidget(row)
        row, bar = style.box(True)
        self.presets = {}
        for name, duration in PRESETS:
            b = style.button(name, lambda seconds=duration: self.scale(seconds), 'flat')
            b.setCheckable(True)
            self.presets[duration] = b
            bar.addWidget(b, 1)
        form.addWidget(row)
        self.chart = BurnChart()
        self.chart.picked.connect(self.select_stage)
        form.addWidget(self.chart)
        columns = QGridLayout()
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setHorizontalSpacing(10)
        columns.setVerticalSpacing(5)
        columns.setColumnStretch(0, 1)
        for i, title in enumerate(['PHASE', 'STARTS AT', 'DURATION']):
            columns.addWidget(style.label(title, 'section'), 0, i)
        self.stage_buttons, self.starts, self.times = {}, {}, {}
        for i, (key, (label, color, tip)) in enumerate(STAGES.items(), 1):
            row, line = style.box(True)
            dot = style.label('')
            dot.setFixedSize(9, 9)
            dot.setStyleSheet('background:'+color+';border-radius:4px;')
            line.addWidget(dot)
            b = style.button(label, lambda s=key: self.select_stage(s), 'flat', tip=tip)
            b.setCheckable(True)
            b.setStyleSheet('text-align:left;')
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.stage_buttons[key] = b
            line.addWidget(b, 1)
            columns.addWidget(row, i, 0)
            self.starts[key] = style.label('', 'hint')
            columns.addWidget(self.starts[key], i, 1)
            field = _time_field(label + ' duration')
            field.timeChanged.connect(lambda t, s=key: self.phase_changed(s))
            self.times[key] = field
            columns.addWidget(field, i, 2)
        form.addLayout(columns)
        self.help = style.label('', 'hint')
        self.help.setWordWrap(True)
        self.help.setMinimumHeight(32)
        form.addWidget(self.help)
        form.addWidget(style.line())
        row, bar = style.box(True)
        bar.addWidget(style.label('Finish', 'muted'))
        self.end = style.combo([])
        self.end.addItem('Keep glowing embers', 'embers')
        self.end.addItem('Cool to black', 'cold')
        self.end.setCurrentIndex(int(self.initial.get('end') == 'cold'))
        self.end.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.end, 1)
        form.addWidget(row)
        self.extend = QCheckBox('Extend the clip and timeline to finish the burn')
        self.extend.setChecked(bool(self.initial.get('extend', True)))
        self.extend.toggled.connect(self.refresh)
        form.addWidget(self.extend)
        row, bar = style.box(True)
        self.play = style.button('Preview in 30 s', self.toggle_preview, 'ai', 'play',
                                 tip='Watch a silent preview of this burn, keeping the flames at normal speed.')
        self.elapsed = style.label('','hint')
        bar.addWidget(self.play)
        bar.addWidget(self.elapsed, 1)
        form.addWidget(row)
        form.addStretch()

    def toggle_preview(self):
        if self.player and self.player.stream:
            self.stop_preview()
            return
        if self.player is None:
            from player import Transport
            self.player = Transport(self.preview,silent=True)
            self.player.position.connect(self.preview_time)
            self.player.stopped.connect(self.stop_preview)
            self.player.error.connect(lambda error: self.status.setText(error[:155]))
        burn = self.settings()
        if not burn:
            return
        self.preview_duration = sum(burn[key] for key in STAGES)
        for key in STAGES:
            burn[key] *= 30/self.preview_duration
        self.preview_times = behavior.burn_times(burn)
        prop = self.preview.prop
        clip = dict(track='T1',layer='prop',start=0,duration=30,prop=prop,
                    path=str(props.asset(prop)),w=1.5,x=.5,y=.36,burn=burn)
        self.elapsed.setText('Loading…')
        self.play.setText('Stop preview')
        air = dict(self.wind)
        if self.simulation['enabled']:
            clip['firelight'] = self.simulation
            air['keys'] = [[(t-self.start)*30/self.preview_duration, v] for t,v in air['keys']]
        self.player.play(dict(width=384,height=324,fps=24,clips=[clip],wind=air),0)

    def preview_time(self, seconds):
        i = next((n for n,end in enumerate(self.preview_times[1:]) if seconds < end),4)
        key = list(STAGES)[i]
        self.stage_label.setText(STAGES[key][0])
        self.chart.selected = key
        for name, button in self.stage_buttons.items():
            button.setChecked(name==key)
        self.chart.cursor = seconds/30
        self.chart.update()
        self.elapsed.setText('Burn time   '+style.stamp(seconds*self.preview_duration/30))

    def stop_preview(self):
        if self.player:
            self.player.stop()
            self.preview.draw(None)
            self.elapsed.clear()
            self.play.setText('Preview in 30 s')
            self.stage_label.setText(STAGES[self.stage][0])
            for name, button in self.stage_buttons.items():
                button.setChecked(name==self.stage)
            self.chart.selected = self.stage
            self.chart.cursor = None
            self.chart.update()

    def done(self, result):
        self.stop_preview()
        super().done(result)

    def values(self):
        return {name: _read(field) for name, field in self.times.items()}

    def settings(self):
        if not self.enabled.isChecked():
            return {}
        return dict(self.values(), enabled=True, wood=self.wood, end=self.end.currentData(),
                    intensity=self.intensity.value()/100, smoke=self.smoke.currentData(),
                    density=self.density.value()/100, extend=self.extend.isChecked(),sound=self.sound.isChecked())

    def write_times(self, values):
        self.setting = True
        try:
            for key, field in self.times.items():
                field.setTime(_clock(values[key]))
        finally:
            self.setting = False
        self.refresh()

    def scale(self, seconds):
        self.write_times(distribute(seconds, list(self.values().values())))

    def retime(self, time):
        if not self.setting:
            self.scale(time.msecsSinceStartOfDay()/1000)

    def phase_changed(self, key):
        if not self.setting:
            self.select_stage(key)

    def select_stage(self, key):
        self.stage = key
        self.refresh()

    def set_wood(self, wood):
        self.wood = wood
        self.wood_buttons[wood].setChecked(True)
        self.write_times(distribute(sum(self.values().values()), WOODS[wood][0]))

    def refresh(self):
        if self.setting:
            return
        self.stop_preview()
        values = self.values()
        total = round(sum(values.values()), 3)
        enabled = self.enabled.isChecked()
        self.timing_panel.setEnabled(enabled)
        self.look.setEnabled(enabled)
        self.total.blockSignals(True)
        self.total.setTime(_clock(total))
        self.total.blockSignals(False)
        for seconds, button in self.presets.items():
            button.setChecked(seconds == total)
        elapsed = 0
        for key, span in values.items():
            self.starts[key].setText(_stamp(elapsed))
            self.stage_buttons[key].setChecked(self.stage == key)
            elapsed += span
        self.chart.values, self.chart.selected = values, self.stage
        self.chart.update()
        self.stage_label.setText(STAGES[self.stage][0] if enabled else 'Loop')
        self.help.setText(STAGES[self.stage][2] + '   Select a phase to preview it.')
        self.wood_tip.setText(WOODS[self.wood][1] + ' Switching wood redistributes the time.')
        self.flame_label.setText(f'{self.intensity.value()}%')
        visible = self.smoke.currentData() != 'none'
        self.density.setEnabled(visible)
        self.smoke_label.setText(f'{self.density.value()}%' if visible else 'Off')
        self.preview.stage, self.preview.schedule = self.stage, self.settings()
        if self.simulation['enabled'] and self.preview.schedule:
            self.preview.schedule['smoke'] = 'none'
        self.preview.update()
        error = False
        if not enabled:
            message = 'The fireplace will repeat its normal flame loop for the full clip.'
        elif total > MAXIMUM:
            error = True
            message = f'The phases total {_stamp(total)}. Reduce a duration or choose a preset of 12 hours or less.'
        elif self.extend.isChecked() and self.start + total > MAXIMUM + .0005:
            error = True
            message = (f'This fire begins at {_stamp(self.start)}. At most {_stamp(max(0, MAXIMUM-self.start))} '
                       'remains before the 12-hour limit. Shorten the burn or disable extension.')
        elif total > self.length + .0005:
            if self.extend.isChecked():
                message = (f'The fireplace will grow by {_stamp(total-self.length)}. '
                           f'The timeline will reach at least {_stamp(self.start + total)}.')
            else:
                message = (f'The clip ends {_stamp(total-self.length)} before the burn finishes. '
                           'Choose Fit clip or enable extension to include every phase.')
        else:
            ending = 'embers keep glowing' if self.end.currentData() == 'embers' else 'hearth stays dark'
            message = (f'Burn ends at {_stamp(self.start + total)} on the timeline. '
                       f'The {ending} for any remaining clip time.')
        self.status.setText(message)
        self.status.setStyleSheet('color:#ffa979;' if error else '')
        self.apply.setEnabled(not error)
        self.play.setEnabled(enabled and not error)
        self.apply.setText('Apply schedule' if enabled else 'Use regular loop')

    def accept(self):
        if self.apply.isEnabled():
            self.burn = self.settings()
            super().accept()
