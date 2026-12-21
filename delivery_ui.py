"""Loop Studio and the persistent render queue. All media work runs off the UI thread."""
from copy import deepcopy
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import tempfile

from PySide6.QtCore import (Qt, QUrl, QObject, QSettings, QStandardPaths, QLockFile,
                            QEventLoop, QTimer)
from PySide6.QtGui import QDesktopServices, QPixmap, QGuiApplication
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
    QCheckBox, QListWidget, QListWidgetItem, QProgressBar, QInputDialog, QFileDialog,
    QMessageBox, QMenu, QSlider, QSizePolicy, QButtonGroup, QStackedWidget)

import delivery
import engine
import motion
import util
from style import box, button, combo, label, line, spin, stamp, Job


def _row(*widgets):
    widget, layout = box(True, gap=8)
    for control in widgets:
        if control is None:
            layout.addStretch()
        elif isinstance(control, str):
            layout.addWidget(label(control, 'muted'))
        else:
            layout.addWidget(control)
    return widget


def _note(text='', style='hint'):
    result = label(text, style)
    result.setTextFormat(Qt.PlainText)
    result.setWordWrap(True)
    return result


def _name(field, name):
    field.setAccessibleName(name)
    field.setToolTip(name)
    return field


def _progress():
    bar = QProgressBar()
    bar.setRange(0, 1000)
    bar.setValue(0)
    bar.setTextVisible(False)
    bar.setFixedHeight(6)
    return bar


def _slug(text):
    return re.sub(r'[^\w .()-]', '', text).strip(' .')[:80] or 'Embercut'


def _range(studio, kind):
    end = engine.length(studio.p)
    if kind == 'Selected clip':
        if not 0 <= studio.idx < len(studio.p['clips']):
            raise ValueError('Select a timeline clip first.')
        clip = studio.p['clips'][studio.idx]
        return clip['start'], clip['start'] + clip['duration']
    if kind == 'Between markers':
        marks = [0., *(t for t in sorted(studio.p.get('markers', [])) if 0 < t < end), end]
        index = max(i for i,t in enumerate(marks[:-1]) if t <= studio.t)
        return marks[index], marks[index+1]
    return 0., end


class Range:
    def __init__(self, studio, changed):
        self.studio = studio
        self.changed = changed
        self.source = _name(combo(['Full timeline', 'Selected clip', 'Between markers', 'Custom']),
                            'Use the timeline, selected clip length or markers around the playhead')
        self.source.setMinimumWidth(145)
        self.start = _name(spin(0, 86400, 0, .1, 3, ' s'), 'In point in seconds')
        self.end = _name(spin(0, 86400, 0, .1, 3, ' s'), 'Out point in seconds')
        self.overlap = _name(spin(0, 8, 0, .1, 3, ' s'), 'Overlap at the loop join, zero for a cut')
        self.overlap.setSpecialValueText('Off')
        self.source.currentTextChanged.connect(self.sync)
        self.start.valueChanged.connect(self._manual)
        self.end.valueChanged.connect(self._manual)
        self.overlap.valueChanged.connect(changed)
        self.row = _row(self.source, _row('In', self.start), _row('Out', self.end))
        self.syncing = False

    def set(self, first, stop, overlap, kind='Custom'):
        self.syncing = True
        self.source.setCurrentText(kind)
        self.start.setValue(first)
        self.end.setValue(stop)
        self.overlap.setValue(overlap)
        self.syncing = False
        self.changed()

    def sync(self):
        if self.syncing:
            return
        kind = self.source.currentText()
        if kind != 'Custom':
            try:
                first, stop = _range(self.studio, kind)
            except ValueError:
                first, stop = 0., 0.
            self.set(first, stop, self.overlap.value(), kind)

    def _manual(self):
        if not self.syncing:
            self.source.setCurrentText('Custom')
            self.changed()

    def span(self):
        if self.source.currentText() == 'Custom':
            first, stop = self.start.value(), self.end.value()
        else:
            first, stop = _range(self.studio, self.source.currentText())
        return delivery.Span.make(self.studio.p, first, stop, self.overlap.value())


