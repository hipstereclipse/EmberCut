"""Edit a projected 3D fireplace without changing the room until Apply."""
from copy import deepcopy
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


def _camera_view(camera, fire, seconds, wind, job):
    """Prepare the scene behind the selected fire on a private worker snapshot."""
    shot, item, dimensions = camera
    room = shot['room3d']
    room['objects'][item]['fire'] = fire
    room['fire_loop'] = True
    elapsed = behavior.time_in(shot, seconds)
    poses = shot.get('room_fires', ())
    if any(p['object'] == item for p in poses):
        # A rendered plate already has a clean grate. Read it before zoom,
        # grading and padding, just where the engine inserts the live fire.
        import room_timeline
        path = next((part['path'] for part in reversed(shot.get('room_segments', ()))
                     if part['start'] <= elapsed), shot['path'])
        base = dict(track='V1', path=path, offset=elapsed)
        image = room_timeline.shot_frame(base, job, 1280)
    else:
        import room_view
        plate, poses = room_fire.prepare(room, *dimensions)
        if not any(p['object'] == item for p in poses):
            raise ValueError('Choose a camera that shows the whole firebox from the front, with the logs in view.')
        if job.cancel:
            return
        scale = min(1., 1280 / max(dimensions))
        w, h = (max(2, round(n * scale)) for n in dimensions)
        view = room_view.Projection(plate, 'camera', w, h)
        image, _ = room_view.draw(plate, view, 'camera', elapsed=elapsed)
    if job.cancel:
        return
    if image.isNull():
        raise ValueError('Could not read the camera view.')
    inserts = list(room_fire.layers(dict(shot, room_fires=poses)))
    others = [c for c in inserts if c['object'] != item]
    if others:
        from scene_overlay import paint_layers
        image = paint_layers(image, others, seconds, wind)
    return next(c for c in inserts if c['object'] == item), image, seconds, wind


class RoomFireDialog(QDialog):
    def __init__(self, parent, name, clip, fire, seconds, fps, camera=None):
        super().__init__(parent)
        self.clip, self.fire, self.fps = clip, fire, fps
        owner = parent.parent() if parent and not hasattr(parent, 'p') else parent
        self.p = getattr(owner, 'p', {})
        self.camera, self.camera_job = camera, None
        self.finished.connect(self.cancel_camera)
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

        self.body, columns = style.box(True, gap=10)
        root.addWidget(self.body, 1)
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
        self.position = style.button('Fire position && edges…', self.edit_position, '', 'expand',
                                     tip='Move the fire and shape its boundary in the active camera.')
        self.position.setVisible(camera is not None)
        right.addWidget(self.position)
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
        self.apply = style.button('Apply fire', self.accept, 'accent')
        row.addWidget(self.apply)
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
        self.position.setEnabled(not unlit)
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

    def edit_position(self):
        camera = deepcopy(self.camera)
        shot, item, _ = camera
        if not shot['room3d']['objects'][item]['power']:
            self.status.setText('Raise the hearth output above zero before positioning the fire.')
            return
        fire = deepcopy(self.fire)
        seconds = self.clip['start'] + self.scrub.value() / self.fps
        wind = firelight.wind(self.p)
        self.status.setText('Preparing the camera view…')
        self.body.setEnabled(False)
        self.apply.setEnabled(False)
        self.camera_job = style.Job(lambda job: _camera_view(camera, fire, seconds, wind, job))
        self.camera_job.start(self.position_ready, self.finish_camera)

    def cancel_camera(self):
        if self.camera_job:
            self.camera_job.cancel = True
            self.camera_job = None

    def finish_camera(self, message):
        if self.camera_job:
            self.camera_job = None
            self.body.setEnabled(True)
            self.apply.setEnabled(True)
            self.status.setText(message)

    def position_ready(self, view):
        if not self.camera_job:
            return
        import fire_fit_ui
        self.finish_camera('Scrub the timeline to preview this fire.')
        fit = fire_fit_ui.edit(self, *view)
        if fit is None:
            return
        if fit:
            self.fire['fire_fit'] = fit
        else:
            self.fire.pop('fire_fit', None)
        self.refresh()
        self.status.setText('Choose Apply fire to keep the new position and edges.')


def edit(parent, obj, clip, seconds, fps=24, *, schedule=False, camera=None):
    """Return the edited fire or None. The shot supplies the complete source offset."""
    fire = room_fire_settings.settings(obj)
    inset = dict(layer='prop', prop='inset', track='T1', firelight=room_fire.lighting(obj),
                 start=clip['start'], duration=clip['duration'], offset=clip.get('offset', 0),
                 speed=clip.get('speed', 1))
    if schedule:
        return _schedule(parent, inset, fire)
    dialog = RoomFireDialog(parent, obj['name'], inset, fire, seconds, fps, camera)
    try:
        if dialog.exec():
            return dialog.fire
    finally:
        dialog.deleteLater()
