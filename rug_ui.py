"""Floor-plane editing for photographic scenes. Handles never enter a frame."""
from copy import deepcopy
from math import hypot
from pathlib import Path
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QSignalBlocker
from PySide6.QtGui import QColor, QIcon, QImageReader, QKeySequence, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QDialog, QGridLayout, QLineEdit,
                               QSizePolicy, QVBoxLayout)

import behavior
import player
import rug
import scenery
import style
from window_pick import source_point, top_picture


def room_at(project, seconds):
    """Use the same active picture as window picking, including V2 and muted tracks."""
    index = top_picture(project, seconds)
    return index if index >= 0 and rug.key_for(project['clips'][index]) is not None else -1


@lru_cache(maxsize=24)
def _aspect(path,stamp):
    size = QImageReader(str(path)).size()
    return size.width()/size.height() if not size.isEmpty() else 16/9


def _source_rect(project, clip, seconds, frame):
    # Invert the player's pan, padding and zoom. The rug model already applies
    # mirror while projecting the floor, so leave that out of the camera here.
    camera = dict(clip, mirror=False)
    path = rug.key_for(clip)
    if isinstance(path,Path) and path.is_file():
        ratio = _aspect(path,path.stat().st_mtime_ns)
        project = dict(project,width=project.get('width',1920)*(16/9)/ratio)
    x, y = source_point(project, camera, seconds, 0, 0)
    right, bottom = source_point(project, camera, seconds, 1, 1)
    w, h = frame.width()/(right-x), frame.height()/(bottom-y)
    return QRectF(frame.x()-x*w, frame.y()-y*h, w, h)


def _visible_part(a, b, bounds):
    """Clip an edge to the frame, retaining the order of its two corners."""
    lo, hi = 0., 1.
    for start, stop, low, high in ((a.x(), b.x(), bounds.left(), bounds.right()),
                                   (a.y(), b.y(), bounds.top(), bounds.bottom())):
        delta = stop-start
        if abs(delta) < 1e-6:
            if not low <= start <= high:
                return
            continue
        near, far = sorted(((low-start)/delta, (high-start)/delta))
        lo, hi = max(lo, near), min(hi, far)
        if lo > hi:
            return
    return a + (b-a)*lo, a + (b-a)*hi


class Placement:
    """A projection in widget pixels, shared by the viewer and the rug editor."""
    def __init__(self, clip, frame, project=None, seconds=0):
        self.clip = clip
        self.frame = QRectF(frame)
        self.room = _source_rect(project, clip, seconds, frame) if project else self.frame
        self.handles = {}
        self.outline = QPolygonF()
        if frame.isEmpty() or not rug.state(clip)['enabled']:
            return
        corners = [self.project(p) for p in rug.corners(clip)]
        self.outline = QPolygonF(corners)
        # Many close-ups crop both near corners. Give each such corner a
        # proxy grip where its edge exits the image, just inside the matte.
        bounds = self.frame.adjusted(7, 7, -7, -7)
        edges = []
        for i, a in enumerate(corners):
            j = (i+1) % 4
            edge = _visible_part(a, corners[j], bounds)
            if not edge:
                continue
            p, q = edge
            self.handles.setdefault(i, p)
            self.handles.setdefault(j, q)
            if (p-q).manhattanLength() > 24:
                edges.append((p+q)/2)
        if edges:
            self.stem = min(edges, key=lambda p: p.y())
            self.handles['rotate'] = self.stem - QPointF(0, 24)

    def project(self, point):
        u, v = point
        return self.room.topLeft()+QPointF(u*self.room.width(), v*self.room.height())

    def uv(self, point):
        delta = QPointF(point)-self.room.topLeft()
        return delta.x()/self.room.width(), delta.y()/self.room.height()

    def hit(self, point, handles=True):
        point = QPointF(point)
        if self.outline.isEmpty() or not self.frame.contains(point):
            return
        if handles:
            for key, handle in self.handles.items():
                delta = point-handle
                if hypot(delta.x(), delta.y()) <= 10:
                    return key
            if 'rotate' in self.handles and abs(point.x()-self.stem.x()) <= 7 and 0 < self.stem.y()-point.y() < 24:
                return 'rotate'
        if rug.hit(self.clip, *self.uv(point)):
            return 'move'

    def cursor(self, mode):
        if mode == 'move':
            return Qt.SizeAllCursor
        if mode == 'rotate':
            return Qt.CrossCursor
        if mode is not None:
            vector = self.handles[mode]-self.project(rug.center(self.clip))
            return Qt.SizeFDiagCursor if vector.x()*vector.y() >= 0 else Qt.SizeBDiagCursor
        return Qt.ArrowCursor

    def draw(self, widget):
        if self.outline.isEmpty():
            return
        with QPainter(widget) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setClipRect(self.frame)
            shadow = QColor(12, 12, 15, 185)
            for width, color in ((3.2, shadow), (1.4, QColor(style.ACCENT))):
                painter.setPen(QPen(color, width))
                painter.drawPolygon(self.outline)
                if 'rotate' in self.handles:
                    painter.drawLine(self.stem, self.handles['rotate'])
            painter.setPen(QPen(shadow, 1.5))
            for key, handle in self.handles.items():
                turn = key == 'rotate'
                painter.setBrush(QColor(style.ACCENT if turn else '#fff8f4'))
                r = 6 if turn else 4.8
                painter.drawEllipse(handle, r, r)


