"""Color studio. Interactive proofs use the ungraded frame at the selected time."""
from __future__ import annotations

from pathlib import Path
import json
import math
import numpy as np
from PySide6.QtCore import QSaveFile, QIODevice, QSettings, Qt, QTimer, QRect, QRectF, QSignalBlocker
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen, QColor, QShortcut, QKeySequence
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QMenu, QInputDialog,
    QButtonGroup, QMessageBox, QFileDialog, QDoubleSpinBox, QSlider, QPushButton,
    QSizePolicy, QWidget)

import color_grade as grade
import engine
from player import Monitor, Transport
from style import ACCENT, box, label, button, tool, line, stamp


def scope_image(image, parade):
    """Density by horizontal position and code value, independent of frame size."""
    size = 128 if parade else 384
    sample = image.scaled(size*2, 216, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    sample = sample.convertToFormat(QImage.Format_RGBA8888)
    rgb = np.frombuffer(sample.constBits(), np.uint8).reshape(216, -1, 4)[:, :, :3]
    if parade:
        planes = zip(rgb.transpose(2, 0, 1), ((246, 102, 86), (99, 216, 154), (109, 164, 255)))
    else:
        y = np.rint(rgb @ np.array(grade.LUMA, np.float32)).astype(np.uint8)
        planes = [(y, (208, 227, 226))]
    result = QImage(384, 256, QImage.Format_RGBA8888)
    pixels = np.frombuffer(result.bits(), np.uint8).reshape(256, 384, 4)
    x = np.arange(size*2, dtype=np.int32) // 2
    for i, (values, color) in enumerate(planes):
        bins = (255 - values).astype(np.int32)*size + x
        density = np.bincount(bins.ravel(), minlength=256*size).reshape(256, size)
        strip = pixels[:, i*size:(i+1)*size]
        strip[:, :, :3] = color
        strip[:, :, 3] = np.minimum(255, np.log1p(density)*89)
    return result


class Scope(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(80)
        self.setMaximumHeight(200)
        self.trace = QImage()
        self.parade = False
        self.setToolTip('Graded preview, left to right. Height shows the 8-bit level. Brighter traces mean more pixels.')

    def paintEvent(self, event):
        with QPainter(self) as p:
            plot = self.rect().adjusted(0, 7, -27, -7)
            p.fillRect(plot, '#0c0e11')
            if not self.trace.isNull():
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.drawImage(plot, self.trace)
            font = p.font()
            font.setPixelSize(10)
            p.setFont(font)
            for i, code in enumerate((255, 192, 128, 64, 0)):
                y = plot.top() + round(i * (plot.height()-1)/4)
                p.setPen(QColor(207, 220, 236, 45))
                p.drawLine(plot.left(), y, plot.right(), y)
                p.setPen(QColor('#a2a5ab'))
                p.drawText(plot.right()+6, y+4, str(code))
            if self.parade:
                for i in (1, 2):
                    x = plot.width()*i//3
                    p.setPen(QColor(207, 220, 236, 50))
                    p.drawLine(x, plot.top(), x, plot.bottom())


class Proof(Monitor):
    def __init__(self):
        super().__init__()
        self.after = QImage()
        self.cut = .50
        self.message = ''
        self.set_mode('Graded')
        self.setAccessibleName('Color preview')

    def set_mode(self, mode):
        self.mode = mode
        self.setCursor(Qt.SplitHCursor if mode == 'Compare' else Qt.ArrowCursor)
        self.setToolTip('Drag across the picture to compare the original and graded frames.' if mode == 'Compare' else '')
        self.update()

    def mousePressEvent(self, event):
        if self.mode == 'Compare' and event.button() == Qt.LeftButton:
            self.drag(event.position().x())

    def mouseMoveEvent(self, event):
        if self.mode == 'Compare' and event.buttons() & Qt.LeftButton:
            self.drag(event.position().x())

    def drag(self, x):
        r = self.picture_rect()
        if r.width() > 0:
            self.cut = min(.97, max(.03, (x-r.x())/r.width()))
            self.update()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), '#090a0c')
            if not self.frame.isNull():
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                rect = self.picture_rect()
                p.drawImage(rect, self.frame if self.mode == 'Original' else self.after)
                if self.mode == 'Compare':
                    x = rect.x()+round(rect.width()*self.cut)
                    p.save()
                    p.setClipRect(QRect(rect.x(), rect.y(), x-rect.x(), rect.height()))
                    p.drawImage(rect, self.frame)
                    p.restore()
                    p.setRenderHint(QPainter.Antialiasing)
                    p.setPen(QPen(QColor(0, 0, 0, 135), 3))
                    p.drawLine(x, rect.top(), x, rect.bottom())
                    p.setPen(QPen(QColor('#ffead0'), 1))
                    p.drawLine(x, rect.top(), x, rect.bottom())
                    y = rect.center().y()
                    p.setBrush(QColor('#221e19'))
                    p.drawEllipse(x-13, y-13, 26, 26)
                    for sign in (-1, 1):
                        for dy in (-3, 3):
                            p.drawLine(x+sign*7, y, x+sign*4, y+dy)
                    for name, left in [('Original', rect.left()+10), ('Graded', rect.right()-78)]:
                        if (name == 'Original' and left+70 > x) or (name == 'Graded' and left < x):
                            continue
                        badge(p, name, QRect(left, rect.top()+10, 68, 25))
            if self.message:
                area = self.rect().adjusted(14, 0, -14, -12)
                area.setTop(area.bottom()-29)
                text = p.fontMetrics().elidedText(self.message, Qt.ElideRight, max(1, area.width()-20))
                area.setWidth(min(area.width(), p.fontMetrics().horizontalAdvance(text)+20))
                badge(p, text, area)


