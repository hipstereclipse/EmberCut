"""Edit a 3D shot in place, keeping timeline trims and camera clocks intact."""
from copy import deepcopy
from pathlib import Path
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QProgressDialog, QMessageBox

import behavior
import engine
import room_cues
import room_fire
import room_life
import room_render
import style
from util import baseproject


def shot_frame(clip, job, limit):
    """Read one frame at the source in point, preserving the camera's aspect ratio."""
    info = engine.probe(clip['path'])
    scale = min(1., limit / max(info['width'], info['height']))
    base = dict(clip, start=0., duration=1., hidden=False, fade=0., zoom=1., motion='None')
    project = baseproject()
    project.update(width=round(info['width']*scale), height=round(info['height']*scale), clips=[base])
    with tempfile.TemporaryDirectory() as tmp:
        target = str(Path(tmp)/'shot.jpg')
        engine.still(project, 0., target, cancelled=lambda: bool(job and job.cancel))
        return QImage(target)


def thumbnail(clip, job):
    """Show live wood and the model pose at the source in point."""
    image = shot_frame(clip, job, 320).scaled(160,90,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation)
    return image.copy((image.width()-160)//2,(image.height()-90)//2,160,90)


def hearths(clip):
    """Include older rendered rooms so their first edit can rebuild the plate."""
    room = clip.get('room3d', {})
    for i, obj in enumerate(room.get('objects', ())):
        if obj['kind'] in ('fireplace','stove') and obj['power']:
            yield i, obj


def replace_shot(project, index, result):
    clip = project['clips'][index]
    old = clip['room3d']
    if 'name' in result and clip.get('name') in (None, f"{old['name']} · {old['cameras'][old['active']]['name']}"):
        clip['name'] = result['name']
    for field in ('room3d', 'room_samples', 'path', 'room_fires', 'room_segments', 'room_span'):
        if field in result:
            clip[field] = result[field]
        else:
            clip.pop(field, None)
    for source in [clip['path']] + [part['path'] for part in clip.get('room_segments', ())]:
        if source not in project['media']:
            project['media'].append(source)


def render(parent, clip, dimensions):
    """Keep a private edit until the worker has finished or been canceled."""
    room = clip['room3d']
    samples = clip.get('room_samples', 0)
    duration = room_render.source_duration(clip)
    title = 'Cycles' if samples else 'Draft'
    dialog = QProgressDialog(f'Updating 3D shot  ·  {title}', 'Cancel render', 0, 1000, parent)
    dialog.setWindowTitle('Embercut')
    dialog.setWindowModality(Qt.WindowModal)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    dialog.setMinimumWidth(360)
    dialog.setValue(0)
    result = []

    def finished(scene):
        if job.cancel:return
        result.append(scene['clips'][0])
        dialog.accept()

    def failed(message):
        if not job.cancel:
            QMessageBox.warning(parent, 'Could not update 3D shot', message)
            dialog.reject()

    job = style.Job(lambda task: room_render.shots(room, [room['active']], dimensions,
                                                  samples, duration, task))
    dialog.canceled.connect(lambda: setattr(job, 'cancel', True))
    job.start(finished, failed, lambda f: None if job.cancel else dialog.setValue(min(999, round(f*1000))))
    try:
        if dialog.exec() == QDialog.Accepted and result:
            return result[0]
    finally:
        job.cancel = True
        dialog.deleteLater()


def edit(studio, item, *, fire=False, schedule=False, state=None, seconds=None, selected_start=None):
    index = studio.idx
    if not 0 <= index < len(studio.p['clips']):
        return
    original = studio.p['clips'][index]
    clip = deepcopy(original)
    room = clip.get('room3d')
    if not room or not 0 <= item < len(room['objects']):
        return
    obj = room['objects'][item]
    fps = studio.p['fps']
    studio.stop()
    refresh = True
    if fire:
        import room_fire_ui
        if obj['kind'] not in ('fireplace','stove') or not obj['power']:
            return
        camera = (clip, item, engine.dimensions(studio.p, False))
        settings = room_fire_ui.edit(studio, obj, room_fire.clock(clip), studio.t, fps,
                                     schedule=schedule, camera=camera)
        if settings is None:
            return
        obj['fire'] = settings
        room['fire_loop'] = True
        refresh = not any(pose['object'] == item for pose in clip.get('room_fires', ()))
    else:
        clock = room_cues.clock(clip)
        if obj['kind'] not in room_life.MODELS:
            return
        if state is None:
            rows = room_cues.edit(studio, obj, clock, studio.t, fps, selected_start=selected_start)
            if rows is None or rows == obj.get('cues', []):
                return
        else:
            if not clip['start'] <= seconds < clip['start'] + clip['duration']:
                studio.note('Move the playhead inside the 3D shot.')
                return
            try:
                rows = room_life.trigger(obj, behavior.time_in(clock, seconds), state)
            except ValueError as exc:
                studio.note(str(exc))
                return
        if rows:
            obj['cues'] = rows
            room['model_motion'] = True
        else:
            obj.pop('cues', None)
    if refresh:
        clip = render(studio, clip, engine.dimensions(studio.p, False))
        if clip is None:
            return
    if index >= len(studio.p['clips']) or studio.p['clips'][index] != original:
        studio.note('The shot changed while rendering. Open it again.')
        return
    project = deepcopy(studio.p)
    replace_shot(project, index, clip)
    if seconds is not None:
        studio.t = seconds
    studio.commit(project, index)
    if fire and not any(pose['object'] == item for pose in clip.get('room_fires', ())):
        studio.note('Fire saved. Frame the entire hearth head-on with a clear view of the logs to see it.')
    elif fire:
        studio.note('Fire updated. Right-click the shot to edit its burn schedule.')
    else:
        studio.note('Animation updated. Double-click an amber cue bar to adjust it.')
