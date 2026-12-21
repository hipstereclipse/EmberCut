"""Draw a motion path across the picture for a prop, image, title or sky prop."""
from bisect import bisect_right
from copy import deepcopy
from math import hypot
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QHBoxLayout, QListWidget,
                               QMenu, QMessageBox, QSizePolicy, QSlider, QVBoxLayout, QWidget)

import flight
import motion_path as paths
import nature
import occlusion
import style
import util
from object_pick import alpha, geometry
from player import _StillCache, _snapshot

FRONT, BEHIND = 'In front of scenery', 'Behind scenery'


def default_art(c, seconds):
    """A still of the layer for positioning. Play scene shows the real thing."""
    import behavior
    from layers import prop_art, text_raster
    if c['layer'] == 'text':
        return text_raster(c)
    if c['layer'] == 'prop':
        try:
            state = behavior.action_at(c, seconds)['state']
            file = behavior.select_file(c['prop'], state)
        except (KeyError, ValueError, IndexError):
            file = None
        if file and file.with_suffix('.png').is_file():
            return prop_art(str(file.with_suffix('.png')))
        from props import catalog
        row = next((r for r in catalog() if r['id'] == c.get('prop')), None)
        if row:
            return prop_art(row.get('thumbnail') or row['preview'])
    reader = QImageReader(str(c.get('path', '')))
    reader.setAutoTransform(True)
    size = reader.size()
    if max(size.width(), size.height()) > 1920:
        reader.setScaledSize(size.scaled(1920, 1920, Qt.KeepAspectRatio))
    return reader.read()