def badge(p, text, rect):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(11, 12, 15, 208))
    p.drawRoundedRect(rect, 5, 5)
    p.setPen(QColor('#fff4e5'))
    p.drawText(rect, Qt.AlignCenter, text)


class Look(QPushButton):
    def __init__(self, name):
        super().__init__(name)
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(60, 66)
        self.setMaximumHeight(108)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.frame = QImage()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            bounds = QRectF(self.rect().adjusted(1, 1, -1, -25))
            path = QPainterPath()
            path.addRoundedRect(bounds, 5, 5)
            p.fillPath(path, QColor('#1c1f24'))
            if not self.frame.isNull():
                p.save()
                p.setClipPath(path)
                size = self.frame.size().scaled(bounds.size().toSize(), Qt.KeepAspectRatioByExpanding)
                target = QRect(self.rect().topLeft(), size)
                target.moveCenter(bounds.center().toPoint())
                p.drawImage(target, self.frame)
                p.restore()
            accent = self.isChecked()
            if accent or self.underMouse() or self.hasFocus():
                p.setPen(QPen(QColor(ACCENT if accent else '#f7f6f0'), 2 if accent else 1))
                p.drawPath(path)
            p.setPen(QColor(ACCENT if accent else '#cecdd1'))
            p.drawText(0, self.height()-21, self.width(), 21, Qt.AlignCenter, self.text())