class Drag:
    """Derive every update from the initial pose, never the last mouse event."""
    def __init__(self, placement, mode, pos):
        self.placement, self.mode, self.start = placement, mode, pos
        self.value = None

    def update(self, event, threshold=1):
        pos = event.position()
        if self.value is None and (pos-self.start).manhattanLength() < threshold:
            return
        place = self.placement
        value = rug.drag(place.clip, self.mode, place.uv(self.start), place.uv(pos))
        if self.mode == 'rotate' and event.modifiers() & Qt.ShiftModifier:
            value['angle'] = round(value['angle']/15)*15
        if value != self.value:
            self.value = value
            return value


class FloorOutline:
    """The visible floor is fixed in the source photo, independent of rug pose."""
    def __init__(self, clip, frame):
        self.key = rug.key_for(clip)
        self.frame = QRectF(frame)
        self.mirror = clip.get('mirror',False)
        self.custom = rug.state(clip).get('cutoff',())
        self.points = self.custom or rug.default_cutoff(self.key)
        self.path = QPolygonF([self.screen(x,y) for x,y in self.points])
        inner = self.frame.adjusted(5,5,-5,-5)
        self.grips = [QPointF(max(inner.left(),min(p.x(),inner.right())),
                              max(inner.top(),min(p.y(),inner.bottom()))) for p in self.path]

    def screen(self,x,y):
        return self.frame.topLeft()+QPointF((640-x if self.mirror else x)*self.frame.width()/640,
                                           y*self.frame.height()/360)

    def delta(self,offset):
        return ((-640 if self.mirror else 640)*offset.x()/self.frame.width(),
                360*offset.y()/self.frame.height())

    def hit(self,pos):
        point = min(range(len(self.grips)),key=lambda i:(pos-self.grips[i]).manhattanLength())
        if (pos-self.grips[point]).manhattanLength()<=12:
            return point
        for i,a in enumerate(self.path):
            d = self.path[(i+1)%len(self.points)]-a
            fraction = QPointF.dotProduct(pos-a,d)/max(.001,QPointF.dotProduct(d,d))
            if 0<fraction<1 and (pos-a-d*fraction).manhattanLength()<=8:
                return ('edge',i,fraction)
        if self.path.containsPoint(pos,Qt.OddEvenFill):
            return 'move'

    def moved(self,index,dx,dy):
        points = list(self.points)
        low = rug.floor_top(self.key)
        if index=='move':
            dy = max(dy,low-min(p[1] for p in points))
            points = [(x+dx,y+dy) for x,y in points]
        else:
            x,y = points[index]
            points[index] = max(0,min(640,x+dx)),max(low,min(360,y+dy))
        return points

    def draw(self,widget,selected):
        with QPainter(widget) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setClipRect(self.frame)
            p.translate(self.frame.topRight() if self.mirror else self.frame.topLeft())
            p.scale((-1 if self.mirror else 1)*self.frame.width()/640,self.frame.height()/360)
            p.fillPath(rug._mask(self.key,self.custom),QColor(255,202,125,32))
            p.resetTransform()
            shadow = QColor(10,10,16,200)
            for width,ink in ((3.2,shadow),(1.55,QColor(style.ACCENT))):
                p.setPen(QPen(ink,width))
                p.drawPolygon(self.path)
            p.setPen(QPen(shadow,1.5))
            for i,grip in enumerate(self.grips):
                p.setBrush(QColor(style.ACCENT if i==selected else '#fff9ec'))
                radius = 6 if i==selected else 4.4
                p.drawEllipse(grip,radius,radius)


