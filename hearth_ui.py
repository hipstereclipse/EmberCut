"""Compare fireplace designs and fuel in place, then commit one timeline edit."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import tempfile

from PySide6.QtCore import Qt, QSize, QTemporaryDir, QSignalBlocker, QTimer
from PySide6.QtGui import QIcon, QImage, QImageReader, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QListWidget, QListWidgetItem,
                               QSizePolicy, QVBoxLayout)
import behavior
import engine
import firelight
from fire_editor import FireControls
import player
import props
import style
import util
from scene_overlay import paint_layers


def fuel_step(clip, seconds):
    """Keep the timing and motion of an existing wood sequence."""
    if not clip.get('program') or clip.get('burn'):
        return None
    rows = behavior.program(clip)
    phase = behavior.time_in(clip, seconds) % (6*sum(r['cycles'] for r in rows))
    for index, row in enumerate(rows):
        phase -= 6*row['cycles']
        if phase < 0:
            return index
    return 0


def current_fuel(clip, seconds):
    if clip.get('burn'):
        return clip['burn']['wood']
    return behavior.action_at(clip, seconds)['state']


def set_fuel(clip, seconds, key):
    step = fuel_step(clip, seconds)
    if clip.get('burn'):
        clip['burn']['wood'] = key
    elif step is not None:
        clip['program'][step]['state'] = key
    else:
        clip['wood'] = key


@lru_cache(maxsize=30)
def thumbnail(path, fuel, room=None, mirror=False):
    # A photo wood's source file is a texture atlas, not a finished stack.
    if fuel in getattr(behavior,'PHOTO_WOODS',{}):
        import firelight
        plate = firelight.poster(dict(prop='inset', wood=fuel), 2)
        if plate is not None:
            return plate.copy(180,360,600,480).scaled(128,94,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    reader = QImageReader(str(path))
    size = reader.size()
    if size.isValid():
        reader.setScaledSize(size.scaled(768 if room else 248, 768 if room else 248, Qt.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        return image
    if room:
        from mantel import BOUNDS
        left, top, right, bottom = BOUNDS[room]
        w, h = image.width()/640, image.height()/360
        image = image.copy(round(left*w), round(top*h), round((right-left)*w), round((bottom-top)*h))
        if mirror:
            image = image.mirrored(True, False)
    if fuel:
        w, h = image.width(), image.height()
        image = image.copy(int(w*.19), int(h*.39), int(w*.62), int(h*.5))
    return image.scaled(128, 94, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class Choices(QListWidget):
    def __init__(self, name, items):
        super().__init__()
        self.setAccessibleName(name)
        self.setFixedWidth(217)
        self.setIconSize(QSize(57, 43))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setStyleSheet('QListWidget{background:#17191d;border-radius:8px;padding:4px;}'
                           'QListWidget:focus{border:1px solid #aa875e;padding:3px;}'
                           'QListWidget::item:selected{background:#3b3127;color:#f2d1a8;}')
        for key, text in items.items():
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, key)
            item.setSizeHint(QSize(0, 50))
            item.setToolTip(text)
            self.addItem(item)

    def select(self, key):
        with QSignalBlocker(self):
            for i in range(self.count()):
                if self.item(i).data(Qt.UserRole) == key:
                    self.setCurrentRow(i)
                    return


class HearthDialog(QDialog):
    def __init__(self, parent, project, index, seconds, mode='mantel'):
        super().__init__(parent)
        self.original, self.original_index = project, index
        self.index, self.project = index, deepcopy(project)
        self.fire = self.project['clips'][index]
        start = self.fire['start']
        self.seconds = seconds if start <= seconds < start + self.fire['duration'] else start
        self.closed = False
        self.generation = 0
        self.refine_timer = QTimer(self, singleShot=True, interval=180)
        self.refine_timer.timeout.connect(self.refine)
        self.refining = None
        self.resume = QTimer(self, singleShot=True, interval=220)
        self.resume.timeout.connect(self.toggle)
        self.backdrop = QImage()
        self.job = self.background_job = self.titles = None
        self.props = {p['id']:p for p in props.catalog() if p['id'] in behavior.HEARTHS}
        self.room = self.linked_room()
        if not self.room and self.fire['prop'] != 'inset':
            self.props.pop('inset', None)
        # Keep the original within reach when comparing new surrounds.
        order = ['inset', *(k for k in behavior.MANTELS if k not in ('timber','marble','walnut'))]
        order.extend(k for k in self.props if k not in order)
        schemes = {k:('Room mantel' if k == 'inset' else self.props[k]['name'])
                   for k in order if k in self.props}
        logs = behavior.WOOD
        if self.fire.get('burn'):
            firewood = getattr(behavior, 'FIREWOOD', ('birch','oak','pine'))
            logs = {k:v for k,v in logs.items() if k in firewood}
        self.mantels = Choices('Mantel', schemes)
        self.fuels = Choices('Logs', logs)
        self.setWindowTitle('Mantel, fire and sound  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 15, 16, 14)
        root.setSpacing(12)
        head, bar = style.box(True, gap=12)
        root.addWidget(head)
        bar.addWidget(style.label('Mantel, fire and sound', 'head'))
        self.summary = style.label('', 'muted')
        self.summary.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.summary, 1)
        bar.addWidget(style.button('Reset', self.reset, 'flat', 'undo', tip='Restore the original fireplace'))
        body, panels = style.box(True, gap=12)
        root.addWidget(body, 1)
        left, col = style.box(False)
        col.addWidget(style.label('Mantel', 'title'))
        col.addWidget(self.mantels, 7)
        col.addWidget(style.label('Logs', 'title'))
        col.addWidget(self.fuels, 6)
        panels.addWidget(left)
        center, col = style.box(False, gap=10)
        panels.addWidget(center, 1)
        self.viewer = player.Monitor()
        self.viewer.setAccessibleName('Fireplace preview')
        self.viewer.setMinimumSize(336, 195)
        col.addWidget(self.viewer, 1)
        self.transport = player.Transport(self.viewer, realtime=True)
        self.transport.stopped.connect(self.stop)
        self.transport.error.connect(self.failed)
        controls, row = style.box(True)
        self.play = style.button('Play preview', self.toggle, '', 'play')
        row.addWidget(self.play)
        self.status = style.label('Preparing room…', 'hint')
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.status, 1)
        self.position = style.button('Fire position && edges…', self.edit_position, 'ai', 'expand',
                                     tip='Move the logs and fire without moving the mantel. Draw the effect boundary.')
        self.position.setEnabled(False)
        row.addWidget(self.position)
        col.addWidget(controls)
        self.decor = self.color = None
        extra, row = style.box(True)
        if self.room:
            import scenery
            self.decor = style.combo(list(scenery.DECOR.values()))
            self.decor.setAccessibleName('Mantel décor')
            row.addWidget(style.label('Décor','muted'))
            row.addWidget(self.decor, 1)
            self.decor.activated.connect(self.change_decor)
            col.addWidget(extra)
        self.controls = FireControls(self)
        self.color = self.controls.color
        panels.addWidget(self.controls)
        foot, bar = style.box(True, gap=10)
        root.addWidget(foot)
        hint = 'Preview changes here. Apply to keep them.'
        step = fuel_step(self.fire, self.seconds)
        if self.fire.get('burn'):
            hint = 'Changing the wood keeps your burn schedule.'
        elif step is not None:
            hint = f'Wood changes apply to step {step+1} of this fire sequence.'
        bar.addWidget(style.label(hint,'hint'), 1)
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        self.submit = style.button('Apply changes', self.accept, 'accent')
        bar.addWidget(self.submit)
        self.mantels.currentItemChanged.connect(self.change_mantel)
        self.fuels.currentItemChanged.connect(self.change_fuel)
        self.sync()
        focus = {'logs': self.fuels, 'fire': self.controls.sliders['power']}
        focus.get(mode, self.mantels).setFocus()
        area = self.screen().availableGeometry()
        self.resize(min(1260,area.width()-25), min(694,area.height()-60))
        self.load_icons()
        self.load_background(parent)

    def linked_room(self):
        tag = self.fire.get('scene_id')
        if tag and 'inset' in self.props:
            import scenery
            return next((c for c in self.project['clips'] if c.get('scene_id') == tag
                         and c.get('scene') in scenery.HEARTHS
                         and c['start'] <= self.seconds < c['start']+c['duration']), None)

    def load_icons(self):
        import scenery
        paths = {}
        room = self.room and self.room['scene']
        mirror = bool(room and self.room.get('mirror'))
        fitted = room and scenery._matches_pose(self.fire, scenery.placement(self.room, self.fire['prop']))
        closeups = set()
        for key, item in self.props.items():
            path = item['preview']
            if room and key == 'inset':
                path = scenery.ART/'posters'/(room+'.jpg')
            elif fitted and (variant := scenery.variant(room, key)):
                path = variant
                closeups.add(key)
            paths[key] = path
        original = self.original['clips'][self.original_index]['prop']
        for wood in behavior.WOOD:
            if wood == 'default':
                paths[wood] = self.props[original]['preview']
            elif wood == 'empty':
                paths[wood] = behavior.ART/'stone-empty.png'
            elif wood in getattr(behavior,'PHOTO_WOODS',{}):
                paths[wood] = behavior.texture_path(wood)
            else:
                paths[wood] = behavior.ART/(wood+'.png')
        def render(job):
            return {k: (thumbnail(p, '', room, mirror) if k in closeups else
                        thumbnail(p, k if k in behavior.WOOD else ''))
                    for k, p in paths.items() if not job.cancel}
        self.loader = style.Job(render).start(self.icons_ready, lambda _:None)

    def icons_ready(self, images):
        if self.closed:
            return
        self.icons = {}
        for choices in (self.mantels, self.fuels):
            for i in range(choices.count()):
                item = choices.item(i)
                image = images.get(item.data(Qt.UserRole))
                if image and not image.isNull():
                    rendered = QIcon(QPixmap.fromImage(image))
                    self.icons[item.data(Qt.UserRole)] = rendered
                    item.setIcon(rendered)
        self.auto_icon()

    def auto_icon(self):
        if self.fire.get('burn') or not hasattr(self, 'icons'):
            return
        prop = self.fire['prop']
        key = behavior.fire_state(self.fire, 'default')
        if key == 'default':
            key = behavior.INSET_WOOD if self.fire.get('fire_fit') else prop
        if key in self.icons:
            self.fuels.item(0).setIcon(self.icons[key])

    def sync(self):
        prop = self.fire['prop']
        fuel = current_fuel(self.fire, self.seconds)
        self.mantels.select(prop)
        if not self.fire.get('burn'):
            pairing = getattr(behavior, 'MANTELS', {}).get(prop)
            label = 'Auto · '+pairing.title() if pairing else behavior.WOOD['default']
            if prop == 'inset' or (not pairing and self.fire.get('fire_fit')):
                label = 'Auto · Iron grate'
            self.fuels.item(0).setText(label)
            self.fuels.item(0).setToolTip('Follow the fire paired with the selected mantel')
        self.auto_icon()
        self.fuels.select(fuel)
        self.controls.sync(fuel)
        if self.decor:
            import scenery
            items = scenery.room_layers(self.room, self.project['clips'])
            key = next((c['decoration'] for c in items if c.get('decoration') in scenery.DECOR), '')
            self.decor.setCurrentIndex(list(scenery.DECOR).index(key))
        self.summary.setText(self.mantels.currentItem().text()+'   ·   '+self.fuels.currentItem().text())

    def reset(self):
        self.stop()
        self.project = deepcopy(self.original)
        self.index = self.original_index
        self.fire = self.project['clips'][self.index]
        self.room = self.linked_room()
        self.controls.reset()
        self.refresh()

    def change_mantel(self, item):
        if item:
            choice = self.props[item.data(Qt.UserRole)]
            if self.room:
                import scenery
                scenery.fit_mantel(self.room, self.fire, choice['id'], self.project['clips'])
            self.fire.update(prop=choice['id'], path=choice['path'], name=choice['name'])
            self.refresh()

    def change_fuel(self, item):
        if item:
            set_fuel(self.fire, self.seconds, item.data(Qt.UserRole))
            self.refresh()

    def change_color(self, row):
        settings = self.fire.get('burn') or self.fire
        settings['flame_color'] = list(behavior.FLAMES)[row]
        self.refresh()

    def edit_position(self):
        import fire_fit_ui
        self.stop()
        self.stop_refining()
        # Leave a clean grate under the draggable insert, including the
        # correct masonry for both photographic swaps and standalone props.
        layers = list(self.project['clips'])
        empty = dict(self.fire, wood='empty', burn={}, smoke='none', firelight={},
                     program=[dict(row, state='empty') for row in behavior.program(self.fire)])
        empty.pop('fire_fit', None)
        layers[self.index] = empty
        wind = self.project.get('wind')
        image = paint_layers(self.backdrop, layers, self.seconds, wind, self.room, prepared=True)
        fit = fire_fit_ui.edit(self, self.fire, image, self.seconds, wind)
        if fit is not None:
            if fit:
                self.fire['fire_fit'] = fit
            else:
                self.fire.pop('fire_fit', None)
        self.refresh()

    def change_decor(self, row):
        import scenery
        clips = self.project['clips']
        scenery.set_decor(self.room, clips, list(scenery.DECOR)[row])
        self.index = next(i for i,c in enumerate(clips) if c is self.fire)
        self.refresh()

    def load_background(self, parent):
        # Render the clean room once. Comparing fuels then only redraws T1.
        import motion
        p = self.project
        camera = next((i for i, children in motion.camera_members(p['clips']).items()
                       if self.index in children), None)
        if hasattr(parent, 'monitor') and not parent.monitor.frame.isNull():
            self.viewer.draw(parent.monitor.frame)
        if (camera is None and hasattr(parent, 'canvas') and self.seconds == parent.seconds and not parent.job
                and not parent.frame_timer.isActive() and not parent.canvas.frame.isNull()):
            self.ready(parent.canvas.frame)
            return
        base = util.mixed(p)
        if camera is not None:
            # Room-owned inserts are rendered before the camera crop.
            shot = base['clips'][camera]
            shot.pop('framing', None)
            shot.update(zoom=1, motion='None', keyframes={k:v for k,v in shot.get('keyframes',{}).items()
                                                        if k not in ('zoom','focus_x','focus_y')})
        base['clips'] = [c for c in base['clips'] if c['track'].startswith('V')]
        width,height = engine.dimensions(p)
        if engine.length(base) <= self.seconds:
            image = QImage(width, height, QImage.Format_RGB32)
            image.fill(Qt.black)
            self.ready(image)
            return
        base.update(width=width, height=height)
        def render(job):
            with tempfile.TemporaryDirectory() as root:
                path = str(Path(root)/'background.jpg')
                engine.still(player.preview(base), self.seconds, path, cancelled=lambda:job.cancel)
                return QImage(path)
        self.background_job = style.Job(render).start(self.ready, self.failed)

    def ready(self, image):
        if not self.closed:
            self.backdrop = image
            self.position.setEnabled(not image.isNull())
            self.render()

    def update_playing(self):
        # Rebuild the preview graph once after a burst of changes. An
        # audition of the raw recording can continue during visual edits.
        if self.transport.stream or self.resume.isActive():
            self.stop()
            self.play.setText('Stop preview')
            self.play.setIcon(style.icon('pause'))
            self.status.setText('Updating preview…')
            self.resume.start()

    def refresh(self):
        self.stop_refining()
        self.update_playing()
        self.sync()
        self.generation += 1
        self.render()

    def render(self):
        if self.closed or self.backdrop.isNull() or self.transport.stream:
            return
        self.status.setText('Updating preview…')
        if self.job:
            return
        layers = deepcopy(self.project['clips'])
        wind = self.project.get('wind')
        self.rendering = self.generation
        self.job = style.Job(lambda _: paint_layers(self.backdrop, layers, self.seconds, wind, self.room, prepared=True))
        self.job.start(self.painted, self.failed)

    def painted(self, image):
        self.job = None
        if self.closed or self.transport.stream:
            return
        if self.rendering != self.generation:
            self.render()
            return
        self.viewer.draw(image)
        if self.resume.isActive():
            return
        # A quick plate is available immediately. Only a full scene pass
        # shows the spill on the room, shadows and effects on filmed loops.
        if firelight.enabled(self.fire):
            self.refine_timer.start()
        if current_fuel(self.fire, self.seconds) == 'empty':
            self.status.setText('Unlit · audio stays on its own track')
        else:
            self.status.setText('Still preview')

    def refine(self):
        if self.closed or self.transport.stream or self.resume.isActive() or self.job or self.refining:
            return
        frame = QImage(self.backdrop)
        layers = [deepcopy(c) for c in self.project['clips'] if c.get('track') == 'T1']
        wind, seconds, rate = self.project.get('wind'), self.seconds, self.project['fps']
        self.refining_version = self.generation
        room = deepcopy(self.room)

        def render(job):
            # Reuse the clean backdrop instead of decoding the movie or
            # rebuilding a generated room for every slider movement.
            with tempfile.TemporaryDirectory() as root:
                base = str(Path(root)/'base.png')
                if job.cancel or not frame.save(base):
                    return QImage()
                for i, c in enumerate(layers):
                    if c.get('layer') == 'text' and not c.get('path'):
                        from layers import text_raster
                        c['path'] = str(Path(root)/f'title-{i}.png')
                        if not text_raster(c, 800).save(c['path']):
                            return QImage()
                picture = dict(track='V1', start=0, duration=seconds+1, path=base)
                if room:
                    picture.update(_mantel_scene=room['scene'], scene_id=room['scene_id'],
                                   mirror=room.get('mirror', False), zoom=room.get('zoom', 1),
                                   motion=room.get('motion'))
                draft = dict(width=frame.width(), height=frame.height(), fps=rate,
                             clips=[picture]+layers, wind=wind)
                path = str(Path(root)/'frame.jpg')
                engine.still(player.preview(draft), seconds, path, cancelled=lambda:job.cancel)
                return QImage(path)
        self.refining = style.Job(render).start(self.refined, self.refine_failed)

    def refined(self, image):
        self.refining = None
        if self.closed or self.transport.stream or not firelight.enabled(self.fire):
            return
        if self.refining_version != self.generation:
            self.refine_timer.start()
        elif not image.isNull():
            self.viewer.draw(image)

    def refine_failed(self, message):
        self.refined(QImage())
        if not self.closed and not self.transport.stream and self.refining_version == self.generation:
            self.status.setText('Still preview · Lighting unavailable')
            self.status.setToolTip(message)

    def stop_refining(self):
        self.refine_timer.stop()
        if self.refining:
            self.refining.cancel = True

    def failed(self, message):
        self.job = None
        if not self.closed:
            self.status.setText('Preview unavailable')
            self.status.setToolTip(message)

    def toggle(self):
        if self.closed:
            return
        if self.transport.stream or self.resume.isActive():
            self.stop()
            self.render()
            return
        # Isolate the chosen fire without sending changes to the timeline mixer.
        self.stop_refining()
        bed = self.controls.bed
        view = util.mixed(dict(self.project, clips=[c for c in self.project['clips']
                                                    if c is bed or not c['track'].startswith('A')]))
        audible = False
        for i,c in enumerate(view['clips']):
            if c['track'].startswith('A'):
                audible = not c.get('muted') and not c.get('hidden') and c.get('volume', 1) > 0
            else:
                c['muted'] = True
            if c.get('layer') == 'text' and not c.get('path'):
                from layers import text_raster
                self.titles = self.titles or QTemporaryDir()
                path = self.titles.filePath(f'{i}.png')
                if not self.titles.isValid() or not text_raster(c, 800).save(path):
                    self.failed('Could not draw a title.')
                    return
                c['path'] = path
        factor = min(1, 848/max(view['width'],view['height']))
        view.update(width=round(view['width']*factor), height=round(view['height']*factor))
        self.play.setText('Stop preview')
        self.play.setIcon(style.icon('pause'))
        self.status.setText('Playing with fire sound' if audible else 'Silent preview')
        self.transport.play(view, self.seconds)

    def stop(self):
        self.resume.stop()
        self.transport.stop()
        self.play.setText('Play preview')
        self.play.setIcon(style.icon('play'))
        if not self.closed and self.status.text() in ('Playing with fire sound', 'Silent preview'):
            self.status.setText('Preview stopped')

    def accept(self):
        bed = self.controls.bed
        if bed and bed.get('fire_id') and bed['path'] not in self.project['media']:
            self.project['media'].append(bed['path'])
        if self.room:
            import scenery
            for clip in scenery.room_layers(self.room, self.project['clips']):
                if clip.get('decoration') and clip['path'] not in self.project['media']:
                    self.project['media'].append(clip['path'])
        super().accept()

    def done(self, result):
        self.closed = True
        self.stop_refining()
        self.loader.cancel = True
        if self.background_job:
            self.background_job.cancel = True
        self.stop()
        super().done(result)