class LoopStudio(QDialog):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.setWindowTitle('Loop Studio')
        self.resize(720, 630)
        self.job = None
        self.temp = None
        self.ready = False
        self.closing = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(_row(label('Loop Studio', 'head'), None, label('END  →  START', 'badge')))
        self.range = Range(studio, self.changed)
        layout.addWidget(self.range.row)
        self.timing = label('', 'time')
        self.auto_button = button('Auto', self.auto)
        layout.addWidget(_row('Overlap', self.range.overlap, self.auto_button,
                              None, self.timing))
        self.screen = label('Compare the original cut and a blended join.', 'screen')
        self.screen.setAlignment(Qt.AlignCenter)
        self.screen.setMinimumSize(400, 160)
        self.screen.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        layout.addWidget(self.screen, 1)
        self.seek = _name(QSlider(Qt.Horizontal), 'Preview position')
        layout.addWidget(self.seek)
        self.play = button('Play', self.toggle)
        self.cut = button('A   Cut', lambda: self.listen(False), 'tab')
        self.blend = button('B   Blended', lambda: self.listen(True), 'tab')
        self.group = QButtonGroup(self)
        for widget in (self.cut, self.blend):
            widget.setCheckable(True)
            self.group.addButton(widget)
        self.clock = label('', 'time')
        self.mute = QCheckBox('Mute')
        layout.addWidget(_row(self.play, self.cut, self.blend, None, self.clock, self.mute))
        self.meters = _note('Analyze the join to measure picture change, audio step and level shift.')
        layout.addWidget(self.meters)
        self.status = _note()
        layout.addWidget(self.status)
        self.progress = _progress()
        layout.addWidget(self.progress)
        self.review = button('Analyze && preview', self.analyze)
        self.apply = button('Use in render queue', self.accept, 'accent')
        layout.addWidget(_row(button('Close', self.reject, 'flat'), None, self.review, self.apply))
        self.player = QMediaPlayer(self)
        if QGuiApplication.platformName() not in ('offscreen','minimal'):
            self.audio = QAudioOutput(self)
            self.audio.setVolume(.72)
            self.player.setAudioOutput(self.audio)
            self.mute.toggled.connect(self.audio.setMuted)
        else:
            self.mute.setEnabled(False)
        self.player.setLoops(QMediaPlayer.Infinite)
        self.video = QVideoSink(self)
        self.player.setVideoSink(self.video)
        self.video.videoFrameChanged.connect(self.frame)
        self.player.durationChanged.connect(self.seek.setMaximum)
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self.position)
        self.player.playingChanged.connect(lambda on: self.play.setText('Pause' if on else 'Play'))
        self.player.errorOccurred.connect(lambda *_: self.status.setText(self.player.errorString()))

    def auto(self):
        self.range.overlap.setValue(max(.001, min(2., (self.range.end.value()-self.range.start.value())*.1)))

    def changed(self):
        self.player.stop()
        self.ready = False
        for w in (self.play, self.cut, self.blend, self.seek):
            w.setEnabled(False)
        self.progress.setValue(0)
        self.clock.clear()
        self.meters.setText('Analyze the join to measure picture change, audio step and level shift.')
        self.screen.setText('The preview plays the last few seconds into the opening.')
        try:
            span = self.range.span()
            if not span.blend or (span.stop-span.first)//2 <= span.blend:
                raise ValueError('Choose an overlap between one frame and just under half of the range.')
            self.timing.setText(f'{span.blend} frames blended   ·   {span.seconds:.3f} s per cycle')
            self.status.setText('The head overlaps the tail. The edited timeline stays intact.')
            valid = True
        except ValueError as error:
            self.timing.clear()
            self.status.setText(str(error))
            valid = False
        self.review.setEnabled(valid)
        self.apply.setEnabled(valid)


    def frame(self, frame):
        if self.ready and frame.isValid():
            image = frame.toImage()
            if not image.isNull():
                self.screen.setPixmap(QPixmap.fromImage(image).scaled(
                    self.screen.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def position(self, ms):
        if not self.seek.isSliderDown():
            self.seek.setValue(ms)
        if self.ready:
            self.clock.setText(f'{ms/1000:.2f}   /   {self.player.duration()/1000:.2f} s')

    def toggle(self):
        self.player.pause() if self.player.isPlaying() else self.player.play()

    def listen(self, blended):
        if not self.ready:
            return
        path = Path(self.temp.name)/('blend.mp4' if blended else 'cut.mp4')
        (self.blend if blended else self.cut).setChecked(True)
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()

    def busy(self, on):
        for control in (self.range.row, self.range.overlap, self.apply, self.auto_button):
            control.setEnabled(not on)
        self.review.setText('Cancel preview' if on else 'Analyze && preview')

    def cleanup(self):
        self.ready = False
        self.player.stop()
        self.player.setSource(QUrl())
        if self.temp is not None:
            self.temp.cleanup()
            self.temp = None

    def analyze(self):
        if self.job:
            self.job.cancel = True
            return
        self.cleanup()
        self.changed()
        self.busy(True)
        self.status.setText('Rendering the two ends of this range…')
        self.temp = tempfile.TemporaryDirectory(prefix='embercut-loop-')
        p = deepcopy(util.mixed(self.studio.p))
        span = self.range.span()
        folder = self.temp.name
        self.job = Job(lambda j: delivery.audition(p, span, folder, j.events.progress.emit, lambda: j.cancel))
        self.job.start(self.finish, self.failed, lambda n: self.progress.setValue(round(n*1000)))

    def finish(self, metrics):
        self.busy(False)
        self.job = None
        if self.closing:
            self.reject()
            return
        self.ready = True
        self.progress.setValue(1000)
        for w in (self.play, self.cut, self.blend, self.seek):
            w.setEnabled(True)
        self.meters.setText(f"Original cut    ·    Picture change {metrics['picture']:.1f}%    ·    "
                            f"Audio step {metrics['step']*100:.1f}% FS    ·    Level shift {metrics['levels']:.1f} dB")
        self.meters.setToolTip('Mean RGB difference between frames, largest sample step as a percentage '
                               'of full scale and absolute RMS difference across the adjacent 100 ms.')
        self.status.setText(f"The cut is at {metrics['join']:.2f} s. The blend starts at "
                            f"{metrics['join'] - self.range.span().fade:.2f} s.")
        self.listen(True)

    def failed(self, message):
        self.job = None
        self.busy(False)
        self.status.setText(message[:240])
        self.cleanup()
        if self.closing:
            self.reject()

    def reject(self):
        if self.job:
            self.job.cancel = True
            self.status.setText('Stopping preview…')
            self.closing = True
        else:
            super().reject()


@dataclass
class Entry:
    project: dict
    span: delivery.Span
    path: str
    profile: delivery.Profile
    repeat: float
    cache: bool
    status: str = 'Waiting'
    detail: str = ''


class RenderQueue(QDialog):
    SIZES = ['Original', '1280 px', '1920 px', '2560 px', '3840 px']

    def __init__(self, owner):
        self.owner = owner
        self.studio = owner.studio
        super().__init__(self.studio)
        self.setWindowTitle('Render queue')
        self.resize(950, 600)
        self.entries = []
        self.job = self.running = self.measure = None
        self.paused = self.suspending = False
        self.settings = QSettings()
        self.profiles = delivery.PRESETS.copy()
        try:
            for k, v in json.loads(self.settings.value('delivery/profiles','{}')).items():
                if k not in self.profiles:
                    self.profiles[k] = delivery.Profile(**v)
        except (TypeError, ValueError, AttributeError):
            pass
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)
        root.addWidget(_row(label('Render queue','head'), None, label('MP4   ·   H.264   ·   AAC','badge')))
        body = QHBoxLayout()
        body.setSpacing(12)
        root.addLayout(body, 1)

        card, left = box(margin=14, gap=9, style='panel')
        body.addWidget(card)
        self.range = Range(self.studio, self.summary)
        left.addWidget(label('SOURCE RANGE', 'section'))
        left.addWidget(self.range.row)
        self.repeat = _name(spin(0, 720, 0, 1, 2, ' min'), 'Total output length, including all repeats')
        self.repeat.setSpecialValueText('One cycle')
        left.addWidget(_row('Overlap', self.range.overlap, button('Loop Studio', self.review),
                            None, 'Repeat to', self.repeat))
        left.addWidget(line())
        self.profile = _name(combo(list(self.profiles)), 'Delivery profile')
        self.profile.setMinimumWidth(175)
        self.remove = button('Remove', self.remove_profile, 'flat')
        left.addWidget(_row(label('PROFILE','section'), self.profile, None,
                            button('Save as…', self.save_profile), self.remove))
        self.resolution = _name(combo(self.SIZES), 'Maximum long edge, preserving aspect ratio')
        self.resolution.setMinimumWidth(106)
        self.crf = _name(spin(12, 30, 17, 1, 0), 'Quality setting, lower values retain more detail')
        self.audio = _name(spin(96, 320, 256, 8, 0, ' kb/s'), 'AAC bitrate')
        self.target = _name(spin(-30, -9, -14, 1, 0, ' LUFS'), 'Integrated loudness target')
        self.norm = QCheckBox('Normalize')
        self.analyze = button('Measure mix', self.loudness)
        left.addWidget(_row('Long edge', self.resolution, 'Quality', self.crf, 'Audio', self.audio))
        left.addWidget(_row(self.norm, self.target, None, self.analyze))
        self.level = _note('Two-pass loudness correction limits true peaks to −1.5 dBTP.')
        left.addWidget(self.level)
        self.gpu = QCheckBox('Try GPU')
        self.gpu.setToolTip('Try NVENC or VAAPI with hardware scaling. Fall back to CPU on failure.')
        self.cache = QCheckBox('Reuse picture sections')
        self.cache.setChecked(True)
        self.cache.setToolTip('Keep up to 4 GiB of reusable rendered sections in the local cache.')
        self.clear = button('Clear cache', self.clear_cache, 'flat')
        left.addWidget(_row(self.gpu, self.cache, None, self.clear))
        left.addWidget(line())
        self.variants = button('Original   ▾')
        self.menu = QMenu(self.variants)
        self.options = {}
        for key, title in {'': 'Original', **motion.VARIATIONS}.items():
            option = self.menu.addAction(title)
            option.setCheckable(True)
            option.setChecked(not key)
            option.toggled.connect(self.batch)
            self.options[key] = option
        self.variants.setMenu(self.menu)
        self.seed = _name(spin(1, 65535, 1, 1, 0), 'Seed for repeatable scene variations')
        left.addWidget(_row(label('VERSIONS','section'), self.variants, None,'Seed',self.seed))
        self.description = _note('', 'format')
        left.addWidget(self.description)
        left.addStretch()

        right_panel, right = box(margin=14, gap=9, style='panel')
        body.addWidget(right_panel, 1)
        right_panel.setMinimumWidth(328)
        self.count = label('JOBS','section')
        self.pause = button('Pause queue', self.hold, 'flat')
        self.pause.setToolTip('Finish the current job before pausing.')
        right.addWidget(_row(self.count, None, self.pause))
        self.list = QListWidget()
        self.list.setSpacing(3)
        self.list.currentRowChanged.connect(self.selected)
        self.list.itemDoubleClicked.connect(self.reveal)
        self.list.setTextElideMode(Qt.ElideMiddle)
        empty, center = box()
        center.addStretch()
        headline = label('Ready to render', 'title')
        headline.setAlignment(Qt.AlignCenter)
        center.addWidget(headline)
        copy = _note('Choose a range and profile, then add your first job. '
                     'Each version renders in the background.')
        copy.setAlignment(Qt.AlignCenter)
        center.addWidget(copy)
        center.addStretch()
        self.stack = QStackedWidget()
        self.stack.addWidget(empty)
        self.stack.addWidget(self.list)
        right.addWidget(self.stack, 1)
        self.track = _progress()
        right.addWidget(self.track)
        self.details = _note()
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.details.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        right.addWidget(self.details)
        self.cancel = button('Cancel', self.stop)
        self.retry = button('Retry', self.restart)
        self.open_folder = button('Show folder', self.reveal, 'flat')
        right.addWidget(_row(self.cancel, self.retry, None, self.open_folder))
        self.message = _note()
        right.addWidget(self.message)
        right.addWidget(_row(button('Clear finished', self.clear_finished, 'flat'), None,
                             button('Hide queue', self.hide, 'flat')))
        self.folder = _name(QLineEdit(), 'Output folder')
        self.folder.setText(self.settings.value('delivery/folder',
            QStandardPaths.writableLocation(QStandardPaths.MoviesLocation)))
        self.filename = _name(QLineEdit(), 'Output filename without extension')
        self.filename.setMaxLength(100)
        self.add = button('Add to queue', self.enqueue, 'accent')
        root.addWidget(_row('Folder',self.folder,button('Browse…', self.browse),
                            'Name', self.filename,self.add))
        self.profile.currentTextChanged.connect(self.use_profile)
        self.norm.toggled.connect(self.target.setEnabled)
        self.repeat.valueChanged.connect(self.summary)
        self.resolution.currentIndexChanged.connect(self.summary)
        self.use_profile()
        self.batch()
        self.journal = util.DATA/'render-queue.json'
        self.restore()
        self.selected()

    def current(self):
        return delivery.Profile((0,1280,1920,2560,3840)[self.resolution.currentIndex()],
                                int(self.crf.value()), int(self.audio.value()),
                                int(self.target.value()) if self.norm.isChecked() else 0,
                                self.gpu.isChecked())

    def use_profile(self):
        name = self.profile.currentText()
        profile = self.profiles[name]
        self.resolution.setCurrentIndex((0,1280,1920,2560,3840).index(profile.edge))
        self.crf.setValue(profile.crf)
        self.audio.setValue(profile.audio)
        self.norm.setChecked(bool(profile.target))
        self.target.setEnabled(bool(profile.target))
        self.target.setValue(profile.target or -14)
        self.gpu.setChecked(profile.gpu)
        self.remove.setEnabled(name not in delivery.PRESETS)

    def save_profile(self):
        name, ok = QInputDialog.getText(self,'Save profile','New profile name')
        if not ok:
            return
        name = name.strip()
        if not name or name in self.profiles or len(name)>40:
            QMessageBox.warning(self,'Save profile','Choose a unique name up to 40 characters long.')
            return
        self.profiles[name] = self.current()
        self.profile.addItem(name)
        self.profile.setCurrentText(name)
        self.store_profiles()

    def remove_profile(self):
        name = self.profile.currentText()
        if name in delivery.PRESETS:
            return
        del self.profiles[name]
        self.profile.removeItem(self.profile.currentIndex())
        self.store_profiles()

    def store_profiles(self):
        values = {k:asdict(v) for k,v in self.profiles.items() if k not in delivery.PRESETS}
        self.settings.setValue('delivery/profiles', json.dumps(values))

    def clear_cache(self):
        delivery.prune(budget=0)
        self.message.setText('Picture cache cleared.')

    def batch(self):
        names = [a.text() for a in self.options.values() if a.isChecked()]
        self.variants.setText((names[0] if len(names) == 1 else f'{len(names)} versions'))
        self.add.setEnabled(bool(names))
        self.seed.setEnabled(any(k and a.isChecked() for k,a in self.options.items()))

    def browse(self):
        path = QFileDialog.getExistingDirectory(self,'Choose output folder',self.folder.text())
        if path:
            self.folder.setText(path)

    def review(self):
        self.range.sync()
        self.owner.loop(self.range)

    def summary(self):
        try:
            span = self.range.span()
            w,h = delivery._even_size(self.studio.p, self.current().edge)
            duration = self.repeat.value()*60 or span.seconds
            self.description.setText(f'{w} × {h}   ·   {span.fps} fps   ·   {stamp(duration, span.fps)}'
                                     f'   ·   {span.seconds:.3f} s per cycle')
        except ValueError as error:
            self.description.setText(str(error))

    def loudness(self):
        if self.measure:
            self.measure.cancel = True
            return
        try:
            span = self.range.span()
        except ValueError as error:
            self.level.setText(str(error))
            return
        project = deepcopy(util.mixed(self.studio.p))
        self.level.setText('Measuring the current mix…')
        self.analyze.setText('Cancel scan')
        self.measure = Job(lambda j: delivery.analyze(project,span,j.events.progress.emit,lambda: j.cancel))
        self.measure.start(self.measured, self.measured,
            lambda n: self.level.setText(f'Measuring the current mix…   {round(100*n)}%'))

    def measured(self, result):
        self.measure = None
        self.analyze.setText('Measure mix')
        self.level.setText('Last scan   ·   '+result[:125])

    def restore(self):
        self.lock = QLockFile(str(self.journal)+'.lock')
        try:
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            if not self.lock.tryLock(0):
                self.message.setText('Another window owns the saved queue. This queue is temporary.')
                return
            if not self.journal.exists():
                return
            entries = []
            for row in json.loads(self.journal.read_text(encoding='utf8')):
                p = util.validate_project(row['project'])
                span = delivery.Span(**row['span'])
                if (span.fps != engine._fps(p) or not 0 <= span.first < span.stop <= engine._frames(
                        engine.length(p), span.fps) or not 0 <= span.blend*2 < span.stop-span.first):
                    raise ValueError('Invalid saved range.')
                path = Path(row['path'])
                if not path.is_absolute() or path.exists() or path.suffix.lower() != '.mp4':
                    continue
                entries.append(Entry(p,span,str(path),delivery.Profile(**row['profile']),
                                     float(row['repeat']),bool(row['cache'])))
            if entries:
                self.hold()
                self.message.setText('Recovered pending jobs. Review the files before resuming.')
                for entry in entries:
                    self.insert(entry)
        except Exception as error:
            self.message.setText('Could not restore saved queue. '+str(error)[:125])

    def save(self):
        if not self.lock.isLocked():
            return
        try:
            pending = [asdict(entry) for entry in self.entries
                       if entry.status in ('Waiting','Rendering','Stopping')]
            if pending:
                util.savejson(self.journal, pending)
            else:
                self.journal.unlink(missing_ok=True)
        except Exception as error:
            self.message.setText('Queue recovery unavailable. '+str(error)[:125])

    def insert(self, entry):
        self.entries.append(entry)
        item = QListWidgetItem()
        self.list.addItem(item)
        self.list.setCurrentItem(item)
        self.update_item(entry)

    def enqueue(self):
        try:
            self.range.sync()
            span = self.range.span()
            name = self.filename.text().strip().removesuffix('.mp4')
            folder = Path(self.folder.text()).expanduser()
            if not folder.is_absolute() or not name or name in ('.','..') or '/' in name or '\0' in name:
                raise ValueError('Choose a folder and a filename without a path.')
            project = deepcopy(self.studio.p)
            reserved = {e.path for e in self.entries if e.status in ('Waiting','Rendering','Stopping')}
            batch = []
            for key, action in self.options.items():
                if not action.isChecked():
                    continue
                suffix = ' - ' + action.text() if key else ''
                path = (folder/(name + suffix + '.mp4')).absolute()
                if str(path) in reserved or path.exists() or path.is_symlink():
                    raise ValueError(path.name+' already exists or is queued. Choose a new name.')
                version = motion.variation(project, key, int(self.seed.value())) if key else project
                batch.append(Entry(util.mixed(version),span,str(path),self.current(),
                                   self.repeat.value()*60,self.cache.isChecked()))
        except Exception as error:
            QMessageBox.warning(self,'Add to queue',str(error))
            return
        self.settings.setValue('delivery/folder',str(folder))
        for entry in batch:
            self.insert(entry)
        self.save()
        self.start()

    def hold(self):
        self.paused = not self.paused
        self.pause.setText('Resume queue' if self.paused else 'Pause queue')
        if not self.paused:
            self.start()

    def start(self):
        if self.running or self.paused or self.suspending:
            return
        entry = next((e for e in self.entries if e.status == 'Waiting'), None)
        if entry is None:
            return
        self.running = entry
        entry.status = 'Rendering'
        self.track.setValue(0)
        self.clear.setEnabled(False)
        self.update_item(entry)
        self.job = Job(lambda j: delivery.render(entry.project,entry.span,entry.path,entry.profile,
                        j.events.progress.emit,lambda: j.cancel,entry.cache,entry.repeat))
        self.job.start(self.complete, self.failed, self.advance)

    def advance(self, n):
        self.track.setValue(max(self.track.value(), round(n*1000)))
        self.update_item(self.running)

    def complete(self, data):
        self.running.status = 'Done'
        detail = f"{data['backend']}   ·   {data['hits']} of {data['sections']} sections reused"
        if data['level']:
            detail += '\nSource   ·   ' + data['level']
        self.running.detail = detail
        self.finish()

    def failed(self, message):
        self.running.status = 'Cancelled' if self.job.cancel else 'Failed'
        if self.suspending:
            self.running.status = 'Waiting'
        self.running.detail = message
        self.finish()

    def finish(self):
        entry = self.running
        self.running = self.job = None
        self.clear.setEnabled(True)
        self.track.setValue(1000 if entry.status == 'Done' else 0)
        self.update_item(entry)
        self.save()
        self.studio.note(f'{Path(entry.path).name}   ·   {entry.status}')
        self.start()

    def update_item(self, entry):
        i = next(i for i,e in enumerate(self.entries) if e is entry)
        percent = f'   {self.track.value()/10:.0f}%' if entry.status == 'Rendering' else ''
        item = self.list.item(i)
        item.setText(f'{Path(entry.path).name}\n{entry.status}{percent}   ·   '
                     f'{stamp(entry.repeat or entry.span.seconds, entry.span.fps)}')
        item.setToolTip(entry.path + '\n'+entry.detail)
        self.selected()

    def current_entry(self):
        i = self.list.currentRow()
        return self.entries[i] if 0 <= i < len(self.entries) else None

    def selected(self):
        entry = self.current_entry()
        self.count.setText(f'JOBS    {len(self.entries)}')
        self.stack.setCurrentIndex(int(bool(self.entries)))
        self.cancel.setEnabled(bool(entry and entry.status in ('Waiting','Rendering')))
        self.retry.setEnabled(bool(entry and entry.status in ('Cancelled','Failed')))
        self.open_folder.setEnabled(entry is not None)
        if entry:
            self.details.setText(entry.path + ('\n'+entry.detail[-210:] if entry.detail else ''))
            self.details.setToolTip(entry.detail)
        else:
            self.details.setText('Queued versions keep their settings as you edit.')

    def stop(self):
        entry = self.current_entry()
        if not entry:
            return
        if entry.status == 'Rendering':
            entry.status = 'Stopping'
            self.job.cancel = True
        elif entry.status == 'Waiting':
            entry.status = 'Cancelled'
        self.update_item(entry)
        self.save()

    def restart(self):
        entry = self.current_entry()
        path = Path(entry.path)
        if path.exists() or path.is_symlink():
            new, _ = QFileDialog.getSaveFileName(self, 'Choose an unused filename', str(path), 'Video (*.mp4)')
            if not new or Path(new).exists():
                return
            entry.path = new if new.lower().endswith('.mp4') else new+'.mp4'
        entry.status = 'Waiting'
        entry.detail = ''
        self.update_item(entry)
        self.save()
        self.start()

    def reveal(self):
        entry = self.current_entry()
        if entry:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(entry.path).parent)))

    def clear_finished(self):
        for i in reversed(range(len(self.entries))):
            if self.entries[i].status in ('Done','Cancelled','Failed'):
                self.entries.pop(i)
                self.list.takeItem(i)
        self.selected()
        if not self.running:
            self.track.setValue(0)


