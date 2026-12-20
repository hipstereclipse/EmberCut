"""Edit a projected 3D fireplace without changing the room until Apply."""
import math

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QDialog, QGridLayout, QSizePolicy, QSlider, QStackedWidget, QVBoxLayout

import behavior
import burn_ui
import firelight
import room_fire
import room_fire_settings
import style


def _schedule(parent, clip, fire):
    dialog = burn_ui.BurnDialog(parent, dict(clip, **fire), room=True)
    try:
        if dialog.exec():
            return room_fire_settings.settings({'fire': dict(fire, burn=dialog.burn)})
    finally:
        dialog.deleteLater()


class RoomFireDialog(QDialog):
    def __init__(self, parent, name, clip, fire, seconds, fps):
        super().__init__(parent)
        self.clip, self.fire, self.fps = clip, fire, fps
        self.p = getattr(parent, 'p', {})
        self.setWindowTitle('3D fireplace  ·  Embercut')
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)
        header, row = style.box(True, gap=10)
        root.addWidget(header)
        row.addWidget(style.label('3D fireplace', 'head'))
        badge = style.label(name, 'badge')
        badge.setTextFormat(Qt.PlainText)
        badge.setMaximumWidth(290)
        badge.setToolTip(name)
        row.addWidget(badge)
        row.addStretch()

        body, columns = style.box(True, gap=10)
        root.addWidget(body, 1)
        panel, left = style.box(margin=12, gap=10, style='panel')
        columns.addWidget(panel, 6)
        top, row = style.box(True)
        left.addWidget(top)
        row.addWidget(style.label('Fire preview', 'title'))
        row.addStretch()
        self.stage = style.label('', 'badge')
        row.addWidget(self.stage)
        self.preview = burn_ui.Hearth('inset', wind=firelight.wind(self.p))
        self.view = QStackedWidget()
        self.view.addWidget(self.preview)
        unlit = style.label('Unlit hearth', 'muted')
        unlit.setAlignment(Qt.AlignCenter)
        self.view.addWidget(unlit)
        left.addWidget(self.view, 1)
        self.scrub = QSlider(Qt.Horizontal)
        self.scrub.setAccessibleName('Preview timeline position')
        self.scrub.setRange(0, max(0, math.ceil(clip['duration']*fps)-1))
        if clip['start'] <= seconds < clip['start'] + clip['duration']:
            self.scrub.setValue(round((seconds-clip['start'])*fps))
        self.scrub.valueChanged.connect(self.preview_time)
        left.addWidget(self.scrub)
        bottom, row = style.box(True)
        left.addWidget(bottom)
        row.addWidget(style.label('Timeline', 'muted'))
        row.addStretch()
        self.time = style.label('', 'time')
        row.addWidget(self.time)

        panel, right = style.box(margin=12, gap=10, style='panel')
        panel.setMinimumWidth(296)
        columns.addWidget(panel, 5)
        right.addWidget(style.label('Wood and flame', 'title'))
        form = QGridLayout()
        form.setSpacing(8)
        form.setColumnStretch(1, 1)
        right.addLayout(form)
        self.wood = style.combo([])
        self.wood.setAccessibleName('Firewood')
        self.color = burn_ui.flame_picker(fire)
        self.strength = QSlider(Qt.Horizontal)
        self.strength.setAccessibleName('Color mix')
        self.strength.setRange(0, 100)
        self.percent = style.label('', 'hint')
        self.percent.setMinimumWidth(self.percent.fontMetrics().horizontalAdvance('100%'))
        self.percent.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for i, (title, field) in enumerate((('Firewood', self.wood), ('Flame color', self.color),
                                            ('Color mix', self.strength))):
            form.addWidget(style.label(title, 'muted'), i, 0)
            form.addWidget(field, i, 1, 1, 1 if field is self.strength else 2)
        form.addWidget(self.percent, 2, 2)
        self.wood.currentIndexChanged.connect(self.adjust)
        self.color.currentIndexChanged.connect(self.adjust)
        self.strength.valueChanged.connect(self.adjust)
        right.addWidget(style.line())
        self.mode = style.label('', 'title')
        right.addWidget(self.mode)
        self.hint = style.label('', 'hint')
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.hint.setWordWrap(True)
        right.addWidget(self.hint)
        right.addStretch()
        self.schedule = style.button('Burn schedule…', self.schedule_fire, 'ai', 'Fire')
        right.addWidget(self.schedule)
        self.steady = style.button('Use steady fire', self.use_steady, 'flat', 'loop',
                                   tip='Remove the burn schedule and keep this wood and color.')
        right.addWidget(self.steady)
        foot, row = style.box(True, gap=10)
        root.addWidget(foot)
        self.status = style.label('Scrub the timeline to preview this fire.', 'hint')
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        row.addWidget(style.button('Cancel', self.reject, 'flat'))
        row.addWidget(style.button('Apply fire', self.accept, 'accent'))
        self.sync()
        self.resize(740, 422)
        if not firelight.poster_ready() and firelight._supported():
            self.build_job = style.Job(lambda _: firelight.module()).start(self.renderer_ready, self.status.setText)

    def renderer_ready(self, _):
        self.preview.update()

    def sync(self):
        burn = self.fire.get('burn')
        with QSignalBlocker(self.wood), QSignalBlocker(self.color), QSignalBlocker(self.strength):
            self.wood.clear()
            for wood in room_fire_settings.WOODS if burn else room_fire_settings.FUELS:
                self.wood.addItem(behavior.WOOD[wood], wood)
            self.wood.setCurrentIndex(self.wood.findData(self.fire['wood']))
            self.color.setCurrentIndex(self.color.findData(self.fire['flame_color']))
            self.strength.setValue(round(self.fire['color_strength']*100))
        self.steady.setVisible(bool(burn))
        self.refresh()

    def adjust(self):
        self.fire.update(wood=self.wood.currentData(), flame_color=self.color.currentData(),
                         color_strength=self.strength.value()/100)
        if self.fire.get('burn'):
            for key in ('wood', 'flame_color', 'color_strength'):
                self.fire['burn'][key] = self.fire[key]
        self.refresh()

    def refresh(self):
        unlit = self.fire['wood'] == 'empty'
        burn = self.fire.get('burn')
        if burn:
            self.mode.setText('Scheduled burn')
            total = burn_ui._stamp(behavior.burn_times(burn)[-1])
            finish = 'Cool to black' if burn.get('end') == 'cold' else 'Keep glowing embers'
            self.hint.setText(f'{total}  ·  {finish}\nChanging wood here keeps your timing.')
        elif unlit:
            self.mode.setText('Fire off')
            self.hint.setText('Choose a wood or set a burn schedule to light this hearth.')
        else:
            self.mode.setText('Steady fire')
            self.hint.setText('Set a burn schedule to time the rise of the flames, the collapse of the logs and the cooling coals.')
        self.color.setEnabled(not unlit and firelight._supported())
        self.strength.setEnabled(self.color.isEnabled() and self.fire['flame_color'] != 'natural')
        self.percent.setText(f'{self.strength.value()}%')
        self.view.setCurrentIndex(int(unlit))
        self.scrub.setEnabled(not unlit)
        self.preview.clip = dict(self.clip, **self.fire)
        self.preview.schedule = self.fire.get('burn', {})
        self.preview_time()

    def preview_time(self):
        seconds = self.clip['start'] + self.scrub.value()/self.fps
        self.time.setText(style.stamp(seconds, self.fps))
        clock = behavior.time_in(self.clip, seconds)
        self.preview.clock = clock
        self.preview.update()
        burn = self.fire.get('burn')
        if burn:
            title = next((phase[0] for phase, end in zip(burn_ui.PHASES.values(), burn_ui.phase_ends(burn))
                          if clock < end), 'Cold' if burn.get('end') == 'cold' else 'Embers')
        else:
            title = behavior.WOOD[self.fire['wood']]
        self.stage.setText(title)

    def schedule_fire(self):
        result = _schedule(self, self.clip, self.fire)
        if result is not None:
            self.fire = result
            self.sync()

    def use_steady(self):
        self.fire.pop('burn', None)
        self.sync()


def edit(parent, obj, clip, seconds, fps=24, *, schedule=False):
    """Return the edited fire or None. The shot supplies the complete source offset."""
    fire = room_fire_settings.settings(obj)
    inset = dict(layer='prop', prop='inset', track='T1', firelight=room_fire.lighting(obj),
                 start=clip['start'], duration=clip['duration'], offset=clip.get('offset', 0),
                 speed=clip.get('speed', 1))
    if schedule:
        return _schedule(parent, inset, fire)
    dialog = RoomFireDialog(parent, obj['name'], inset, fire, seconds, fps)
    try:
        if dialog.exec():
            return dialog.fire
    finally:
        dialog.deleteLater()
