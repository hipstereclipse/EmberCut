"""Silent, isolated layer previews using the timeline's FFmpeg renderer."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from queue import Empty

from PySide6.QtCore import QEvent, QObject, QSize, QTemporaryDir, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QImageReader, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QListWidget, QListWidgetItem, QProgressBar,
                               QSizePolicy, QVBoxLayout, QWidget)

import atelier
import nature
import behavior
import firelight
import flight
import player
import props
import style


def steam_duration(seconds=0):
    timer = style.spin(0, 43200, seconds, 1, 2, ' s')
    timer.setAccessibleName('Steam duration')
    timer.setSpecialValueText('Continuous')
    timer.setButtonSymbols(timer.ButtonSymbols.UpDownArrows)
    timer.setToolTip('Steam fades over the last quarter of this many source seconds. '
                     'Set zero for continuous steam. Trimming or splitting keeps the elapsed time.')
    return timer


def wood_picker():
    picker = style.combo([])
    picker.setAccessibleName('Wood')
    for key, title in behavior.WOOD.items():
        picker.addItem(title, key)
    return picker


def show_pairing(picker, prop):
    """Auto follows the mantel. An explicit wood choice survives a swap."""
    wood = behavior.MANTELS.get(prop)
    picker.setItemText(0, 'Auto · '+wood.title() if wood else behavior.WOOD['default'])
    picker.setToolTip('Auto uses the wood paired with this mantel. Choose a species to keep it '
                      'when changing mantels.' if wood else '')


def _place(clip, zoom):
    """Fit the artwork and motion into a 480 px preview."""
    if flight.enabled(clip):
        # Always show a pass in the gallery, even for a delayed or split visit.
        key = clip['prop']
        width, y, travel, duration = {
            'ufo': (.43, .26, .65, 6.),
            'meteor': (.40, .27, .68, 1.8),
            'sky-lantern': (.18, .44, .29, 6.),
        }[key]
        clip.update(x=.5, y=y, w=width, fade=0., rotation=0., opacity=1., hidden=False,
                    offset=0., phase=0., phase_length=duration, duration=duration,
                    flight=dict(mode='once', travel=travel, duration=duration, fade=.18, reflect=True))
        return
    path = Path(clip['path'])
    poster = path.with_suffix('.png') if path.suffix.lower() == '.mov' else path
    size = QImageReader(str(poster)).size()
    aspect = size.width()/size.height() if size.isValid() else 1.
    sway, lift = 0., 0.
    for row in behavior.program(clip):
        strength = row['amount']/100
        if row['effect'] in ('sway', 'drift'):
            sway = max(sway, .08*strength)
        if row['effect'] in ('float', 'lift', 'drift'):
            lift = max(lift, (.26 if row['effect'] == 'lift' else .07)*strength)
    width = .95*zoom*min(1/(1+2*sway), .8*aspect/(1+lift))
    y = .5 + lift*width/(1.6*aspect) - .32*(zoom-1)
    clip.update(x=.5, y=y, w=width, opacity=1., rotation=0., fade=0., phase=0., hidden=False)


@lru_cache(maxsize=64)
def thumbnail(path):
    # Decode each catalogue image once off the GUI thread. Store only the
    # small QImage, as Qt must create the QIcon and QPixmap on the GUI thread.
    reader = QImageReader(path)
    size = reader.size()
    if size.isValid():
        reader.setScaledSize(size.scaled(104, 84, Qt.KeepAspectRatio))
    return reader.read()


class Thumbnails(QObject):
    ready = Signal()

    def __init__(self, parent, catalog, palette, combo=None):
        super().__init__(parent)
        self.palette, self.combo = palette, combo
        self.paths = [p.get('thumbnail',p['preview']) for p in catalog]
        self.job = None
        parent.finished.connect(self.stop)

    def start(self):
        if self.job:
            return
        paths = self.paths

        def read(job):
            images = []
            for path in paths:
                if job.cancel:
                    return []
                images.append(thumbnail(path))
            return images

        self.job = style.Job(read).start(self.install, lambda _: None)

    def install(self, images):
        if self.job.cancel:
            return
        for index, image in enumerate(images):
            if image.isNull():
                continue
            icon = QIcon(QPixmap.fromImage(image))
            if self.palette is not None:
                self.palette.item(index).setIcon(icon)
            if self.combo is not None:
                self.combo.setItemIcon(index, icon)
        self.ready.emit()

    def stop(self):
        if self.job:
            self.job.cancel = True


class ClipPreview(QWidget):
    """Loop a disposable copy of an action, animation program or burn excerpt."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.project = self.stream = self.title_dir = self.title = None
        self.cursor = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self.screen = player.Monitor()
        self.screen.setMinimumSize(168, 116)
        self.screen.setAccessibleName('Animation preview')
        layout.addWidget(self.screen, 1)
        controls, bar = style.box(True, gap=3)
        layout.addWidget(controls)
        self.toggle = style.tool('pause', 'Pause preview', self.pause)
        self.replay = style.tool('loop', 'Replay from the start', self.restart)
        self.toggle.setEnabled(False)
        self.replay.setEnabled(False)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setFixedHeight(4)
        self.progress.setAccessibleName('Preview progress')
        self.status = style.label('Preview', 'hint')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        bar.addWidget(self.toggle)
        bar.addWidget(self.replay)
        bar.addWidget(self.progress, 1)
        bar.addSpacing(4)
        bar.addWidget(self.status)
        self.timer = QTimer(self, interval=42)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        # Coalesce slider changes and pointer travel over menu items.
        self.delay = QTimer(self, interval=95, singleShot=True)
        self.delay.timeout.connect(self._start)

    def play(self, clip, wind=None, *, offset=0, duration=None, zoom=1):
        c = deepcopy(clip)
        speed = c.get('speed', 1)
        start = max(0, c.get('start', 0) + (offset-c.get('offset', 0))/speed)
        duration = max(1/24, duration if duration is not None else 6/speed)
        c.update(start=start, duration=duration, offset=offset, track='T1')
        c.setdefault('layer', 'prop')
        c.pop('outside',None)
        if c['layer'] == 'text':
            # A new title has no file until Apply layers. Only write to a
            # private temporary directory and never change its saved path.
            from layers import TEXT_KEYS, text_raster
            title = tuple(c.get(key) for key in TEXT_KEYS)
            if self.title != title:
                self.stop()
                self.title_dir = QTemporaryDir()
                if not self.title_dir.isValid() or not text_raster(c, 800).save(self.title_dir.filePath('title.png')):
                    self._error('Could not render the title.')
                    return
                self.title = title
            c['path'] = self.title_dir.filePath('title.png')
        elif not c.get('path') and c.get('prop'):
            c['path'] = str(props.asset(c['prop']))
        _place(c, zoom)
        still = (not nature.enabled(c) and not atelier.enabled(c) and not flight.enabled(c) and not firelight.enabled(c) and not c.get('burn')
                 and c.get('prop') not in behavior.HEARTHS
                 and Path(c['path']).suffix.lower() in ('.png', '.jpg', '.jpeg', '.bmp', '.webp')
                 and all(row['effect'] == 'rest' for row in behavior.program(c)))
        if still:
            c['duration'] = 1/24
        project = dict(width=480, height=384, fps=24, wind=deepcopy(wind), clips=[c])
        if flight.enabled(c):
            project['height'] = 270
            project['clips'].append(dict(track='V1', start=start, duration=c['duration'],
                                         path=str(style.ROOT/'scenes'/'tarn.png')))
        if project == self.project:
            return
        self.project = project
        self.screen.draw(QImage())
        self.restart()

    def _release(self):
        self.delay.stop()
        self.timer.stop()
        if self.stream is not None:
            self.stream.cancel.set()
            self.destroyed.disconnect(self.stream.cancel.set)
            self.stream = None

    def stop(self):
        self._release()
        self.project = self.title_dir = self.title = None
        self.toggle.setEnabled(False)
        self.replay.setEnabled(False)

    def restart(self):
        self._release()
        self.cursor = 0
        self.status.setText('Loading…')
        self.status.setToolTip('')
        self.progress.setValue(0)
        self.toggle.setEnabled(False)
        self.replay.setEnabled(bool(self.project))
        if self.project and self.isVisible():
            self.delay.start()

    def _start(self):
        self.cursor = 0
        clip = self.project['clips'][0]
        if nature.enabled(clip):
            # Paint from the same articulated source as the video master.
            # Moving across the shelf must not encode an entire loop per hover.
            self.timer.start()
            self._play_icon()
            self.tick()
            return
        self.stream = player.Stream(self.project, clip['start'])
        # A parent may be deleted even if its dialog never receives done().
        self.destroyed.connect(self.stream.cancel.set)
        self.stream.start()
        self.timer.start()
        self._play_icon()

    def _play_icon(self):
        playing = self.timer.isActive()
        self.toggle.setIcon(style.icon('pause' if playing else 'play'))
        name = 'Pause preview' if playing else 'Resume preview'
        self.toggle.setAccessibleName(name)
        self.toggle.setToolTip(name)

    def pause(self):
        if self.timer.isActive():
            self.timer.stop()
        elif self.stream or (self.project and nature.enabled(self.project['clips'][0])):
            self.timer.start()
        self._play_icon()

    def _error(self, message):
        self._release()
        self.screen.draw(QImage())
        self.status.setText('Preview unavailable')
        self.status.setToolTip(message)
        self.toggle.setEnabled(False)

    def tick(self):
        s = self.stream
        if self.project and nature.enabled(self.project['clips'][0]):
            from scene_overlay import paint_layers
            c = self.project['clips'][0]
            clock = self.cursor/self.project['fps']
            if clock >= c['duration']:
                self.cursor = clock = 0
            image = QImage(self.project['width'],self.project['height'],QImage.Format_RGBA8888)
            image.fill(QColor('#15181c'))
            try:
                self.show_frame(paint_layers(image,[c],c['start']+clock))
            except (RuntimeError, ValueError) as error:
                self._error(str(error))
            return
        if s is None:
            return
        s.pcm.clear()
        if s.error:
            self._error(s.error)
            return
        try:
            frame = s.frames.get_nowait()
        except Empty:
            if s.finished:
                if self.cursor:
                    self._release()
                    self._start()
                else:
                    self._error('The renderer did not return any frames.')
            return
        self.show_frame(frame)

    def show_frame(self, frame):
        self.screen.draw(frame)
        self.toggle.setEnabled(True)
        self.cursor += 1
        duration = self.project['clips'][0]['duration']
        if duration <= 1/24:
            self._release()
            self.toggle.setEnabled(False)
            self.replay.setEnabled(False)
            self.status.setText('Still image')
            return
        elapsed = min(duration, self.cursor/self.project['fps'])
        self.progress.setValue(round(elapsed/duration * 1000))
        if duration < 60:
            self.status.setText(f'{elapsed:.1f} / {duration:.1f} s')
        else:
            self.status.setText(style.stamp(elapsed)+' / '+style.stamp(duration))

    def showEvent(self, event):
        super().showEvent(event)
        if self.project and not self.stream:
            self.delay.start()

    def hideEvent(self, event):
        self._release()
        super().hideEvent(event)


