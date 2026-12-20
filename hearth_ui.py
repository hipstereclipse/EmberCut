"""Compare fireplace designs and fuel in place, then commit one timeline edit."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import tempfile

from PySide6.QtCore import Qt, QSize, QTemporaryDir, QSignalBlocker
from PySide6.QtGui import QIcon, QImage, QImageReader, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QListWidget, QListWidgetItem,
                               QSizePolicy, QVBoxLayout)
import behavior
import engine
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
def thumbnail(path, fuel):
    # A photo wood's source file is a texture atlas, not a finished stack.
    if fuel in getattr(behavior,'PHOTO_WOODS',{}):
        import firelight
        plate = firelight.poster(dict(prop='inset', wood=fuel), 2)
        if plate is not None:
            return plate.copy(180,360,600,480).scaled(128,94,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    reader = QImageReader(str(path))
    size = reader.size()
    if size.isValid():
        reader.setScaledSize(size.scaled(248, 248, Qt.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        return image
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
        self.setStyleSheet('QListWidget{background:#1c1e23;border-radius:8px;padding:4px;}'
                           'QListWidget:focus{border:1px solid #945736;padding:3px;}'
                           'QListWidget::item:selected{background:#543a2c;color:#ffcfac;}')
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
        self.backdrop = QImage()
        self.job = self.background_job = self.titles = None
        self.props = {p['id']:p for p in props.catalog() if p['id'] in behavior.HEARTHS}
        self.room = self.linked_room()
        if not self.room and self.fire['prop'] != 'inset':
            self.props.pop('inset', None)
        schemes = {k:('Room mantel' if k == 'inset' else p['name']) for k,p in self.props.items()}
        logs = behavior.WOOD
        if self.fire.get('burn'):
            firewood = getattr(behavior, 'FIREWOOD', ('birch','oak','pine'))
            logs = {k:v for k,v in logs.items() if k in firewood}
        self.mantels = Choices('Mantel', schemes)
        self.fuels = Choices('Fire and logs', logs)
        self.setWindowTitle('Mantel and fire  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 15, 16, 14)
        root.setSpacing(12)
        head, bar = style.box(True, gap=12)
        root.addWidget(head)
        bar.addWidget(style.label('Mantel and fire', 'head'))
        self.summary = style.label('', 'muted')
        self.summary.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.summary, 1)
        bar.addWidget(style.button('Reset', self.reset, 'flat', 'undo', tip='Restore the original fireplace'))
        body, panels = style.box(True, gap=12)
        root.addWidget(body, 1)
        left, col = style.box(False)
        col.addWidget(style.label('Mantel', 'title'))
        col.addWidget(self.mantels, 1)
        panels.addWidget(left)
        center, col = style.box(False, gap=10)
        panels.addWidget(center, 1)
        self.viewer = player.Monitor()
        self.viewer.setAccessibleName('Fireplace preview')
        self.viewer.setMinimumSize(336, 195)
        col.addWidget(self.viewer, 1)
        self.transport = player.Transport(self.viewer, silent=True, realtime=True)
        self.transport.stopped.connect(self.stop)
        self.transport.error.connect(self.failed)
        controls, row = style.box(True)
        self.play = style.button('Play preview', self.toggle, '', 'play')
        row.addWidget(self.play)
        self.status = style.label('Preparing room…', 'hint')
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.status, 1)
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
        if hasattr(behavior, 'FLAMES'):
            self.color = style.combo([item[0] for item in behavior.FLAMES.values()])
            self.color.setAccessibleName('Flame color')
            self.color.setToolTip('Choose a wood species to adjust flame color.')
            row.addWidget(style.label('Flame','muted'))
            row.addWidget(self.color, 1)
            self.color.activated.connect(self.change_color)
        if self.decor or self.color:
            col.addWidget(extra)
        right, col = style.box(False)
        col.addWidget(style.label('Fire and logs', 'title'))
        col.addWidget(self.fuels, 1)
        panels.addWidget(right)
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
        (self.fuels if mode=='fire' else self.mantels).setFocus()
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
        paths = {}
        for key, item in self.props.items():
            if key == 'inset' and self.room:
                import scenery
                path = scenery.ART/'posters'/(self.room['scene']+'.jpg')
            else:
                path = item['preview']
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
            return {k:thumbnail(p, k if k in behavior.WOOD else '') for k,p in paths.items() if not job.cancel}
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
        key = getattr(behavior, 'MANTELS', {}).get(prop, 'tavern' if prop == 'inset' else prop)
        if key in self.icons:
            self.fuels.item(0).setIcon(self.icons[key])

    def sync(self):
        prop = self.fire['prop']
        fuel = current_fuel(self.fire, self.seconds)
        self.mantels.select(prop)
        if not self.fire.get('burn'):
            pairing = getattr(behavior, 'MANTELS', {}).get(prop)
            label = 'Auto · '+pairing.title() if pairing else behavior.WOOD['default']
            if prop == 'inset':
                label = 'Auto · Iron grate'
            self.fuels.item(0).setText(label)
            self.fuels.item(0).setToolTip('Follow the fire paired with the selected mantel')
        self.auto_icon()
        self.fuels.select(fuel)
        if self.color:
            with QSignalBlocker(self.color):
                self.color.setCurrentIndex(list(behavior.FLAMES).index(behavior.flame_color(self.fire)))
                self.color.setEnabled(behavior.fire_state(self.fire, fuel) in behavior.FUEL)
        if self.decor:
            import scenery
            items = scenery.room_layers(self.room, self.project['clips'])
            key = next((c['decoration'] for c in items if c.get('decoration') in scenery.DECOR), '')
            self.decor.setCurrentIndex(list(scenery.DECOR).index(key))
        self.summary.setText(self.mantels.currentItem().text()+'   ·   '+self.fuels.currentItem().text())

    def reset(self):
        self.project = deepcopy(self.original)
        self.index = self.original_index
        self.fire = self.project['clips'][self.index]
        self.room = self.linked_room()
        self.refresh()

    def change_mantel(self, item):
        if item:
            choice = self.props[item.data(Qt.UserRole)]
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

    def change_decor(self, row):
        import scenery
        clips = self.project['clips']
        scenery.set_decor(self.room, clips, list(scenery.DECOR)[row])
        self.index = next(i for i,c in enumerate(clips) if c is self.fire)
        self.refresh()

    def load_background(self, parent):
        # Render the clean room once. Comparing fuels then only redraws T1.
        if hasattr(parent, 'monitor') and not parent.monitor.frame.isNull():
            self.viewer.draw(parent.monitor.frame)
        if (hasattr(parent, 'canvas') and self.seconds == parent.seconds and not parent.job
                and not parent.frame_timer.isActive() and not parent.canvas.frame.isNull()):
            self.ready(parent.canvas.frame)
            return
        p = self.project
        base = util.mixed(dict(p, clips=[c for c in p['clips'] if c['track'].startswith('V')]))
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
            self.render()

    def refresh(self):
        self.stop()
        self.sync()
        self.generation += 1
        self.render()

    def render(self):
        if self.closed or self.backdrop.isNull() or self.transport.stream:
            return
        self.status.setText('Updating preview…')
        if self.job:
            return
        layers = [deepcopy(c) for c in self.project['clips'] if c.get('track')=='T1']
        wind = self.project.get('wind')
        self.rendering = self.generation
        self.job = style.Job(lambda _: paint_layers(self.backdrop, layers, self.seconds, wind))
        self.job.start(self.painted, self.failed)

    def painted(self, image):
        self.job = None
        if self.closed or self.transport.stream:
            return
        if self.rendering != self.generation:
            self.render()
            return
        self.viewer.draw(image)
        if current_fuel(self.fire, self.seconds) == 'empty':
            self.status.setText('Unlit · audio stays on its own track')
        else:
            self.status.setText('Still preview')

    def failed(self, message):
        self.job = None
        if not self.closed:
            self.status.setText('Preview unavailable')
            self.status.setToolTip(message)

    def toggle(self):
        if self.transport.stream:
            self.stop()
            self.render()
            return
        view = util.mixed(dict(self.project, clips=[c for c in self.project['clips']
                                                    if not c['track'].startswith('A')]))
        for i,c in enumerate(view['clips']):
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
        self.status.setText('Silent preview')
        self.transport.play(view, self.seconds)

    def stop(self):
        self.transport.stop()
        self.play.setText('Play preview')
        self.play.setIcon(style.icon('play'))

    def accept(self):
        if self.room:
            import scenery
            for clip in scenery.room_layers(self.room, self.project['clips']):
                if clip.get('decoration') and clip['path'] not in self.project['media']:
                    self.project['media'].append(clip['path'])
        super().accept()

    def done(self, result):
        self.closed = True
        self.loader.cancel = True
        if self.background_job:
            self.background_job.cancel = True
        self.stop()
        super().done(result)
