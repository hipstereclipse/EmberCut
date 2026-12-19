"""Photographic preset browser and non-destructive clip editor."""
from copy import deepcopy
from pathlib import Path
import random

from PySide6.QtCore import QSize, Qt, QSignalBlocker
from PySide6.QtGui import QIcon, QImage
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QFileDialog, QGridLayout,
                               QListWidget, QListWidgetItem, QSizePolicy, QSlider, QVBoxLayout)

import behavior
import scenery
import style
import window_view
from prop_preview import ClipPreview

WOOD = {k: v for k, v in behavior.WOOD.items() if k != 'default'}
LAYOUTS = {
    'Fire on the left': lambda box: box.centre < 280,
    'Centered fire': lambda box: 280 <= box.centre <= 360,
    'Fire on the right': lambda box: box.centre > 360,
    'Angled fireplaces': lambda box: abs(box.skew) >= .04,
}


def poster(scene):
    path = scenery.ART/'posters'/(scene.key+'.jpg')
    return str(path if path.is_file() else scene.path)


class ScenePreview(ClipPreview):
    """Play the actual layered edit, at a modest preview resolution."""
    def scene(self, base, layers, width=800):
        changed = not self.project or self.project['clips'][0]['scene'] != base['scene']
        length = min(scenery.SECONDS, base['duration'])
        clips = [dict(base, start=0, duration=length)]
        for layer in layers:
            part = deepcopy(layer)
            # Keep the phase of long or split fires at the beginning of the room.
            lead = base['start'] - part['start']
            if lead >= part['duration'] or lead <= -length:
                continue
            part.update(start=max(0, -lead), duration=min(part['duration']-max(0, lead),
                                                        length+min(0, lead)),
                        offset=part.get('offset', 0)+max(0, lead)*part.get('speed', 1))
            clips.append(part)
        self.project = dict(width=width, height=width*9//16, fps=24, clips=clips)
        if changed:
            self.screen.draw(QImage(poster(scenery.spec_for(base))))
        self.restart()


class SceneDialog(QDialog):
    """When editing, only change the selected scene and its own garland."""
    def __init__(self, parent, scene, *, clip=None, layers=(), replace=False):
        super().__init__(parent)
        self.original = clip
        self.related = deepcopy(scenery.room_layers(clip, layers)) if clip else []
        self.was_mirrored = bool(clip and clip.get('mirror'))
        self.split = bool(clip and sum(1 for c in layers if c.get('scene_id') == clip.get('scene_id')
                                       and scenery.spec_for(c)) > 1)
        self.checked_photo = None
        area = self.screen().availableGeometry()
        compact = not clip and area.width()<990
        self.updating = True
        self.setWindowTitle('Embercut  /  Scene studio')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        head, bar = style.box(True, gap=10)
        layout.addWidget(head)
        self.heading = style.label('', 'head')
        bar.addWidget(self.heading)
        self.badge = style.label('', 'badge')
        bar.addWidget(self.badge)
        bar.addStretch()
        self.variation = style.button('New variation', self.shuffle, 'flat', 'spark',
                                      tip='Vary the natural motion, weather and aurora')
        bar.addWidget(self.variation)
        bar.addWidget(style.button('Reset', lambda: self.select(self.spec, reset=True), 'flat', 'undo'))
        body, columns = style.box(True, gap=14)
        layout.addWidget(body, 1)
        if not clip:
            panel, left = style.box(False, 9, 8, 'panel')
            panel.setFixedWidth(242 if compact else 305)
            columns.addWidget(panel)
            groups = list(dict.fromkeys(s.group for s in scenery.SCENES))
            self.group = style.combo(['All scenes', 'All fireplaces', *LAYOUTS, *groups])
            self.group.setAccessibleName('Scene collection')
            left.addWidget(self.group)
            self.listing = QListWidget()
            self.listing.setAccessibleName('Photorealistic scenes')
            self.listing.setIconSize(QSize(74, 42) if compact else QSize(102, 58))
            self.listing.setSpacing(2)
            self.listing.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.listing.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
            self.listing.setUniformItemSizes(True)
            for spec in scenery.SCENES:
                item = QListWidgetItem(QIcon(poster(spec)), spec.name)
                item.setToolTip(spec.name+'  ·  '+spec.group)
                item.setData(Qt.UserRole, spec.key)
                self.listing.addItem(item)
                if spec == scene:
                    self.listing.setCurrentItem(item)
            self.group.currentTextChanged.connect(self.filter)
            self.listing.currentItemChanged.connect(self.choose)
            self.listing.itemDoubleClicked.connect(lambda _: self.accept())
            left.addWidget(self.listing, 1)
        right, stack = style.box(False, gap=9)
        columns.addWidget(right, 1)
        self.preview = ScenePreview()
        self.preview.screen.setMinimumSize(388, 220)
        stack.addWidget(self.preview, 1)
        self.options, pad = style.box(False, 12, 9, 'panel')
        self.options.setStyleSheet('QSlider::sub-page:horizontal:disabled{background:#545965;}'
                                  'QSlider::handle:horizontal:disabled{background:#777f8c;}'
                                  'QLabel:disabled{color:#858b97;}')
        stack.addWidget(self.options)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(0, 6)
        grid.setColumnStretch(1, 5)
        pad.addLayout(grid)
        self.rows = {}

        def field(key, name, widget, y, x):
            panel, line = style.box(True, gap=7)
            caption = style.label(name, 'muted')
            widget.setAccessibleName(name)
            line.addWidget(caption)
            line.addWidget(widget, 1)
            self.rows[key] = panel, caption, line
            grid.addWidget(panel, y, x)
            return widget

        def percent(key, name, y, x):
            slider = field(key, name, QSlider(Qt.Horizontal), y, x)
            slider.setRange(0, 100)
            readout = style.label('')
            readout.setFixedWidth(42)
            readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.rows[key][2].addWidget(readout)
            slider.valueChanged.connect(lambda n: readout.setText(str(n)+'%'))
            slider.valueChanged.connect(self.update_preview)
            slider.setValue(1)
            return slider

        self.wood = field('wood', 'Fire', style.combo(list(WOOD.values())), 0, 0)
        self.decor = field('decor', 'Holiday', style.combo(list(scenery.DECOR.values())), 0, 1)
        self.view = field('view', 'Outside', style.combo([]), 1, 0)
        for k, v in window_view.VIEWS.items():
            self.view.addItem(v, k)
        self.rows['view'][2].addWidget(style.tool('folder', 'Use your own PNG or JPEG', self.custom))
        if compact:
            self.rows['view'][1].setText('View')
        self.mirror = field('mirror', 'Layout', QCheckBox('Mirror room'), 1, 1)
        self.weather = field('weather', 'Weather', style.combo(list(scenery.WEATHER)), 2, 0)
        self.intensity = percent('intensity', 'Intensity', 2, 1)
        self.aurora = field('aurora', 'Aurora', style.combo(list(scenery.AURORAS)), 3, 0)
        self.aurora.setToolTip('Add northern lights to the outside view. Dark skies show them best.')
        self.aurora_strength = percent('aurora_strength', 'Brightness', 3, 1)
        self.aurora_strength.setAccessibleName('Aurora brightness')
        self.primary = percent('primary', 'Motion', 4, 0)
        self.secondary = percent('secondary', 'Atmosphere', 4, 1)
        self.pattern = field('pattern', 'Lights', style.combo(list(scenery.PATTERNS)), 4, 1)
        for field in (self.wood, self.decor, self.view, self.pattern, self.weather, self.aurora):
            field.currentIndexChanged.connect(self.update_preview)
        self.mirror.toggled.connect(self.update_preview)
        foot, bar = style.box(True, gap=10)
        layout.addWidget(foot)
        self.replace = QCheckBox('Replace timeline')
        self.replace.setChecked(replace)
        self.replace.setVisible(not clip)
        bar.addWidget(self.replace)
        self.hint = style.label('', 'hint')
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(35)
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.hint, 1)
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        self.submit = style.button('Apply changes' if clip else 'Add scene', self.accept, 'accent')
        bar.addWidget(self.submit)
        self.resize(min(1180 if not clip else 880, area.width()-20), min(750, area.height()-50))
        self.select(scene)

    def filter(self, group):
        first = None
        layout = LAYOUTS.get(group)
        for i, scene in enumerate(scenery.SCENES):
            show = (group == 'All scenes' or group == scene.group
                    or group == 'All fireplaces' and scene.fireplace
                    or layout is not None and scene.fireplace and layout(scenery.HEARTHS[scene.key]))
            item = self.listing.item(i)
            item.setHidden(not show)
            if show and first is None:
                first = item
        if self.listing.currentItem().isHidden():
            self.listing.setCurrentItem(first)
        self.listing.scrollToItem(self.listing.currentItem())

    def choose(self, item):
        if item:
            self.select(scenery.BY_KEY[item.data(Qt.UserRole)])

    def select(self, scene, reset=False):
        self.updating = True
        self.spec = scene
        self.heading.setText(scene.name)
        self.badge.setText(scene.group)
        self.clip = deepcopy(self.original) if self.original else scene.clip()
        data = scenery.settings(scene.clip() if reset else self.clip)
        self.seed = data['seed']
        self.primary.setValue(round(data['strength']*100))
        self.secondary.setValue(round(data['atmosphere']*100))
        self.intensity.setValue(round(data['intensity']*100))
        self.weather.setCurrentIndex(data['weather'])
        self.aurora.setCurrentIndex(data.get('aurora', 0))
        self.aurora_strength.setValue(round(data.get('aurora_strength', 0)*100))
        self.pattern.setCurrentIndex(data['mode'])
        self.set_view(data['view'])
        self.mirror.setChecked(bool(self.clip.get('mirror')) and (not reset or self.split))
        self.decor.setCurrentIndex(0)
        if scene.fireplace:
            self.wood.setCurrentText(WOOD[scenery.HEARTHS[scene.key].wood])
            if not reset:
                for c in self.related:
                    if c.get('decoration') in scenery.DECOR:
                        self.decor.setCurrentText(scenery.DECOR[c['decoration']])
        for k, title in [('primary', scene.primary), ('secondary', scene.secondary)]:
            self.rows[k][1].setText(title)
            getattr(self, k).setAccessibleName(title)
        for key, visible in dict(wood=scene.fireplace and not self.original,
                                 decor=scene.fireplace and (not self.original or self.clip.get('scene_id')),
                                 mirror=scene.fireplace and not self.split, view=scene.windows,
                                 aurora=scene.windows, aurora_strength=scene.windows,
                                 primary=scene.primary, secondary=scene.secondary, pattern=scene.lights).items():
            self.rows[key][0].setVisible(bool(visible))
        self.updating = False
        self.update_preview()

    def shuffle(self):
        self.seed = (self.seed+random.randint(1, 65534)-1) % 65535 + 1
        self.update_preview()

    def custom(self):
        path = QFileDialog.getOpenFileName(self, 'Choose a window view', '',
                                           'Landscape (*.png *.jpg *.jpeg *.PNG *.JPG *.JPEG)')[0]
        if path:
            self.set_view(path)
            self.update_preview()

    def set_view(self, path):
        with QSignalBlocker(self.view):
            if self.view.count() > len(window_view.VIEWS):
                self.view.removeItem(self.view.count()-1)
            if path not in window_view.VIEWS:
                self.view.addItem(Path(path).name, path)
            self.view.setCurrentIndex(self.view.findData(path))

    def update_preview(self):
        if self.updating:
            return
        self.rows['intensity'][0].setEnabled(bool(self.weather.currentIndex()))
        self.rows['aurora_strength'][0].setEnabled(bool(self.aurora.currentIndex()))
        data = dict(strength=self.primary.value()/100, atmosphere=self.secondary.value()/100,
                    weather=self.weather.currentIndex(), intensity=self.intensity.value()/100,
                    aurora=self.aurora.currentIndex(), aurora_strength=self.aurora_strength.value()/100,
                    mode=self.pattern.currentIndex(), view=self.view.currentData(), seed=self.seed)
        self.clip['animation'] = scenery.settings(dict(self.clip, animation=data))
        self.view.setToolTip(self.view.currentText())
        outside = scenery.BY_KEY.get(data['view'])
        self.variation.setEnabled(bool(data['weather'] and data['intensity'] or
                                       data['aurora'] and data['aurora_strength'] or
                                       self.spec.uses_seed or outside and outside.uses_seed))
        self.decor_key = list(scenery.DECOR)[self.decor.currentIndex()]
        self.room = None
        layers = []
        base = self.clip
        if self.spec.fireplace:
            self.clip['mirror'] = self.mirror.isChecked()
        if self.spec.fireplace and not self.original:
            self.room = scenery.fireplace_project(self.clip, list(WOOD)[self.wood.currentIndex()], self.decor_key)
            base, sound, *layers = self.room['clips']
            audio = 'Fire sound muted on A1' if sound['muted'] else sound['name']
            tip = f"{audio}  ·  {style.stamp(sound['duration'])}  ·  Edit the fire on T1."
        elif self.spec.fireplace:
            layers = deepcopy(self.related)
            self.decorate(base, layers)
            tip = 'Weather stays outside. Edit the fire and holiday layers on T1.'
        else:
            tip = '16 s loop. Change motion and weather later in the Inspector.'
        self.hint.setText(tip)
        self.submit.setEnabled(True)
        path = data['view']
        if not self.spec.path.is_file() or (path not in window_view.VIEWS and not self.valid_photo(path)):
            self.submit.setEnabled(False)
            self.hint.setText('Missing or unreadable artwork. Choose another scene or window view.')
            self.preview.stop()
            return
        self.preview.scene(base, layers)

    def valid_photo(self, path):
        if not window_view.valid(path):
            return False
        try:
            key = (path, Path(path).stat().st_mtime_ns)
            if key != self.checked_photo:
                window_view.exterior(path, 160, 90)
                self.checked_photo = key
            return True
        except (OSError, ValueError):
            return False

    def decorate(self, clip, layers):
        if self.spec.fireplace and clip.get('scene_id'):
            if self.was_mirrored != bool(clip.get('mirror')):
                for item in scenery.room_layers(clip, layers):
                    item.update(x=1-item['x'], rotation=-item.get('rotation', 0),
                                skew=-item.get('skew', 0))
            scenery.set_decor(clip, layers, self.decor_key)

    def accept(self):
        if self.submit.isEnabled():
            super().accept()

    def done(self, result):
        self.preview.stop()
        super().done(result)
