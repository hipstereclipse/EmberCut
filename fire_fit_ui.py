"""Adjust a live fire against the clean plate in either room editor."""
from copy import deepcopy
from pathlib import Path
import tempfile

from PySide6.QtCore import QPointF, QRectF, QSize, QSignalBlocker, QTimer, Qt
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QDialog, QSizePolicy, QSlider, QVBoxLayout, QWidget

import behavior
import engine
import fire_fit
import mantel
from object_pick import geometry
import scene_overlay
import style


def clamp(x, low, high):
    return max(low, min(high, x))


def opening(clip, seconds, aspect):
    """Six editable points around the logs and flame, including the lintel."""
    frame = QRectF(0, 0, 1280, 1280/aspect)
    tx, rect = geometry(fire_fit.placed(clip, aspect), seconds, frame, QSize(1, 1))
    points = []
    for x,y in ((-.24,-.04), (-.19,-.115), (.19,-.115), (.24,-.04), (.24,.322), (-.24,.322)):
        p = tx.map(QPointF(x,y)*rect.width())
        points.append([p.x()/frame.width(), p.y()/frame.height()])
    return points


class FireCanvas(QWidget):
    def __init__(self, dialog):
        super().__init__()
        self.dialog = dialog
        self.setMinimumSize(350, 230)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName('Fire placement')
        self.setAccessibleDescription('Drag the fire or the outline. Use arrow keys for small adjustments.')
        self.drag = self.selected = self.crop = None

    def frame(self):
        """Keep zoom fixed during a drag, including in the close-up view."""
        aspect = self.dialog.aspect
        if self.crop:
            focus, span = self.crop
            w = max(self.width(), self.height()*aspect,
                    min(self.width(), self.height())/span)
            h = w/aspect
            return QRectF(clamp(self.width()/2-focus.x()*w, self.width()-w, 0),
                          clamp(self.height()/2-focus.y()*h, self.height()-h, 0), w, h)
        w = min(self.width(), self.height()*aspect)
        h = w/aspect
        return QRectF((self.width()-w)/2, (self.height()-h)/2, w, h)

    def zoom(self, on):
        self.crop = None
        if on:
            box = self.fire_path().boundingRect()
            frame = self.frame()
            p = box.center() - frame.topLeft()
            self.crop = (QPointF(p.x()/frame.width(), p.y()/frame.height()),
                         max(.025, .9*self.dialog.clip['w']*self.dialog.fit.get('scale', 1)))
        self.update()
        self.setFocus()

    def screen(self, points):
        frame = self.frame()
        return QPolygonF([frame.topLeft()+QPointF(x*frame.width(), y*frame.height()) for x,y in points])

    def fire_path(self):
        d = self.dialog
        return self.screen(opening(d.clip, d.seconds, d.aspect))

    def outline(self):
        region = fire_fit.region(self.dialog.clip, self.dialog.aspect)
        return self.screen(region['polygons'][0]) if region else self.fire_path()

    def paintEvent(self, event):
        d = self.dialog
        with QPainter(self) as p:
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            p.fillRect(self.rect(), QColor('#090a0d'))
            p.drawImage(self.frame(), d.image)
            if not d.guides.isChecked():
                return
            p.setClipRect(self.frame().adjusted(-6,-6,6,6))
            shadow = QColor(8, 9, 12, 210)
            if d.editing or 'cutoff' in d.fit:
                path = self.outline()
                p.setPen(QPen(shadow, 3.7))
                p.drawPolygon(path)
                p.setPen(QPen(QColor(style.ACCENT), 1.65))
                p.drawPolygon(path)
                if d.editing:
                    for i,a in enumerate(path):
                        b = path[(i+1)%len(path)]
                        if (a-b).manhattanLength() > 47 and len(path)<fire_fit.MAX_POINTS:
                            mid = (a+b)/2
                            p.setPen(QPen(QColor(style.ACCENT), 1.25))
                            p.setBrush(shadow)
                            p.drawEllipse(mid, 7, 7)
                            for v in (QPointF(3,0), QPointF(0,3)):
                                p.drawLine(mid-v, mid+v)
                    p.setPen(QPen(shadow, 1.6))
                    for i,a in enumerate(path):
                        r = 6.5 if i==self.selected else 5
                        p.setBrush(QColor(style.ACCENT if i==self.selected else '#fff9ec'))
                        p.drawEllipse(a, r, r)
                    return
            path = self.fire_path()
            for ink, width in ((shadow, 3.2), (QColor('#fffaf1'), 1.4)):
                p.setPen(QPen(ink, width, Qt.DashLine))
                p.drawPolygon(path)
            center = path.boundingRect().center()
            p.setPen(QPen(QColor('#fff4e1'), 1.4))
            p.setBrush(shadow)
            p.drawEllipse(center, 13, 13)
            for v in (QPointF(1,0), QPointF(0,1)):
                p.drawLine(center-v*8, center+v*8)
                for sign in (-1,1):
                    tip = center+v*(8*sign)
                    for side in (-1,1):
                        p.drawLine(tip, tip-v*(3*sign)+QPointF(v.y(),v.x())*(3*side))

    def hit(self, pos):
        if not self.frame().adjusted(-6,-6,6,6).contains(pos):
            return None
        if not self.dialog.editing:
            return 'fire'
        path = self.outline()
        nearest = min(range(len(path)), key=lambda i: (pos-path[i]).manhattanLength())
        if (pos-path[nearest]).manhattanLength() <= 13:
            return nearest
        for i,a in enumerate(path):
            edge = path[(i+1)%len(path)]-a
            mid = a+edge*.5
            if (edge.manhattanLength()>47 and (pos-mid).manhattanLength()<=9
                    and len(path)<fire_fit.MAX_POINTS):
                return i+1, mid
            t = QPointF.dotProduct(pos-a,edge)/max(.001,QPointF.dotProduct(edge,edge))
            if 0<t<1 and (pos-a-edge*t).manhattanLength() <= 10:
                return i+1, a+edge*t
        if path.containsPoint(pos,Qt.OddEvenFill):
            return 'move'

    def reshape(self, path, group=None):
        frame = self.frame()
        d = self.dialog
        points = [fire_fit.unproject(d.clip, d.aspect, (p.x()-frame.x())/frame.width(),
                                      (p.y()-frame.y())/frame.height()) for p in path]
        return d.change(dict(d.fit, cutoff=points), group)

    def remove_point(self):
        if self.selected is None:
            return
        path = list(self.outline())
        if len(path)>3:
            path.pop(self.selected)
            self.selected = None
            self.reshape(path)
            self.dialog.sync()
        self.setFocus()

    def mousePressEvent(self, event):
        mode = self.hit(event.position())
        if event.button()==Qt.RightButton and isinstance(mode,int):
            self.selected = mode
            self.remove_point()
            return
        if event.button()!=Qt.LeftButton:
            return
        d = self.dialog
        self.selected = self.drag = None
        if mode is not None:
            d.guides.setChecked(True)
            path, group = list(self.outline()), object()
            if isinstance(mode,tuple):
                mode, point = mode
                path.insert(mode, point)
                if not self.reshape(path, group):
                    d.sync()
                    return
            if isinstance(mode,int):
                self.selected = mode
            self.drag = (mode, event.position(), d.clip, path, group)
            self.setCursor(Qt.ClosedHandCursor)
        d.sync()

    def adjust(self, mode, delta, clip, path, group=None):
        frame = self.frame()
        if mode == 'fire':
            d = self.dialog
            d.change(fire_fit.moved(clip, d.aspect, delta.x()/frame.width(), delta.y()/frame.height()), group)
            return
        moved = list(path)
        indices = range(len(moved)) if mode == 'move' else [mode]
        # Keep the outline reachable while allowing a fitted edge to meet a border.
        box = QPolygonF([path[i] for i in indices]).boundingRect()
        dx = clamp(delta.x(), min(0,frame.left()-box.left()), max(0,frame.right()-box.right()))
        dy = clamp(delta.y(), min(0,frame.top()-box.top()), max(0,frame.bottom()-box.bottom()))
        for i in indices:
            moved[i] = path[i] + QPointF(dx,dy)
        self.reshape(moved, group)

    def mouseMoveEvent(self, event):
        if self.drag:
            mode, start, clip, path, group = self.drag
            delta = event.position()-start
            if delta.manhattanLength() or self.dialog.group is group:
                self.adjust(mode, delta, clip, path, group)
        else:
            mode = self.hit(event.position())
            self.setCursor(Qt.CrossCursor if isinstance(mode,tuple) else
                           Qt.OpenHandCursor if mode is not None else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if event.button()==Qt.LeftButton and self.drag:
            self.mouseMoveEvent(event)
            self.drag = None
            self.unsetCursor()

    def keyPressEvent(self, event):
        keys = {Qt.Key_Left:(-1,0), Qt.Key_Right:(1,0), Qt.Key_Up:(0,-1), Qt.Key_Down:(0,1)}
        d = self.dialog
        if event.key() in keys:
            step = 8 if event.modifiers() & Qt.ShiftModifier else 1
            mode = self.selected if self.selected is not None else ('move' if d.editing else 'fire')
            d.guides.setChecked(True)
            self.adjust(mode, QPointF(*keys[event.key()])*step, d.clip, list(self.outline()))
        elif d.editing and event.key() in (Qt.Key_Delete,Qt.Key_Backspace):
            self.remove_point()
        elif d.editing and event.key()==Qt.Key_Escape:
            d.mode(False)
        else:
            super().keyPressEvent(event)


class FireFitDialog(QDialog):
    def __init__(self, parent, clip, background, seconds, wind=None):
        super().__init__(parent)
        self.setWindowTitle('Fire position and edges  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.clip = deepcopy(mantel.insert(clip))
        self.clip.setdefault('w', .25)
        self.background, self.wind, self.seconds = background, wind, seconds
        self.aspect = background.width()/background.height()
        self.history, self.future = [], []
        self.group = self.job = None
        self.closed = self.editing = False
        self.timer = QTimer(self, interval=220, singleShot=True)
        self.timer.timeout.connect(self.refine)
        self.art = scene_overlay._art(self.clip, seconds, wind)
        root = QVBoxLayout(self)
        root.setContentsMargins(16,14,16,14)
        root.setSpacing(12)
        header, row = style.box(True,gap=10)
        root.addWidget(header)
        row.addWidget(style.label('Fire position and edges','head'))
        row.addStretch()
        self.undo_button = style.tool('undo','Undo (Ctrl+Z)',self.undo)
        self.redo_button = style.tool('redo','Redo (Ctrl+Shift+Z)',self.redo)
        row.addWidget(self.undo_button)
        row.addWidget(self.redo_button)
        row.addWidget(style.divider())
        self.guides = QCheckBox('Show handles')
        self.guides.setChecked(True)
        row.addWidget(self.guides)
        self.closeup = style.button('Close-up',None,'tab','search')
        self.closeup.setCheckable(True)
        row.addWidget(self.closeup)
        body, columns = style.box(True,gap=12)
        root.addWidget(body,1)
        self.canvas = FireCanvas(self)
        self.guides.toggled.connect(self.canvas.update)
        self.closeup.toggled.connect(self.canvas.zoom)
        columns.addWidget(self.canvas,1)
        panel, tools = style.box(margin=14, gap=10, style='panel')
        panel.setFixedWidth(260)
        columns.addWidget(panel)
        chooser, row = style.box(True, gap=4)
        tools.addWidget(chooser)
        modes = QButtonGroup(self)
        self.move_fire = style.button('Move fire',lambda:self.mode(False),'tab','Fire')
        self.edit_edges = style.button('Edit edges',lambda:self.mode(True),'tab','cut')
        for button in (self.move_fire,self.edit_edges):
            button.setCheckable(True)
            modes.addButton(button)
            row.addWidget(button,1)
        self.hint = style.label('', 'muted')
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(64)
        tools.addWidget(self.hint)
        tools.addWidget(style.line())

        def slider(label, low, high, key):
            holder, row = style.box(True)
            row.addWidget(style.label(label,'title'),1)
            value = style.label('', 'measure')
            row.addWidget(value)
            tools.addWidget(holder)
            field = QSlider(Qt.Horizontal)
            field.setRange(low,high)
            field.setAccessibleName(label)
            field.valueChanged.connect(lambda v:self.set_slider(key,v,field if field.isSliderDown() else None))
            field.sliderReleased.connect(self.end_group)
            tools.addWidget(field)
            return field,value

        self.size_slider,self.size_value = slider('Fire size',round(100*fire_fit.MIN_SCALE),
                                                   round(100*fire_fit.MAX_SCALE),'scale')
        self.reset_position = style.button('Reset position', self.reset_pose,'flat','undo',
                                           tip='Restore the original position and size. Keep the outline.')
        tools.addWidget(self.reset_position)
        tools.addWidget(style.line())
        self.feather,self.softness = slider('Edge softness',0,60,'feather')
        self.feather.setToolTip('Soften the cutoff in pixels at 1080p. Zero keeps the edge sharp.')
        self.summary = style.label('', 'hint')
        self.summary.setWordWrap(True)
        tools.addWidget(self.summary)
        actions, row = style.box(True)
        tools.addWidget(actions)
        self.new_outline = style.button('Fit to fire', self.fit_edges,'','expand',
                                        tip='Start a new outline around the current fire')
        self.remove = style.tool('minus', 'Remove selected point (Delete)',self.canvas.remove_point,'')
        row.addWidget(self.new_outline,1)
        row.addWidget(self.remove)
        self.reset_edges = style.button('Reset edges',self.clear_edges,'flat','undo',
                                         tip='Remove the cutoff and restore the full glow')
        tools.addWidget(self.reset_edges)
        if (not clip.get('burn') and
                behavior.fire_state(clip, behavior.action_at(clip, seconds)['state']) == 'default'):
            note = style.label('The original flames are built in. Adjustments use the filmed iron grate.', 'hint')
            note.setWordWrap(True)
            tools.addWidget(note)
        tools.addStretch()
        footer, row = style.box(True,gap=10)
        root.addWidget(footer)
        self.status = style.label('', 'hint')
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.status,1)
        row.addWidget(style.button('Cancel',self.reject,'flat'))
        self.submit = style.button('Apply placement',self.accept,'accent')
        row.addWidget(self.submit)
        area = self.screen().availableGeometry()
        self.resize(min(1220,area.width()-24), min(680,area.height()-54))
        self.mode('cutoff' in self.fit)
        self.closeup.setChecked(self.clip['w'] < .27)
        self.preview()

    @property
    def fit(self):
        return self.clip.get('fire_fit', {})

    def mode(self, editing):
        self.editing = editing
        self.canvas.drag = self.canvas.selected = None
        self.guides.setChecked(True)
        if editing and 'cutoff' not in self.fit:
            self.fit_edges()
            return
        self.sync()
        self.canvas.setFocus()

    def fit_edges(self):
        self.editing = True
        self.canvas.selected = None
        self.guides.setChecked(True)
        self.canvas.reshape(self.canvas.fire_path())
        self.canvas.setFocus()

    def clear_edges(self):
        self.mode(False)
        self.change({k:v for k,v in self.fit.items() if k not in ('cutoff','feather')})

    def reset_pose(self):
        self.change({k:v for k,v in self.fit.items() if k in ('cutoff','feather')})
        self.mode(False)
        self.canvas.zoom(self.closeup.isChecked())

    def set_slider(self, key, value, group):
        fit = dict(self.fit)
        if key=='scale':
            value /= 100
        if value == (1 if key=='scale' else 0):
            fit.pop(key, None)
        else:
            fit[key] = value
        self.change(fit, group)

    def end_group(self):
        self.group = None

    def sync(self):
        self.undo_button.setEnabled(bool(self.history))
        self.redo_button.setEnabled(bool(self.future))
        self.edit_edges.setChecked(self.editing)
        self.move_fire.setChecked(not self.editing)
        self.hint.setText('Drag a corner to reshape. Click an edge to add a point. Drag inside to move the outline.'
                          if self.editing else 'Drag the fire into place. Use the arrow keys to fine-tune it. The mantel stays in place.')
        scale, feather = self.fit.get('scale',1), self.fit.get('feather',0)
        with QSignalBlocker(self.size_slider), QSignalBlocker(self.feather):
            self.size_slider.setValue(round(100*scale))
            self.feather.setValue(round(feather))
        self.size_value.setText(f'{100*scale:.0f}%')
        self.softness.setText(f'{feather:g} px')
        self.reset_position.setEnabled(bool(self.fit.keys() & {'dx','dy','scale'}))
        n = len(self.fit.get('cutoff', ()))
        self.feather.setEnabled(bool(n))
        self.reset_edges.setEnabled(bool(n))
        self.remove.setEnabled(n>3 and self.canvas.selected is not None)
        self.summary.setText(f'{n} points  ·  Fire, smoke and light stay inside the outline.' if n else
                             'No cutoff. Choose Edit edges to limit the fire, smoke and light.')
        self.canvas.update()

    def change(self, fit, group=None):
        try:
            fire_fit.validate(fit)
        except ValueError as error:
            self.status.setText(str(error))
            return False
        if fit != self.fit:
            if group is None or group is not self.group:
                self.history.append(self.clip)
                del self.history[:-80]
            self.group = group
            self.future.clear()
            self.clip = dict(self.clip, fire_fit=fit)
            self.preview()
        self.sync()
        return True

    def restore(self, source, target):
        if source:
            self.group = None
            target.append(self.clip)
            had_outline = 'cutoff' in self.fit
            self.clip = source.pop()
            self.mode('cutoff' in self.fit and (self.editing or not had_outline))
            self.preview()

    def undo(self):
        self.restore(self.history, self.future)

    def redo(self):
        self.restore(self.future, self.history)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Undo):
            self.undo()
        elif event.matches(QKeySequence.Redo):
            self.redo()
        else:
            super().keyPressEvent(event)

    def preview(self):
        # Drag with a cached local plate. Once the pointer settles, redraw
        # the glow, sparks, smoke and film frame via the playback graph.
        self.image = QImage(self.background)
        scene_overlay.paint_fire(self.image,self.clip,self.seconds,self.wind,art=self.art)
        self.canvas.update()
        self.status.setText('Updating light…')
        if self.job:
            self.job.cancel = True
        self.timer.start()

    def refine(self):
        if self.job or self.closed:
            return
        clip, seconds, frame, wind = self.clip, self.seconds, self.background, self.wind
        def render(job):
            with tempfile.TemporaryDirectory() as root:
                path = str(Path(root)/'room.png')
                target = str(Path(root)/'view.jpg')
                if job.cancel or not frame.save(path):
                    return QImage()
                base = dict(track='V1', start=0, duration=seconds+1, path=path)
                project = dict(width=frame.width(),height=frame.height(),fps=24,
                               clips=[base,clip], wind=wind)
                engine.still(project,seconds,target,cancelled=lambda:job.cancel)
                return QImage(target)
        self.job = style.Job(render)
        self.job.start(self.rendered, self.rendered)

    def rendered(self, image):
        stale = self.job.cancel
        self.job = None
        if self.closed:
            return
        if stale:
            if not self.timer.isActive():
                self.timer.start()
            return
        if isinstance(image,QImage) and not image.isNull():
            self.image = image
            self.canvas.update()
            self.status.setText('Arrow keys nudge by one pixel. Hold Shift for eight.')
        else:
            self.status.setText('Draft preview · Full lighting unavailable')
            self.status.setToolTip(str(image))

    def done(self, result):
        self.closed = True
        self.timer.stop()
        if self.job:
            self.job.cancel = True
        super().done(result)


def edit(parent, clip, background, seconds, wind=None):
    """Return only the fit. The owner commits it with the rest of its draft."""
    dialog = FireFitDialog(parent, clip, background, seconds, wind)
    try:
        if dialog.exec():
            return dialog.fit
    finally:
        dialog.deleteLater()
