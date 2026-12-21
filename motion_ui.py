"""Animation, atmosphere, grading, spatial mix and variant tools for the timeline."""
from copy import deepcopy
import math
from pathlib import Path
import secrets

from PySide6.QtCore import Qt, QPointF, QSignalBlocker, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath, QKeySequence, QShortcut
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QSlider,
                               QScrollArea, QCheckBox, QLineEdit, QFileDialog, QMessageBox)

import behavior
import color_grade
import engine
import flight
import motion
import scenery
import util
from player import Monitor, Transport
from style import ACCENT, INK, MUTED, box, button, combo, label, spin, stamp, tool


MODES = {'keys': 'Keyframes', 'atmosphere': 'Atmosphere', 'grade': 'Clip color',
         'adjustments': 'Adjustment layers', 'spatial': 'Spatial audio',
         'variations': 'Scene variations'}


def edit(w, mode='keys'):
    """A single undo step per accepted dialog, never change the timeline on cancel."""
    if not w.p['clips']:
        return w.note('Add a scene or a clip to the timeline first.')
    if mode in ('keys', 'grade', 'spatial'):
        if not 0 <= w.idx < len(w.p['clips']):
            return w.note('Select a timeline clip to edit.')
        c = w.p['clips'][w.idx]
        if mode == 'spatial' and 'gain' not in motion.channels(c):
            return w.note('Select an audio track, a video with sound or a room with fire audio.')
        if mode == 'grade' and (c['track'].startswith('A') or (c['track']=='T1' and not c.get('layer'))):
            return w.note('Select a video, photo or image layer to grade.')
        if mode == 'grade' and flight.enabled(c):
            return w.note('Use an adjustment layer to grade the scene with the sky object included.')
    w.stop()
    before = w.p
    dialog = Editor(w, w.p, mode, w.idx, w.t)
    try:
        if dialog.exec() and before is w.p:
            w.commit(dialog.project, min(w.idx, len(dialog.project['clips'])-1))
            w.note(MODES[mode] + ' applied.')
    finally:
        dialog.deleteLater()


def row(layout):
    child = QHBoxLayout()
    child.setSpacing(7)
    layout.addLayout(child)
    return child


def hint(layout, text):
    info = label(text, 'hint')
    info.setWordWrap(True)
    layout.addWidget(info)
    return info


def pair(layout, name, field):
    field.setAccessibleName(name)
    h = row(layout)
    h.addWidget(label(name, 'muted'))
    h.addWidget(field, 1)
    return field


class Dial(QWidget):
    """Linked slider / numeric field with a common scale and accessible name."""
    changed = Signal(float)

    def __init__(self, name, low, high, value, digits=2, suffix=''):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        title = label(name, 'muted')
        title.setMinimumWidth(86)
        layout.addWidget(title)
        self.slider = QSlider(Qt.Horizontal)
        self.scale = 10**digits
        self.slider.setRange(round(low*self.scale), round(high*self.scale))
        self.slider.setAccessibleName(name)
        self.field = spin(low, high, value, 1/self.scale, digits, suffix)
        self.field.setFixedWidth(83)
        self.field.setAccessibleName(name+' value')
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.field)
        self.set(value)
        self.slider.valueChanged.connect(lambda v: self.field.setValue(v/self.scale))
        self.field.valueChanged.connect(self._change)

    def _change(self, val):
        self.set(val)
        self.changed.emit(val)

    def set(self, val):
        with QSignalBlocker(self.slider), QSignalBlocker(self.field):
            self.field.setValue(val)
            self.slider.setValue(round(val*self.scale))


