"""A non-destructive, orbitable comparison for the selected room object."""
from functools import partial
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt, QSize, QTimer, Signal, Slot
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QFileDialog, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QSizePolicy, QVBoxLayout)

import room_data as data
import room_curves
import room_life
import room_mantels
import room_rugs
import room_pillows
import room_render
import room_swap as swap
import room_view
from style import Job, box, button, icon, label, line, tool


def _angles(obj):
    kind = obj['kind']
    yaw = room_pillows.frame(obj)['angle'] - 90
    if kind in ('rug', 'rangoli'):
        return yaw, 78
    if kind in (*data.OPENINGS, *data.SHELVES, 'curtains', 'blinds', 'art', 'mirror', 'blackboard'):
        return yaw+8, 10
    if kind in swap.HEARTHS:
        return yaw+14, 15
    return yaw+25, 24


def _thumbnail(obj, job):
    if job.cancel:
        return
    room = data.default_room(False)
    room.update(objects=[obj], ambient=1.9, exposure=.75)
    if obj['kind']=='fireplace':
        room.update(ambient=1.34, exposure=.29)
        view=room_view.Projection(room,'orbit',352,224,*_angles(obj),zoom=1.22,focus=0)
        return room_view.draw(room,view,'orbit',focus=0)[0].scaled(
            176,112,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
    view = room_view.Projection(room, 'orbit', 176, 112, *_angles(obj), zoom=1.12, focus=0)
    return room_view.draw(room, view, 'orbit', focus=0, motion=True)[0]


def _render_glb(obj, view, zoom, job):
    """A compressed model may have no draft mesh. Render it in a temporary studio."""
    studio = data.default_room(False)
    item = dict(obj, x=0., y=0., z=0.)
    item.pop('support', None)
    factor = 1.4/max(item[k] for k in 'wdh')
    for key in 'wdh':
        item[key] *= factor
    room_size = 8
    studio.update(objects=[item], ambient=2., exposure=1.2, height=7., look='Neutral',
                  outline=[[-room_size,-room_size],[room_size,-room_size],
                           [room_size,room_size],[-room_size,room_size]])
    target = (0., 0., item['h']/2)
    distance = min(5.8, max(3., 1.6*view.w/view.h))
    eye = target-view.front*distance
    studio['cameras'][0].update(x=float(eye[0]), y=float(eye[1]), z=float(eye[2]),
                                tx=0., ty=0., tz=target[2], lens=max(10., 32*zoom))
    with TemporaryDirectory() as directory:
        image = QImage(room_render.frame(studio, view.w, view.h, 3, job, directory))
    if image.isNull():
        raise ValueError('Could not read the rendered model.')
    return image, True


def _frame(scene, index, reference, size, angles, zoom, isolated, cache, job, *, hd=False):
    if job.cancel:
        return
    # Use the same scale and centre for both halves of the comparison.
    view = room_view.Projection(reference, 'orbit', *size, *angles, zoom=zoom, focus=index)
    item = scene['objects'][index]
    if (isolated and item['kind']=='glb' and room_view.imported(item) is None
            and room_render.blender() and Path(item['path']).is_file()):
        return _render_glb(item, view, zoom, job)
    mode = 'orbit'
    if not isolated:
        # Move inside the room for close-ups. A distant orthographic camera
        # would put the opposite wall's window frames in front of the model.
        obj = reference['objects'][index]
        if obj['kind']=='fireplace':
            obj = room_mantels.footprint(obj)
            view.scale *= .86
        distance = max(.25, .72*size[0]*zoom/view.scale, .62*math.hypot(*(obj[k] for k in 'wdh')))
        centre = (obj['x'], obj['y'], obj['z'] + obj['h']*.52)
        view.eye = centre - view.front*distance
        view.perspective = True
        view.scale *= distance
        if (0 < view.eye[2] < scene['height'] and data.contains(room_curves.boundary(scene), *view.eye[:2])
                or obj['kind'] in room_life.MODELS and room_life.outside(reference, obj)):
            mode = 'camera'
    image, ids = room_view.draw(scene, view, mode, selected=index, highlight=False,
                               focus=index if isolated else None, cache=cache, high_detail=hd)
    return image, bool((ids == index).any())


class ObjectPreview(QLabel):
    """At most one frame in flight. A late frame must never enable a different swap."""
    ready = Signal(bool, str)

    def __init__(self, index, obj, zoom=1.):
        super().__init__()
        self.index = index
        self.hd = False
        self.start = _angles(obj)
        self.start_zoom = zoom
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 200)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setStyleSheet('background:#1a1d23;border-radius:6px')
        self.setAccessibleName('3D swap preview')
        self.setCursor(Qt.OpenHandCursor)
        self.setWordWrap(True)
        self.scene = self.job = self.drag = None
        self.cache = room_view.ViewCache()
        self.timer = QTimer(self, interval=12, singleShot=True)
        self.timer.timeout.connect(self.render)
        self.reset()

    def reset(self):
        self.yaw, self.pitch = self.start
        self.zoom = self.start_zoom
        self.request()

    def show_scene(self, scene, reference, isolated):
        self.scene, self.reference, self.isolated = scene, reference, isolated
        if not scene or self.pixmap().isNull():
            self.setText('Preparing preview…' if scene else '')
        self.request()

    def request(self):
        if self.job:
            self.job.cancel = True
        self.ready.emit(False, '')
        if self.scene:
            self.timer.start()

    def render(self):
        if not self.scene or self.job:
            return
        scale = (min(max(2.,self.devicePixelRatioF()), 2560/self.width(), 1600/self.height())
                 if self.hd else min(self.devicePixelRatioF(), 1280/self.width(), 900/self.height()))
        size = round(self.width()*scale), round(self.height()*scale)
        work = partial(_frame, self.scene, self.index, self.reference, size,
                       (self.yaw, self.pitch), self.zoom, self.isolated, self.cache, hd=self.hd)
        self.job = Job(work).start(self.arrived, self.failed)

    @Slot(object)
    def arrived(self, result):
        self.finish(result, '')

    @Slot(str)
    def failed(self, message):
        self.finish(None, message)

    def finish(self, result, message):
        job, self.job = self.job, None
        if job.cancel:
            if self.scene:
                self.timer.start()
            return
        if message:
            self.setText(message)
            self.ready.emit(False, 'Preview unavailable')
            return
        image, visible = result
        if self.hd and image.width()>self.width()*self.devicePixelRatioF():
            image = image.scaledToWidth(round(self.width()*self.devicePixelRatioF()), Qt.SmoothTransformation)
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(image.width()/self.width())
        self.setPixmap(pixmap)
        self.ready.emit(visible, '' if visible else 'Object hidden from this angle. Try Object only or rotate the view.')

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.request()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            delta = event.position()-self.drag
            self.drag = event.position()
            self.yaw -= delta.x()*.42
            self.pitch = min(89., max(2., self.pitch+delta.y()*.32))
            self.request()

    def mouseReleaseEvent(self, event):
        self.drag = None
        self.setCursor(Qt.OpenHandCursor)

    def wheelEvent(self, event):
        self.zoom = max(.25, min(5., self.zoom*1.12**(event.angleDelta().y()/120)))
        self.request()