class Delivery(QObject):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.queue = None

    def open(self):
        if not self.queue:
            self.queue = RenderQueue(self)
        q = self.queue
        if getattr(q, 'project', None) is not self.studio.p:
            q.project = self.studio.p
            q.filename.setText(_slug(self.studio.p['title']))
            q.range.set(0, engine.length(self.studio.p), 0, 'Full timeline')
        q.range.sync()
        q.showNormal()
        q.raise_()
        q.activateWindow()

    def loop(self, current=None):
        self.studio.stop()
        if engine.length(self.studio.p) <= 0:
            self.studio.note('Add a clip before previewing a loop.')
            return
        dialog = LoopStudio(self.studio)
        if current:
            dialog.range.set(current.start.value(),current.end.value(),current.overlap.value(),
                             current.source.currentText())
        else:
            dialog.range.sync()
        if not dialog.range.overlap.value():
            dialog.auto()
        if dialog.exec():
            self.open()
            r = dialog.range
            self.queue.range.set(r.start.value(),r.end.value(),r.overlap.value(),r.source.currentText())
        dialog.cleanup()
        dialog.deleteLater()

    def close(self):
        q = self.queue
        if not q:
            return True
        if q.job or any(e.status == 'Waiting' for e in q.entries):
            text = ('Save pending jobs for next time? The current render will stop. '
                    'Open Render queue and choose Resume queue to continue.' if q.lock.isLocked()
                    else 'This temporary queue cannot be saved. Stop and discard pending jobs?')
            if QMessageBox.question(self.studio,'Render queue',text,
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return False
        q.suspending = True
        q.save()
        for worker in (q.job, q.measure):
            if worker:
                worker.cancel = True
        if q.job or q.measure:
            # Keep queued job callbacks alive until FFmpeg has stopped and
            # removed staging files. The dialog stays responsive during shutdown.
            loop = QEventLoop()
            timer = QTimer(interval=40)
            timer.timeout.connect(lambda: None if q.job or q.measure else loop.quit())
            timer.start()
            q.setEnabled(False)
            loop.exec()
            timer.stop()
        q.hide()
        if q.lock.isLocked():
            q.lock.unlock()
        return True
