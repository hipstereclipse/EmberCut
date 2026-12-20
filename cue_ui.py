"""Edit a private copy of an object's schedule and audition individual cues."""
from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QListWidget, QListWidgetItem, QSizePolicy, QVBoxLayout

from animation_cues import MAX_CUES, active_row, project_time
import behavior
import prop_cues
from prop_preview import ClipPreview
import style


def _row(layout):
    area, line = style.box(True)
    layout.addWidget(area)
    return line


class CueDialog(QDialog):
    period = prop_cues.CYCLE
    speed_label = 'Layer speed'

    def prepare(self):
        """Bind the schedule and preview for this kind of animation."""
        self.states = behavior.states(self.clip)
        self.rows = prop_cues.cues(self.clip)
        self.preview = ClipPreview()

    def base_state(self, t):
        return behavior.action_at(self.clip, t)['state']

    def audition(self, state, length):
        step = dict(state=state, cycles=1, effect='rest', amount=40)
        self.preview.play(dict(self.clip, program=[step], cues=[], start=0, offset=0), duration=length)

    def __init__(self, parent, clip, seconds, fps=24, *, selected_start=None):
        super().__init__(parent)
        self.setWindowTitle('Animation cues  ·  Embercut')
        self.clip, self.playhead, self.fps = clip, seconds, int(fps)
        self.begin, self.end = clip['start'], clip['start'] + clip['duration']
        self.speed = clip.get('speed', 1)
        self.prepare()
        self.current = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        header = _row(layout)
        header.addWidget(style.label('Animation cues', 'head'))
        badge = style.label(clip.get('name') or clip.get('prop', ''), 'badge')
        badge.setTextFormat(Qt.PlainText)
        header.addWidget(badge)
        header.addStretch()
        header.addWidget(style.label(f'{clip.get("track", "T1")}   {style.stamp(self.begin, self.fps)}  –  '
                                     f'{style.stamp(self.end, self.fps)}', 'time'))
        layout.addWidget(style.label('Cues override the looping sequence. If they overlap, '
                                     'the animation that started last takes priority.', 'muted'))

        area, columns = style.box(True, gap=10)
        layout.addWidget(area, 1)
        panel, left = style.box(margin=12, gap=8, style='panel')
        columns.addWidget(panel, 3)
        bar = _row(left)
        bar.addWidget(style.label('Schedule', 'title'))
        bar.addStretch()
        self.add = style.button('New cue', self.insert, 'ai', 'plus')
        bar.addWidget(self.add)
        self.list = QListWidget()
        self.list.setMinimumWidth(190)
        self.list.setAccessibleName('Scheduled animations')
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self.choose)
        left.addWidget(self.list, 1)
        bar = _row(left)
        self.count = style.label('', 'hint')
        bar.addWidget(self.count)
        bar.addStretch()
        self.remove = style.button('Remove', self.delete, 'flat', 'bin')
        bar.addWidget(self.remove)

        panel, middle = style.box(margin=12, gap=8, style='panel')
        columns.addWidget(panel, 5)
        middle.addWidget(style.label('Cue preview', 'title'))
        self.finished.connect(self.preview.stop)
        middle.addWidget(self.preview, 1)

        self.controls, form = style.box(margin=12, gap=8, style='panel')
        self.controls.setMinimumWidth(221)
        columns.addWidget(self.controls, 3)
        form.addWidget(style.label('Animation', 'title'))
        self.state = style.combo([])
        self.state.setAccessibleName('Cue animation')
        for key, title in self.states.items():
            self.state.addItem(title, key)
        self.state.currentIndexChanged.connect(lambda _: self.change('state', self.state.currentData()))
        form.addWidget(self.state)
        form.addSpacing(4)
        bar = _row(form)
        bar.addWidget(style.label('Timeline start', 'muted'))
        self.start = style.spin(self.begin, self.end, self.begin, .1, 3, ' s')
        self.start.setAccessibleName('Timeline start in seconds')
        self.start.valueChanged.connect(self.set_start)
        bar.addWidget(self.start, 1)
        self.here = style.button('At playhead', lambda: self.set_start(self.playhead), 'flat', 'marker',
                                 tip='Start this cue at the current timeline position.')
        self.here.setEnabled(self.begin <= self.playhead < self.end)
        form.addWidget(self.here)
        bar = _row(form)
        bar.addWidget(style.label('Duration', 'muted'))
        self.duration = style.spin(1/self.fps, 43200, self.period/self.speed, .1, 3, ' s')
        self.duration.setAccessibleName('Cue duration in seconds')
        self.duration.valueChanged.connect(lambda t: self.change('duration', t*self.speed))
        bar.addWidget(self.duration, 1)
        self.cycle = style.button(f'One cycle  ·  {self.period/self.speed:.3f} s',
                                  lambda: self.change('duration', self.period), 'flat', 'loop')
        form.addWidget(self.cycle)
        form.addWidget(style.line())
        self.hint = style.label('', 'hint')
        self.hint.setWordWrap(True)
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        form.addWidget(self.hint)
        form.addStretch()

        bar = _row(layout)
        self.status = style.label('', 'muted')
        bar.addWidget(self.status, 1)
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        self.apply = style.button('Apply cues', self.accept, 'accent')
        bar.addWidget(self.apply)
        self.resize(960, 475)
        if self.rows:
            if selected_start is None and self.here.isEnabled():
                live = active_row(self.rows, behavior.time_in(clip, seconds))
                if live:
                    selected_start = live['start']
            current = next((r for r in self.rows if r['start'] == selected_start), None)
            if not current:
                current = min(self.rows, key=lambda r: abs(project_time(clip, r)-seconds))
            self.show_rows(current)
        else:
            self.insert()

    def insert(self):
        if len(self.rows) >= MAX_CUES:
            return
        t = self.playhead if self.here.isEnabled() else self.begin
        start = behavior.time_in(self.clip, t)
        keys = list(self.states)
        # Default to an alternative to the repeating action. Subsequent cues
        # can follow one another without moving the playhead.
        state = self.current['state'] if self.current else self.base_state(t)
        for item in self.rows:
            if abs(start-item['start']) < 1e-7:
                start = item['start'] + item['duration']
        stop = behavior.time_in(self.clip, self.end)
        if start >= stop:
            # A full cycle may occupy the entire clip. Place the next cue
            # between existing starts so it can be edited without a collision.
            origin = self.clip.get('offset', 0)
            points = [origin, *(r['start'] for r in self.rows if origin < r['start'] < stop), stop]
            a, b = max(zip(points, points[1:]), key=lambda pair: pair[1]-pair[0])
            start = (a+b)/2
        row = dict(state=keys[(keys.index(state)+1) % len(keys)], start=start, duration=self.period)
        self.rows.append(row)
        self.show_rows(row)

    def delete(self):
        index = self.list.currentRow()
        if index >= 0:
            self.rows.pop(index)
            self.show_rows(self.rows[min(len(self.rows)-1, index)] if self.rows else None)

    def change(self, key, value):
        if self.current is not None:
            self.current[key] = value
            self.show_rows(self.current)

    def set_start(self, seconds):
        source = self.clip.get('offset', 0) + (seconds-self.begin)*self.speed
        self.change('start', max(0., source))

    def show_rows(self, selected):
        self.rows.sort(key=lambda r: r['start'])
        with QSignalBlocker(self.list):
            self.list.clear()
            index = -1
            for i, row in enumerate(self.rows):
                if row is selected:
                    index = i
                start = project_time(self.clip, row)
                length = row['duration']/self.speed
                when = style.stamp(start, self.fps) if start >= self.begin else 'Before trim'
                if start >= self.end or start + length <= self.begin:
                    when = 'Outside clip'
                name = self.states[row['state']]
                item = QListWidgetItem(f'{name}\n{when}   ·   {length:.3f} s')
                item.setToolTip(f'{name}   ·   {start:.3f} – {start+length:.3f} s')
                item.setSizeHint(QSize(175, 47))
                self.list.addItem(item)
            self.list.setCurrentRow(index)
        self.add.setEnabled(len(self.rows) < MAX_CUES)
        self.count.setText(f'{len(self.rows)} / {MAX_CUES} cues')
        conflict = any(b['start']-a['start'] < 1e-7 for a, b in zip(self.rows, self.rows[1:]))
        self.apply.setEnabled(not conflict)
        self.status.setText('Two cues start together. Move or remove one.' if conflict else
                            'Only the looping sequence will play.' if not self.rows else
                            f'{self.speed_label}  ·  {self.speed:g}×     Moving the clip moves its cues.')
        self.choose(index)

    def choose(self, index):
        self.current = row = self.rows[index] if index >= 0 else None
        self.remove.setEnabled(bool(row))
        self.controls.setEnabled(bool(row))
        if not row:
            self.preview.stop()
            self.preview.screen.draw(QImage())
            self.preview.status.setText('No cues')
            self.hint.setText('')
            return
        start = project_time(self.clip, row)
        length = row['duration']/self.speed
        # A split can leave a partially visible cue on either side. Preserve
        # the original starting instant until the user explicitly moves it.
        with QSignalBlocker(self.start), QSignalBlocker(self.duration), QSignalBlocker(self.state):
            self.state.setCurrentIndex(self.state.findData(row['state']))
            self.start.setRange(min(start, self.begin), max(start, self.end-1/self.fps))
            self.start.setValue(start)
            self.duration.setRange(min(length, 1/self.fps), max(length, 43200))
            self.duration.setValue(length)
        if start >= self.end or start + length <= self.begin:
            message = 'This cue is outside the trimmed clip. Move it to the playhead to bring it back.'
        elif start < self.begin or start + length > self.end + 1e-7:
            message = 'Only part of this cue plays inside the clip. The preview shows the full cue.'
        else:
            message = f'Ends at {style.stamp(start+length, self.fps)}. Longer cues loop until they end.'
        self.hint.setText(message)
        self.audition(row['state'], length)