class Curve(QWidget):
    """Draggable animation keys, with value and playhead in the same graph."""
    seek = Signal(float)
    place = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(158)
        self.setMaximumHeight(230)
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName('Keyframe curve')
        self.setToolTip('Click to seek. Drag a diamond to change its value. Double-click to add a key.')
        self.points = []
        self.time, self.start, self.span = 0., 0., 1.
        self.low, self.high, self.default = 0., 1., .5
        self.drag = None

    def coord(self, time, value):
        return QPointF(12 + (self.width()-24)*(time-self.start)/self.span,
                       12 + (self.height()-24)*(self.high-value)/(self.high-self.low))

    def from_event(self, event):
        x = (event.position().x()-12)/(self.width()-24)
        y = (event.position().y()-12)/(self.height()-24)
        return (self.start+self.span*max(0., min(1., x)),
                self.high-(self.high-self.low)*max(0., min(1., y)))

    def mousePressEvent(self, event):
        self.drag = None
        for point in self.points:
            if (event.position()-self.coord(point['time'], point['value'])).manhattanLength() < 12:
                self.drag = point['time']
                self.seek.emit(self.drag)
                return
        self.seek.emit(self.from_event(event)[0])

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            t, v = self.from_event(event)
            if self.drag is None:
                self.seek.emit(t)
            else:
                self.place.emit(self.drag, v)

    def mouseReleaseEvent(self, event):
        self.drag = None

    def mouseDoubleClickEvent(self, event):
        self.place.emit(*self.from_event(event))

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(self.rect(), '#101216')
            p.setPen(QColor('#2b3039'))
            for i in range(5):
                y = round(12+i*(self.height()-24)/4)
                p.drawLine(12, y, self.width()-12, y)
                x = round(12+i*(self.width()-24)/4)
                p.drawLine(x, 12, x, self.height()-12)
            path = QPainterPath()
            for i in range(self.width()-23):
                t = self.start+self.span*i/(self.width()-24)
                point = self.coord(t, motion.sample(self.points, t, self.default))
                if i:
                    path.lineTo(point)
                else:
                    path.moveTo(point)
            p.setPen(QPen(QColor(ACCENT), 1.8))
            p.drawPath(path)
            p.setPen(QPen(QColor('#ededf0'), 1))
            x = round(self.coord(self.time, 0).x())
            p.drawLine(x, 4, x, self.height()-4)
            for key in self.points:
                if not self.start <= key['time'] <= self.start+self.span:
                    continue
                p.save()
                p.translate(self.coord(key['time'], key['value']))
                p.rotate(45)
                p.fillRect(-4, -4, 8, 8, QColor(INK if abs(key['time']-self.time)<.0001 else ACCENT))
                p.restore()


