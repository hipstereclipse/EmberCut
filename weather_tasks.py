"""Render a classic room in the background without locking the timeline."""
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QAbstractSlider, QApplication, QHBoxLayout, QMessageBox, QProgressBar, QWidget

import style
import weather


def _target(clip):
    # Clips lack stable IDs. A split, move, replacement or second weather
    # edit invalidates the request. Leave unrelated inspector changes alone.
    return tuple(clip.get(k) for k in ('track', 'start', 'offset', 'phase', 'phase_length', 'path', 'room', 'window'))


class WeatherTasks(QWidget):
    """One pending room edit. Keep the original playable until the MP4 is ready."""
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.job = None
        self.ready = None
        self.retry = QTimer(self, interval=120, singleShot=True)
        self.retry.timeout.connect(self.apply_ready)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.label = style.label('Weather', 'hint')
        self.label.setFixedWidth(96)
        row.addWidget(self.label)
        self.progress = QProgressBar()
        self.progress.setAccessibleName('Weather render')
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(96, 7)
        row.addWidget(self.progress)
        self.stop = style.button('Cancel', self.stop_clicked, 'flat',
                                 tip='Stop rendering and keep the original view')
        self.stop.setStyleSheet('padding: 1px 6px; font-size: 12px')
        row.addWidget(self.stop)
        self.hide()

    def pending(self):
        if self.job is None:
            return False
        self.studio.note('Weather is still rendering. Wait for it to finish or cancel it to use the current view.')
        return True

    def allow_leave(self):
        if self.job is None:
            return True
        return QMessageBox.question(
            self.studio, 'Weather is still rendering',
            'Leaving this project will discard the pending weather change. Continue?',
            QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Discard

    def open(self, index):
        clip = self.studio.p['clips'][index]
        if self.job:
            if self.target != _target(clip):
                self.pending()
                return
            # Reopen the in-flight settings so a refinement can supersede them.
            initial = dict(clip, room=self.room, window=self.settings)
        else:
            initial = clip
        dialog = weather.WeatherDialog(self.studio, initial, background=True,
                                       project=self.studio.p, seconds=self.studio.t)
        try:
            if dialog.exec():
                self.start(index, dialog.room, dialog.settings())
        finally:
            dialog.deleteLater()

    def start(self, index, room, settings):
        source = self.studio.p['clips'][index]
        if self.job and self.room == room and self.settings == settings:
            return
        self.cancel()
        if weather.already_rendered(source, room, settings):
            self.studio.note('The current view already has these settings.')
            return
        self.target = deepcopy(_target(source))
        self.room, self.settings = room, settings
        self.progress.setValue(0)
        self.label.setText('Weather  0%')
        self.show()
        self.studio.note('Keep editing. The new view will appear when rendering finishes.')

        def render(job):
            return weather.compose(room, **settings, cancelled=lambda: job.cancel,
                                   progress=job.events.progress.emit)

        def advance(value):
            if self.job is job:
                self.progress.setValue(int(value*100))
                self.label.setText(f'Weather  {int(value*100)}%')

        def done(path):
            if self.job is not job:
                Path(path).unlink(missing_ok=True)
                return
            self.ready = path
            self.progress.setValue(100)
            self.label.setText('Weather ready')
            self.apply_ready()

        def failed(message):
            if self.job is job:
                self.cancel()
                self.studio.note('Weather could not be applied. '+message)

        self.job = job = style.Job(render)
        job.start(done, failed, advance)

    def apply_ready(self):
        if not self.ready:
            return
        # Other editors can hold a private snapshot until their OK/Cancel.
        # Don't replace the project underneath their pending transaction.
        if (QApplication.activeModalWidget() or QApplication.activePopupWidget()
                or getattr(getattr(self.studio, 'timeline', None), 'drag', None)
                or any(bar.isSliderDown() for bar in self.studio.findChildren(QAbstractSlider))):
            self.retry.start()
            return
        project = self.studio.p
        matches = [i for i, clip in enumerate(project['clips']) if _target(clip) == self.target]
        if len(matches) != 1:
            self.cancel()
            self.studio.note('The room moved or changed during rendering. Reopen Weather to update it.')
            return
        updated = deepcopy(project)
        clip = updated['clips'][matches[0]]
        clip.update(room=self.room, path=self.ready, window=self.settings)
        if self.ready not in updated['media']:
            updated['media'].append(self.ready)
        self.ready = self.job = None
        self.hide()
        self.studio.commit(updated)
        self.studio.note('Weather applied. Use Undo to return to the previous view.')

    def stop_clicked(self):
        self.cancel()
        self.studio.note('Weather cancelled. The original view is unchanged.')

    def cancel(self):
        self.retry.stop()
        if self.job:
            self.job.cancel = True
            self.job = None
        if self.ready:
            Path(self.ready).unlink(missing_ok=True)
            self.ready = None
        self.hide()