class MenuPreview(QObject):
    """Temporarily cover a monitor while a candidate menu is open."""
    def __init__(self, combo, monitor, candidate, wind):
        super().__init__(combo)
        self.combo, self.monitor = combo, monitor
        self.candidate, self.wind = candidate, wind
        self.preview = None
        combo.view().installEventFilter(self)
        combo.view().setMouseTracking(True)
        combo.highlighted.connect(self.audition)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Hide and self.preview:
            self.preview.stop()
            self.preview.hide()
            self.preview.deleteLater()
            self.preview = None
        return super().eventFilter(obj, event)

    def audition(self, index):
        if index < 0 or not self.combo.view().isVisible():
            return
        clip = self.candidate(index)
        if not clip:
            return
        if self.preview is None:
            self.preview = ClipPreview(self.monitor)
            self.preview.setGeometry(self.monitor.rect())
            self.preview.setObjectName('panel')
            self.preview.setAttribute(Qt.WA_StyledBackground)
            self.preview.show()
            self.preview.raise_()
        offset = clip.get('offset', 0)
        if clip.get('burn'):
            start, end = behavior.burn_times(clip['burn'])[1:3]
            offset = start + .25*(end - start)
        self.preview.play(clip, self.wind(), offset=offset)


class PropChooser(QDialog):
    """Browse props without writing to the scene or its undo history."""
    def __init__(self, parent, catalog, index=0, wind=None):
        super().__init__(parent)
        self.catalog, self.wind = catalog, wind
        self.index, self.simulated, self.selected_wood = index, False, None
        self.selected_state = self.preview_id = None
        self.setWindowTitle('Preview props  ·  Embercut')
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        header, bar = style.box(True)
        root.addWidget(header)
        bar.addWidget(style.label('Preview props', 'head'))
        bar.addStretch()
        for group, title in (('Animal','Animals'),('Tree','Plants && trees')):
            first=next((i for i,p in enumerate(catalog) if p['id'] in nature.ITEMS and p['group']==group),None)
            if first is not None:
                bar.addWidget(style.button(title, lambda checked=False,i=first:self.jump_to(i), 'ai'))
        mantel = next((i for i, p in enumerate(catalog) if p['id'] in behavior.MANTELS), None)
        if mantel is not None:
            bar.addWidget(style.button('Mantels', lambda: self.jump_to(mantel), 'ai', 'Fire',
                                       tip='Compare mantel designs and firewood'))
        sky = next((i for i, p in enumerate(catalog) if p['id'] == 'ufo'), None)
        if sky is not None:
            bar.addWidget(style.button('Sky props', lambda: self.jump_to_sky(sky), 'ai', 'spark',
                                       tip='Jump to the UFO, meteor and sky lantern'))
        root.addWidget(style.label('Hover over a prop or use the arrow keys to see it before adding it.', 'muted'))
        area, columns = style.box(True, gap=10)
        root.addWidget(area, 1)
        left, v = style.box(margin=6, style='panel')
        columns.addWidget(left, 1)
        self.list = QListWidget()
        self.list.setAccessibleName('Available props')
        self.list.setMinimumWidth(236)
        self.list.setIconSize(QSize(52, 42))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.setMouseTracking(True)
        self.list.setCursor(Qt.PointingHandCursor)
        v.addWidget(self.list)
        for prop in catalog:
            item = QListWidgetItem(prop['name'])
            item.setSizeHint(QSize(215, 50))
            self.list.addItem(item)
        self.thumbnails = Thumbnails(self, catalog, self.list)
        right, v = style.box(margin=12, style='panel')
        columns.addWidget(right, 2)
        header, bar = style.box(True)
        v.addWidget(header)
        self.name = style.label('', 'title')
        self.name.setTextFormat(Qt.PlainText)
        self.name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.name, 1)
        self.closeup = style.button('Close-up', style='flat', symbol='expand',
                                    tip='Inspect the firewood without changing the layer size')
        self.closeup.setCheckable(True)
        self.closeup.toggled.connect(lambda: self.select(self.list.currentRow()))
        bar.addWidget(self.closeup)
        self.group = style.label('', 'badge')
        bar.addWidget(self.group)
        self.preview = ClipPreview()
        v.addWidget(self.preview, 1)
        options, controls = style.box(True, gap=14)
        v.addWidget(options)
        self.simulation = QCheckBox('Firelight simulation')
        self.simulation.setChecked(True)
        self.simulation.setToolTip('Use animated light, smoke particles and scene wind. Edit in Firelight after adding.')
        self.simulation.toggled.connect(lambda: self.select(self.list.currentRow()))
        controls.addWidget(self.simulation)
        self.state_row, state_layout = style.box(True, gap=7)
        self.motion = style.combo([])
        self.motion.setAccessibleName('Object animation')
        self.motion.currentIndexChanged.connect(lambda _: self.select(self.list.currentRow()))
        state_layout.addWidget(style.label('Animation', 'hint'))
        state_layout.addWidget(self.motion, 1)
        controls.addWidget(self.state_row, 1)
        self.season = style.combo(list(nature.SEASONS.values()), 'Summer')
        self.season.setAccessibleName('Season')
        self.season.currentIndexChanged.connect(lambda _: self.select(self.list.currentRow()))
        controls.addWidget(self.season)
        self.outdoors = QCheckBox('Outside')
        self.outdoors.setToolTip('Place behind the other objects, visible through the glass in a windowed scene.')
        self.outdoors.toggled.connect(lambda _: self.select(self.list.currentRow()))
        controls.addWidget(self.outdoors)
        self.wood_row, line = style.box(True, gap=7)
        controls.addWidget(self.wood_row, 1)
        self.wood = wood_picker()
        self.wood.currentIndexChanged.connect(lambda: self.select(self.list.currentRow()))
        line.addWidget(style.label('Wood', 'hint'))
        line.addWidget(self.wood, 1)
        footer, bar = style.box(True)
        root.addWidget(footer)
        self.hint = style.label('', 'hint')
        bar.addWidget(self.hint)
        bar.addStretch()
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        self.apply = style.button('Add prop', self.accept, 'accent', 'plus')
        self.apply.setEnabled(bool(catalog))
        bar.addWidget(self.apply)
        self.hover = QTimer(self, interval=150, singleShot=True)
        self.hover.timeout.connect(lambda: self.list.setCurrentRow(self.hovered))
        self.list.viewport().installEventFilter(self)
        self.list.itemEntered.connect(self.browse)
        self.list.currentRowChanged.connect(self.select)
        self.list.setCurrentRow(max(0, min(index, len(catalog)-1)))
        self.resize(810, 585)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Leave:
            self.hover.stop()
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        super().showEvent(event)
        self.thumbnails.start()

    def browse(self, item):
        self.hovered = self.list.row(item)
        self.hover.start()

    def jump_to(self, index):
        self.hover.stop()
        self.list.setCurrentRow(index)
        self.list.scrollToItem(self.list.item(index), QListWidget.PositionAtTop)
        self.list.setFocus()

    def jump_to_sky(self, index):
        self.jump_to(index)

    def select(self, i):
        self.hover.stop()
        if i < 0:
            return
        prop = self.catalog[i]
        self.name.setText(prop['name'])
        self.group.setText(prop['group'])
        living = prop['id'] in nature.ITEMS
        seasonal = nature.seasonal(prop['id'])
        self.outdoors.setVisible(living or prop['id']=='cat')
        self.season.setVisible(seasonal)
        self.selected_season = list(nature.SEASONS)[self.season.currentIndex()] if seasonal else None
        self.selected_outside = (living or prop['id']=='cat') and self.outdoors.isChecked()
        self.state_row.setVisible(prop['id'] in atelier.ITEMS or living)
        if self.preview_id != prop['id']:
            self.preview_id = prop['id']
            self.motion.blockSignals(True)
            self.motion.clear()
            if prop['id'] in atelier.ITEMS or living:
                for key, label in behavior.states(dict(prop=prop['id'])).items():
                    self.motion.addItem(label, key)
            self.motion.blockSignals(False)
        self.selected_state = self.motion.currentData()
        eligible = prop['id'] in firelight.SOURCES
        self.simulation.setVisible(eligible)
        self.simulated = eligible and self.simulation.isChecked()
        fireplace = prop['id'] in behavior.HEARTHS
        self.closeup.setVisible(fireplace)
        self.wood_row.setVisible(fireplace)
        show_pairing(self.wood, prop['id'])
        self.selected_wood = self.wood.currentData() if fireplace else None
        animated = fireplace or prop['path'].lower().endswith('.mov')
        self.hint.setText('Animation loops silently.' if animated else 'Still prop. Add motion in Animation sequence.')
        if prop['id'] in flight.MOTIONS:
            self.hint.setText('After adding, use Flight & timing to set a path and schedule visits.')
        clip = dict(prop=prop['id'], path=prop['path'], program=props.default_actions(prop['id']),
                    **atelier.new_drink(prop['id']))
        if self.selected_state:
            clip['program'][0]['state'] = self.selected_state
            self.hint.setText('Add with this animation. Schedule changes on the timeline.')
            if atelier.has_steam(clip) and self.selected_state != 'still':
                self.hint.setText('After placing, set Steam and Steam duration in Layers or the Inspector.')
        if living:
            clip['season'] = self.selected_season
            self.hint.setText('Use Animation sequence to combine moves after placing the object.')
        if self.selected_wood:
            clip['wood'] = self.selected_wood
        if self.simulated:
            clip['firelight'] = {'enabled': True}
        self.preview.play(clip, self.wind, zoom=2.2 if fireplace and self.closeup.isChecked() else 1)

    def done(self, result):
        self.hover.stop()
        self.preview.stop()
        if result == QDialog.Accepted:
            self.index = self.list.currentRow()
        super().done(result)
