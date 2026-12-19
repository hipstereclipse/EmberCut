"""Review a scene extension before committing a single timeline edit."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QDialog, QVBoxLayout

import engine
import scene_timing
import style
from controls import clip_title


class ExtendDialog(QDialog):
    def __init__(self, parent, project, index):
        super().__init__(parent)
        self.original, self.index = project, index
        self.clip = project['clips'][index]
        self.maximum = scene_timing.max_duration(project, index)
        self.setWindowTitle('Embercut  /  Extend scene')
        self.setFixedWidth(488)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(14)
        root.addWidget(style.label('Extend scene', 'head'))
        card, row = style.box(True, 10, 12, 'panel')
        root.addWidget(card)
        timeline = getattr(parent, 'timeline', None)
        image = timeline.cache.get((self.clip.get('path'), 'V')) if timeline else None
        if isinstance(image, QImage) and not image.isNull():
            thumb = style.label('')
            thumb.setPixmap(QPixmap.fromImage(image.scaled(96, 54, Qt.KeepAspectRatio,
                                                            Qt.SmoothTransformation)))
            row.addWidget(thumb)
        text, column = style.box(False, gap=4)
        row.addWidget(text, 1)
        column.addWidget(clip_title(self.clip))
        column.addWidget(style.label(f"{self.clip['track']}    ·    {style.stamp(self.clip['duration'])} now",
                                     'muted'))

        target, row = style.box(True)
        root.addWidget(target)
        row.addWidget(style.label('New scene length', 'title'))
        row.addStretch()
        self.hours = style.spin(0, 12, 1, .25, 3, ' h')
        self.hours.setAccessibleName('Total scene length in hours')
        self.hours.setToolTip('Enter decimal hours, such as 1.5 for 90 minutes.')
        self.hours.setKeyboardTracking(True)
        self.hours.setMinimumWidth(105)
        row.addWidget(self.hours)

        presets, row = style.box(True, 3, 3, 'rail')
        root.addWidget(presets)
        self.presets = {}
        for value in (.5, 1, 2, 4, 8, 12):
            button = style.button(f'{value} h', lambda v=value: self.hours.setValue(v), 'flat')
            button.setCheckable(True)
            button.setEnabled(self.clip['duration'] < value * 3600 <= self.maximum)
            row.addWidget(button, 1)
            self.presets[value] = button
            button.clicked.connect(self.update_length)
        self.limit = style.button('Use remaining time', self.use_maximum, 'flat')
        self.limit.setVisible(self.maximum < engine.MAX_REPEAT)
        self.limit.setToolTip('Reserve space for the rest of this project.')
        limit, row = style.box(True, gap=0)
        root.addWidget(limit)
        row.addWidget(style.label(f'Maximum here   {style.stamp(self.maximum)}', 'hint'))
        row.addStretch()
        row.addWidget(self.limit)

        panel, info = style.box(False, 14, 8, 'panel')
        root.addWidget(panel)
        for name, title in [('scene_time', 'Scene length'), ('total', 'Timeline length')]:
            line, row = style.box(True)
            info.addWidget(line)
            row.addWidget(style.label(title, 'muted'))
            row.addStretch()
            value = style.label('', 'time')
            row.addWidget(value)
            setattr(self, name, value)
        info.addWidget(style.line())
        self.detail = style.label('')
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(42)
        info.addWidget(self.detail)
        footer, row = style.box(True)
        root.addWidget(footer)
        row.addStretch()
        row.addWidget(style.button('Cancel', self.reject))
        self.apply = style.button('Extend scene', self.accept, 'accent')
        self.apply.setDefault(True)
        row.addWidget(self.apply)
        default = next((h for h in self.presets if h >= 1 and self.presets[h].isEnabled()), None)
        self.hours.valueChanged.connect(self.update_length)
        if default is None:
            self.use_maximum()
        else:
            self.hours.setValue(default)
            self.update_length()
        self.hours.setFocus()
        self.hours.selectAll()

    def use_maximum(self):
        self.hours.setValue(self.maximum / 3600)
        # The remaining duration may not be an exact decimal hour.
        self.review(self.maximum)

    def update_length(self):
        self.review(round(self.hours.value() * 3600, 6))

    def review(self, seconds):
        self.seconds = seconds
        for hours, preset in self.presets.items():
            preset.setChecked(seconds == hours * 3600)
        self.scene_time.setText(style.stamp(seconds))
        self.project = None
        try:
            self.project = scene_timing.extend_scene(self.original, self.index, seconds)
        except ValueError as exc:
            self.total.setText('—')
            self.detail.setText(str(exc))
        else:
            self.total.setText(style.stamp(engine.length(self.project)))
            changed = [(a, b) for a, b in zip(self.original['clips'], self.project['clips']) if a != b]
            grown = sum(a['duration'] < b['duration'] for a, b in changed) - 1
            shifted = sum(a['start'] < b['start'] for a, b in changed)
            info = ['Playback speed stays the same.']
            if grown:
                info.append(f"{grown} matching clip{'s' if grown != 1 else ''} will extend.")
            if any(a.get('burn') != b.get('burn') for a, b in changed):
                info.append('Fire stages will follow the new length.')
            if shifted:
                info.append(f"{shifted} clip{'s' if shifted != 1 else ''} will move later.")
            self.detail.setText(' '.join(info))
        self.apply.setEnabled(self.project is not None)