class RugCanvas(player.Monitor):
    def __init__(self, dialog):
        super().__init__()
        self.dialog = dialog
        self.drag = self.selected = None
        self.setAccessibleName('Rug placement')
        self.setAccessibleDescription('Drag the rug or use arrow keys to move. Drag corners to resize and the gold handle to rotate.')
        self.setMinimumSize(355, 210)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    def placement(self):
        return Placement(self.dialog.clip, self.picture_rect())

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.dialog.cut_edit.isChecked() and not self.picture_rect().isEmpty():
            self.outline().draw(self,self.selected)
        elif self.dialog.guides.isChecked():
            self.placement().draw(self)

    def outline(self):
        return FloorOutline(self.dialog.clip,self.picture_rect())

    def reshape(self,points,group=None):
        key = rug.key_for(self.dialog.clip)
        valid = rug.cutoff(key,points)
        if valid:
            state = dict(rug.state(self.dialog.clip),cutoff=valid)
            self.dialog.change(state,group)
            return True
        return False

    def remove_point(self):
        points = list(self.outline().points)
        if self.selected is None or len(points)<=3:
            return
        points.pop(self.selected)
        self.selected = None
        self.reshape(points)
        self.dialog.sync()

    def press_outline(self,event):
        shape = self.outline()
        mode = shape.hit(event.position())
        group = object()
        self.selected = None
        if isinstance(mode,tuple):
            _,i,t = mode
            points = list(shape.points)
            a,b = points[i],points[(i+1)%len(points)]
            points.insert(i+1,tuple(x+t*(y-x) for x,y in zip(a,b)))
            if not self.reshape(points,group):
                return
            mode,shape = i+1,self.outline()
        if isinstance(mode,int):
            self.selected = mode
        if mode is not None:
            self.drag = shape,mode,event.position(),group
        self.dialog.sync()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        if self.dialog.cut_edit.isChecked():
            if not self.picture_rect().isEmpty():
                self.press_outline(event)
            return
        place = self.placement()
        mode = place.hit(event.position(), self.dialog.guides.isChecked())
        if mode is not None:
            self.drag = Drag(place, mode, event.position())
            self.dialog.guides.setChecked(True)

    def mouseMoveEvent(self, event):
        if self.dialog.cut_edit.isChecked():
            if self.drag:
                shape,mode,start,group = self.drag
                offset = event.position()-start
                if offset.manhattanLength() or self.dialog.group is group:
                    self.reshape(shape.moved(mode,*shape.delta(offset)),group)
            elif not self.picture_rect().isEmpty():
                mode = self.outline().hit(event.position())
                self.setCursor(Qt.CrossCursor if isinstance(mode,tuple) else
                               Qt.SizeAllCursor if mode is not None else Qt.ArrowCursor)
            return
        if self.drag:
            value = self.drag.update(event)
            if value is not None:
                self.dialog.change(value, self.drag)
        else:
            place = self.placement()
            mode = place.hit(event.position(), self.dialog.guides.isChecked())
            self.setCursor(place.cursor(mode))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.drag:
            self.mouseMoveEvent(event)
            self.drag = None

    def keyPressEvent(self, event):
        directions = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
        clip = self.dialog.clip
        if self.dialog.cut_edit.isChecked():
            if event.key() in directions:
                dx,dy = directions[event.key()]
                step = 8 if event.modifiers() & Qt.ShiftModifier else 1
                index = self.selected if self.selected is not None else 'move'
                self.reshape(self.outline().moved(index,(-dx if clip.get('mirror') else dx)*step,dy*step))
            elif event.key() in (Qt.Key_Delete,Qt.Key_Backspace):
                self.remove_point()
            elif event.key()==Qt.Key_Escape:
                self.dialog.cut_edit.setChecked(False)
            else:
                super().keyPressEvent(event)
            return
        if event.key() in directions and rug.state(clip)['enabled']:
            step = 8 if event.modifiers() & Qt.ShiftModifier else 1
            x, y = directions[event.key()]
            a, b = rug.center(clip)
            self.dialog.change(rug.drag(clip, 'move', (a,b), (a+x*step/640, b+y*step/360)))
        elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.dialog.edit(enabled=False)
        else:
            super().keyPressEvent(event)


