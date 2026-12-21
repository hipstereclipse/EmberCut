"""Audition firelight and scene wind on a disposable timeline copy."""
from copy import deepcopy
from math import ceil
from queue import Empty
from random import SystemRandom

from PySide6.QtCore import Qt, QEvent, QTimer, QTemporaryDir, QSignalBlocker
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QScrollArea,
                               QSizePolicy, QSlider, QVBoxLayout)

import engine
import fire_fit
import firelight
import player
import style
import util
from wind_ui import WindEditor


class FirelightDialog(QDialog):
    def __init__(self, parent, project, index, seconds):
        super().__init__(parent)
        self.setWindowTitle('Firelight & wind  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.index = index
        self.original = project
        self.clip = project['clips'][index]
        self.candle = self.clip['prop'] in firelight.CANDLES
        self.has_coals = bool(firelight.fuels(self.clip))
        self.fps = int(project['fps'])
        self.duration = engine.length(project)
        self.values = firelight.settings(self.clip)
        self.values['enabled'] = True
        self.seconds = seconds
        if not self.clip['start'] <= seconds < self.clip['start']+self.clip['duration']:
            self.seconds = self.clip['start']
        self.timer = QTimer(self, interval=max(1, round(1000/self.fps)))
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.delay = QTimer(self, interval=110, singleShot=True)
        self.delay.timeout.connect(self.start)
        self.stream = self.frame = self.hover = None
        self.playing = True
        self.controls, self.presets = {}, {}
        self.images = QTemporaryDir()
        self.scratch = deepcopy(project)
        self.others = [i for i, c in enumerate(project['clips']) if i != index and
                       c.get('layer') == 'prop' and c.get('prop') in firelight.SOURCES and
                       not firelight.enabled(c) and not c.get('hidden')]
        self.build()
        self.position(self.seconds)
        area = self.screen().availableGeometry()
        self.resize(min(1230, area.width()-28), min(786, area.height()-58))

    def build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)
        top, header = style.box(True, gap=10)
        header.addWidget(style.label('Firelight & wind', 'head'))
        name = style.label(self.clip.get('name', self.clip['prop']), 'badge')
        name.setTextFormat(Qt.PlainText)
        name.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        header.addWidget(name)
        header.addStretch()
        self.enable = QCheckBox('Simulate this '+('candle' if self.candle else 'fireplace'))
        self.enable.setChecked(True)
        header.addWidget(self.enable)
        layout.addWidget(top)
        main = QHBoxLayout()
        main.setSpacing(12)
        layout.addLayout(main, 1)

        left, body = style.box(margin=12, gap=9, style='panel')
        main.addWidget(left, 1)
        head, bar = style.box(True)
        self.status = style.label('Preparing preview…', 'hint')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.status, 1)
        self.original_button = style.button('Original', style='flat', symbol='eye',
                                           tip='Compare with the saved scene before these changes')
        self.original_button.setCheckable(True)
        self.original_button.toggled.connect(self.restart)
        self.zoom = style.button('Close-up', style='flat', symbol='expand')
        self.zoom.setCheckable(True)
        self.zoom.toggled.connect(self.draw)
        bar.addWidget(self.original_button)
        bar.addWidget(self.zoom)
        body.addWidget(head)
        self.monitor = player.Monitor()
        self.monitor.setMinimumSize(310, 175)
        body.addWidget(self.monitor, 1)
        transport, bar = style.box(True)
        self.play = style.tool('pause', 'Pause preview', self.toggle)
        bar.addWidget(self.play)
        bar.addWidget(style.tool('loop', 'Replay from the start of this clip',
                                 lambda: self.seek(self.clip['start'], True)))
        self.scrub = QSlider(Qt.Horizontal)
        self.scrub.setAccessibleName('Preview the scene at a timeline position')
        self.scrub.setRange(0, max(0, ceil(self.duration*self.fps)-1))
        self.scrub.valueChanged.connect(lambda v: self.seek(v/self.fps))
        bar.addWidget(self.scrub, 1)
        self.clock = style.label('', 'time')
        bar.addWidget(self.clock)
        body.addWidget(transport)
        body.addWidget(style.line())
        head, bar = style.box(True)
        bar.addWidget(style.label('FLAME PRESETS', 'section'))
        bar.addStretch()
        bar.addWidget(style.label('Hover to preview  ·  Click to keep', 'hint'))
        body.addWidget(head)
        strip, bar = style.box(True)
        profiles = [
            ('Quiet', dict(power=.69, flicker=.19, light=.47, radius=.82, shadows=.48,
                           density=.08 if self.candle else .21, turbulence=.23, linger=2., sparks=0.)),
            ('Natural', firelight.settings(dict(prop=self.clip['prop']))),
            ('Lively', dict(power=1.27, flicker=.86, light=1.08, radius=1.28, shadows=.87,
                            density=.38 if self.candle else .62, turbulence=.79, linger=4.8, sparks=.64)),
            ('Smoky', dict(power=.72, flicker=.55, light=.65, radius=.91, shadows=.76,
                           density=.95, turbulence=.64, linger=7.5, sparks=.11))]
        for title, values in profiles:
            button = style.button(title, style='tab')
            button.setCheckable(True)
            self.presets[button] = {k: v for k, v in values.items() if k in firelight.FIELDS
                                    and k not in ('snuff', 'seed', 'ember_glow') and (not self.candle or k != 'sparks')}
            button.installEventFilter(self)
            button.clicked.connect(lambda _, b=button: self.choose(b))
            bar.addWidget(button, 1)
        body.addWidget(strip)
        self.also = QCheckBox(f'Enable simulation on {len(self.others)} other fire source'
                              + ('s' if len(self.others) != 1 else ''))
        self.also.setVisible(bool(self.others))
        self.also.toggled.connect(self.restart)
        body.addWidget(self.also)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedWidth(401)
        main.addWidget(scroll)
        right, form = style.box(margin=(12, 11, 14, 11), gap=8, style='panel')
        scroll.setWidget(right)
        group, bar = style.box(True)
        bar.addWidget(style.label('Flame & light', 'title'))
        bar.addStretch()
        bar.addWidget(style.button('New variation', self.reseed, 'flat', 'spark'))
        form.addWidget(group)
        self.slider(form, 'power', 'Flame size')
        self.slider(form, 'flicker', 'Flicker')
        if self.has_coals:
            self.slider(form, 'ember_glow', 'Ember glow')
            self.controls['ember_glow'][0].setToolTip(
                'Adjust glowing cracks, coals and their reflections independently of flame size.')
        self.slider(form, 'light', 'Room light')
        self.slider(form, 'radius', 'Light reach')
        self.slider(form, 'shadows', 'Cast shadows')
        form.addWidget(style.line())
        form.addWidget(style.label('Smoke' if self.candle else 'Smoke & sparks', 'title'))
        self.slider(form, 'density', 'Density')
        self.slider(form, 'linger', 'Linger')
        self.slider(form, 'turbulence', 'Turbulence')
        if self.candle:
            item, row = style.box(True)
            self.snuff = QCheckBox('Snuff at')
            self.snuff.setToolTip('Stop the flame at this point on the timeline and let the last smoke drift away.')
            self.snuff.setChecked(self.values['snuff'] >= 0)
            self.speed = self.clip.get('speed', 1)
            self.source_zero = self.clip['start'] - self.clip.get('offset', 0)/self.speed
            cut = self.source_zero + self.values['snuff']/self.speed if self.snuff.isChecked() else self.seconds+3
            self.cut = style.spin(min(self.source_zero, self.clip['start']),
                                  max(cut, self.clip['start']+self.clip['duration']) if self.snuff.isChecked()
                                  else self.clip['start']+self.clip['duration'], cut, .1, 2, ' s')
            self.cut.setEnabled(self.snuff.isChecked())
            self.cut.setAccessibleName('Snuff at timeline second')
            self.snuff.toggled.connect(self.set_cut)
            self.cut.valueChanged.connect(self.set_cut)
            row.addWidget(self.snuff)
            row.addWidget(self.cut, 1)
            row.addWidget(style.button('At playhead', self.snuff_here, 'flat', 'marker'))
            form.addWidget(item)
        else:
            self.slider(form, 'sparks', 'Sparks')
        form.addWidget(style.line())
        self.wind = WindEditor(firelight.wind(self.original), self.duration, self.seconds)
        self.wind.changed.connect(self.changed)
        self.wind.seek.connect(self.seek)
        form.addWidget(self.wind)
        form.addStretch()
        self.enable.toggled.connect(self.restart)
        self.match_preset()

        footer, bar = style.box(True)
        tip = style.label('Preview is silent. Wind follows timeline time across all simulated fires.', 'hint')
        tip.setWordWrap(True)
        bar.addWidget(tip, 1)
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        self.apply = style.button('Apply firelight', self.accept, 'accent')
        bar.addWidget(self.apply)
        layout.addWidget(footer)

    def slider(self, layout, key, title):
        item, row = style.box(True)
        label = style.label(title, 'muted')
        label.setFixedWidth(100)
        row.addWidget(label)
        slider = QSlider(Qt.Horizontal)
        slider.setAccessibleName(title)
        _, low, high = firelight.FIELDS[key]
        scale = 10 if key == 'linger' else 100
        slider.setRange(round(low*scale), round(high*scale))
        row.addWidget(slider, 1)
        value = style.label('', 'time')
        value.setFixedWidth(58)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(value)
        self.controls[key] = slider, scale
        slider.setValue(round(self.values[key]*scale))
        def update(n):
            value.setText(f'{n/10:.1f} s' if key == 'linger' else f'{n}%')
        def edit(n):
            update(n)
            self.values[key] = n/scale
            self.match_preset()
            self.changed()
        update(slider.value())
        slider.valueChanged.connect(edit)
        layout.addWidget(item)

    def eventFilter(self, obj, event):
        if obj in self.presets:
            if event.type() == QEvent.Enter:
                self.hover = obj
                self.changed()
            elif event.type() == QEvent.Leave and self.hover == obj:
                self.hover = None
                self.changed()
        return super().eventFilter(obj, event)

    def choose(self, button):
        self.hover = None
        self.values.update(self.presets[button])
        for key, (slider, scale) in self.controls.items():
            slider.setValue(round(self.values[key]*scale))
        self.match_preset()
        self.changed()

    def match_preset(self):
        for button, values in self.presets.items():
            button.setChecked(all(self.values[k] == v for k, v in values.items()))

    def reseed(self):
        self.values['seed'] = SystemRandom().randint(1, 65535)
        self.changed()

    def snuff_here(self):
        self.cut.setValue(self.seconds)
        self.snuff.setChecked(True)

    def set_cut(self):
        self.cut.setEnabled(self.snuff.isChecked())
        self.values['snuff'] = max(0., (self.cut.value()-self.source_zero)*self.speed) if self.snuff.isChecked() else -1
        self.changed()

    def settings(self, preview=False):
        result = dict(self.values, enabled=self.enable.isChecked())
        if preview and self.hover is not None:
            result.update(self.presets[self.hover])
        return result

    def edit(self, p, preview=False):
        p['clips'][self.index]['firelight'] = self.settings(preview)
        p['wind'] = self.wind.settings()
        if self.also.isChecked():
            for i in self.others:
                p['clips'][i]['firelight'] = dict(firelight.settings(p['clips'][i]), enabled=True)

    def changed(self):
        if self.original_button.isChecked():
            return
        if self.stream and self.playing and not self.stream.finished:
            self.stream.live.update(self.settings(True), self.wind.settings())
            self.note()
        else:
            self.restart()

    def position(self, seconds):
        self.seconds = min(max(0, seconds), self.scrub.maximum()/self.fps)
        self.wind.set_time(seconds)
        with QSignalBlocker(self.scrub):
            self.scrub.setValue(round(self.seconds*self.fps))
        self.clock.setText(style.stamp(self.seconds, self.fps))

    def seek(self, seconds, play=False):
        self.playing = play
        self.position(seconds)
        self.restart()

    def toggle(self):
        self.playing = not self.playing
        if not self.stream or self.playing:
            self.restart()
        else:
            self.stop()
            self.note()
            self.icon()

    def icon(self):
        self.play.setIcon(style.icon('pause' if self.playing else 'play'))
        name = 'Pause preview' if self.playing else 'Play preview'
        self.play.setAccessibleName(name)
        self.play.setToolTip(name)

    def note(self):
        text = 'Playing' if self.playing else 'Paused'
        if self.original_button.isChecked():
            text += '  ·  Original scene'
        elif self.hover is not None:
            text += '  ·  '+self.hover.text()+' preview'
        elif not self.clip['start'] <= self.seconds < self.clip['start'] + self.clip['duration']:
            text += '  ·  Outside this clip'
        elif self.clip.get('hidden') or self.original.get('mix', {}).get('T1', {}).get('off'):
            text += '  ·  Layer hidden'
        self.status.setText(text)

    def stop(self):
        self.timer.stop()
        self.delay.stop()
        if self.stream:
            self.stream.cancel.set()
            self.destroyed.disconnect(self.stream.cancel.set)
            self.stream = None

    def restart(self):
        self.stop()
        self.icon()
        self.status.setText('Loading preview…')
        if self.isVisible():
            self.delay.start()

    def start(self):
        # New titles in Layers need a private raster until Apply layers.
        for i, c in enumerate(self.scratch['clips']):
            if c.get('layer') == 'text' and not c.get('path'):
                from layers import text_raster
                path = self.images.filePath(f'title-{i}.png')
                if self.images.isValid() and text_raster(c).save(path):
                    c['path'] = path
                else:
                    c['hidden'] = True
        p = util.mixed(self.scratch)
        if not self.original_button.isChecked():
            self.edit(p, True)
        for c in p['clips']:
            c['muted'] = True
        self.begin = self.seconds
        self.cursor = 0
        self.stream = player.Stream(p, self.begin, live=firelight.Live(self.index))
        self.destroyed.connect(self.stream.cancel.set)
        self.stream.start()
        self.timer.start()

    def tick(self):
        s = self.stream
        if not s:
            return
        s.pcm.clear()
        if s.error:
            self.status.setText('Preview unavailable  ·  '+s.error.splitlines()[-1])
            self.status.setToolTip(s.error)
            self.stop()
            return
        try:
            frame = s.frames.get_nowait()
        except Empty:
            if s.finished:
                self.stop()
                if self.cursor and self.playing:
                    self.seek(self.clip['start'], True)
            return
        if self.playing:
            self.position(self.begin + self.cursor/self.fps)
        self.cursor += 1
        self.frame = frame
        self.draw()
        self.note()
        if not self.playing:
            self.stop()

    def draw(self):
        if self.frame is None:
            return
        image = self.frame
        if self.zoom.isChecked():
            w, h = image.width(), image.height()
            clip = fire_fit.placed(self.clip, w/h) if self.clip.get('fire_fit') and h else self.clip
            extent = min(w, h, max(96, int(w*clip.get('w', .25)*(1.75 if self.candle else .78))))
            x = max(0, min(w-extent, round(w*clip['x']-extent/2)))
            y = max(0, min(h-extent, round(h*clip['y']-extent/2)))
            image = image.copy(x, y, extent, extent)
        self.monitor.draw(image)

    def showEvent(self, event):
        super().showEvent(event)
        self.restart()

    def done(self, result):
        self.stop()
        super().done(result)
