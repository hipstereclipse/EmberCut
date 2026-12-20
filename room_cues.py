"""Edit model actions on the same source clock as a rendered 3D shot."""
from collections import Counter
from time import monotonic

from PySide6.QtCore import Slot
from PySide6.QtGui import QImage

from animation_cues import visible_sections
from cue_ui import CueDialog
from prop_preview import ClipPreview
import room_life
import style


def models(clip):
    room = clip.get('room3d') or {}
    for i, obj in enumerate(room.get('objects', ())):
        if obj['kind'] in room_life.MODELS:
            yield i, obj


def clock(clip):
    """Combine the camera's start in the room with any later clip trim."""
    room = clip.get('room3d') or {}
    return dict(start=clip['start'], duration=clip['duration'], track=clip.get('track', 'V1'),
                speed=clip.get('speed', 1), offset=room.get('cue_offset', 0) + clip.get('offset', 0))


def _name(obj):
    return obj.get('name') or room_life.MODELS[obj['kind']][0]


def sections(clip):
    """Visible cue bars in draw order, retaining their model and source start."""
    if not clip.get('room3d') or not clip['room3d'].get('model_motion', True):
        return
    timing = clock(clip)
    bars = []
    for i, obj in models(clip):
        for a, b, row in visible_sections(timing, room_life.cues(obj)):
            action = room_life.ACTIONS[obj['kind']][row['state']]
            bars.append((a, b, dict(row, object=i, title=f'{_name(obj)} · {action}')))
    yield from sorted(bars, key=lambda entry: entry[2]['start'])


def menu(menu, clip, seconds, trigger, schedule, seek):
    """Use the standard cue commands, grouping by model for a shared video track."""
    targets = list(models(clip))
    if not targets:
        return
    actions = menu.addMenu('Trigger at playhead')
    actions.setEnabled(clip['start'] <= seconds < clip['start'] + clip['duration'])
    many = len(targets) > 1
    schedules = menu.addMenu('Schedule cues…') if many else menu
    names = Counter(_name(obj) for _, obj in targets)
    for i, obj in targets:
        title = _name(obj)
        if names[title] > 1:
            title = f'{i+1} · {title}'
        title = title.replace('&', '&&')
        choices = actions.addMenu(title) if many else actions
        for state, label in room_life.ACTIONS[obj['kind']].items():
            choices.addAction(label.replace('&', '&&'),
                              lambda checked=False, n=i, key=state: trigger(n, key, seconds))
        schedules.addAction(title if many else 'Schedule cues…', lambda checked=False, n=i: schedule(n))
    starts = [a for a, _, _ in sections(clip)]
    if starts:
        when = next((t for t in starts if t > seconds + 1e-7), starts[0])
        menu.addAction('Jump to next cue', lambda: seek(when))


def _frame(model, elapsed):
    """Use the same isolated, posed mesh and projection as Inspect in 3D."""
    import room_data
    import room_view
    room = room_data.default_room(False)
    room.update(objects=[model], ambient=2., exposure=.85, daylight=1.6)
    view = room_view.Projection(room, 'orbit', 416, 304, -68, 14, zoom=1.15, focus=0)
    image, _ = room_view.draw(room, view, 'orbit', focus=0, elapsed=elapsed, motion=True)
    return image


class ModelPreview(ClipPreview):
    """One draft pose in flight. Slow frames must not slow the preview clock."""
    def __init__(self):
        super().__init__()
        self.job = None
        self.paused = 0.

    def play_model(self, obj, state, speed, length):
        cue = dict(state=state, start=0, duration=length*speed)
        model = dict(obj, x=0., y=0., z=0., angle=0., cues=[cue])
        project = dict(fps=24, clips=[dict(duration=length, speed=speed, model=model)])
        if self.project != project:
            self.project = project
            self.screen.draw(QImage())
            self.restart()

    def _release(self):
        super()._release()
        if self.job:
            self.job.cancel = True

    def _start(self):
        self.started = None
        self.timer.start()
        self._play_icon()
        self.tick()

    def pause(self):
        if self.timer.isActive():
            self.timer.stop()
            self.paused = monotonic() - self.started if self.started is not None else 0.
        elif self.project:
            self.started = monotonic() - self.paused
            self.timer.start()
        self._play_icon()

    def tick(self):
        if self.job or not self.project:
            return
        clip = self.project['clips'][0]
        elapsed = (monotonic() - self.started) % clip['duration'] if self.started is not None else 0.
        self.cursor = int(elapsed * self.project['fps'])
        if clip['model']['cues'][0]['state'] == 'still' and not self.screen.frame.isNull():
            self.show_frame(self.screen.frame)
            return
        t = self.cursor / self.project['fps'] * clip['speed']
        self.job = style.Job(lambda job: _frame(clip['model'], t)).start(self.arrived, self.failed)

    @Slot(object)
    def arrived(self, image):
        job, self.job = self.job, None
        if not job.cancel and self.timer.isActive():
            # Start the clock once the first pose is ready. Building a new
            # mesh can take longer than a short cue on slower machines.
            if self.started is None:
                self.started = monotonic()
            self.show_frame(image)

    @Slot(str)
    def failed(self, message):
        job, self.job = self.job, None
        if not job.cancel:
            self._error(message)


class ModelCueDialog(CueDialog):
    speed_label = 'Shot speed'

    def __init__(self, parent, obj, clip, seconds, fps=24, *, selected_start=None):
        self.obj = obj
        timing = dict(clip, name=_name(obj), track=clip.get('track', 'V1'))
        super().__init__(parent, timing, seconds, fps, selected_start=selected_start)

    def prepare(self):
        self.states = room_life.ACTIONS[self.obj['kind']]
        self.rows = room_life.cues(self.obj)
        self.period = room_life.PERIOD / self.obj.get('pace', 1)
        self.preview = ModelPreview()

    def base_state(self, t):
        return room_life.action(self.obj)

    def audition(self, state, length):
        self.preview.play_model(self.obj, state, self.speed, length)


def edit(parent, obj, clip, seconds, fps=24, *, selected_start=None):
    """Edit a private score. The caller supplies the combined shot and trim offset."""
    dialog = ModelCueDialog(parent, obj, clip, seconds, fps, selected_start=selected_start)
    try:
        if dialog.exec():
            return dialog.rows
    finally:
        dialog.deleteLater()