class PathCanvas(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.ed = editor
        self.background = QImage()
        self.drag = None
        self.setMinimumSize(460, 280)
        self.setCursor(Qt.CrossCursor)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setToolTip('Drag a point to reshape the path. Double-click a segment to insert a point. '
                        'Shift-click to add a point at the end. Right-click a point for depth.')

    def frame(self):
        width = min(self.width()*.8, self.height()*.88*self.ed.aspect)
        rect = QRectF(0, 0, width, width/self.ed.aspect)
        rect.moveCenter(QRectF(self.rect()).center())
        return rect

    def point(self, pos):
        r = self.frame()
        return [min(1.5, max(-.5, v)) for v in ((pos.x()-r.x())/r.width(), (pos.y()-r.y())/r.height())]

    def pixel(self, x, y):
        r = self.frame()
        return QPointF(r.x()+r.width()*x, r.y()+r.height()*y)

    def waypoint(self, pos):
        for i in reversed(range(len(self.ed.points))):
            x, y, _ = self.ed.points[i]
            if (self.pixel(x, y)-pos).manhattanLength() <= 19:
                return i
        return None

    def mousePressEvent(self, e):
        hit = self.waypoint(e.position())
        if e.button() == Qt.RightButton and hit is not None:
            self.ed.pick(hit)
            menu = QMenu(self)
            depth = menu.addAction('Behind scenery from here')
            depth.setCheckable(True)
            depth.setChecked(self.ed.track['behind'][hit])
            depth.setEnabled(self.ed.depth_ready)
            depth.toggled.connect(lambda on: self.ed.set_depth(on))
            gone = menu.addAction('Remove point', self.ed.remove)
            gone.setEnabled(len(self.ed.points) > 2)
            menu.exec(e.globalPosition().toPoint())
            return
        if e.button() != Qt.LeftButton:
            return
        if hit is not None:
            self.drag = hit
            self.ed.pick(hit)
        elif e.modifiers() & Qt.ShiftModifier:
            self.ed.append(self.point(e.position()))

    def mouseMoveEvent(self, e):
        if self.drag is None:
            return
        self.ed.points[self.drag][:2] = self.point(e.position())
        self.ed.sync()

    def mouseReleaseEvent(self, e):
        self.drag = None

    def mouseDoubleClickEvent(self, e):
        self.drag = None
        if e.button() != Qt.LeftButton or self.waypoint(e.position()) is not None:
            return
        x, y = self.point(e.position())
        best = (float('inf'), 0, 1.)
        for i, (a, b) in enumerate(zip(self.ed.points, self.ed.points[1:])):
            u, v = b[0]-a[0], b[1]-a[1]
            t = min(1., max(0., ((x-a[0])*u+(y-a[1])*v)/max(1e-10, u*u+v*v)))
            best = min(best, (hypot(x-a[0]-t*u, y-a[1]-t*v), i, a[2]+(b[2]-a[2])*t))
        _, i, size = best
        self.ed.insert(i+1, [x, y, size])

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.ed.remove()
        else:
            super().keyPressEvent(e)

    def picture(self, size):
        ed = self.ed
        image = QImage(size, QImage.Format_RGBA8888)
        image.fill(QColor('#252930'))
        if not self.background.isNull():
            with QPainter(image) as brush:
                brush.setRenderHint(QPainter.SmoothPixmapTransform)
                brush.drawImage(image.rect(), self.background)
        if ed.show_masks.isChecked():
            for region in ed.regions:
                tint = occlusion.mask(region, image.width(), image.height()).copy()
                with QPainter(tint) as p:
                    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
                    p.fillRect(tint.rect(), QColor(92, 168, 255, 70))
                with QPainter(image) as p:
                    p.drawImage(0, 0, tint)
        c, t = ed.preview_clip(), ed.now()
        if ed.sky:
            if ed.sky_ready:
                if nature.outside(c):
                    nature.sky(image, c, ed.base, t)
                else:
                    flight.paint(image, c, t)
            return image
        art = ed.art(c)
        if art.isNull():
            return image
        tx, bounds = geometry(c, t, QRectF(image.rect()), art.size())
        if nature.outside(c):
            nature.draw(image, c, ed.base, tx, bounds, art, alpha(c, t), t)
        else:
            with QPainter(image) as brush:
                brush.setRenderHint(QPainter.SmoothPixmapTransform)
                brush.setTransform(tx)
                brush.setOpacity(alpha(c, t))
                brush.drawImage(bounds, art)
        return image

    def paintEvent(self, event):
        ed = self.ed
        rect = self.frame()
        with QPainter(self) as brush:
            brush.fillRect(self.rect(), QColor('#101115'))
            brush.setRenderHint(QPainter.Antialiasing)
            brush.drawImage(rect, self.picture(rect.size().toSize()))
            brush.setPen(QPen(QColor('#888e98'), 1, Qt.DashLine))
            brush.drawRect(rect)
            if not ed.guide.isChecked():
                return
            rows, _, way = paths._times(ed.preview_clip())
            flags = ed.track['behind']
            for a, b in zip(rows, rows[1:]):
                hidden = ed.depth_ready and flags[max(0, bisect_right(way, (a[0]+b[0])*.5)-1)]
                start, end = self.pixel(a[1], a[2]), self.pixel(b[1], b[2])
                brush.setPen(QPen(QColor('#202226'), 4))
                brush.drawLine(start, end)
                brush.setPen(QPen(QColor('#8cc4ff' if hidden else '#ffc58c'), 2,
                                  Qt.DashLine if hidden else Qt.SolidLine))
                brush.drawLine(start, end)
            for i, (x, y, _) in enumerate(ed.points):
                pos = self.pixel(x, y)
                hidden = ed.depth_ready and flags[i]
                ring = QColor('#8cc4ff' if hidden else '#ffbc84')
                brush.setPen(QPen(ring, 2))
                brush.setBrush(ring if i == ed.idx else QColor('#1b1d21'))
                brush.drawEllipse(pos, 10, 10)
                brush.setPen(QColor('#15171a' if i == ed.idx else '#fff0de'))
                brush.drawText(QRectF(pos.x()-11, pos.y()-11, 22, 22), Qt.AlignCenter, str(i+1))


class PathDialog(QDialog):
    def __init__(self, parent, project, index, seconds, art=None):
        super().__init__(parent)
        self.c = c = deepcopy(project['clips'][index])
        self.sky = paths.sky(c)
        self.setWindowTitle(('Flight path' if self.sky else 'Motion path')+'  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.resize(1160, 700)
        self.aspect = project['width']/project['height']
        self.fps = project['fps']
        self.start, self.duration, self.phase = c['start'], c['duration'], c.get('phase', 0)
        self.playhead = seconds
        self.custom_art = art
        self.idx = 0
        self.closing = False
        self.cleared = False
        self.sky_ready = False
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.tick)
        existed = bool(c.get('motion_path'))
        self.track = c.get('motion_path') or paths.preset(c, self.aspect, 'Fly across')
        self.track['aspect'] = self.aspect
        c['motion_path'] = self.track
        self.points = self.track['points']
        t = max(self.start, min(seconds, self.start+self.duration-1/self.fps))
        self.base = nature.picture(project, t)
        self.regions = [r for r in (self.base or {}).get('foreground_masks', ())
                        if r.get('enabled', True) and not c.get('in_front')
                        and r['id'] not in c.get('foreground_ignore', ())]
        self.depth_ready = nature.outside(c) and bool(self.regions)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        header = QHBoxLayout()
        root.addLayout(header)
        header.addWidget(style.label('Flight path' if self.sky else 'Motion path', 'head'))
        badge = style.label(c.get('name', 'Layer'), 'hint')
        badge.setTextFormat(Qt.PlainText)
        header.addWidget(badge)
        header.addStretch()
        header.addWidget(style.label('Start with', 'hint'))
        self.preset = style.combo(['Custom path', *paths.PRESETS])
        self.preset.setMinimumWidth(190)
        self.preset.setCurrentIndex(0 if existed else 1)
        self.preset.activated.connect(self.choose)
        header.addWidget(self.preset)

        body = QHBoxLayout()
        root.addLayout(body, 1)
        stage, left = style.box(gap=8)
        body.addWidget(stage, 1)
        self.canvas = PathCanvas(self)
        left.addWidget(self.canvas, 1)
        controls = QHBoxLayout()
        left.addLayout(controls)
        self.play = style.button('Play', self.toggle, 'ai', 'play')
        self.play.setShortcut('Space')
        controls.addWidget(self.play)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName('Preview time')
        self.slider.valueChanged.connect(self.update_frame)
        self.slider.sliderPressed.connect(self.stop)
        controls.addWidget(self.slider, 1)
        self.clock = style.label('', 'time')
        controls.addWidget(self.clock)
        self.guide = QCheckBox('Show path')
        self.guide.setChecked(True)
        self.guide.toggled.connect(self.canvas.update)
        controls.addWidget(self.guide)
        self.show_masks = QCheckBox('Show scenery masks')
        self.show_masks.setToolTip('Tint the foreground masks this layer can pass behind.')
        self.show_masks.setVisible(self.depth_ready)
        self.show_masks.toggled.connect(self.canvas.update)
        controls.addWidget(self.show_masks)

        panel, right = style.box(margin=12, gap=7, style='panel')
        panel.setFixedWidth(286)
        body.addWidget(panel)
        right.addWidget(style.label('WAYPOINTS', 'section'))
        self.list = QListWidget()
        self.list.setMinimumHeight(80)
        self.list.currentRowChanged.connect(self.pick)
        right.addWidget(self.list, 1)
        actions = QHBoxLayout()
        right.addLayout(actions)
        self.plus = style.button('Insert', self.midpoint, 'flat', 'plus')
        self.minus = style.tool('bin', 'Remove selected point', self.remove)
        for widget in (self.plus, self.minus, style.button('Reverse', self.reverse, 'flat')):
            actions.addWidget(widget)
        form = QFormLayout()
        right.addLayout(form)
        self.xyz = []
        for n, title in enumerate(('Horizontal', 'Vertical', 'Size')):
            field = style.spin(1 if n == 2 else -50, 200 if n == 2 else 150, 100, 1, 1, '%')
            field.setAccessibleName(title)
            field.valueChanged.connect(lambda value, axis=n: self.set_axis(axis, value))
            form.addRow(title, field)
            self.xyz.append(field)
        self.depth = style.combo([FRONT, BEHIND])
        self.depth.setAccessibleName('Depth from this point')
        self.depth.setEnabled(self.depth_ready)
        self.depth.activated.connect(lambda i: self.set_depth(bool(i)))
        form.addRow('Depth', self.depth)
        depth_note = style.label('', 'hint')
        depth_note.setWordWrap(True)
        if self.depth_ready:
            depth_note.setText('From this point on, pass in front of or behind the scenery masks. '
                               'Blue dashes mark the hidden stretches.')
        elif nature.outside(c):
            depth_note.setText('To pass behind trees, hills or buildings, draw masks in Foreground & depth first.')
        else:
            depth_note.setText('This layer is in the foreground. To pass behind scenery, choose Move outside '
                               'in the Inspector, then draw masks in Foreground & depth.')
        right.addWidget(depth_note)
        right.addWidget(style.line())
        right.addWidget(style.label('VISITS' if self.sky else 'MOVEMENT', 'section'))
        form = QFormLayout()
        right.addLayout(form)
        self.ease = style.combo(list(paths.EASE), self.track['ease'])
        self.ease.currentTextChanged.connect(lambda v: self.set_field('ease', v))
        self.smooth = QCheckBox('Smooth curve')
        self.smooth.setChecked(self.track['smooth'])
        self.smooth.toggled.connect(lambda v: self.set_field('smooth', v))
        if self.sky:
            note = style.label('Each visit follows the path from the first point to the last. '
                               'Set when visits happen in Flight & timing.', 'hint')
            note.setWordWrap(True)
            right.addWidget(note)
            form.addRow('Speed', self.ease)
        else:
            delay = QHBoxLayout()
            self.delay = style.spin(-self.phase, self.duration, self.track['start']-self.phase, .1, 2, ' s')
            self.delay.setAccessibleName('Delay from clip start')
            self.delay.valueChanged.connect(lambda v: self.set_field('start', max(0., v+self.phase)))
            delay.addWidget(self.delay, 1)
            delay.addWidget(style.tool('marker', 'Start at the preview position',
                                       lambda: self.delay.setValue(self.now()-self.start)))
            form.addRow('Delay', delay)
            self.length = style.spin(.05, max(self.phase+self.duration, self.track['duration'], 60),
                                     self.track['duration'], .25, 2, ' s')
            self.length.setAccessibleName('Travel time')
            self.length.valueChanged.connect(lambda v: self.set_field('duration', v))
            form.addRow('Travel time', self.length)
            form.addRow('Speed', self.ease)
            self.end = style.combo(list(paths.FINISH), self.track['finish'])
            self.end.currentTextChanged.connect(lambda v: self.set_field('finish', v))
            form.addRow('At the end', self.end)
            self.facing = style.combo(list(paths.FACING), self.track['facing'])
            self.facing.setToolTip('Face direction mirrors the art when it turns back. '
                                   'Follow the curve also tilts it to climb and dive.')
            self.facing.currentTextChanged.connect(lambda v: self.set_field('facing', v))
            form.addRow('Facing', self.facing)
            self.mirror = QCheckBox('Mirror artwork')
            self.mirror.setChecked(self.track['mirror'])
            self.mirror.toggled.connect(lambda v: self.set_field('mirror', v))
            right.addWidget(self.mirror)
        right.addWidget(self.smooth)

        footer = QHBoxLayout()
        root.addLayout(footer)
        self.hint = style.label('Drag points across the picture. Put a point in the margin to enter or leave '
                                'the frame. Double-click to insert, Shift-click to extend.', 'hint')
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.hint.setWordWrap(True)
        footer.addWidget(self.hint, 1)
        if existed:
            footer.addWidget(style.button('Remove path', self.clear, 'flat'))
        footer.addWidget(style.button('Cancel', self.reject))
        footer.addWidget(style.button('Apply path', self.accept, 'accent'))

        self.retime(seconds)
        self.relist()
        self.load_background(project, index, t)
        if self.sky:
            def ready(_):
                if not self.closing:
                    self.sky_ready = True
                    self.canvas.update()
            self.build = style.Job(lambda _: flight.renderer()).start(
                ready, lambda message: self.hint.setText(message))

    # Timing -----------------------------------------------------------------
    def visit_length(self):
        data = flight.settings(self.c)
        return self.duration if data['mode'] == 'whole' else data['duration']

    def retime(self, seconds=None):
        """The slider spans one visit for sky props, otherwise the clip."""
        if self.sky:
            frames = max(1, round(self.visit_length()*self.fps))
            self.slider.setRange(0, frames)
            self.slider.setValue(0)
        else:
            self.slider.setRange(0, max(1, round(self.duration*self.fps)-1))
            if seconds is not None:
                self.slider.setValue(round((seconds-self.start)*self.fps))
        self.update_frame()

    def now(self):
        """Preview time on the preview clip's own clock."""
        if self.sky:
            return self.slider.value()/self.fps
        return self.start+self.slider.value()/self.fps

    def seconds(self):
        """Where the main playhead should land after applying."""
        return self.playhead if self.sky else self.now()

    def preview_clip(self):
        if not self.sky:
            return self.c
        # One visit from the start of a stand-in layer, with the real fades.
        length = self.visit_length()
        data = dict(flight.settings(self.c), mode='once', delay=0., duration=length)
        clip = dict(self.c, start=0., duration=length, phase=0., fade=0., flight=data,
                    motion_path=self.track)
        clip.pop('phase_length', None)
        return clip

    def art(self, c):
        image = self.custom_art(c) if self.custom_art else default_art(c, self.now())
        return image if image is not None else QImage()

    def load_background(self, project, index, t):
        """One reference frame without this layer keeps dragging responsive."""
        view = _snapshot(util.mixed(project))
        view['clips'][index] = dict(view['clips'][index], hidden=True)
        view['clips'] = [part for part in view['clips'] if not part.get('layer') or part.get('path')]

        def done(image):
            if self.closing or not image:
                return
            self.canvas.background = image
            self.canvas.update()
        self.job = style.Job(lambda task: _StillCache().read(task, view, t) if view['clips'] else None)
        self.job.start(done, lambda _: None)

    # Editing ----------------------------------------------------------------
    def set_field(self, name, value):
        self.track[name] = value
        if name in ('duration', 'start'):
            self.preset.setCurrentIndex(0)
        self.canvas.update()

    def update_frame(self):
        if self.sky:
            length = self.visit_length()
            self.clock.setText(f'{self.now():.2f} / {length:.2f} s')
        else:
            self.clock.setText(style.stamp(self.now(), self.fps))
        self.canvas.update()

    def choose(self, index):
        if not index:
            return
        self.stop()
        keep = {k: self.track[k] for k in ('start',) if k in self.track}
        self.track = paths.preset(self.c, self.aspect, paths.PRESETS[index-1])
        self.track.update(keep)
        self.c['motion_path'] = self.track
        self.points = self.track['points']
        self.idx = 0
        with_signals_blocked(self.ease, lambda: self.ease.setCurrentText(self.track['ease']))
        with_signals_blocked(self.smooth, lambda: self.smooth.setChecked(self.track['smooth']))
        if not self.sky:
            with_signals_blocked(self.length, lambda: self.length.setValue(self.track['duration']))
            with_signals_blocked(self.end, lambda: self.end.setCurrentText(self.track['finish']))
            self.track['facing'] = self.facing.currentText()
            self.track['mirror'] = self.mirror.isChecked()
            self.slider.setValue(max(0, round((self.track['start']-self.phase)*self.fps)))
        else:
            self.slider.setValue(0)
        self.relist()

    def pick(self, i):
        if not 0 <= i < len(self.points):
            return
        self.idx = i
        self.sync()

    def sync(self):
        self.list.blockSignals(True)
        self.list.setCurrentRow(self.idx)
        for i, (x, y, size) in enumerate(self.points):
            where = '  ·  behind' if self.depth_ready and self.track['behind'][i] else ''
            self.list.item(i).setText(f'{i+1:02}     {x*100:5.1f}  /  {y*100:5.1f}     {size*100:.0f}%{where}')
        self.list.blockSignals(False)
        for widget, v in zip(self.xyz, self.points[self.idx]):
            widget.blockSignals(True)
            widget.setValue(v*100)
            widget.blockSignals(False)
        self.depth.setCurrentIndex(int(self.track['behind'][self.idx]))
        self.canvas.update()

    def relist(self):
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems(['']*len(self.points))
        self.list.blockSignals(False)
        self.minus.setEnabled(len(self.points) > 2)
        self.plus.setEnabled(len(self.points) < paths.MAX_POINTS)
        self.sync()

    def set_axis(self, axis, value):
        self.points[self.idx][axis] = value/100
        self.preset.setCurrentIndex(0)
        self.sync()

    def set_depth(self, hidden):
        self.track['behind'][self.idx] = hidden
        self.sync()

    def insert(self, i, point):
        if len(self.points) >= paths.MAX_POINTS:
            self.hint.setText(f'A path can have up to {paths.MAX_POINTS} points.')
            return
        self.points.insert(i, [min(1.5, max(-.5, point[0])), min(1.5, max(-.5, point[1])),
                               min(2., max(.01, point[2]))])
        # A new point continues the depth of the stretch it splits.
        self.track['behind'].insert(i, self.track['behind'][max(0, i-1)])
        self.idx = i
        self.preset.setCurrentIndex(0)
        self.relist()

    def append(self, xy):
        self.insert(len(self.points), [*xy, self.points[-1][2]])

    def midpoint(self):
        if self.idx == len(self.points)-1:
            # Extend past the end in the direction of the last leg.
            a, b = self.points[-2], self.points[-1]
            return self.insert(len(self.points), [2*q-p for p, q in zip(a, b)])
        i = self.idx
        self.insert(i+1, [(a+b)*.5 for a, b in zip(self.points[i], self.points[i+1])])

    def reverse(self):
        self.points.reverse()
        # Depth belongs to the stretch after each point, so it shifts by one.
        flags = self.track['behind']
        flags[:] = flags[-2::-1]+[flags[0]] if len(flags) > 1 else flags
        self.idx = len(self.points)-1-self.idx
        self.preset.setCurrentIndex(0)
        self.sync()

    def remove(self):
        if len(self.points) > 2:
            self.points.pop(self.idx)
            self.track['behind'].pop(self.idx)
            self.idx = min(self.idx, len(self.points)-1)
            self.preset.setCurrentIndex(0)
            self.relist()

    # Transport --------------------------------------------------------------
    def tick(self):
        pos = self.origin+round((time.monotonic()-self.wall)*self.fps)
        if pos > self.slider.maximum():
            self.stop()
            pos = self.slider.maximum()
        self.slider.setValue(pos)

    def stop(self):
        self.timer.stop()
        self.play.setText('Play')
        self.play.setIcon(style.icon('play', style.ACCENT))

    def toggle(self):
        if self.timer.isActive():
            return self.stop()
        if self.slider.value() >= self.slider.maximum():
            self.slider.setValue(0)
        self.origin = self.slider.value()
        self.wall = time.monotonic()
        self.play.setText('Pause')
        self.play.setIcon(style.icon('pause', style.ACCENT))
        self.timer.start()

    # Result -----------------------------------------------------------------
    def clear(self):
        self.cleared = True
        super().accept()

    def accept(self):
        try:
            paths.validate(dict(self.c, motion_path=self.track))
        except ValueError as exc:
            QMessageBox.warning(self, 'Motion path', str(exc))
            return
        super().accept()

    def apply(self, c):
        if self.cleared:
            c.pop('motion_path', None)
        else:
            c['motion_path'] = deepcopy(self.track)

    def done(self, result):
        self.closing = True
        self.timer.stop()
        self.job.cancel = True
        super().done(result)


def with_signals_blocked(widget, action):
    widget.blockSignals(True)
    try:
        action()
    finally:
        widget.blockSignals(False)
