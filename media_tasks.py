"""Probe local media off the event thread. All state and project edits stay on Qt."""
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QAbstractSlider, QApplication, QWidget, QHBoxLayout
import engine
from style import Job, label, tool


def scan(job, paths):
    found, errors = {}, []
    for i, path in enumerate(paths):
        if job.cancel:
            break
        try:
            found[path] = engine.probe(path)
        except Exception as exc:
            errors.append(str(exc))
        job.events.progress.emit(i+1)
    return found, errors


class MediaTasks(QWidget):
    """Ignore obsolete results after a switch, close or second import."""
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.index = {}
        self.paths = None
        self.reader = self.importer = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        self.status = label('', 'hint')
        row.addWidget(self.status)
        row.addWidget(tool('close','Cancel import',self.cancel_import))
        self.hide()

    def cancel_import(self):
        if self.importer:
            self.importer.cancel = True
            self.importer = None
            self.studio.note('Import canceled.')
        self.hide()

    def reset(self):
        self.cancel_import()
        if self.reader:
            self.reader.cancel = True
            self.reader = None
        self.index.clear()
        self.paths = None

    def ready(self, job, callback):
        # Don't change the timeline underneath a drag or a modal draft.
        if job.cancel:
            return
        if (QApplication.activeModalWidget() or QApplication.activePopupWidget()
                or getattr(getattr(self.studio, 'timeline', None), 'drag', None)
                or any(bar.isSliderDown() for bar in self.studio.findChildren(QAbstractSlider))):
            QTimer.singleShot(80, self, lambda: self.ready(job,callback))
        else:
            callback()

    def read(self, paths, callback):
        paths = tuple(dict.fromkeys(paths))
        if not paths:
            return
        self.cancel_import()
        def progress(n):
            if not job.cancel:
                self.status.setText(f'Reading media   {int(n)} / {len(paths)}')
        def finish(result):
            self.importer = None
            self.hide()
            found, errors = result
            self.index.update(found)
            if hasattr(self.studio,'proxies'):self.studio.proxies.add(found)
            callback(found, errors)
        def done(result):
            self.ready(job, lambda: finish(result))
        job = self.importer = Job(lambda worker:scan(worker,paths))
        progress(0)
        self.show()
        job.start(done,lambda msg:done(({},[msg])),progress)

    def sync(self, project):
        media = tuple(project['media'])
        # Imported clips can be absent from the bin in older projects.
        videos = tuple(c['path'] for c in project['clips'] if c['track'].startswith('V'))
        if (media,videos)==self.paths:
            return
        self.paths = media,videos
        if self.reader:
            self.reader.cancel = True
            self.reader = None
        paths = dict.fromkeys((*videos,*media))
        missing = tuple(p for p in paths if p not in self.index)

        def publish(loading):
            rows = []
            for path in media:
                info = self.index.get(path)
                if info:
                    video = info['video']
                    rows.append(dict(path=path, name=Path(path).stem, kind='Video' if video else 'Audio',
                                     duration=info['duration'],
                                     genre=f"{info['width']} × {info['height']}" if video else 'Audio'))
            self.studio.library.setmedia(rows,loading)

        publish(bool(missing))
        if not missing:
            return

        def finish(result):
            found, errors = result
            self.reader = None
            self.index.update(dict.fromkeys(missing))
            self.index.update(found)
            if hasattr(self.studio,'proxies'):self.studio.proxies.add(found)
            publish(False)
            self.studio.insp.audio_ready(missing)
            if errors:
                self.studio.note(f'{len(errors)} media files unavailable.  '+errors[0])

        def done(result):
            self.ready(job, lambda: finish(result))
        job = self.reader = Job(lambda worker:scan(worker,missing))
        job.start(done,lambda msg:done(({},[msg])))
