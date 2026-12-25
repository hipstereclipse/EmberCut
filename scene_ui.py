"""Photographic preset browser and non-destructive clip editor."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import random

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QSignalBlocker, Slot
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QImage, QImageReader, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QFileDialog, QGridLayout,
                               QLineEdit, QListWidget, QListWidgetItem, QSizePolicy, QSlider,
                               QStyle, QStyledItemDelegate, QVBoxLayout)

import backgrounds
import behavior
import rug
import scenery
import scenery_native
import style
import window_view
import exterior_views
from prop_preview import ClipPreview
from scene_overlay import paint_layers
from window_framing import Framing

WOOD = {k: v for k, v in behavior.WOOD.items() if k != 'default'}
LAYOUTS = {
    'Fire on the left': lambda box: box.centre < 280,
    'Centered fire': lambda box: 280 <= box.centre <= 360,
    'Fire on the right': lambda box: box.centre > 360,
    'Angled fireplaces': lambda box: bool(box.skew),
}


def poster(scene):
    path = scenery.ART/'posters'/(scene.key+'.jpg')
    return str(path if path.is_file() else scene.path)


def _mirror_keys(clip):
    """Replace changed curves so preview copies never write through to the timeline."""
    keys = clip.get('keyframes', {})
    changes = {}
    for channel in ('x', 'focus_x', 'rotation', 'pan'):
        if channel in keys:
            origin = 1 if channel in ('x', 'focus_x') else 0
            changes[channel] = [dict(point, value=origin-point['value']) for point in keys[channel]]
    if changes:
        clip['keyframes'] = {**keys, **changes}


def _mirror_picture(clip):
    _mirror_keys(clip)
    framing = clip.get('framing')
    if framing and 'angle' in framing:
        clip['framing'] = dict(framing, angle=-framing['angle'])
    # Built-in window mattes already follow the native plate. User-drawn
    # panes and foreground outlines live in the displayed picture instead.
    if panes := clip.get('window_panes'):
        clip['window_panes'] = [[max(0, 1-x-w), y, w, h] for x,y,w,h in panes]
    if masks := clip.get('foreground_masks'):
        clip['foreground_masks'] = [dict(region) for region in masks]
        for mask in clip['foreground_masks']:
            for field in ('polygons', 'holes'):
                if mask.get(field):
                    mask[field] = [[[1-x, y] for x,y in ring] for ring in mask[field]]


def _mirror_layer(item):
    import flight
    import nature
    if 'x' in item:
        item['x'] = 1-item['x']
    for field in ('rotation', 'skew'):
        if field in item:
            item[field] = -item[field]
    _mirror_keys(item)
    if item.get('fire_fit'):
        import fire_fit
        item['fire_fit'] = fire_fit.mirrored(item['fire_fit'])
    if route := item.get('animal_path'):
        # Gait direction is already inferred from the path. Flipping the
        # animal as well would make it walk backwards.
        points = [[1-x, y, size] for x,y,size in route['points']]
        item['animal_path'] = dict(route, points=points)
    elif nature.placeable(item):
        item['flip_subject'] = not item.get('flip_subject')
    if flight.enabled(item):
        direction = flight.settings(item)['direction']
        if direction != 'either':
            settings = item.get('flight')
            item['flight'] = dict(settings if isinstance(settings, dict) else {},
                                  direction='left' if direction=='right' else 'right')


def _plate(path, width):
    stat = Path(path).stat()
    return _decoded_plate(path, width, stat.st_size, stat.st_mtime_ns, stat.st_ino)


@lru_cache(maxsize=8)
def _decoded_plate(path, width, size, mtime, inode):
    """Small clean plates for the bundled artwork, decoded away from Qt's UI thread."""
    reader = QImageReader(str(path))
    reader.setScaledSize(QSize(width, width*9//16))
    return reader.read()


class SceneRow(QStyledItemDelegate):
    """Keep the artwork's actual colours when a scene is selected."""
    def sizeHint(self, option, index):
        return QSize(0, self.parent().iconSize().height() + 16)

    def paint(self, painter, option, index):
        selected = option.state & QStyle.State_Selected
        hovered = option.state & QStyle.State_MouseOver
        focused = option.state & QStyle.State_HasFocus
        rect = option.rect.adjusted(0, 2, -4, -2)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        if selected or hovered or focused:
            painter.setBrush(QColor('#3b3127' if selected else '#22252a'))
            painter.setPen(QColor(style.ACCENT if focused else '#69523a') if selected or focused else Qt.NoPen)
            painter.drawRoundedRect(QRectF(rect).adjusted(.5, .5, -.5, -.5), 7, 7)

        photo = QRect(rect.left() + 6, rect.top() + 6, 0, 0)
        photo.setSize(self.parent().iconSize())
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(photo), 4, 4)
        painter.save()
        painter.setClipPath(clip, Qt.IntersectClip)
        index.data(Qt.DecorationRole).paint(painter, photo)
        painter.restore()

        key = index.data(Qt.UserRole)
        if key in scenery.BY_KEY:
            collection = scenery.BY_KEY[key].group
        elif key == 'original':
            collection = 'Scene default'
        elif key in exterior_views.VIEWS:
            collection = exterior_views.COLLECTION
        else:
            collection = ('Classic views' if key in window_view.VIEWS else
                          backgrounds.GROUP if index.data().startswith('AI · ') else 'Custom photo')
        left = photo.right() + 11
        font = QFont(option.font)
        for text, size, weight, offset, tone in (
            (index.data(), 13, QFont.DemiBold, -19, style.ACCENT if selected else style.INK),
            (collection, 12, QFont.Normal, 1, '#c9b9a6' if selected else style.MUTED),
        ):
            font.setPixelSize(size)
            font.setWeight(weight)
            painter.setFont(font)
            painter.setPen(QColor(tone))
            line = QRect(left, rect.center().y() + offset, rect.right() - left - 5, 19)
            painter.drawText(line, Qt.AlignVCenter | Qt.AlignLeft,
                             QFontMetrics(font).elidedText(text, Qt.ElideRight, line.width()))
        painter.restore()


class SceneBrowser(QListWidget):
    def __init__(self, width, name):
        super().__init__()
        self.setAccessibleName(name)
        self.setIconSize(QSize(width, round(width * 9 / 16)))
        self.setItemDelegate(SceneRow(self))
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setStyleSheet('QListWidget {border:0;background:transparent;}')


class OutsideViews(SceneBrowser):
    """The row order mirrors the Outside combo, including its optional photo."""
    def __init__(self, scene, views):
        super().__init__(80, 'Outside views')
        self.fixed_count = len(views)
        self.pending = {}
        self.loader = None
        for key, name in views.items():
            spec = scene if key == 'original' else scenery.BY_KEY.get(key)
            icon = QIcon(poster(spec)) if spec else style.icon('image')
            if not spec:
                self.pending[self.count()] = window_view.view_path(key)
            self.add_view(name, key, icon)
        self.verticalScrollBar().valueChanged.connect(self.load_visible)

    def showEvent(self, event):
        super().showEvent(event)
        self.load_visible()

    def load_visible(self):
        # The still views and the user's own backgrounds have no small posters.
        if self.loader or not self.isVisible():
            return
        viewport = self.viewport().rect().adjusted(0, -60, 0, 60)
        rows = [i for i in self.pending if self.visualItemRect(self.item(i)).intersects(viewport)]
        if not rows:
            return
        batch = {i: self.pending.pop(i) for i in rows[:8]}
        def read(job):
            images = {}
            for i, path in batch.items():
                if job.cancel:
                    break
                reader = QImageReader(str(backgrounds.window_source(path)))
                reader.setAutoTransform(True)
                reader.setScaledSize(reader.size().scaled(160, 90, Qt.KeepAspectRatio))
                images[i] = reader.read()
            return images
        self.loader = style.Job(read).start(self.finished_batch, lambda _: self.finished_batch({}))

    @Slot(object)
    def finished_batch(self, images):
        self.loader = None
        self.loaded(images)
        self.load_visible()

    def add_view(self, name, key, icon):
        item = QListWidgetItem(icon, name)
        item.setData(Qt.UserRole, key)
        item.setToolTip(name)
        self.addItem(item)

    @Slot(object)
    def loaded(self, thumbnails):
        for row, image in thumbnails.items():
            if not image.isNull():
                self.item(row).setIcon(QIcon(QPixmap.fromImage(image)))

    def sync(self, combo):
        with QSignalBlocker(self):
            i = self.fixed_count
            if self.count() > i and self.item(i).data(Qt.UserRole) != combo.itemData(i):
                self.takeItem(i)
            if self.count() < combo.count():
                self.add_view(combo.itemText(i), combo.itemData(i), style.icon('image'))
            if self.currentRow() != combo.currentIndex():
                self.setCurrentRow(combo.currentIndex())
                self.scrollToItem(self.currentItem())


class ScenePreview(ClipPreview):
    """Play the actual layered edit, at a modest preview resolution."""
    def __init__(self):
        super().__init__()
        self.draft_job = self.draft_request = self.motion = None

    def scene(self, base, layers, width=800, *, dragging=False, draft=False, playhead=0, wind=None):
        changed = not self.project or self.project['clips'][0]['scene'] != base['scene']
        # Start at the clicked frame when editing. Keep the phase of layers
        # crossing the cut, including fades, camera motion and scheduled props.
        begin = base['start']
        end = begin + base['duration']
        if begin <= playhead < end:
            begin = max(begin, min(playhead, end - .5))
        end = min(end, begin + scenery.SECONDS)
        clips = []
        for layer in (base, *layers):
            start = max(begin, layer['start'])
            stop = min(end, layer['start'] + layer['duration'])
            if start >= stop or layer is not base and layer.get('hidden'):
                continue
            part = deepcopy(layer)
            lead = start - part['start']
            phase = part.get('phase', 0)
            part.update(start=start-begin, duration=stop-start,
                        offset=part.get('offset', 0)+lead*part.get('speed', 1),
                        phase=phase+lead, phase_length=max(part.get('phase_length', 0), part['duration']+phase))
            clips.append(part)
        self.project = dict(width=width, height=width*9//16, fps=24, clips=clips, wind=wind)
        if changed:
            self.screen.draw(QImage(poster(scenery.spec_for(base))))
        self.delay.setInterval(270 if draft else 95)
        self.restart()
        self.draft_request = None
        if dragging or draft:
            # Show the window immediately. Let the layered stream take over
            # once the user settles on a view or releases the slider.
            if dragging:
                self.delay.stop()
            self.status.setText('Outside preview' if draft else 'Background preview')
            self.draft_request = clips[0]
            if self.isVisible() and not self.draft_job:
                self.draw_draft()

    def showEvent(self, event):
        super().showEvent(event)
        # On opening an existing edit the catalogue poster may show the
        # original exterior. Replace it while the playback stream starts.
        if self.draft_request and not self.draft_job and not self.cursor:
            self.draw_draft()

    def draw_draft(self):
        base = self.draft_request
        layers = self.project['clips']
        wind = self.project['wind']
        spec = scenery.spec_for(base)
        data = scenery.settings(base)
        key = (spec, data['seed'], data['view'])
        motion = self.motion

        def frame(job):
            if motion and motion[0] == key and data['view'] in window_view.VIEWS:
                renderer = motion[1]
            else:
                # Posters have baked lighting and weather. Downsample the
                # clean source plate before drawing new weather over it.
                renderer = scenery_native.Preview(_plate(spec.path, 576), spec.index, data['seed'], data['view'])
            image = renderer.frame(base.get('offset', 0), data['strength'], data['atmosphere'],
                                   data['mode'], data['weather'], data['intensity'],
                                   data.get('aurora', 0), data.get('aurora_strength', .72), framing=data,
                                   foreground_masks=base.get('foreground_masks'),
                                   mirror=bool(base.get('mirror')))
            if base.get('mirror'):
                image = image.mirrored(True, False)
            return renderer, paint_layers(image, layers, wind=wind, base=base)

        def done(result):
            self.draft_job = None
            latest = self.draft_request
            if not latest or not self.project or self.cursor:
                return
            if result:
                self.motion = (key, result[0])
                if latest is base:
                    self.screen.draw(result[1])
            if latest is not base:
                self.draw_draft()

        self.draft_job = style.Job(frame).start(done, lambda _: done(None))

    def stop(self):
        self.draft_request = self.motion = None
        super().stop()


class SceneDialog(QDialog):
    """When editing, only change the selected scene and its own garland."""
    def __init__(self, parent, scene, *, clip=None, layers=(), replace=False, starter=None):
        super().__init__(parent)
        self.starter = starter
        self.original = clip
        self.related = deepcopy(scenery.room_layers(clip, layers)) if clip else []
        # The Layers editor passes only T1 to decorate(), but its original
        # audio clips are part of the same undoable edit. Keep references
        # to the associated beds for use only when the dialog is accepted.
        tag = clip and clip.get('scene_id')
        fires = {c['fire_id'] for c in self.related if c.get('fire_id')}
        if tag:
            fires.add(tag)
        self.beds = [c for c in layers if c.get('bed') and c['track'].startswith('A') and
                     (c.get('scene_id') == tag if c.get('scene_id') else c.get('fire_id') in fires)]
        self.playhead = 0
        self.wind = None
        self.hide_layers = False
        self.preview_layers = self.related
        if clip:
            project = starter or getattr(parent, 'p', None) or getattr(parent, 'project', None) or {}
            if not starter:
                self.playhead = getattr(parent, 't', getattr(parent, 'seconds', 0))
            self.wind = deepcopy(project.get('wind'))
            self.hide_layers = project.get('mix', {}).get('T1', {}).get('off')
            # Include the user's placed objects, in order. Only the tagged
            # room layers are eligible for changes when the dialog is applied.
            self.preview_layers = [c for c in layers if c.get('track') == 'T1' and c.get('path')
                                   and c['start'] < clip['start'] + clip['duration']
                                   and c['start'] + c['duration'] > clip['start']]
        self.was_mirrored = bool(clip and clip.get('mirror'))
        self.split = bool(tag and sum(1 for c in layers if c.get('scene_id') == tag
                                       and scenery.spec_for(c)) > 1)
        self.checked_photo = None
        self.photo_job = None
        self.has_matches = True
        area = self.screen().availableGeometry()
        compact = area.width() < 990
        short = area.height() < 660
        self.updating = True
        self.setWindowTitle('Embercut  /  Scene studio')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        layout = QVBoxLayout(self)
        margins = (12, 10, 12, 10) if compact or short else (20, 16, 20, 16)
        layout.setContentsMargins(*margins)
        layout.setSpacing(8 if short else 12)
        head, bar = style.box(True, gap=14)
        layout.addWidget(head)
        self.heading = style.label('', 'display')
        self.heading.setWordWrap(True)
        bar.addWidget(self.heading)
        self.badge = style.label('', 'section')
        bar.addWidget(self.badge)
        bar.addStretch()
        self.variation = style.button('New variation', self.shuffle, 'flat', 'spark',
                                      tip='Vary the natural motion, weather and aurora')
        bar.addWidget(self.variation)
        bar.addWidget(style.button('Reset', lambda: self.select(self.spec, reset=not self.starter), 'flat', 'undo'))
        body, columns = style.box(True, gap=14)
        layout.addWidget(body, 1)
        self.outside = None
        self.preview_view = None
        # Keep path keys compatible with imported images in existing projects.
        own = backgrounds.window_images() if not clip or scene.windows else {}
        views = {'original': window_view.VIEWS['original'],
                 **{path: 'AI · '+name for path, name in own.items()}, **window_view.VIEWS}
        self.view_count = len(views)
        if clip and scene.windows:
            panel, left = style.box(False, (10, 13, 10, 10), 10, 'panel')
            panel.setFixedWidth(254 if compact else 280)
            caption = style.label('OUTSIDE VIEW', 'section')
            caption.setMargin(4)
            left.addWidget(caption)
            self.outside = OutsideViews(scene, views)
            left.addWidget(self.outside, 1)
            columns.addWidget(panel)
        if not clip:
            panel, left = style.box(False, 10, 9, 'panel')
            panel.setFixedWidth(254 if compact else 300)
            columns.addWidget(panel)
            groups = list(dict.fromkeys(s.group for s in scenery.SCENES))
            self.search = QLineEdit()
            self.search.addAction(style.icon('search'), QLineEdit.LeadingPosition)
            self.search.setAccessibleName('Search scenes')
            self.search.setPlaceholderText('Search scenes…')
            self.search.setClearButtonEnabled(True)
            left.addWidget(self.search)
            self.group = style.combo(['All scenes', 'All fireplaces', *LAYOUTS, *groups])
            self.group.setAccessibleName('Scene collection')
            left.addWidget(self.group)
            self.listing = SceneBrowser(72 if compact else 96, 'Photorealistic scenes')
            for spec in scenery.SCENES:
                item = QListWidgetItem(QIcon(poster(spec)), spec.name)
                item.setToolTip(spec.name+'  ·  '+spec.group)
                item.setData(Qt.UserRole, spec.key)
                self.listing.addItem(item)
                if spec == scene:
                    self.listing.setCurrentItem(item)
            self.group.currentTextChanged.connect(self.filter)
            self.search.textChanged.connect(lambda: self.filter(self.group.currentText()))
            self.no_matches = style.label('No matches. Try another search or collection.', 'muted')
            self.no_matches.setWordWrap(True)
            self.no_matches.hide()
            left.addWidget(self.no_matches)
            self.listing.currentItemChanged.connect(self.choose)
            self.listing.itemDoubleClicked.connect(lambda _: self.accept())
            left.addWidget(self.listing, 1)
        right, stack = style.box(False, gap=5 if short else 9)
        columns.addWidget(right, 1)
        self.preview = ScenePreview()
        self.preview.screen.setMinimumSize(388, 220)
        self.estate_preview_height = 180 if short else 220
        stack.addWidget(self.preview, 1)
        self.framing = Framing()
        self.framing.attach(self.preview.screen, travel=self.view_travel)
        self.framing.changed.connect(self.update_preview)
        stack.addWidget(self.framing)
        self.options, pad = style.box(False, 10 if compact or short else (16, 12, 16, 12), 9, 'panel')
        stack.addWidget(self.options)
        # Share the space under the preview on short screens.
        self.bath_bar, tabs = style.box(True, gap=5)
        self.tub_tab = style.button('Tub && water', self.show_fields, 'tab')
        self.weather_tab = style.button('View && weather', self.show_fields, 'tab')
        for tab in (self.tub_tab, self.weather_tab):
            tab.setCheckable(True)
            tab.setAutoExclusive(True)
            tabs.addWidget(tab)
        tabs.addStretch()
        self.tub_name = style.label('', 'title')
        tabs.addWidget(self.tub_name)
        pad.addWidget(self.bath_bar)
        self.grid = grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14 if compact else 24)
        grid.setVerticalSpacing(5 if short else 8)
        grid.setColumnStretch(0, 6)
        grid.setColumnStretch(1, 5)
        pad.addLayout(grid)
        self.rows = {}
        self.field_columns = ([], [], [], [])

        def field(key, name, widget, y, x):
            panel, line = style.box(True, gap=7 if compact else 10)
            caption = style.label(name, 'muted')
            widget.setAccessibleName(name)
            line.addWidget(caption)
            line.addWidget(widget, 1)
            self.rows[key] = panel, caption, line
            # Narrow screens need the full combo width even when the slider
            # below it has a long label such as "Christmas lights".
            column = x + 2 if compact and isinstance(widget, QSlider) else x
            self.field_columns[column].append((panel, caption))
            grid.addWidget(panel, y, x)
            return widget

        def percent(key, name, y, x):
            slider = field(key, name, QSlider(Qt.Horizontal), y, x)
            slider.setRange(0, 100)
            readout = style.label('', 'measure')
            readout.setFixedWidth(42)
            readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.rows[key][2].addWidget(readout)
            slider.valueChanged.connect(lambda n: readout.setText(str(n)+'%'))
            slider.valueChanged.connect(self.update_preview)
            slider.sliderReleased.connect(self.update_preview)
            slider.setValue(1)
            return slider

        self.wood = field('wood', 'Fire', style.combo(list(WOOD.values())), 0, 0)
        self.decor = field('decor', 'Holiday', style.combo(list(scenery.DECOR.values())), 0, 1)
        self.view = field('view', 'Outside', style.combo([]), 1, 0)
        for k, v in views.items():
            self.view.addItem(v, k)
        self.rows['view'][2].addWidget(style.tool('folder', 'Use your own PNG or JPEG', self.custom))
        if self.outside is not None:
            self.outside.currentRowChanged.connect(self.view.setCurrentIndex)
        if compact:
            self.rows['view'][1].setText('View')
        self.mirror = field('mirror', 'Layout', QCheckBox('Mirror room'), 1, 1)
        if self.outside is not None and not scene.estate:
            # The fire is already placed. Reclaim its empty control cell
            # for Outside and leave more of the room visible on laptops.
            grid.addWidget(self.rows['view'][0], 0, 0)
            self.rows['mirror'][1].hide()
            self.mirror.setAccessibleName('Mirror room')
            self.rows['mirror'][0].setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
            bar.insertWidget(3, self.rows['mirror'][0])
        from scene_weather_ui import WeatherStack
        self.weather_stack = WeatherStack()
        self.weather, self.intensity = self.weather_stack.weather, self.weather_stack.intensity
        self.weather_stack.changed.connect(self.update_preview)
        holder, line = style.box(True)
        line.addWidget(self.weather_stack)
        self.rows['weather'] = holder, None, line
        grid.addWidget(holder, 2, 0, 1, 2)
        self.aurora = field('aurora', 'Aurora', style.combo(list(scenery.AURORAS)), 3, 0)
        self.aurora.setToolTip('Add northern lights to the outside view. Dark skies show them best.')
        self.aurora_strength = percent('aurora_strength', 'Brightness', 3, 1)
        self.aurora_strength.setAccessibleName('Aurora brightness')
        from aurora_ui import AuroraBuilder
        self.aurora_builder = AuroraBuilder(self.aurora, compact=compact, wide=True)
        self.aurora_builder.changed.connect(self.update_preview)
        holder, line = style.box(True)
        line.addWidget(self.aurora_builder)
        self.rows['aurora_colors'] = holder, None, line
        grid.addWidget(holder, 5, 0, 1, 2)
        self.primary = percent('primary', 'Motion', 4, 0)
        self.secondary = percent('secondary', 'Atmosphere', 4, 1)
        self.steam_seconds = field('steam_seconds', 'Steam duration', style.spin(0, 43200, 0, 1, 2, ' s'), 4, 1)
        self.steam_seconds.setSpecialValueText('Continuous')
        self.steam_seconds.setToolTip('Enter a duration in seconds. Steam fades over the final quarter. '
                                      'Set zero for continuous steam.')
        self.steam_seconds.valueChanged.connect(self.update_preview)
        self.pattern = field('pattern', 'Lights', style.combo(list(scenery.PATTERNS)), 4, 1)
        self.tub_finish = field('tub_finish', 'Tub finish', style.combo(scenery.TUB_FINISHES), 0, 0)
        self.tub_finish.setToolTip('Tint the outside of the tub while keeping its original texture.')
        self.water_tint = field('water_tint', 'Water tint', style.combo(scenery.WATER_TINTS), 0, 1)
        self.reflection = percent('reflection', 'Reflection', 1, 1)
        self.reflection.setToolTip('Adjust how strongly the live window view shimmers on the water.')
        self.bubble_style = field('bubble_style', 'Bubble style', style.combo(scenery.BUBBLE_STYLES), 2, 0)
        self.bubble_style.setToolTip('Choose a pattern, then set its amount with Bubbles.')
        self.steam = percent('steam', 'Steam', 4, 0)
        self.steam.setMaximum(150)
        self.steam.setToolTip('Steam rises from this tub’s waterline. Use up to 150% for a denser mist.')
        for field in (self.wood, self.decor, self.view, self.pattern, self.aurora,
                      self.tub_finish, self.water_tint, self.bubble_style):
            field.currentIndexChanged.connect(self.update_preview)
        self.mirror.toggled.connect(self.update_preview)
        foot, bar = style.box(True, gap=16)
        layout.addWidget(foot)
        self.replace = QCheckBox('Replace timeline')
        self.replace.setToolTip('Remove existing clips and add this scene. Undo restores the previous timeline.')
        self.replace.setChecked(replace)
        self.replace.setVisible(not clip)
        bar.addWidget(self.replace)
        self.hint = style.label('', 'hint')
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(35)
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.hint, 1)
        self.rug_button = style.button('Rugs && carpets…', self.edit_rug, 'ai', 'rug',
                                       tip='Change the rug design, size and placement')
        bar.addWidget(self.rug_button)
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        editing = clip and not starter
        self.submit = style.button('Apply changes' if editing else 'Add scene', self.accept, 'accent',
                                   symbol=None if editing else 'plus')
        self.add_icon = self.submit.icon()
        if not clip:
            self.replace.toggled.connect(self.placement)
            self.placement(replace)
        bar.addWidget(self.submit)
        wide = not clip or self.outside is not None
        self.resize(min(1180 if wide else 880, area.width()-20), min(800, area.height()-50))
        self.select(scene)
        if not clip:
            self.search.setFocus()
        elif self.outside is not None:
            self.outside.setFocus()

    def placement(self, replace):
        self.submit.setText('Replace timeline' if replace else 'Add scene')
        self.submit.setIcon(QIcon() if replace else self.add_icon)

    def filter(self, group):
        first = None
        layout = LAYOUTS.get(group)
        words = self.search.text().casefold().split()
        for i, scene in enumerate(scenery.SCENES):
            show = (group == 'All scenes' or group == scene.group
                    or group == 'All fireplaces' and scene.fireplace
                    or layout is not None and scene.fireplace and layout(scenery.HEARTHS[scene.key]))
            title = ' '.join((scene.name, scene.group, scene.keywords, scene.tub,
                              'fireplace' if scene.fireplace else '')).casefold()
            show = show and all(word in title for word in words)
            item = self.listing.item(i)
            item.setHidden(not show)
            if show and first is None:
                first = item
        had_matches = self.has_matches
        self.has_matches = first is not None
        self.no_matches.setVisible(not self.has_matches)
        if first is None:
            self.submit.setEnabled(False)
            return
        if self.listing.currentItem() is None or self.listing.currentItem().isHidden():
            self.listing.setCurrentItem(first)
        elif not had_matches:
            self.update_preview()
        self.listing.scrollToItem(self.listing.currentItem())

    def choose(self, item):
        if item:
            self.select(scenery.BY_KEY[item.data(Qt.UserRole)])

    def select(self, scene, reset=False):
        self.updating = True
        self.spec = scene
        self.heading.setText(self.starter['title'] if self.starter else scene.name)
        self.badge.setText('LAYERED' if self.starter else scene.group.upper())
        self.clip = deepcopy(self.original) if self.original else scene.clip()
        self.rug_button.setVisible(rug.available(self.clip))
        data = scenery.settings(scene.clip() if reset else self.clip)
        self.seed = data['seed']
        self.primary.setMaximum(150 if scene.kitchen else 100)
        self.primary.setValue(round(data['strength']*100))
        self.secondary.setValue(round(data['atmosphere']*100))
        self.steam_seconds.setValue(data.get('steam_seconds', 0))
        self.bath_bar.setVisible(bool(scene.tub))
        # Pair ripples with reflection and bubble style with amount. The
        # last row holds steam strength and duration in both types of room.
        self.grid.addWidget(self.rows['primary'][0], 1 if scene.tub else 4, 0)
        self.grid.addWidget(self.rows['secondary'][0], 2 if scene.tub else 4, 1)
        self.preview.screen.setMinimumHeight(self.estate_preview_height if scene.estate else 220)
        if scene.tub:
            self.tub_name.setText(scene.tub)
            self.tub_tab.setChecked(True)
            self.tub_finish.setCurrentIndex(data['tub_finish'])
            self.water_tint.setCurrentIndex(data['water_tint'])
            self.bubble_style.setCurrentIndex(data['bubble_style'])
            self.steam.setValue(round(data['steam']*100))
            self.reflection.setValue(round(data['reflection']*100))
        self.weather_stack.load(data, scene.windows, len(self.clip.get('foreground_masks') or ()))
        self.aurora.setCurrentIndex(data.get('aurora', 0))
        self.aurora_builder.load(data.get('aurora', 0), data.get('aurora_colors'))
        self.aurora_strength.setValue(round(data.get('aurora_strength', 0)*100))
        self.pattern.setCurrentIndex(data['mode'])
        self.set_view(data['view'])
        self.mirror.setChecked(bool(self.clip.get('mirror')) and (not reset or self.split))
        self.framing.load(data)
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
        self.show_fields()
        self.updating = False
        self.update_preview()

    def show_fields(self):
        scene = self.spec
        bath = bool(scene.tub and self.tub_tab.isChecked())
        if bath:
            visible = {'tub_finish', 'water_tint', 'primary', 'reflection',
                       'bubble_style', 'secondary', 'steam', 'steam_seconds'}
        else:
            visible = {'weather'}
            if scene.windows:
                visible.update(('view', 'aurora', 'aurora_strength', 'aurora_colors'))
            if scene.fireplace:
                if not self.original:
                    visible.add('wood')
                if not self.original or self.clip.get('scene_id'):
                    visible.add('decor')
            if not scene.tub:
                if scene.primary:
                    visible.add('primary')
                if scene.secondary:
                    visible.add('secondary')
            if scene.lights:
                visible.add('pattern')
            if scene.kitchen:
                visible.add('steam_seconds')
            if (scene.estate or scene.fireplace) and not self.split:
                visible.add('mirror')
        # Hide outgoing rows first so the window never grows to fit both tabs.
        for key in self.rows.keys() - visible:
            self.rows[key][0].hide()
        for key in visible:
            self.rows[key][0].show()
        # Align controls within each column, including changing motion names.
        for column in self.field_columns:
            captions = [label for panel, label in column if not panel.isHidden() and not label.isHidden()]
            width = max((c.sizeHint().width() for c in captions), default=0)
            for caption in captions:
                caption.setFixedWidth(width)

    def shuffle(self):
        self.seed = (self.seed+random.randint(1, 65534)-1) % 65535 + 1
        self.update_preview()

    def edit_rug(self):
        from rug_ui import edit_rug
        if self.preview.project:
            self.preview._release()
            value = edit_rug(self, self.preview.project, 0, 0)
            if value is not None:
                self.clip['rug'] = value
            self.update_preview()

    def custom(self):
        path = QFileDialog.getOpenFileName(self, 'Choose a window view', '',
                                           'Landscape (*.png *.jpg *.jpeg *.PNG *.JPG *.JPEG)')[0]
        if path:
            self.set_view(path)
            self.update_preview()

    def set_view(self, path):
        with QSignalBlocker(self.view):
            if self.view.count() > self.view_count:
                self.view.removeItem(self.view.count()-1)
            if self.view.findData(path) < 0:
                self.view.addItem(Path(path).name, path)
            self.view.setCurrentIndex(self.view.findData(path))

    def view_travel(self, zoom):
        # Drafts share a 576 × 324 raster. Convert displacement back to the
        # displayed size, including a possible mirror of the entire room.
        rect = self.preview.screen.picture_rect()
        x, y = scenery_native.view_travel(self.spec.index, self.view.currentData(), 576, 324, zoom)
        if self.mirror.isChecked():
            x = -x
        return x * rect.width()/576, y * rect.height()/324

    def update_preview(self):
        if self.updating:
            return
        self.rows['aurora_strength'][0].setEnabled(bool(self.aurora.currentIndex()))
        data = dict(strength=self.primary.value()/100, atmosphere=self.secondary.value()/100,
                    **self.weather_stack.settings(),
                    aurora=self.aurora.currentIndex(), aurora_strength=self.aurora_strength.value()/100,
                    mode=self.pattern.currentIndex(), view=self.view.currentData(), seed=self.seed)
        if self.aurora_builder.colors():
            data['aurora_colors'] = self.aurora_builder.colors()
        if self.spec.tub:
            data.update(tub_finish=self.tub_finish.currentIndex(), water_tint=self.water_tint.currentIndex(),
                        bubble_style=self.bubble_style.currentIndex(), steam=self.steam.value()/100,
                        reflection=self.reflection.value()/100)
        if self.spec.estate:
            data['steam_seconds'] = self.steam_seconds.value()
        replacement = self.spec.windows and data['view'] != 'original'
        self.framing.setVisible(replacement)
        self.framing.setEnabled(replacement)
        self.framing.x.setToolTip('Positive values move the view left in a mirrored room.'
                                  if self.mirror.isChecked()
                                  else 'Positive values move the view right.')
        self.preview.screen.setToolTip('Drag the view to reposition it. Scroll to zoom.' if replacement else
                                       'Choose an outside view to move or resize it.' if self.spec.windows else '')
        if replacement:
            data.update(self.framing.settings())
        self.clip['animation'] = scenery.settings(dict(self.clip, animation=data))
        self.view.setToolTip(self.view.currentText())
        outside = scenery.BY_KEY.get(data['view'])
        self.variation.setEnabled(bool(scenery.weather_active(data) or
                                       data['aurora'] and data['aurora_strength'] or
                                       self.spec.uses_seed or outside and outside.uses_seed))
        self.decor_key = list(scenery.DECOR)[self.decor.currentIndex()]
        self.room = None
        layers = [dict(c) for c in self.preview_layers]
        base = self.clip
        if self.spec.fireplace or self.spec.estate and (self.mirror.isChecked() or 'mirror' in self.clip):
            self.clip['mirror'] = self.mirror.isChecked()
        if self.spec.fireplace and not self.original:
            self.room = scenery.fireplace_project(self.clip, list(WOOD)[self.wood.currentIndex()], self.decor_key)
            base, sound, *layers = self.room['clips']
            audio = 'Fire sound muted on A1' if sound['muted'] else sound['name']
            tip = f"{audio}  ·  {style.stamp(sound['duration'])}  ·  Edit the fire on T1."
        elif self.original and (self.spec.fireplace or self.spec.estate):
            base = dict(base)
            self.decorate(base, layers, preview=True)
            tip = ('Weather stays outside. Edit the fire and holiday layers on T1.' if self.spec.fireplace
                   else 'Edit the water, steam or weather, then apply your changes.')
        else:
            tip = '16 s loop. Change motion and weather later in the Inspector.'
        if self.outside is not None:
            self.outside.sync(self.view)
            tip = ('Drag the preview to move the view. Scroll to zoom. Outside weather and aurora stay behind the glass.'
                   if replacement else 'Choose a different outside view to move and resize it behind the glass.')
        if self.starter:
            tip = 'Silent preview. Add this scene to edit its layers, mix the ambience and choose a score.'
        elif self.spec.estate and data['steam_seconds']:
            tip = 'Steam fades over the last quarter of its duration.'
        elif self.spec.tub:
            tip = 'Set ripples, bubbles and steam to zero for a still bath.'
        elif self.spec.kitchen:
            tip = 'Set a duration in seconds to let the drink cool.'
        self.hint.setText(tip)
        self.submit.setEnabled(self.has_matches)
        self.rug_button.setEnabled(self.has_matches)
        path = data['view']
        if self.photo_job and self.photo_job.path != path:
            self.photo_job.cancel = True
            self.photo_job = None
        if not self.spec.path.is_file() or not window_view.valid(path):
            self.submit.setEnabled(False)
            self.rug_button.setEnabled(False)
            self.hint.setText('Missing or unreadable artwork. Choose another scene or window view.')
            self.preview.stop()
            return
        if path not in window_view.VIEWS and not self.valid_photo(path):
            self.rug_button.setEnabled(False)
            return
        dragging = self.framing.dragging or any(s.isSliderDown() for s in (
            self.primary, self.secondary, self.steam, self.reflection, *self.weather_stack.sliders(),
            self.aurora_strength, self.framing.slider))
        framing = (path, self.framing.settings())
        draft = (self.outside is not None or replacement) and framing != self.preview_view
        self.preview_view = framing
        self.preview.scene(base, [] if self.hide_layers else layers, dragging=dragging,
                           draft=draft, playhead=self.playhead, wind=self.wind)

    def valid_photo(self, path):
        try:
            key = (path, backgrounds.window_source(path).stat().st_mtime_ns)
        except OSError:
            key = None
        if key and key == self.checked_photo:
            return True
        self.submit.setEnabled(False)
        self.preview.stop()
        self.hint.setText('Checking window image…')
        if not self.photo_job:
            def checked(success):
                if self.photo_job is not job:
                    return
                self.photo_job = None
                if success and key:
                    self.checked_photo = key
                    if self.outside is not None:
                        self.outside.loaded({self.view.currentIndex(): success[0]})
                    self.update_preview()
                else:
                    self.hint.setText('Could not read that image. Choose another window view.')

            job = self.photo_job = style.Job(lambda _: window_view.exterior(
                backgrounds.prepare_window(path), 160, 90))
            job.path = path
            job.start(checked, lambda _: checked(None))
        return False

    def decorate(self, clip, layers, *, preview=False):
        if not (self.spec.fireplace or self.spec.estate):
            return
        tag = clip.get('scene_id')
        if self.was_mirrored != bool(clip.get('mirror')):
            _mirror_picture(clip)
            for item in layers:
                if tag and item['track']=='T1' and (item.get('outside_scene') or item.get('scene_id')) == tag:
                    _mirror_layer(item)
            if not preview:
                self.was_mirrored = bool(clip.get('mirror'))
                for bed in self.beds:
                    _mirror_keys(bed)
                    space = bed.get('spatial', {})
                    if 'pan' in space:
                        bed['spatial'] = dict(space, pan=-space['pan'])
        if self.spec.fireplace and tag:
            scenery.set_decor(clip, layers, self.decor_key)

    def accept(self):
        if self.submit.isEnabled():
            super().accept()

    def done(self, result):
        if self.outside is not None and self.outside.loader:
            self.outside.loader.cancel = True
        self.photo_job = None
        self.preview.stop()
        super().done(result)
