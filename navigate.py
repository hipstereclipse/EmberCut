"""Frame-accurate jumps and a searchable timeline index."""
from __future__ import annotations

import math
import re
from bisect import bisect_left, bisect_right
from PySide6.QtCore import Qt, QEvent, QAbstractListModel, QModelIndex
from PySide6.QtWidgets import QDialog, QLineEdit, QListView, QVBoxLayout, QHBoxLayout
from style import stamp, button, label, ACCENT, icon, TRACK_COLORS


def marker_time(markers, current, duration, step):
    """Take a step in a sorted, possibly duplicated list. Skip stranded markers."""
    if step < 0:
        i = min(bisect_left(markers, current-1e-7), bisect_right(markers, duration)) - 1
    else:
        i = bisect_right(markers, current+1e-7)
    if 0 <= i < len(markers) and 0 <= markers[i] <= duration:
        return markers[i]


def parse_time(text, fps, current, duration):
    """Accept timecode, seconds or frame counts. A leading sign means relative."""
    text = text.strip().lower()
    direction = text[:1] if text.startswith(('+', '-')) else ''
    body = text[len(direction):].strip()
    if not body or len(body)>26:
        return
    if re.fullmatch(r'[0-9]+f', body):
        frames = int(body[:-1])
    elif re.fullmatch(r'[0-9]+(?:\.[0-9]+)?s?', body):
        frames = round(float(body.removesuffix('s'))*fps)
    elif re.fullmatch(r'[0-9]+(?::[0-9]{1,2}){1,3}', body):
        parts = [int(n) for n in body.split(':')]
        fraction = parts.pop() if len(parts)==4 else 0
        if fraction >= fps or any(n >= 60 for n in parts[1:]):
            return
        seconds = 0
        for n in parts:
            seconds = seconds*60+n
        frames = seconds*fps + fraction
    else:
        return
    if direction:
        frames = round(current*fps) + (-frames if direction == '-' else frames)
    if 0 <= frames <= math.ceil(duration*fps-1e-7)-1:
        return frames/fps


class Results(QAbstractListModel):
    def __init__(self, project, duration, parent):
        super().__init__(parent)
        self.rows = []
        self.fps = project['fps']
        self.entries = sorted(
            [(c['start'], i, c['track'], c.get('name') or c.get('text') or 'Clip')
             for i,c in enumerate(project['clips'])] +
            [(t, -1, 'M', f'Marker {n}') for n,t in enumerate(sorted(project['markers']), 1) if t <= duration])
        self.keys = [(track+' '+name).casefold() for _,_,track,name in self.entries]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self.rows):
            return
        t, _, track, name = self.rows[index.row()]
        if role == Qt.DisplayRole:
            return f'{stamp(t,self.fps)}     {track:2}   {name}'
        if role == Qt.DecorationRole:
            kind = track[:1]
            symbol = {'A':'audio','V':'video','T':'layers','M':'marker'}.get(kind,'next')
            return icon(symbol, TRACK_COLORS.get(kind, ACCENT))

    def search(self, text, time):
        terms = text.strip().casefold().split()
        self.beginResetModel()
        self.rows = [] if time is None else [(time, -1, '', 'Go to frame')]
        if terms:
            self.rows.extend(entry for entry,key in zip(self.entries, self.keys)
                             if all(term in key for term in terms))
        else:
            self.rows = self.entries
        self.endResetModel()


class JumpDialog(QDialog):
    def __init__(self, parent, project, current, duration):
        super().__init__(parent)
        self.setWindowTitle('Go to timeline position')
        self.resize(550, 434)
        self.current, self.duration = current, duration
        self.destination = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(19, 17, 19, 17)
        layout.setSpacing(11)
        head = QHBoxLayout()
        head.addWidget(label('Go to', 'head'))
        head.addStretch()
        head.addWidget(label(stamp(current,project['fps']), 'time'))
        layout.addLayout(head)
        self.query = QLineEdit()
        self.query.setAccessibleName('Find a time, clip or marker')
        self.query.setPlaceholderText('Timecode, seconds, clip name or marker')
        self.query.setClearButtonEnabled(True)
        self.query.installEventFilter(self)
        layout.addWidget(self.query)
        layout.addWidget(label('Try 00:01:15:08, 90s, +12f, V1 or marker 2.', 'hint'))
        self.results = Results(project, duration, self)
        self.matches = QListView()
        self.matches.setAccessibleName('Timeline matches')
        self.matches.setModel(self.results)
        self.matches.setUniformItemSizes(True)
        self.matches.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.matches.setTextElideMode(Qt.ElideRight)
        self.matches.setStyleSheet('''
            QListView {background:#15171a; outline:none; border:1px solid #2a2c30; border-radius:6px; padding:4px;}
            QListView::item {padding:8px 10px; border-radius:4px;}
            QListView::item:selected {color:#f9e2c4; background:#40362b;}
            QListView::item:hover:!selected {background:#24272c;}
        ''')
        self.matches.activated.connect(self.accept)
        layout.addWidget(self.matches, 1)
        footer = QHBoxLayout()
        self.count = label('', 'hint')
        footer.addWidget(self.count)
        footer.addStretch()
        footer.addWidget(button('Cancel', self.reject, 'flat'))
        self.go = button('Go to', self.accept, 'accent')
        footer.addWidget(self.go)
        layout.addLayout(footer)
        self.query.textChanged.connect(self.refresh)
        self.query.returnPressed.connect(self.accept)
        self.refresh()

    def refresh(self):
        text = self.query.text()
        t = parse_time(text, self.results.fps, self.current, self.duration)
        self.results.search(text, t)
        count = self.results.rowCount()
        if count:
            self.matches.setCurrentIndex(self.results.index(0))
        self.go.setEnabled(bool(count))
        self.count.setText(('1 match' if count==1 else f'{count} matches') if count else
                           f'No match in this {self.results.fps} fps timeline.')

    def eventFilter(self, watched, event):
        if watched is self.query and event.type()==QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            step = -1 if event.key()==Qt.Key_Up else 1
            row = self.matches.currentIndex().row()+step
            if 0 <= row < self.results.rowCount():
                self.matches.setCurrentIndex(self.results.index(row))
            return True
        return super().eventFilter(watched, event)

    def accept(self):
        current = self.matches.currentIndex()
        if current.isValid():
            self.destination = self.results.rows[current.row()][:2]
            super().accept()