class RugDialog(QDialog):
    """Edit an isolated room copy. Apply returns only this clip's rug data."""
    def __init__(self, parent, project, index, seconds):
        super().__init__(parent)
        from hearth_ui import Choices
        self.clip = deepcopy(project['clips'][index])
        start = self.clip['start']
        self.seconds = seconds if start <= seconds < start+self.clip['duration'] else start
        self.layers = [] if project.get('mix', {}).get('T1', {}).get('off') else [
            deepcopy(c) for c in project['clips'] if c.get('track') == 'T1'
            and not c.get('hidden') and c['start'] <= self.seconds < c['start']+c['duration']]
        self.wind = deepcopy(project.get('wind'))
        self.history, self.future = [], []
        self.group = self.job = self.backdrop = None
        self.closed = False
        self.setWindowTitle('Rugs and carpets  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)
        head, bar = style.box(True, gap=10)
        root.addWidget(head)
        bar.addWidget(style.label('Rugs and carpets', 'head'))
        bar.addWidget(style.label(self.clip.get('name', ''), 'muted'), 1)
        self.undo_button = style.tool('undo', 'Undo rug edit', self.undo)
        self.redo_button = style.tool('redo', 'Redo rug edit', self.redo)
        bar.addWidget(self.undo_button)
        bar.addWidget(self.redo_button)
        self.reset = style.button('Reset placement', lambda: self.change(rug.reset(self.clip)),
                                  'flat', tip='Restore the room’s size, position and angle. Keep this design.')
        bar.addWidget(self.reset)
        body, columns = style.box(True, gap=12)
        root.addWidget(body, 1)
        panel, left = style.box(margin=10, gap=8, style='panel')
        columns.addWidget(panel)
        left.addWidget(style.label('DESIGN', 'section'))
        home = rug.original(rug.key_for(self.clip))
        designs = {home: 'Scene original'} if home else {}
        designs.update((k, name) for k, name in rug.DESIGNS.items() if k != home)
        self.search = QLineEdit()
        self.search.setAccessibleName('Search rug designs')
        self.search.setPlaceholderText('Search designs or rooms')
        self.search.setClearButtonEnabled(True)
        left.addWidget(self.search)
        self.designs = Choices('Rug design', designs)
        self.designs.setFixedWidth(270)
        self.designs.setIconSize(QSize(60, 40))
        self.designs.setMinimumHeight(118)
        # A starter and its background can have different names, e.g.
        # First snow in Kyoto and Autumn ryokan share the same textile.
        import scene_recipes
        import starter_details
        aliases = {}
        for card in scene_recipes.catalog():
            mix = card.mix
            textile = starter_details.RUGS.get(mix.slug or mix.key)
            design = textile[0] if textile else rug.original(mix.key)
            if design:
                aliases.setdefault(design, []).append(card.name)
        for i, (key, label) in enumerate(designs.items()):
            source = key.removeprefix('scene_')
            scene = scenery.BY_KEY.get(source)
            names = (label, rug.DESIGNS[key], scene.name if scene else '', *aliases.get(key, ()))
            self.designs.item(i).setToolTip(' · '.join(dict.fromkeys(filter(None, names))))
        self.search.textChanged.connect(self.filter_designs)
        left.addWidget(self.designs, 1)
        self.designs.currentItemChanged.connect(self.choose)
        self.designs.itemClicked.connect(self.choose)
        materials, line = style.box(True, gap=8)
        line.addWidget(style.label('Material', 'muted'))
        self.material = style.combo([])
        self.material.setAccessibleName('Rug material')
        for key, label in rug.MATERIALS.items():
            self.material.addItem(label, key)
        self.material.activated.connect(lambda i: self.edit(material=self.material.itemData(i), enabled=True))
        line.addWidget(self.material, 1)
        left.addWidget(materials)
        left.addWidget(style.label('COLOR', 'section'))
        palette, line = style.box(True, gap=5)
        self.colors = {}
        for key, title in (('', 'Original'), ('#a13d32', 'Madder'), ('#be9253', 'Wheat'),
                           ('#75866c', 'Sage'), ('#425b77', 'Indigo'), ('#595158', 'Slate')):
            button = style.button('↺' if not key else '', lambda k=key: self.edit(color=k, enabled=True),
                                  tip=title if key else 'Restore the original colors')
            button.setFixedSize(26, 26)
            button.setCheckable(True)
            button.setAccessibleName(title)
            button.setStyleSheet('QPushButton {padding:0;border-radius:13px;background:'+(key or '#292c31')+
                                 ';border:2px solid #34363b;} QPushButton:hover {border-color:#baa284;}'
                                 ' QPushButton:checked {border:2px solid #ffdfb3;}')
            self.colors[key] = button
            line.addWidget(button)
        self.custom = style.tool('color', 'Choose a custom rug color', self.pick_color)
        line.addWidget(self.custom)
        left.addWidget(palette)
        left.addWidget(style.line())
        left.addWidget(style.label('PLACEMENT', 'section'))
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setColumnStretch(1, 1)
        left.addLayout(grid)
        self.fields = {}
        for i, (key, text) in enumerate((('width','Width'), ('depth','Depth'), ('angle','Rotation'))):
            field = (style.spin(-180, 180, 0, 1, 1, '°') if key == 'angle'
                     else style.spin(35, 200, 100, 2, 1, '%'))
            field.setAccessibleName('Rug '+text.lower())
            field.valueChanged.connect(lambda v, k=key: self.edit(**{k: v if k == 'angle' else v/100}))
            self.fields[key] = field
            grid.addWidget(style.label(text, 'muted'), i, 0)
            grid.addWidget(field, i, 1)
        self.toggle = style.button('', lambda: self.edit(enabled=not rug.state(self.clip)['enabled']), 'ai')
        left.addWidget(self.toggle)
        panel, right = style.box(gap=8)
        columns.addWidget(panel, 1)
        row, line = style.box(True,gap=6)
        right.addWidget(row)
        self.cut_edit = QCheckBox('Edit rug cutoff')
        self.cut_edit.setToolTip('Show the visible floor outline and edit it independently of the rug.')
        line.addWidget(self.cut_edit)
        line.addStretch()
        self.cut_new = style.button('New outline',self.new_cutoff,'flat','plus',
                                    tip='Start with four points on the floor')
        self.cut_delete = style.tool('minus','Delete selected point',lambda:self.canvas.remove_point())
        self.cut_reset = style.button('Reset cutoff',self.reset_cutoff,'flat',
                                      tip='Restore the original visible floor for this photo')
        for control in (self.cut_new,self.cut_delete,self.cut_reset):
            line.addWidget(control)
        self.canvas = RugCanvas(self)
        self.cut_edit.toggled.connect(self.cut_mode)
        right.addWidget(self.canvas, 1)
        row, line = style.box(True, gap=8)
        right.addWidget(row)
        self.status = style.label('Preparing room…', 'hint')
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        line.addWidget(self.status, 1)
        self.guides = QCheckBox('Show handles')
        self.guides.setChecked(True)
        self.guides.toggled.connect(self.canvas.update)
        line.addWidget(self.guides)
        footer, bar = style.box(True, gap=10)
        root.addWidget(footer)
        hint = style.label('Drag to move  ·  Corners resize  ·  Gold handle rotates  ·  Shift snaps to 15°', 'hint')
        self.hint = hint
        self.move_hint = hint.text()
        hint.setWordWrap(True)
        bar.addWidget(hint, 1)
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        self.submit = style.button('Apply changes', self.accept, 'accent')
        bar.addWidget(self.submit)
        area = self.screen().availableGeometry()
        self.resize(min(1260, area.width()-24), min(750, area.height()-54))
        self.sync()
        self.canvas.setFocus()
        self.loader = style.Job(lambda job: {k: rug.swatch(k) for k in rug.DESIGNS if not job.cancel})
        self.loader.start(self.icons_ready, lambda _: None)
        self.preview()

    def icons_ready(self, icons):
        if self.closed:
            return
        for i in range(self.designs.count()):
            item = self.designs.item(i)
            image = icons.get(item.data(Qt.UserRole))
            if image and not image.isNull():
                item.setIcon(QIcon(QPixmap.fromImage(image)))

    def filter_designs(self, text):
        words = text.casefold().split()
        for i in range(self.designs.count()):
            item = self.designs.item(i)
            name = item.toolTip().casefold()
            item.setHidden(any(word not in name for word in words))

    def choose(self, item):
        if item:
            self.change(rug.select_design(self.clip, item.data(Qt.UserRole)))

    def pick_color(self):
        color = rug.state(self.clip)['color'] or '#a45e4a'
        chosen = QColorDialog.getColor(QColor(color), self, 'Rug color')
        if chosen.isValid():
            self.edit(color=chosen.name(), enabled=True)

    def cut_mode(self,editing):
        self.canvas.drag = self.canvas.selected = None
        self.canvas.setCursor(Qt.ArrowCursor)
        self.hint.setText('Drag inside to move  ·  Drag points to reshape  ·  Click an edge to add a point  ·  Delete removes a point'
                          if editing else self.move_hint)
        self.sync()
        self.canvas.setFocus()

    def new_cutoff(self):
        self.cut_edit.setChecked(True)
        key = rug.key_for(self.clip)
        x,y = zip(*rug.default_cutoff(key))
        left,right = max(16,min(x)), min(624,max(x))
        top = max(rug.floor_top(key)+8,min(y))
        self.canvas.selected = None
        self.canvas.reshape(((left,top),(right,top),(right,354),(left,354)))
        self.canvas.setFocus()

    def reset_cutoff(self):
        self.canvas.selected = None
        state = rug.state(self.clip)
        state.pop('cutoff',None)
        self.change(state)
        self.canvas.setFocus()

    def sync(self):
        state = rug.state(self.clip)
        enabled = state['enabled']
        self.undo_button.setEnabled(bool(self.history))
        self.redo_button.setEnabled(bool(self.future))
        self.designs.select(state['design'])
        self.material.setCurrentIndex(self.material.findData(state['material']))
        for key, button in self.colors.items():
            button.setChecked(key == state['color'])
        custom = state['color'] if state['color'] not in self.colors else ''
        self.custom.setStyleSheet('background:'+custom+';border:2px solid #ffdfb3;' if custom else '')
        for key, field in self.fields.items():
            field.setEnabled(enabled)
            with QSignalBlocker(field):
                field.setValue(state[key] if key == 'angle' else 100*state[key])
        if enabled:
            action, tip = 'Remove rug', 'Show the bare floor. Keep this rug’s design and placement for later.'
        elif 'rug' in self.clip:
            action, tip = 'Add rug back', 'Restore the last rug with its saved design, size, position and angle.'
        else:
            action, tip = 'Add rug', 'Place the selected design on the floor.'
        self.toggle.setText(action)
        self.toggle.setToolTip(tip)
        self.toggle.setIcon(style.icon('bin' if enabled else 'plus', style.ACCENT))
        editing = self.cut_edit.isChecked()
        self.guides.setEnabled(enabled and not editing)
        self.cut_reset.setEnabled('cutoff' in state)
        self.cut_delete.setEnabled(editing and self.canvas.selected is not None
                                   and len(self.canvas.outline().points)>3)
        self.canvas.update()

    def edit(self, **fields):
        # Appearance and visibility changes must preserve the exact saved pose,
        # even for a small rug at the edge of the visible floor.
        state = dict(rug.state(self.clip), **fields)
        if self.fields.keys() & fields.keys():
            state = rug.constrain(self.clip, state)
        self.change(state)

    def change(self, value, group=None):
        if value == rug.state(self.clip):
            self.sync()
            return
        if group is None or self.group is not group:
            self.history.append(self.clip)
            del self.history[:-80]
        self.group = group
        self.future.clear()
        self.clip = dict(self.clip, rug=value)
        self.sync()
        self.preview()

    def restore(self, source, target):
        if source:
            self.group = self.canvas.drag = self.canvas.selected = None
            target.append(self.clip)
            self.clip = source.pop()
            self.sync()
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
        # Keep one worker in flight. Repaint the latest state from the same
        # clean plate, so moving the rug can never leave a previous copy.
        if self.closed or self.job:
            return
        base = self.clip
        layers, wind, seconds, backdrop = self.layers, self.wind, self.seconds, self.backdrop

        def render(job):
            from scene_overlay import paint_layers
            from scene_ui import _plate
            image = backdrop
            if image is None:
                spec = scenery.spec_for(base)
                key = rug.key_for(base)
                if isinstance(key,Path):
                    reader = QImageReader(str(key))
                    if not reader.size().isEmpty():
                        reader.setScaledSize(reader.size().scaled(1152,960,Qt.KeepAspectRatio))
                    image = reader.read()
                elif spec:
                    image = _plate(spec.path, 1152)
                else:
                    key = rug.key_for(base)
                    image = _plate(behavior.ART/(key+'.png'), 1152)
                    if isinstance(base.get('window'), dict):
                        # A custom view remains visible even when the active
                        # clip is a weather loop, not the original room PNG.
                        import weather
                        settings = {k: v for k, v in base['window'].items()
                                    if k in (*weather.DEFAULTS, 'aurora', 'aurora_strength', 'aurora_colors',
                                             'view_zoom', 'view_x', 'view_y')}
                        try:
                            image = weather.compose(key, **settings, still=True, cancelled=lambda: job.cancel)
                        except (OSError, RuntimeError, ValueError):
                            pass
                settings = scenery.settings(base)
                if spec and (settings['view'] != 'original' or scenery.weather_active(settings)
                             or settings['strength'] or settings['atmosphere'] or 'tub_finish' in settings
                             or settings.get('aurora') and settings['aurora_strength']):
                    import scenery_native
                    view = scenery_native.Preview(image, spec.index, settings['seed'], settings['view'])
                    t = base.get('offset', 0) + (seconds-base['start'])*base.get('speed', 1)
                    image = view.frame(t, settings['strength'], settings['atmosphere'], settings['mode'],
                                       settings['weather'], settings['intensity'], settings.get('aurora',0),
                                       settings.get('aurora_strength',.72), framing=settings,
                                       foreground_masks=base.get('foreground_masks'),
                                       mirror=bool(base.get('mirror')))
                if base.get('mirror'):
                    image = image.mirrored(True, False)
            if image.isNull():
                raise ValueError('Could not open this room.')
            room = dict(base, hidden=False, motion='None', zoom=1, rug=rug.state(base))
            result = paint_layers(image, [room, *layers], seconds, wind, room)
            return image, result

        def shown(images):
            if self.closed:
                return
            self.job = None
            self.backdrop, result = images
            self.canvas.draw(result)
            if self.clip is not base:
                self.preview()
            elif rug.state(base)['enabled']:
                self.status.setText('Room preview')
            elif 'rug' in base:
                self.status.setText('Bare floor  ·  Add the rug back in its last position or choose another design.')
            else:
                self.status.setText('Bare floor  ·  Choose a design to add a rug.')

        def failed(message):
            if not self.closed:
                self.job = None
                self.status.setText(message)
                self.status.setToolTip(message)
                if self.clip is not base:
                    self.preview()
        self.job = style.Job(render).start(shown, failed)

    def done(self, result):
        self.closed = True
        self.loader.cancel = True
        if self.job:
            self.job.cancel = True
        super().done(result)


def edit_rug(parent, project, index, seconds):
    """Keep clip timing, the layer stack and scene tags in the caller's transaction."""
    dialog = RugDialog(parent, project, index, seconds)
    try:
        if dialog.exec() and 'rug' in dialog.clip and dialog.clip != project['clips'][index]:
            result = dict(dialog.clip['rug'])
            if 'cutoff' in result:
                result['cutoff'] = [list(p) for p in result['cutoff']]
            return result
    finally:
        dialog.deleteLater()