class Editor(QDialog):
    def __init__(self, parent, project, mode, index=-1, seconds=0):
        super().__init__(parent)
        self.mode, self.index = mode, index
        self.original, self.project = project, deepcopy(project)
        self.setWindowTitle(MODES[mode]+' · Embercut')
        available = self.screen().availableGeometry()
        self.resize(min(available.width()-32, 1240 if mode == 'variations' else 1080),
                    min(available.height()-64, 798))
        self.setMinimumSize(780, 530)
        self.fps = project['fps']
        self.duration = engine.length(project)
        self.clip = self.project['clips'][index] if mode in ('keys', 'spatial', 'grade') else None
        self.begin = self.clip['start'] if self.clip else 0.
        self.span = self.clip['duration'] if self.clip else self.duration
        self.phase = self.clip.get('phase', 0.) if self.clip else 0.
        self.busy = False
        self.pending = QTimer(self, singleShot=True, interval=100)
        self.pending.timeout.connect(self.refresh)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(11)
        header = row(layout)
        header.addWidget(label(MODES[mode], 'head'))
        header.addStretch()
        header.addWidget(label((self.clip.get('name') or self.clip['track'])[:45] if self.clip
                               else 'Entire timeline', 'badge'))
        main = row(layout)
        left, column = box(False, margin=10, gap=8, style='panel')
        main.addWidget(left, 1)
        views = row(column)
        self.compare = None
        if mode == 'variations':
            current = Monitor()
            col = QVBoxLayout()
            col.addWidget(label('CURRENT', 'section'))
            col.addWidget(current, 1)
            views.addLayout(col, 1)
            self.compare = Transport(current, silent=True)
            self.compare.error.connect(self.failed)
        preview = QVBoxLayout()
        views.addLayout(preview, 1)
        caption = row(preview)
        caption.addWidget(label('VARIATION' if self.compare else 'PREVIEW', 'section'))
        caption.addStretch()
        self.status = label('', 'hint')
        caption.addWidget(self.status)
        self.screen = Monitor()
        self.screen.setMinimumHeight(104)
        self.player = Transport(self.screen, realtime=mode=='spatial')
        self.player.error.connect(self.failed)
        self.player.position.connect(self.position)
        self.player.stopped.connect(self.paused)
        self.player.busyChanged.connect(lambda on:self.status.setText('Rendering…' if on else ''))
        preview.addWidget(self.screen, 1)
        controls = row(column)
        self.play = button('Play', self.toggle)
        controls.addWidget(self.play)
        QShortcut(QKeySequence('Space'), self, activated=self.toggle)
        self.cursor = QSlider(Qt.Horizontal)
        self.cursor.setAccessibleName('Preview frame')
        self.cursor.setRange(math.ceil(self.begin*self.fps-1e-7),
                             max(0, math.ceil((self.begin+self.span)*self.fps-1e-7)-1))
        if not self.begin <= seconds < self.begin+self.span:
            seconds = self.begin
        self.cursor.setValue(round(seconds*self.fps))
        controls.addWidget(self.cursor, 1)
        self.time = label('', 'time')
        controls.addWidget(self.time)
        for s, symbol, name in ((-1, 'prev', 'Previous frame'), (1, 'next', 'Next frame')):
            controls.addWidget(tool(symbol, name, lambda d=s: self.cursor.setValue(self.cursor.value()+d)))
        self.cursor.valueChanged.connect(self.changed)
        self.left = column
        panel, self.form = box(False, margin=13, gap=9, style='panel')
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        scroll.setMinimumWidth(368)
        scroll.setMaximumWidth(390)
        main.addWidget(scroll)
        footer = row(layout)
        self.message = label('', 'hint')
        self.message.setWordWrap(True)
        footer.addWidget(self.message, 1)
        footer.addWidget(button('Cancel', self.reject, 'flat'))
        self.apply = button('Apply variation' if self.compare else 'Apply', self.accept, 'accent')
        footer.addWidget(self.apply)
        self.busy = True
        getattr(self, 'build_'+mode)()
        self.form.addStretch()
        self.busy = False
        self.changed()

    def failed(self, reason):
        self.message.setText(reason[:155])
        self.message.setToolTip(reason)

    def seconds(self):
        return self.cursor.value()/self.fps

    def paused(self):
        self.play.setText('Play')
        if self.compare:
            self.compare.stop()

    def toggle(self):
        self.pending.stop()
        if self.player.stream:
            self.player.stop()
            self.paused()
            return
        if self.cursor.value() == self.cursor.maximum():
            self.cursor.setValue(self.cursor.minimum())
            self.pending.stop()
        self.play.setText('Pause')
        self.player.play(util.mixed(self.project), self.seconds(),
                         solo=self.index if self.mode=='spatial' and self.solo.isChecked() else None)
        if self.compare:
            self.compare.play(util.mixed(self.original), self.seconds())

    def position(self, seconds):
        with QSignalBlocker(self.cursor):
            self.cursor.setValue(round(seconds*self.fps))
        self.transport_text()
        if seconds >= self.begin+self.span and self.player.stream:
            self.player.stop()
            self.paused()

    def transport_text(self):
        self.time.setText(stamp(self.seconds(), self.fps))
        if self.mode == 'keys':
            self.load_key()

    def changed(self):
        if self.busy:
            return
        self.player.stop()
        self.paused()
        self.transport_text()
        self.pending.start()

    def refresh(self):
        self.message.clear()
        self.player.seek(util.mixed(self.project), self.seconds())
        if self.compare:
            self.compare.seek(util.mixed(self.original), self.seconds())

    def done(self, result):
        self.pending.stop()
        self.player.stop()
        self.paused()
        super().done(result)

    def build_keys(self):
        self.names = motion.channels(self.clip)
        self.channel = pair(self.form, 'Property', combo([motion.CHANNELS[name][0] for name in self.names]))
        self.channel.currentIndexChanged.connect(self.changed)
        self.chart = Curve()
        self.chart.start = self.phase
        self.chart.span = self.span
        self.chart.seek.connect(self.jump)
        self.chart.place.connect(self.place)
        self.left.addWidget(self.chart)
        self.key_info = hint(self.left, '')
        self.value = pair(self.form, 'Value', spin(-360, 360, 0, .01, 3))
        self.ease = pair(self.form, 'To next key', combo(list(motion.EASING), 'Smooth'))
        self.handles = []
        for name in ('Handle 1', 'Handle 2'):
            d = Dial(name, 0, 1, 0 if not self.handles else 1)
            self.handles.append(d)
            self.form.addWidget(d)
            d.changed.connect(self.update_key)
        self.ease.currentTextChanged.connect(self.update_key)
        self.value.valueChanged.connect(self.update_key)
        actions = row(self.form)
        self.add_key = button('Add key', self.save_key)
        self.remove = button('Remove', self.remove_key)
        actions.addWidget(self.add_key)
        actions.addWidget(self.remove)
        self.jump_to = pair(self.form, 'Jump to key', combo([]))
        self.jump_to.activated.connect(lambda i: self.jump(self.points()[i]['time']))
        self.form.addWidget(button('Clear this curve', self.clear_keys, 'flat'))
        self.about_keys = hint(self.form, '')

    def key(self):
        return self.names[self.channel.currentIndex()]

    def points(self):
        return self.clip.get('keyframes', {}).get(self.key(), [])

    def selected(self):
        return next((p for p in self.points() if abs(p['time']-self.local()) < .5/self.fps), None)

    def local(self):
        return self.seconds()-self.begin+self.phase

    def jump(self, time):
        self.cursor.setValue(round((time-self.phase+self.begin)*self.fps))

    def place(self, time, value):
        self.jump(time)
        with QSignalBlocker(self.value):
            self.value.setValue(value)
        self.save_key()

    def update_key(self):
        if self.busy:
            return
        for slider in self.handles:
            slider.setVisible(self.ease.currentText() == 'Bézier')
        if self.selected() is not None:
            self.save_key()

    def save_key(self):
        points = self.clip.setdefault('keyframes', {}).setdefault(self.key(), [])
        key = self.selected()
        if key is None:
            if len(points) >= motion.MAX_KEYS:
                return self.failed(f'Use up to {motion.MAX_KEYS} keys per property.')
            key = dict(time=self.local())
            points.append(key)
            points.sort(key=lambda item:item['time'])
        key.update(value=self.value.value(), ease=self.ease.currentText(),
                   p1=self.handles[0].field.value(), p2=self.handles[1].field.value())
        self.changed()

    def clear_keys(self):
        frames = self.clip.get('keyframes', {})
        frames.pop(self.key(), None)
        if not frames:
            self.clip.pop('keyframes', None)
        self.changed()

    def remove_key(self):
        key = self.selected()
        if key is not None:
            self.points().remove(key)
            if not self.points():
                self.clear_keys()
            else:
                self.changed()

    def load_key(self):
        self.busy = True
        points, key = self.points(), self.selected()
        name = self.key()
        title, low, high, default = motion.CHANNELS[name]
        if name in ('brightness', 'contrast', 'saturation', 'zoom', 'x', 'y', 'rotation'):
            default = self.clip.get(name, default)
        if name == 'pan':
            default = self.clip.get('spatial', {}).get('pan', default)
        self.chart.time, self.chart.points = self.local(), points
        self.chart.low, self.chart.high, self.chart.default = low, high, default
        self.chart.update()
        self.key_info.setText(f'{title}   ·   {len(points)} keys   ·   Double-click the graph to add a key. Drag to adjust.')
        self.value.setRange(low, high)
        self.value.setSingleStep(1 if name=='rotation' else .01)
        self.value.setValue(key['value'] if key else motion.sample(points, self.local(), default))
        if key:
            self.ease.setCurrentText(key.get('ease', 'Linear'))
            for slider, value in zip(self.handles, (key.get('p1', 0), key.get('p2', 1))):
                slider.set(value)
        for slider in self.handles:
            slider.setVisible(self.ease.currentText() == 'Bézier')
        self.add_key.setEnabled(not key)
        self.add_key.setText('On key' if key else 'Add key')
        self.remove.setEnabled(bool(key))
        self.jump_to.clear()
        for item in points:
            self.jump_to.addItem(f"{stamp(item['time']-self.phase+self.begin, self.fps)}   ·   {item['value']:.3f}")
        self.jump_to.setCurrentIndex(points.index(key) if key else -1)
        self.jump_to.setEnabled(bool(points))
        help_text = 'Change a value on a key to update it. Between keys, set a value and choose Add key.'
        if name in ('focus_x', 'focus_y','zoom'):
            help_text += ' Camera keys replace preset camera moves. A zoom above 1 creates room to pan.'
        if name in ('gain','pan'):
            help_text += ' Applies to the sound in this clip. Pan ranges from −1 left to +1 right.'
        if name in ('x','y'):
            help_text += ' Position is a fraction of the frame. 0.5 is centered.'
            if flight.enabled(self.clip):
                help_text += ' The flight follows this animated anchor. Set travel to zero for precise paths.'
        if self.clip.get('animal_path'):
            help_text += ' This animal’s route controls position and scale.'
        self.about_keys.setText(help_text)
        self.busy = False

    def build_atmosphere(self):
        a = self.project.setdefault('atmosphere', motion.atmosphere(self.duration))
        switch = QCheckBox('Automate this timeline')
        switch.setChecked(True)
        self.form.addWidget(switch)
        body, form = box(False, gap=7)
        self.form.addWidget(body)

        def enabled(on):
            body.setEnabled(on)
            if on:
                self.project['atmosphere'] = a
            else:
                self.project.pop('atmosphere', None)
            self.changed()

        switch.toggled.connect(enabled)
        for key, name in (('start', 'Start'), ('duration', 'Transition length')):
            field = pair(form, name, spin(.001 if key=='duration' else 0, 86400, a[key], 1, 3, ' s'))
            field.valueChanged.connect(lambda value, k=key: self.field(a, k, value))
        for side, name in (('first', 'OPENING LIGHT'), ('last', 'CLOSING LIGHT')):
            end = a[side]
            form.addWidget(label(name, 'section'))
            light = pair(form, 'Time of day', combo(list(motion.LIGHT), end['light']))
            light.currentTextChanged.connect(lambda value, dest=end:self.field(dest,'light',value))
            options = ['Use scene weather', *scenery.WEATHER]
            weather = pair(form, 'Weather', combo(options, options[int(end['weather'])+1]))
            amount = Dial('Intensity', 0, 100, end['intensity']*100, 0, '%')
            form.addWidget(amount)
            amount.setEnabled(end['weather'] > 0)
            weather.currentIndexChanged.connect(lambda i, dest=end:self.field(dest,'weather',i-1))
            weather.currentIndexChanged.connect(lambda i, d=amount:d.setEnabled(i>1))
            amount.changed.connect(lambda v, dest=end:self.field(dest,'intensity',v/100))
        form.addWidget(label('NATURAL VARIATION', 'section'))
        self.seed_control(form, a['seed'], lambda value:self.field(a, 'seed', value))
        variation = Dial('Gusts', 0, 100, a['variation']*100, 0, '%')
        variation.changed.connect(lambda value:self.field(a, 'variation', value/100))
        form.addWidget(variation)
        hint(self.left, 'Light affects picture tracks. Weather follows the glass in animated rooms and the sky in built-in landscapes. The seed keeps each render repeatable.')

    def field(self, target, key, value):
        target[key] = value
        self.changed()

    def seed_control(self, layout, seed, callback):
        h = row(layout)
        h.addWidget(label('Seed', 'muted'))
        self.seed = spin(1, 65535, seed, 1, 0)
        self.seed.setAccessibleName('Seed')
        self.seed.valueChanged.connect(lambda value:callback(int(value)))
        h.addWidget(self.seed, 1)
        h.addWidget(button('Shuffle', lambda:self.seed.setValue(1+secrets.randbelow(65535))))

    def build_variations(self):
        self.form.addWidget(label('SCENE PRESET', 'section'))
        self.preset = combo(list(motion.VARIATIONS.values()))
        self.preset.setAccessibleName('Scene preset')
        self.preset.currentIndexChanged.connect(self.load_recipe)
        self.form.addWidget(self.preset)
        self.seed_control(self.form, 1, self.load_recipe)
        self.form.addWidget(label('SCENE DETAILS', 'section'))
        clips = self.original['clips']
        scenes = [scenery.spec_for(c) for c in clips if scenery.spec_for(c)]
        self.light = pair(self.form, 'Light', combo(list(motion.LIGHT)))
        self.weather = pair(self.form, 'Weather', combo(list(scenery.WEATHER)))
        self.weather.setEnabled(bool(scenes))
        self.decor = pair(self.form, 'Mantel', combo(['Keep existing', *scenery.DECOR.values()]))
        self.decor.setEnabled(any(scene.fireplace for scene in scenes))
        self.fire = pair(self.form, 'Fire color', combo(['Keep existing', *(v[0] for v in behavior.FLAMES.values())]))
        self.fire.setEnabled(any(c.get('room_fires') or c.get('prop') in behavior.HEARTHS for c in clips))
        self.angle = Dial('Camera roll', -8, 8, 0, 1, '°')
        self.zoom = Dial('Zoom', 100, 200, 100, 0, '%')
        for control in (self.light, self.weather, self.decor, self.fire):
            control.activated.connect(self.update_variation)
        for dial in (self.angle, self.zoom):
            self.form.addWidget(dial)
            dial.setEnabled(bool(scenes or any(c.get('room3d') for c in clips)))
            dial.changed.connect(self.update_variation)
        self.changes = hint(self.form, '')
        self.form.addWidget(button('Save as separate project…', self.save_copy))
        hint(self.form, 'Apply changes lighting, weather, grade and room acoustics in one undo step. Save a copy to keep both projects.')
        hint(self.left, 'Both views follow the playhead. Playback uses the variation’s audio. Camera roll crops the edges to fill the frame.')
        self.load_recipe()

    def load_recipe(self):
        self.variant = list(motion.VARIATIONS)[self.preset.currentIndex()]
        settings = motion.options(self.variant, int(self.seed.value()))
        self.decor.setCurrentIndex(1+list(scenery.DECOR).index(settings['decor']))
        self.fire.setCurrentIndex(1+list(behavior.FLAMES).index(settings['fire']))
        self.angle.set(settings['angle'])
        self.zoom.set(settings['zoom']*100)
        self.light.setCurrentText(settings['light'])
        self.weather.setCurrentIndex(settings['weather'])
        self.update_variation()

    def update_variation(self):
        self.project = motion.variation(self.original, self.variant, int(self.seed.value()),
            decor=[None, *scenery.DECOR][self.decor.currentIndex()],
            fire=[None, *behavior.FLAMES][self.fire.currentIndex()],
            angle=self.angle.field.value(), zoom=self.zoom.field.value()/100,
            light=self.light.currentText(), weather=self.weather.currentIndex())
        cue = self.project['atmosphere']['first']
        change = f"Grade strength {self.project['color_grade']['strength']}%   ·   {cue['light']}"
        self.changes.setText(change)
        self.changed()

    def save_copy(self):
        title = self.project['title'] + ' – ' + self.preset.currentText() + f' {int(self.seed.value())}'
        file, _ = QFileDialog.getSaveFileName(self, 'Save variation', title.replace('/', '-')+'.ember',
                                              'Embercut projects (*.ember)')
        if not file:
            return
        path = Path(file if file.endswith('.ember') else file+'.ember')
        current = getattr(self.parent(), 'path', None)
        if current and path.resolve() == Path(current).resolve():
            return self.failed('Choose a different name to preserve the open project.')
        if str(path) != file and path.exists():
            return self.failed('That project already exists. Choose another name.')
        try:
            util.savejson(path, dict(self.project, title=title))
        except OSError as e:
            QMessageBox.warning(self, 'Could not save variation', str(e))
            return
        self.message.setText('Saved '+path.name)

    def build_spatial(self):
        self.solo = QCheckBox('Solo this clip during playback')
        self.solo.setChecked(True)
        self.solo.toggled.connect(lambda on: self.player.set_solo(self.index if on else None))
        self.relisten = QTimer(self, singleShot=True, interval=160)
        self.relisten.timeout.connect(self.audition_space)
        self.finished.connect(self.relisten.stop)
        self.form.addWidget(self.solo)
        self.form.addWidget(label('SOURCE', 'section'))
        sound = self.clip.get('spatial', {})
        self.pan = Dial('Pan', -100, 100, sound.get('pan', 0)*100, 0, '%')
        self.form.addWidget(self.pan)
        self.pan.setEnabled('pan' not in self.clip.get('keyframes', {}))
        hint(self.form, 'Left −100%     ·     Center 0%     ·     Right +100%' if self.pan.isEnabled()
             else 'Pan is controlled by this clip’s keyframes.')
        self.distance = Dial('Distance', 0, 100, sound.get('distance', 0), 1, ' m')
        self.form.addWidget(self.distance)
        self.space = pair(self.form, 'Acoustics', combo(list(motion.ROOMS), sound.get('room', 'Dry')))
        self.pan.changed.connect(self.update_space)
        self.distance.changed.connect(self.update_space)
        self.space.currentTextChanged.connect(self.update_space)
        self.form.addWidget(button('Reset space', self.reset_space, 'flat'))
        hint(self.form, 'Distance softens high frequencies and lowers the level. Each room adds a different pattern of early reflections. Press Play to audition the edit.')

    def update_space(self):
        data = dict(room=self.space.currentText(), distance=self.distance.field.value(),
                    pan=self.pan.field.value()/100)
        if data == dict(room='Dry', distance=0, pan=0):
            self.clip.pop('spatial', None)
        else:
            self.clip['spatial'] = data
        if self.player.stream:
            self.relisten.start()
        else:
            self.changed()

    def audition_space(self):
        if self.player.stream:
            self.player.play(util.mixed(self.project), self.seconds(),
                             solo=self.index if self.solo.isChecked() else None)

    def reset_space(self):
        self.pan.set(0)
        self.distance.set(0)
        self.space.setCurrentText('Dry')
        self.update_space()

    def build_grade(self):
        self.grade_panel(self.form)
        self.load_grade(self.clip.get('color_grade'))
        hint(self.left, 'This grade applies only to the selected clip, before adjustment layers and timeline color.')

    def grade_panel(self, layout):
        self.sliders = {}
        self.look = pair(layout, 'Look', combo(['Custom', *color_grade.LOOKS]))
        self.look.activated.connect(self.set_look)
        for key in color_grade.DEFAULT:
            dial = Dial(key.title(), *color_grade.limits(key), 0, 0, '%' if key=='strength' else '')
            self.sliders[key] = dial
            layout.addWidget(dial)
            dial.changed.connect(self.update_grade)
        layout.addWidget(button('Reset color', lambda:self.set_look(1), 'flat'))

    def load_grade(self, settings):
        values = color_grade.settings(settings)
        for k, v in values.items():
            self.sliders[k].set(v)
        self.look.setCurrentText(next((name for name, look in color_grade.LOOKS.items()
                                       if values == color_grade.settings(look)), 'Custom'))

    def set_look(self, i):
        if i:
            self.load_grade(list(color_grade.LOOKS.values())[i-1])
            self.update_grade()

    def update_grade(self):
        grade = {k:int(d.field.value()) for k, d in self.sliders.items()}
        self.load_grade(grade)
        if self.mode == 'grade':
            if color_grade.active(grade):
                self.clip['color_grade'] = grade
            else:
                self.clip.pop('color_grade', None)
        else:
            self.current_layer()['grade'] = grade
        self.changed()

    def build_adjustments(self):
        self.layers = self.project.get('adjustments', [])
        self.stack = combo([])
        self.stack.setAccessibleName('Adjustment layer')
        self.form.addWidget(self.stack)
        self.stack.activated.connect(self.load_layer)
        actions = row(self.form)
        self.plus = button('Add', self.new_layer)
        self.up = button('Earlier', lambda:self.move_layer(-1), tip='Apply earlier in the color stack')
        self.down = button('Later', lambda:self.move_layer(1), tip='Apply later in the color stack')
        self.delete = button('Remove', self.delete_layer)
        for item in (self.plus, self.up, self.down, self.delete):
            actions.addWidget(item)
        self.layer_body, form = box(False, gap=6)
        self.form.addWidget(self.layer_body)
        self.enabled = QCheckBox('Enabled')
        self.enabled.toggled.connect(self.update_layer)
        self.name = QLineEdit()
        self.name.setAccessibleName('Layer name')
        self.name.setMaxLength(90)
        self.name.editingFinished.connect(self.update_layer)
        names = row(form)
        names.addWidget(self.enabled)
        names.addWidget(self.name, 1)
        span = row(form)
        self.start = spin(0, 86400, 0, .5, 3, ' s')
        self.length = spin(.001, 86400, 1, .5, 3, ' s')
        for field, title in ((self.start, 'Start'), (self.length, 'Duration')):
            field.setAccessibleName(title)
            field.valueChanged.connect(self.update_layer)
            span.addWidget(label(title, 'hint'))
            span.addWidget(field, 1)
        self.opacity = Dial('Opacity', 0, 100, 100, 0, '%')
        self.opacity.changed.connect(self.update_layer)
        form.addWidget(self.opacity)
        self.grade_panel(form)
        hint(self.left, 'Layers apply in list order across all tracks, before timeline color. Each range uses the timeline clock and stays in place as clips move.')
        if self.layers:
            self.load_layer(0)
        else:
            self.new_layer()

    def current_layer(self):
        return self.layers[self.stack.currentIndex()]

    def load_layer(self, i):
        previous = self.busy
        self.busy = True
        self.stack.clear()
        self.stack.addItems([f"{j+1}   ·   {v['name']}" for j,v in enumerate(self.layers)])
        self.stack.setCurrentIndex(i)
        self.plus.setEnabled(len(self.layers)<64)
        self.up.setEnabled(i>0)
        self.down.setEnabled(0<=i<len(self.layers)-1)
        self.delete.setEnabled(i>=0)
        self.layer_body.setVisible(i>=0)
        if i >= 0:
            layer = self.current_layer()
            self.enabled.setChecked(layer.get('enabled', True))
            self.name.setText(layer['name'])
            self.start.setValue(layer['start'])
            self.length.setValue(layer['duration'])
            self.opacity.set(layer['opacity']*100)
            self.load_grade(layer.get('grade'))
            if not layer['start'] <= self.seconds() < layer['start']+layer['duration']:
                self.cursor.setValue(math.ceil(layer['start'] * self.fps))
        self.busy = previous
        self.changed()

    def update_layer(self):
        if self.busy or not self.layers:
            return
        layer = self.current_layer()
        layer.update(name=self.name.text().strip() or 'Adjustment', start=self.start.value(),
                     duration=self.length.value(), opacity=self.opacity.field.value()/100,
                     enabled=self.enabled.isChecked())
        n = self.stack.currentIndex()
        self.stack.setItemText(n, f"{n+1}   ·   {layer['name']}")
        self.changed()

    def new_layer(self):
        start = self.seconds()
        self.layers.append(dict(name='Adjustment '+str(len(self.layers)+1), start=start,
                                duration=max(.001, self.duration-start), opacity=1., enabled=True,
                                grade=color_grade.settings(color_grade.LOOKS['Ember'])))
        self.project['adjustments'] = self.layers
        self.load_layer(len(self.layers)-1)

    def move_layer(self, offset):
        i = self.stack.currentIndex()
        self.layers.insert(i+offset, self.layers.pop(i))
        self.load_layer(i+offset)

    def delete_layer(self):
        i = self.stack.currentIndex()
        self.layers.pop(i)
        if not self.layers:
            self.project.pop('adjustments', None)
        self.load_layer(min(i, len(self.layers)-1))