class Scrubber(QSlider):
    """A click can traverse the whole timeline. Arrow keys still step a frame."""
    def update_from(self, event):
        ratio = (event.position().x() - 5) / max(1, self.width() - 10)
        self.setSliderPosition(round(self.minimum() + ratio * (self.maximum() - self.minimum())))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setSliderDown(True)
            self.update_from(event)
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self.update_from(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setSliderDown(False)


class Adjustment(Scrubber):
    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setSliderDown(False)
            self.setValue(self.default)
        else:
            super().mouseDoubleClickEvent(event)


def tabs(parent, layout, choices, callback):
    group = QButtonGroup(parent)
    group.setExclusive(True)
    for i, name in enumerate(choices):
        tab = button(name, lambda text=name: callback(text), 'tab')
        tab.setCheckable(True)
        group.addButton(tab, i)
        tab.setChecked(i == 0)
        layout.addWidget(tab)
    return group


class ColorStudio(QDialog):
    def __init__(self, parent, project, seconds):
        super().__init__(parent)
        self.setWindowTitle('Color studio')
        self.setMinimumSize(900, 620)
        self.resize(1270, 800)
        self.setStyleSheet('''
            QDoubleSpinBox {font-family:"Adwaita Mono","Consolas","DejaVu Sans Mono";
                font-size:12px; padding:4px; border-radius:4px; color:#eddbc3;}
            QPushButton#tab {font-size:12px; padding:5px 8px;}
            QLabel#section {letter-spacing:1.4px;}
        ''')
        self.project = project.copy()
        self.values = grade.settings(self.project.pop('color_grade', None))
        self.initial = self.values.copy()
        self.fps = project['fps']
        self.last_frame = max(0, math.ceil(engine.length(project)*self.fps - 1e-7)-1)
        self.sliders, self.fields, self.looks = {}, {}, {}
        self.screen_view = Proof()
        self.transport = Transport(self.screen_view, silent=True)
        self.transport.busyChanged.connect(self.busy)
        self.transport.error.connect(self.failed)
        self.screen_view.frameChanged.connect(self.loaded)
        self.quick = QImage()
        self.next_draw = QTimer(self, interval=16, singleShot=True)
        self.next_draw.timeout.connect(self.proof)
        self.refine = QTimer(self, interval=130, singleShot=True)
        self.refine.timeout.connect(lambda:self.proof(full=True))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 10, 18, 14)
        outer.setSpacing(10)
        header, h = box(True, gap=12)
        h.addWidget(label('Color studio', 'head'))
        h.addWidget(label('Entire timeline', 'badge'))
        h.addStretch()
        self.my_button = button('My looks', self.my_looks, 'flat', 'star')
        h.addWidget(self.my_button)
        h.addWidget(button('Export LUT', self.export_lut, 'flat', 'export', tip='Save this grade as a 33-point RGB .cube'))
        self.my_button.setAccessibleName('Manage saved color looks')
        outer.addWidget(header)
        workspace = QHBoxLayout()
        workspace.setSpacing(12)
        outer.addLayout(workspace, 1)
        left, col = box(False, gap=7)
        workspace.addWidget(left, 1)
        viewer, stack = box(False, margin=8, gap=7, style='panel')
        col.addWidget(viewer, 6)
        top, row = box(True, gap=3)
        row.addWidget(label('  PREVIEW', 'section'))
        row.addStretch()
        self.modes = tabs(self, row, ('Graded', 'Compare', 'Original'), self.screen_view.set_mode)
        self.modes.button(1).setToolTip('Drag the divider to compare both versions   C')
        QShortcut(QKeySequence('C'), self, activated=lambda: self.modes.button(
            0 if self.screen_view.mode == 'Compare' else 1).click())
        stack.addWidget(top)
        stack.addWidget(self.screen_view, 1)
        transport, t = box(True, margin=(4,0,4,0), gap=8)
        self.time = label('', 'time')
        t.addWidget(self.time)
        self.cursor = Scrubber(Qt.Horizontal)
        self.cursor.setRange(0, self.last_frame)
        self.cursor.setAccessibleName('Preview frame')
        self.cursor.setValue(round(seconds*self.fps))
        self.cursor.valueChanged.connect(self.seek)
        t.addWidget(self.cursor, 1)
        for step, glyph, caption in ((-1,'prev','Previous frame'), (1,'next','Next frame')):
            t.addWidget(tool(glyph, caption, lambda delta=step: self.cursor.setValue(self.cursor.value()+delta)))
        stack.addWidget(transport)
        presets, strip = box(False, margin=(12,8,12,9), gap=7, style='panel')
        col.addWidget(presets, 1)
        strip.addWidget(label('LOOKS', 'section'))
        reel = QHBoxLayout()
        reel.setSpacing(9)
        strip.addLayout(reel, 1)
        for name, look in grade.LOOKS.items():
            item = Look(name)
            self.looks[name] = item
            item.clicked.connect(lambda checked=False, data=look: self.load(data))
            reel.addWidget(item, 1)

        panel, right = box(False, margin=14, gap=5, style='panel')
        workspace.addWidget(panel, 0)
        panel.setFixedWidth(342)
        scopes, row = box(True, gap=2)
        row.addWidget(label('SCOPE', 'section'))
        row.addStretch()
        self.scope = Scope()
        self.scopes = tabs(self, row, ('Waveform', 'RGB parade'), self.set_scope)
        right.addWidget(scopes)
        right.addWidget(self.scope, 3)
        right.addWidget(line())
        self.control(right, 'strength', 'Amount')
        for title, keys in (('LIGHT', ('exposure','contrast','shadows','highlights','fade')),
                            ('COLOR', ('warmth','tint','saturation'))):
            right.addSpacing(3)
            right.addWidget(label(title, 'section'))
            for key in keys:
                self.control(right, key, key.capitalize())
        right.addStretch(1)
        footer, h = box(True, gap=8)
        self.reset = button('Revert changes', lambda:self.load(self.initial), 'flat', 'undo')
        h.addWidget(self.reset)
        h.addWidget(label('Double-click a slider to reset it.', 'hint'))
        h.addStretch()
        h.addWidget(button('Cancel', self.reject))
        h.addWidget(button('Apply grade', self.accept, 'accent'))
        outer.addWidget(footer)
        self.load(self.values)
        self.seek()
        self.cursor.setFocus()
        screen = self.screen().availableGeometry()
        self.resize(min(1270, max(900,screen.width()-64)), min(800, max(620,screen.height()-88)))

    def control(self, layout, key, name):
        w, h = box(True, gap=9)
        title = label(name, 'muted')
        title.setFixedWidth(78)
        h.addWidget(title)
        slider = self.sliders[key] = Adjustment(Qt.Horizontal)
        slider.setAccessibleName(name)
        slider.setRange(*grade.limits(key))
        slider.default = grade.DEFAULT[key]
        slider.setToolTip('Double-click to reset ' + name.lower())
        if key in ('warmth', 'tint', 'saturation'):
            a, b = {'warmth':('#659be2','#efb26e'), 'tint':('#6aaf8a','#d789bb'),
                    'saturation':('#999b9f','#fa8861')}[key]
            slider.setStyleSheet('QSlider::groove:horizontal {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,'
                'stop:0 '+a+',stop:0.5 #676b70,stop:1 '+b+');} QSlider::sub-page:horizontal {background:transparent;}')
        h.addWidget(slider, 1)
        field = self.fields[key] = QDoubleSpinBox()
        field.setAccessibleName(name+' value')
        field.setButtonSymbols(QDoubleSpinBox.NoButtons)
        field.setAlignment(Qt.AlignCenter)
        field.setKeyboardTracking(False)
        scale = 100 if key == 'exposure' else 1
        field.setDecimals(2 if scale == 100 else 0)
        field.setRange(slider.minimum()/scale, slider.maximum()/scale)
        field.setSingleStep(1/scale)
        field.setSuffix('%' if key == 'strength' else '')
        field.setFixedWidth(57)
        h.addWidget(field)
        layout.addWidget(w)
        field.valueChanged.connect(lambda value:slider.setValue(round(value*scale)))
        slider.valueChanged.connect(lambda value:field.setValue(value/scale))
        slider.valueChanged.connect(lambda value:self.adjust(key, value))

    def load(self, data):
        self.values = grade.settings(data)
        for key, value in self.values.items():
            with QSignalBlocker(self.sliders[key]):
                self.sliders[key].setValue(value)
            self.fields[key].setValue(value/100 if key == 'exposure' else value)
        self.changed()

    def adjust(self, key, value):
        self.values[key] = value
        self.changed()

    def changed(self):
        self.reset.setEnabled(self.values != self.initial)
        for name, item in self.looks.items():
            item.setChecked(self.values == grade.settings(grade.LOOKS[name]))
        if not self.next_draw.isActive():
            self.next_draw.start()
        self.refine.start()

    def seek(self):
        seconds = self.cursor.value()/self.fps
        self.time.setText(stamp(seconds, self.fps))
        self.transport.seek(self.project, seconds)

    def busy(self, on):
        self.screen_view.message = 'Loading frame…' if on else ''
        self.screen_view.set_mode(self.screen_view.mode)

    def failed(self, message):
        self.screen_view.draw(QImage())
        self.scope.trace = QImage()
        self.scope.update()
        self.screen_view.message = message
        self.screen_view.setToolTip(message)
        self.screen_view.update()

    def loaded(self, image):
        if image.isNull():
            for item in self.looks.values():
                item.frame = QImage()
                item.update()
            return
        self.quick = image if max(image.width(),image.height()) <= 640 else image.scaled(
            640, 640, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        thumb = self.quick.scaled(204, 204, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        for name, item in self.looks.items():
            item.frame = grade.apply(thumb, grade.LOOKS[name])
            item.update()
        self.next_draw.stop()
        self.refine.stop()
        self.proof(full=True)

    def proof(self, full=False):
        view = self.screen_view
        if view.frame.isNull():
            return
        view.after = grade.apply(view.frame if full else self.quick, self.values)
        view.update()
        self.update_scope()

    def set_scope(self, name):
        self.scope.parade = name == 'RGB parade'
        self.update_scope()

    def update_scope(self):
        if not self.screen_view.after.isNull():
            self.scope.trace = scope_image(self.screen_view.after, self.scope.parade)
            self.scope.update()

    def my_looks(self):
        storage = QSettings()
        key = 'colorStudio/looks'
        try:
            looks = json.loads(storage.value(key, '{}'))
            looks = {name:grade.settings(data) for name,data in looks.items() if isinstance(name,str)}
        except (ValueError, TypeError, AttributeError):
            looks = {}
        menu = QMenu(self)
        save = menu.addAction('Save current look…')
        recall, remove = {}, {}
        if looks:
            menu.addSeparator()
            delete = menu.addMenu('Delete look')
            for name in sorted(looks, key=str.casefold):
                title = name.replace('&', '&&')
                recall[menu.addAction(title)] = name
                remove[delete.addAction(title)] = name
        choice = menu.exec(self.my_button.mapToGlobal(self.my_button.rect().bottomLeft()))
        menu.deleteLater()
        if choice == save:
            name, ok = QInputDialog.getText(self, 'Save look', 'Look name')
            name = name.strip()
            if not ok or not name:
                return
            if len(name)>48:
                QMessageBox.warning(self, 'Save look', 'Use a name with up to 48 characters.')
                return
            if name in looks and QMessageBox.question(self, 'Save look', 'Replace the existing look?',
                    QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
                return
            looks[name] = self.values
        elif choice in remove:
            if QMessageBox.question(self, 'Delete look', 'Remove this saved look from My looks?',
                    QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
                return
            del looks[remove[choice]]
        elif choice in recall:
            self.load(looks[recall[choice]])
            return
        else:
            return
        storage.setValue(key, json.dumps(looks, ensure_ascii=False))

    def export_lut(self):
        file, _ = QFileDialog.getSaveFileName(self, 'Export color LUT',
            str(Path.home()/'Embercut.cube'), '3D LUT (*.cube)')
        if not file:
            return
        if not file.lower().endswith('.cube'):
            file += '.cube'
            if Path(file).exists():
                QMessageBox.warning(self, 'Export LUT', 'That LUT already exists. Choose another name.')
                return
        output = QSaveFile(file)
        data = grade.cube(self.values)
        if not output.open(QIODevice.WriteOnly) or output.write(data) != len(data) or not output.commit():
            QMessageBox.warning(self, 'Export LUT', output.errorString())

    def done(self, code):
        self.transport.stop()
        self.next_draw.stop()
        self.refine.stop()
        super().done(code)