class SwapDialog(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.setWindowTitle('Swap object · Embercut')
        self.resize(950, 608)
        self.setMinimumSize(740, 444)
        self.before, self.index = editor.room, editor.selected
        self.old = self.before['objects'][self.index]
        self.candidate = self.icon_job = None
        self.options = list(swap.choices(self.old))
        self.group = swap.library_group(self.old)
        self.closed = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        head, row = box(True, gap=12)
        row.addWidget(label('Swap object', 'head'))
        current = label(self.old['name'], 'muted')
        current.setTextFormat(Qt.PlainText)
        current.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        current.setToolTip(self.old['name'])
        row.addWidget(current, 1)
        self.compare = button('Show original', None, 'flat', 'eye')
        self.compare.setCheckable(True)
        self.compare.setToolTip('Compare from the same angle without leaving the preview')
        self.compare.toggled.connect(self.show_preview)
        row.addWidget(self.compare)
        layout.addWidget(head)

        body, columns = box(True, gap=12)
        layout.addWidget(body, 1)
        menu, left = box(False, 9, 7, 'panel')
        menu.setFixedWidth(282)
        columns.addWidget(menu)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Find an alternative')
        self.search.setAccessibleName('Filter alternatives')
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon('search'), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self.filter)
        self.count = label('', 'section')
        left.addWidget(self.count)
        left.addWidget(self.search)
        self.list = QListWidget()
        self.list.setAccessibleName('Similar objects and designs')
        self.list.setIconSize(QSize(88, 56))
        self.list.setUniformItemSizes(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.setSpacing(2)
        self.list.setStyleSheet('QListWidget::item {padding:4px;border:1px solid transparent;}'
                                'QListWidget::item:selected {border-color:#ab6c40;background:#402d21;}')
        left.addWidget(self.list, 1)
        if self.group or self.old['kind']=='glb':
            left.addWidget(button('Browse 3D library…', self.library, '', 'search'))
        if self.old["kind"] not in swap.BUILT_IN_ONLY:
            left.addWidget(button('Choose GLB file…', self.from_file, '', 'folder'))
        pane, right = box(False, gap=9)
        columns.addWidget(pane, 1)
        modes, row = box(True, gap=3)
        self.modes = QButtonGroup(self)
        self.room_mode = button('In room', None, 'tab')
        self.isolated = button('Object only', None, 'tab')
        for control in (self.room_mode, self.isolated):
            control.setCheckable(True)
            self.modes.addButton(control)
            row.addWidget(control)
        self.room_mode.setChecked(True)
        self.isolated.toggled.connect(self.show_preview)
        row.addStretch()
        self.keep = QCheckBox('Keep original size')
        self.keep.setToolTip('Use the current width, depth and height where possible')
        self.keep.toggled.connect(self.choose)
        row.addWidget(self.keep)
        self.view = ObjectPreview(self.index, self.old)
        self.view.cache = editor.canvas.cache.fork()
        self.view.ready.connect(self.ready)
        row.addWidget(tool('expand', 'Reset preview angle and zoom', self.view.reset))
        right.addWidget(modes)
        right.addWidget(self.view, 1)
        description, row = box(True)
        self.title = label('', 'title')
        self.title.setTextFormat(Qt.PlainText)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.size_text = label('', 'measure')
        row.addWidget(self.title, 1)
        row.addWidget(self.size_text)
        right.addWidget(description)
        self.hint = label('', 'hint')
        self.hint.setTextFormat(Qt.PlainText)
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(30)
        right.addWidget(self.hint)
        layout.addWidget(line())
        footer, row = box(True, gap=10)
        self.status = label('', 'muted')
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.hd = QCheckBox('HD preview')
        self.hd.setToolTip('Render more surface detail and smooth edges. Large objects take longer to update.')
        self.hd.toggled.connect(self.set_detail)
        row.addWidget(self.hd)
        row.addWidget(self.status, 1)
        row.addWidget(button('Cancel', self.reject, 'flat'))
        self.confirm = button('Confirm swap', self.accept, 'accent', 'loop')
        self.confirm.setEnabled(False)
        row.addWidget(self.confirm)
        layout.addWidget(footer)

        self.icons = QTimer(self, singleShot=True, interval=12)
        self.icons.timeout.connect(self.next_icon)
        self.list.verticalScrollBar().valueChanged.connect(lambda: self.icons.start())
        self.list.currentRowChanged.connect(self.choose)
        for option in self.options:
            self.add_row(option[0])
        self.filter()
        self.list.setFocus()

    def set_detail(self,enabled):
        self.view.hd = enabled
        self.view.request()

    def add_row(self, title):
        row = QListWidgetItem(title, self.list)
        row.setSizeHint(QSize(240, 66))
        row.setToolTip(title)

    def filter(self):
        words = self.search.text().casefold().split()
        matches = []
        for i, (title, kind, _) in enumerate(self.options):
            text = (title+' '+kind+' '+data.MODELS.get(kind, ('',))[0]).casefold()
            match = all(word in text for word in words)
            self.list.item(i).setHidden(not match)
            if match:
                matches.append(i)
        self.count.setText(f'ALTERNATIVES   ·   {len(matches)}')
        self.search.setVisible(len(self.options)>8)
        if self.list.currentRow() not in matches:
            self.list.setCurrentRow(matches[0] if matches else -1)
        if not matches:
            self.choose()
        self.icons.start()

    def next_icon(self):
        if self.closed or self.icon_job:
            return
        # Only prepare visible rows. Scrolling past expensive models is cheap.
        for i, option in enumerate(self.options):
            row = self.list.item(i)
            if (row.isHidden() or not row.icon().isNull() or
                    not self.list.visualItemRect(row).intersects(self.list.viewport().rect())):
                continue
            item = swap.replacement(self.old, option, self.before['height'])
            self.icon_row = row
            self.icon_job = Job(partial(_thumbnail, item)).start(self.got_icon, self.icon_failed)
            break

    @Slot(object)
    def got_icon(self, image):
        if self.closed:
            return
        self.icon_job = None
        if image and not image.isNull():
            pixmap = QPixmap.fromImage(image)
            preview = QIcon(pixmap)
            preview.addPixmap(pixmap, QIcon.Selected)
        else:
            preview = icon('cube')
        self.icon_row.setIcon(preview)
        self.icons.start()

    @Slot(str)
    def icon_failed(self, message):
        self.got_icon(None)

    def choose(self):
        index = self.list.currentRow()
        self.candidate = None
        self.confirm.setEnabled(False)
        self.compare.setEnabled(False)
        self.compare.setChecked(False)
        self.compare.setText('Show original')
        self.keep.setVisible(False)
        self.view.show_scene(None, None, False)
        self.title.clear()
        self.hint.clear()
        self.status.clear()
        self.size_text.clear()
        if index < 0:
            self.view.setText('No matching alternatives. Try a different search.' if self.options else
                              'Choose a GLB file or browse the 3D library to preview a replacement.')
            return
        choice = self.options[index]
        kind = choice[1]
        self.title.setText(choice[0])
        resizable = ((kind != self.old['kind'] or kind=='glb') and kind not in swap.FITTED
                     and kind not in room_life.MODELS and kind not in swap.HEARTHS)
        if kind=='rug' and 'w' in choice[2]:
            resizable = True
        self.keep.setVisible(resizable)
        try:
            self.candidate = swap.preview(self.before, self.index, choice, resizable and self.keep.isChecked())
        except ValueError as error:
            self.view.setText(str(error))
            self.status.setText('Choose another model')
            return
        self.compare.setEnabled(True)
        self.show_preview()

    def show_preview(self):
        if not self.candidate:
            return
        original = self.compare.isChecked()
        scene = self.before if original else self.candidate
        obj = scene['objects'][self.index]
        current = self.candidate['objects'][self.index]
        self.title.setText(self.old['name'] if original else self.options[self.list.currentRow()][0])
        self.title.setToolTip(self.title.text())
        self.compare.setText('Show replacement' if original else 'Show original')
        self.size_text.setText(' × '.join(f'{obj[k]:.3g}' for k in 'wdh')+' m')
        note = 'Drag to rotate   ·   Scroll to zoom'
        if obj['kind']=='glb' and room_view.imported(obj) is None:
            if room_render.blender() and Path(obj['path']).is_file():
                note = ('Cycles renders this model separately. Rotating or zooming starts a new render.'
                        if self.isolated.isChecked() else
                        'Draft shows a box for this model. Choose Object only to render its geometry in Cycles.')
            else:
                note = 'Draft shows the bounding box. This model needs its GLB file and Blender for a full preview.'
        elif len(obj.get('cues', ())) < len(self.old.get('cues', ())):
            note = 'This model cannot perform all the original actions. Unsupported cues will be removed.'
        elif obj['kind']=='rug' and not original and 'w' in self.options[self.list.currentRow()][2]:
            note = ('Using the original size and a new cut. Drag to rotate, scroll to zoom.'
                    if self.keep.isChecked() else
                    'The cut fits the available floor space. Choose Keep original size to stretch it to the old footprint.')
        elif obj['kind']=='fireplace':
            note = room_rugs.hearth_warning(scene,obj) or note
        elif obj['kind'] in data.SHELVES:
            note = 'The frame changes. Your shelves and their contents stay in place.'
        self.note = note
        self.hint.setText(note)
        # Fit the union of the two envelopes, including ceiling-mounted pieces.
        bounds = dict(self.old, **{k:max(self.old[k], current[k]) for k in 'wd'})
        bounds['z'] = min(self.old['z'], current['z'])
        bounds['h'] = max(o['z']+o['h'] for o in (self.old, current))-bounds['z']
        if current['kind']=='fireplace':
            # Include both the side log store and the deeper of the two aprons.
            def apron(item):
                return room_mantels.treatment(item.get('hearth_style'),item.get('hearth_base','As designed'))
            bounds.update(kind='fireplace',hearth_base=max(map(apron,(current,self.old)),
                                                           key=room_mantels.BASES.get))
            if current.get('hearth_style')=='Ranch house':
                bounds['hearth_style']='Ranch house'
        objects = self.before['objects'].copy()
        objects[self.index] = bounds
        self.view.show_scene(scene, dict(self.before, objects=objects), self.isolated.isChecked())

    def ready(self, ready, message):
        original = self.compare.isChecked()
        self.confirm.setEnabled(ready and not original and self.candidate is not None and self.candidate!=self.before)
        if not self.candidate:
            return
        if ready or message:
            self.hint.setText(message or self.note)
        self.status.setText(('Original' if original else 'Preview only') if ready else
                            'Check preview' if message else 'Updating preview…')

    def add_import(self, obj):
        self.options.append((obj['name'], 'glb', obj))
        self.add_row(obj['name'])
        self.search.clear()
        self.filter()
        self.list.setCurrentRow(len(self.options)-1)

    def load(self, *args):
        try:
            self.add_import(swap.imported_model(*args))
        except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
            QMessageBox.warning(self, 'Could not import model', str(error))

    def library(self):
        from room_catalog import RoomCatalog
        dialog = RoomCatalog(self)
        if self.group:
            dialog.group.setCurrentText(self.group)
        if dialog.exec():
            self.load(dialog.path, dialog.title, dialog.credit, dialog.dimensions,
                      dialog.current.kind=='SOFA', dialog.current.kind=='PILLOW')
        dialog.deleteLater()

    def from_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Preview a replacement', '', '3D models (*.glb *.GLB)')
        if path:
            self.load(path, Path(path).stem)

    def accept(self):
        if self.confirm.isEnabled():
            super().accept()

    def done(self, result):
        self.closed = True
        self.icons.stop()
        if self.icon_job:
            self.icon_job.cancel = True
        self.view.show_scene(None, None, False)
        super().done(result)
