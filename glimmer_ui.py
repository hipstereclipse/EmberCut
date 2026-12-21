"""Choose which flames and bulbs in a still picture come alive, alone or in groups."""
from copy import deepcopy
import math
import time

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPen, QPolygonF, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QHBoxLayout, QListWidget,
                               QListWidgetItem, QScrollArea, QSizePolicy, QSlider, QVBoxLayout, QWidget)

import glimmer
import style

COLORS = dict(flame='#ff8a3d', bulb='#7ee07a', glow='#d78cff', torch='#ff5a36', pulse='#5ec8ff',
              blink='#ffd84a', chase='#4ae0c8', sparkle='#f4f0ff', faulty='#b8d06a')
SLIDERS = (('strength', 'Liveliness', 'How far each light strays from the picture'),
           ('draft', 'Draft', 'A shared current of air that leans flames together and makes them gutter'),
           ('twinkle', 'Twinkle', 'The share of bulbs that dim and recover now and then'),
           ('haze', 'Heat shimmer', 'Rising warm air that ripples the picture above large flames'))
CHARACTER = (('amount', 'Amount', 'How strongly the selected lights flicker, shimmer or breathe'),
             ('speed', 'Speed', 'The tempo of their flicker. Slower for a still room, faster for a lively flame'),
             ('sway', 'Sway', 'How far a flame leans, stretches and ripples. Bulbs and lamp glow ignore it'))
PREVIEW_WIDTH = 1280
STILL = '#8d8378'
# The Changes view: warm where the picture brightens, blue where it dims.
WARM, COOL = np.array((255, 168, 60), np.float32), np.array((70, 170, 255), np.float32)
TRACE_SECONDS, TRACE_LIGHTS = 6., 6
NOTE_SECONDS = 2.6


class FlickerTrace(QWidget):
    """How bright each traced light is over the last few seconds.

    The native filter computes brightness from the clock alone, so the whole
    trace redraws the moment a setting changes, with no history to wait for.
    """
    def __init__(self):
        super().__init__()
        self.preview = None
        self.traced = []          # (score row, colour, number)
        self.caption = ''
        self.clock = 0.
        self.setFixedHeight(92)
        self.setAccessibleName('Flicker trace')
        self.setToolTip('Brightness over the last six seconds. The dashed line is the picture as painted.')

    def level(self, value, mid, half):
        # A gentle curve, so a candle's few percent shows and a blink still fits.
        d = value - 1
        return mid - math.copysign(min(1., abs(d) / 1.2) ** .55, d) * half

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor('#14100d'))
        plot = QRectF(self.rect()).adjusted(10, 20, -70, -8)
        mid, half = plot.center().y(), plot.height() / 2
        p.setPen(QColor('#a89c8e'))
        p.drawText(QRectF(10, 2, self.width() - 20, 16), Qt.AlignLeft | Qt.AlignVCenter, self.caption)
        for value, text in ((1.5, 'brighter'), (1., 'as painted'), (.5, 'dimmer')):
            y = self.level(value, mid, half)
            pen = QPen(QColor('#5a4d42' if value == 1 else '#2e2721'), 1, Qt.DashLine if value == 1 else Qt.SolidLine)
            p.setPen(pen)
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor('#7d7064'))
            p.drawText(QRectF(plot.right() + 6, y - 8, 64, 16), Qt.AlignLeft | Qt.AlignVCenter, text)
        if self.preview is None or not self.traced:
            return
        samples = max(40, min(220, int(plot.width() / 3)))
        lines = [QPolygonF() for _ in self.traced]
        for i in range(samples):
            t = self.clock - TRACE_SECONDS * (1 - i / (samples - 1))
            levels = self.preview.levels(t)
            x = plot.left() + plot.width() * i / (samples - 1)
            for line, (row, _, _) in zip(lines, self.traced):
                if row < len(levels):
                    line.append(QPointF(x, self.level(levels[row], mid, half)))
        for line, (_, colour, _) in zip(lines, self.traced):
            if line.isEmpty():
                continue
            p.setPen(QPen(QColor(colour), 1.6))
            p.drawPolyline(line)
            p.setBrush(QColor(colour))
            p.drawEllipse(line.last(), 2.6, 2.6)
            p.setBrush(Qt.NoBrush)


class LightCanvas(QWidget):
    """The animated picture with a ring on every light found or added.

    Click a ring to select it. Shift or Ctrl adds to the selection, and a drag
    across empty picture selects every light in the box. While adding, each
    click places a light and a drag sets its size.
    """
    picked = Signal(str, bool)
    boxed = Signal(QRectF, bool)
    placed = Signal(float, float, float)

    def __init__(self):
        super().__init__()
        self.frame = None
        self.lights = []
        self.selected = set()
        self.markers = True
        self.adding = False
        self.closeup = True
        self.press = self.drag = None
        # A short pulse on the rings of lights that just changed, and a note.
        self.flashed, self.flash_at = set(), -10.
        self.note, self.note_at = '', -10.
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMinimumSize(420, 236)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def area(self):
        if self.frame is None or self.frame.isNull():
            return QRectF(self.rect())
        scale = min(self.width() / self.frame.width(), self.height() / self.frame.height())
        w, h = self.frame.width() * scale, self.frame.height() * scale
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def spot(self, light):
        r = self.area()
        return QPointF(r.x() + light['x'] * r.width(), r.y() + light['y'] * r.height())

    def normal(self, pos):
        r = self.area()
        return (pos.x() - r.x()) / r.width(), (pos.y() - r.y()) / r.height()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor('#100c09'))
        r = self.area()
        if self.frame is not None:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(r, self.frame)
        if self.markers:
            for light in self.lights:
                self.ring(p, light, r)
        self.loupe(p, r)
        self.notice(p, r)
        if self.press is not None and self.drag is not None:
            if self.adding:
                radius = math.hypot(self.drag.x() - self.press.x(), self.drag.y() - self.press.y())
                p.setPen(QPen(QColor('#fff4e0'), 1.4, Qt.DashLine))
                p.drawEllipse(self.press, max(4., radius * .55), max(6., radius))
            else:
                p.setPen(QPen(QColor('#fff4e0'), 1, Qt.DashLine))
                p.setBrush(QColor(255, 244, 224, 28))
                p.drawRect(QRectF(self.press, self.drag).normalized())

    def ring(self, p, light, r):
        c = self.spot(light)
        color = QColor(COLORS[light['kind']] if light['on'] else STILL)
        radius = max(5., light['h'] * r.height() * .75)
        selected = light['id'] in self.selected
        pen = QPen(color, 2.4 if selected else 1.4)
        if not light['on']:
            pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, radius * .8 + 3, radius + 3)
        if selected:
            p.setPen(QPen(QColor('#fff4e0'), 1))
            p.drawEllipse(c, radius * .8 + 6.5, radius + 6.5)
        if light['group']:
            p.setPen(QColor('#fff4e0'))
            p.drawText(QPointF(c.x() + radius * .8 + 6, c.y() - radius - 2), str(light['group']))
        age = time.monotonic() - self.flash_at
        if light['id'] in self.flashed and age < .9:
            # An expanding ring says: this light just changed.
            grow = 4 + 26 * age
            glow = QColor(color)
            glow.setAlphaF(max(0., 1 - age / .9))
            p.setPen(QPen(glow, 2.2))
            p.drawEllipse(c, radius * .8 + grow, radius + grow)

    def flash(self, ids, note=''):
        self.flashed, self.flash_at = set(ids), time.monotonic()
        if note:
            self.note, self.note_at = note, self.flash_at
        self.update()

    def notice(self, p, r):
        age = time.monotonic() - self.note_at
        if not self.note or age > NOTE_SECONDS:
            return
        fade = min(1., (NOTE_SECONDS - age) / .6)
        metrics = p.fontMetrics()
        box = QRectF(r.left() + 12, r.top() + 12, metrics.horizontalAdvance(self.note) + 24, metrics.height() + 12)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(16, 12, 9, int(215 * fade)))
        p.drawRoundedRect(box, 8, 8)
        text = QColor('#ffdcb8')
        text.setAlphaF(fade)
        p.setPen(text)
        p.drawText(box, Qt.AlignCenter, self.note)
        p.setBrush(Qt.NoBrush)

    def loupe(self, p, r):
        """Magnify the selected lights in a corner, so small flames show their motion."""
        chosen = [l for l in self.lights if l['id'] in self.selected]
        if not self.closeup or not chosen or self.frame is None or self.frame.isNull():
            return
        fw, fh = self.frame.width(), self.frame.height()
        scale = r.width() / fw
        lw = min(r.width() * .36, 420.)
        lh = lw * .75

        def fit(group):
            x0 = y0 = math.inf
            x1 = y1 = -math.inf
            for l in group:
                reach = max(l['h'] * fh * 1.4, fh * .03)
                x0, x1 = min(x0, l['x'] * fw - reach), max(x1, l['x'] * fw + reach)
                y0, y1 = min(y0, l['y'] * fh - reach), max(y1, l['y'] * fh + reach)
            # Fit the lights, but never magnify more than eight times.
            sw = max(x1 - x0, (y1 - y0) * lw / lh, lw / (8 * scale))
            return x0, y0, x1, y1, sw, lw / (sw * scale)
        x0, y0, x1, y1, sw, zoom = fit(chosen)
        if zoom < 2 and len(chosen) > 1:
            # Lights across the room: magnify the first of them.
            x0, y0, x1, y1, sw, zoom = fit(chosen[:1])
        sh = sw * lh / lw
        if zoom < 1.4 or sw > fw or sh > fh:
            return
        sx = min(max(0., (x0 + x1 - sw) / 2), fw - sw)
        sy = min(max(0., (y0 + y1 - sh) / 2), fh - sh)
        shown = QRectF(r.x() + sx * scale, r.y() + sy * scale, sw * scale, sh * scale)
        # The first corner that leaves the selection itself in view.
        margin = 10
        for cx, cy in ((1, 1), (0, 1), (1, 0), (0, 0)):
            box = QRectF(r.left() + margin if not cx else r.right() - margin - lw,
                         r.top() + margin if not cy else r.bottom() - margin - lh, lw, lh)
            if not box.intersects(shown):
                break
        p.setPen(QPen(QColor(255, 244, 224, 150), 1, Qt.DashLine))
        p.drawRect(shown)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        p.drawRoundedRect(box.adjusted(-3, -3, 3, 3), 6, 6)
        p.setBrush(Qt.NoBrush)
        p.drawImage(box, self.frame, QRectF(sx, sy, sw, sh))
        p.setPen(QPen(QColor('#fff4e0'), 1.2))
        p.drawRect(box)
        tag = f'Close-up  ×{zoom:.1f}'
        width = p.fontMetrics().horizontalAdvance(tag) + 14
        p.fillRect(QRectF(box.left(), box.top(), width, 20), QColor(16, 12, 9, 200))
        p.setPen(QColor('#ffdcb8'))
        p.drawText(QRectF(box.left(), box.top(), width, 20), Qt.AlignCenter, tag)

    def nearest(self, pos):
        best, distance = None, 16.
        for light in self.lights:
            c = self.spot(light)
            d = math.hypot(c.x() - pos.x(), c.y() - pos.y())
            if d < distance:
                best, distance = light, d
        return best

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self.press is not None:
            self.drag = pos
            self.update()
            return
        hit = None if self.adding else self.nearest(pos)
        self.setCursor(Qt.CrossCursor if self.adding else Qt.PointingHandCursor if hit else Qt.ArrowCursor)
        self.setToolTip(f"{glimmer.NAMES[hit['kind']]}  ·  {'animated' if hit['on'] else 'still'}" if hit else '')

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = event.position()
        extend = bool(event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier))
        hit = None if self.adding else self.nearest(pos)
        if hit:
            self.picked.emit(hit['id'], extend)
            return
        if self.adding and not self.area().contains(pos):
            return
        self.press, self.drag = pos, None

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self.press is None:
            return
        start, end = self.press, self.drag
        self.press = self.drag = None
        moved = end is not None and math.hypot(end.x() - start.x(), end.y() - start.y()) > 4
        if self.adding:
            x, y = self.normal(start)
            # A drag sets the height of the light; a click measures it.
            size = 2 * math.hypot(end.x() - start.x(), end.y() - start.y()) / self.area().height() if moved else 0.
            self.placed.emit(x, y, size)
        else:
            extend = bool(event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier))
            if moved:
                (x0, y0), (x1, y1) = self.normal(start), self.normal(end)
                self.boxed.emit(QRectF(QPointF(x0, y0), QPointF(x1, y1)).normalized(), extend)
            elif not extend:
                self.boxed.emit(QRectF(), False)
        self.update()


class GlimmerDialog(QDialog):
    def __init__(self, parent, project, index, seconds=0.):
        super().__init__(parent)
        self.setWindowTitle('Living lights  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.clip = deepcopy(project['clips'][index])
        self.data = glimmer.settings(self.clip)
        self.enabled = self.data.pop('on')
        source = QImage(str(self.clip.get('path', '')))
        if source.width() > PREVIEW_WIDTH:
            source = source.scaledToWidth(PREVIEW_WIDTH, Qt.SmoothTransformation)
        self.image = source.convertToFormat(QImage.Format_RGBA8888)
        self.prepare_changes()
        self.preview = None
        self.drawn = []
        self.items, self.found = [], {}
        self.selected = set()
        self.began = time.monotonic()
        self.timer = QTimer(self, interval=33)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.build()
        self.refresh()
        area = self.screen().availableGeometry()
        self.resize(min(1260, area.width() - 28), min(800, area.height() - 58))
        self.timer.start()

    # ------------------------------------------------------------ layout
    def build(self):
        # A selection where only some lights are animated or in step shows a dash.
        self.setStyleSheet('QCheckBox::indicator:indeterminate {border-color:#ffb779;background:qlineargradient('
                           'x1:0,y1:0,x2:0,y2:1,stop:0 #111318,stop:.4 #111318,stop:.41 #ffb779,'
                           'stop:.6 #ffb779,stop:.61 #111318,stop:1 #111318);}')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)
        top, header = style.box(True, gap=10)
        header.addWidget(style.label('Living lights', 'head'))
        name = style.label(self.clip.get('name', ''), 'badge')
        name.setTextFormat(Qt.PlainText)
        name.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        header.addWidget(name)
        header.addStretch()
        self.enable = QCheckBox('Animate the lights in this picture')
        self.enable.setChecked(self.enabled)
        self.enable.toggled.connect(self.toggle_all)
        header.addWidget(self.enable)
        layout.addWidget(top)

        main = QHBoxLayout()
        main.setSpacing(12)
        layout.addLayout(main, 1)
        left, body = style.box(margin=12, gap=8, style='panel')
        main.addWidget(left, 1)
        head, bar = style.box(True)
        self.status = style.label('', 'hint')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.status, 1)
        self.add = style.button('Add lights', style='flat', symbol='plus',
                                tip='Click each flame or bulb the search missed. Drag to set its size. Esc to finish.')
        self.add.setCheckable(True)
        self.add.toggled.connect(self.adding)
        bar.addWidget(self.add)
        self.compare = style.button('Original', style='flat', symbol='eye',
                                    tip='Hold the picture still to compare')
        self.compare.setCheckable(True)
        bar.addWidget(self.compare)
        self.changes = style.button('Changes', style='flat', symbol='spark',
                                    tip='Show only what the animation changes: warm where the picture '
                                        'brightens, blue where it dims')
        self.changes.setCheckable(True)
        bar.addWidget(self.changes)
        # Original and Changes are two ways to look; one at a time.
        self.compare.toggled.connect(lambda on: on and self.changes.setChecked(False))
        self.changes.toggled.connect(self.show_changes)
        self.zoom = style.button('Close-up', style='flat', symbol='search',
                                 tip='Magnify the selected lights in a corner of the preview')
        self.zoom.setCheckable(True)
        self.zoom.setChecked(True)
        self.zoom.toggled.connect(self.closeup)
        bar.addWidget(self.zoom)
        self.show_markers = style.button('Markers', style='flat', symbol='marker',
                                         tip='Show or hide a ring around each light')
        self.show_markers.setCheckable(True)
        self.show_markers.setChecked(True)
        self.show_markers.toggled.connect(self.markers)
        bar.addWidget(self.show_markers)
        body.addWidget(head)
        self.canvas = LightCanvas()
        self.canvas.picked.connect(self.pick)
        self.canvas.boxed.connect(self.box)
        self.canvas.placed.connect(self.place)
        body.addWidget(self.canvas, 1)
        self.trace = FlickerTrace()
        body.addWidget(self.trace)
        legend, bar = style.box(True, gap=14)
        self.legend = {}
        for kind in glimmer.KINDS:
            mark = style.label(f'◯  {glimmer.NAMES[kind]}', 'hint')
            mark.setStyleSheet(f'color:{COLORS[kind]};')
            mark.setToolTip(glimmer.HINTS[kind])
            bar.addWidget(mark)
            self.legend[kind] = mark
        still = style.label('┅  Still', 'hint')
        still.setToolTip('Found, but left as painted. Select it and turn on Animate.')
        bar.addWidget(still)
        bar.addStretch()
        self.help = style.label('', 'hint')
        bar.addWidget(self.help)
        body.addWidget(legend)

        side = QWidget()
        side.setFixedWidth(340)
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(side)
        scroll.setFixedWidth(354)
        main.addWidget(scroll)

        column.addWidget(style.label('WHOLE PICTURE', 'section'))
        item, row = style.box(True, gap=4)
        label = style.label('Intensity', 'muted')
        label.setFixedWidth(88)
        label.setToolTip('Quick choices for Liveliness')
        row.addWidget(label)
        self.presets = {}
        for name, value in glimmer.INTENSITIES:
            button = style.button(name, lambda _=False, v=value: self.sliders['strength'].setValue(round(v * 100)),
                                  'flat', tip=f'Liveliness {round(value * 100)}%')
            button.setCheckable(True)
            button.setStyleSheet('padding:4px 3px;')
            button.setMinimumWidth(button.fontMetrics().horizontalAdvance(name) + 12)
            row.addWidget(button, 1)
            self.presets[value] = button
        column.addWidget(item)
        self.sliders = {}
        for key, title, tip in SLIDERS:
            column.addWidget(self.slider(key, title, tip))
        column.addWidget(style.line())

        head, bar = style.box(True, gap=4)
        bar.addWidget(style.label('LIGHTS', 'section'))
        bar.addStretch()
        bar.addWidget(style.button('All', self.select_all, 'flat', tip='Select every light  ·  Ctrl+A'))
        bar.addWidget(style.button('Same kind', self.select_similar, 'flat',
                                   tip='Add every light of the same kind and about the same size'))
        bar.addWidget(style.button('Clear', lambda: self.choose(set()), 'flat', tip='Select nothing  ·  Esc'))
        column.addWidget(head)
        self.list = QListWidget()
        self.list.setMinimumHeight(150)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setAccessibleName('Lights in this picture')
        self.list.itemSelectionChanged.connect(self.listed)
        column.addWidget(self.list, 1)
        column.addWidget(style.button('Find again', self.reset, 'flat', 'loop',
                                      tip='Forget every edit to single lights and keep the added ones'))
        column.addWidget(style.line())

        self.heading = style.label('SELECTION', 'section')
        column.addWidget(self.heading)
        self.detail = style.label('', 'hint')
        self.detail.setWordWrap(True)
        column.addWidget(self.detail)
        self.animate = QCheckBox('Animate')
        self.animate.clicked.connect(self.toggle_animate)
        column.addWidget(self.animate)
        row, bar = style.box(True)
        label = style.label('Kind', 'muted')
        label.setFixedWidth(88)
        bar.addWidget(label)
        self.kind = style.combo([glimmer.NAMES[k] for k in glimmer.KINDS])
        self.kind.setPlaceholderText('Mixed')
        self.kind.setAccessibleName('Kind of light')
        for i, k in enumerate(glimmer.KINDS):
            self.kind.setItemData(i, glimmer.HINTS[k], Qt.ToolTipRole)
        self.kind.activated.connect(lambda i: self.apply('kind', glimmer.KINDS[i]))
        bar.addWidget(self.kind, 1)
        column.addWidget(row)
        self.character = {}
        for key, title, tip in CHARACTER:
            column.addWidget(self.trait(key, title, tip))
        self.step = QCheckBox('Flicker in step')
        self.step.setToolTip('Share one rhythm and one draft, like the candles of a chandelier')
        self.step.clicked.connect(self.toggle_step)
        column.addWidget(self.step)
        tools, bar = style.box(True, gap=4)
        self.restore = style.button('Restore', self.restore_found, 'flat', 'undo',
                                    tip='Return the selected found lights to what the search chose')
        bar.addWidget(self.restore)
        self.remove = style.button('Remove added', self.discard, 'flat', 'bin',
                                   tip='Delete the selected lights you added  ·  Delete')
        bar.addWidget(self.remove)
        bar.addStretch()
        column.addWidget(tools)
        column.addStretch()

        footer, bar = style.box(True, gap=10)
        tip = style.label('Edits apply to this clip in previews, stills and exports. Videos and animated '
                          'props keep their own motion.', 'hint')
        tip.setWordWrap(True)
        bar.addWidget(tip, 1)
        bar.addWidget(style.button('Cancel', self.reject, 'flat'))
        bar.addWidget(style.button('Apply living lights', self.accept, 'accent'))
        layout.addWidget(footer)

        QShortcut(QKeySequence.SelectAll, self, self.select_all)
        QShortcut(QKeySequence.Delete, self, self.discard)

    def slider(self, key, title, tip):
        item, row = style.box(True)
        label = style.label(title, 'muted')
        label.setFixedWidth(88)
        label.setToolTip(tip)
        row.addWidget(label)
        slider = QSlider(Qt.Horizontal)
        slider.setAccessibleName(title)
        slider.setToolTip(tip)
        _, low, high = glimmer.FIELDS[key]
        slider.setRange(round(low * 100), round(high * 100))
        slider.setValue(round(self.data[key] * 100))
        value = style.label(f'{slider.value()}%', 'time')
        value.setFixedWidth(46)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(slider, 1)
        row.addWidget(value)

        def edit(n):
            value.setText(f'{n}%')
            self.data[key] = n / 100
            self.rescore()
            if key == 'strength':
                self.sync_presets()
            self.canvas.flash([l['id'] for l in self.drawn], f'{title} {n}%' + self.reach(key))
        slider.valueChanged.connect(edit)
        self.sliders[key] = slider
        if key == 'strength' and hasattr(self, 'presets'):
            self.sync_presets()
        return item

    def trait(self, key, title, tip):
        """A slider that sets one characteristic on every selected light."""
        item, row = style.box(True)
        label = style.label(title, 'muted')
        label.setFixedWidth(88)
        label.setToolTip(tip)
        row.addWidget(label)
        slider = QSlider(Qt.Horizontal)
        slider.setAccessibleName(f'{title} for the selected lights')
        slider.setToolTip(tip)
        _, low, high = glimmer.LIGHT_FIELDS[key]
        slider.setRange(round(low * 100), round(high * 100))
        value = style.label('', 'time')
        value.setFixedWidth(54)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(slider, 1)
        row.addWidget(value)
        unit = '×' if key == 'speed' else '%'

        def text(n):
            value.setText(f'{n / 100:.2f}×' if unit == '×' else f'{n}%')

        def moved(n):
            text(n)
            # Dragging previews the change. Letting go records it in the list.
            self.apply(key, n / 100, quick=slider.isSliderDown())
        slider.valueChanged.connect(moved)
        slider.sliderReleased.connect(lambda: self.apply(key, slider.value() / 100))
        self.character[key] = slider, value, text
        return item

    # ------------------------------------------------------------- state
    def settings(self):
        """The clip's stored settings: only what differs from what was found."""
        data = deepcopy(self.data)
        data['on'] = self.enable.isChecked()
        data['lights'] = {k: v for k, v in data['lights'].items() if v}
        if not data['added']:
            data.pop('added')
        return data

    def merged(self, edits=True):
        settings = self.settings()
        if not edits:
            settings['lights'] = {}
        return glimmer.lights(dict(self.clip, glimmer=settings))

    def rescore(self):
        clip = dict(self.clip, glimmer=self.settings())
        old, self.preview = self.preview, None
        if old:
            old.close()
        self.drawn = glimmer.rows(clip) if self.enable.isChecked() else []
        try:
            if self.enable.isChecked() and not self.image.isNull():
                self.preview = glimmer.Preview(self.image, glimmer.score(clip, 0.))
        except (OSError, RuntimeError, ValueError) as error:
            self.status.setText(str(error))
        self.canvas.lights = self.items
        self.canvas.update()
        self.traced()

    def refresh(self):
        self.items = self.merged()
        self.found = {l['id']: l for l in self.merged(edits=False)}
        ids = {l['id'] for l in self.items}
        self.selected &= ids
        animated = sum(l['on'] for l in self.items)
        own = sum(1 for l in glimmer.detect(self.clip) if l['animated'])
        text = (f'{len(self.items)} lights  ·  {animated} animated' if self.items else
                'No flames or bulbs found. Use Add lights to place them.')
        if own:
            text += f'  ·  {own} already animated by this scene, left out'
        if any(l.get('electric') for l in self.items):
            text += '  ·  electric lamps start still'
        if not self.add.isChecked():
            self.status.setText(text)
        kinds = {l['kind'] for l in self.items} or set(glimmer.KINDS[:3])
        for kind, mark in self.legend.items():
            mark.setVisible(kind in kinds)
        scrolled = self.list.verticalScrollBar().value()
        with QSignalBlocker(self.list):
            self.list.clear()
            for i, light in enumerate(self.items):
                where = 'added' if light['added'] else f"{round(light['x'] * 100)}%, {round(light['y'] * 100)}%"
                group = f"  ·  in step {light['group']}" if light['group'] else ''
                item = QListWidgetItem(f"{i + 1:>2}  {glimmer.NAMES[light['kind']]}  ·  "
                                       f"{'animated' if light['on'] else 'still'}{group}  ·  {where}")
                item.setData(Qt.UserRole, light['id'])
                item.setForeground(QColor(COLORS[light['kind']] if light['on'] else STILL))
                self.list.addItem(item)
                item.setSelected(light['id'] in self.selected)
        self.list.verticalScrollBar().setValue(scrolled)
        self.rescore()
        self.show_selection()

    def chosen(self):
        return [l for l in self.items if l['id'] in self.selected]

    def show_selection(self):
        self.canvas.selected = self.selected
        lights = self.chosen()
        controls = [self.animate, self.kind, self.step, self.restore]
        controls += [slider for slider, _, _ in self.character.values()]
        for w in controls:
            w.setEnabled(bool(lights))
        self.remove.setEnabled(any(l['added'] for l in lights))
        self.help.setText('Click to add  ·  drag to size  ·  Esc to finish' if self.add.isChecked() else
                          'Warm: brighter or moved in  ·  blue: dimmer or moved away' if self.changes.isChecked()
                          else 'Shift-click or drag a box to select several')
        if not lights:
            self.heading.setText('SELECTION')
            self.detail.setText('Select lights in the picture or the list. Shift-click or drag a box '
                                'across the picture to select several and set them together.')
            for slider, value, text in self.character.values():
                with QSignalBlocker(slider):
                    slider.setValue(100)
                value.setText('')
            self.canvas.update()
            self.traced()
            return
        kinds = sorted({l['kind'] for l in lights}, key=glimmer.KINDS.index)
        if len(lights) == 1:
            light = lights[0]
            self.heading.setText(f'LIGHT {self.items.index(light) + 1}')
            note = glimmer.HINTS[light['kind']]
            if light.get('follow'):
                note = 'A reflection. It follows the flame beside it.'
            elif light.get('electric') and not light['added']:
                note = 'An electric lamp in this room. Animate it for a soft, steady glow.'
            self.detail.setText(note)
        else:
            self.heading.setText(f'{len(lights)} LIGHTS SELECTED')
            counts = ', '.join(self.count(sum(l['kind'] == k for l in lights), glimmer.NAMES[k].lower())
                               for k in kinds)
            self.detail.setText(f'{counts}. Changes below apply to all of them.')
        on = {l['on'] for l in lights}
        self.animate.setCheckState(Qt.Checked if on == {True} else Qt.Unchecked if on == {False}
                                   else Qt.PartiallyChecked)
        with QSignalBlocker(self.kind):
            self.kind.setCurrentIndex(glimmer.KINDS.index(kinds[0]) if len(kinds) == 1 else -1)
        for key, (slider, value, text) in self.character.items():
            values = [l[key] for l in lights]
            with QSignalBlocker(slider):
                slider.setValue(round(sum(values) / len(values) * 100))
            text(slider.value())
            if max(values) - min(values) > .005:
                value.setText('mixed')
        groups = {l['group'] for l in lights}
        self.step.setCheckState(Qt.Checked if len(groups) == 1 and 0 not in groups and len(lights) > 1
                                else Qt.Unchecked if groups == {0} else Qt.PartiallyChecked)
        self.step.setEnabled(len(lights) > 1 or groups != {0})
        self.canvas.update()
        self.traced()

    @staticmethod
    def count(n, name):
        if n == 1:
            return f'{n} {name}'
        return f'{n} {name}' + ('es' if name.endswith(('ch', 'sh', 's', 'x')) else 's')

    # ---------------------------------------------------------- selection
    def choose(self, ids):
        self.selected = set(ids)
        with QSignalBlocker(self.list):
            for i in range(self.list.count()):
                item = self.list.item(i)
                item.setSelected(item.data(Qt.UserRole) in self.selected)
        self.show_selection()

    def pick(self, key, extend):
        if extend:
            self.choose(self.selected ^ {key})
        else:
            self.choose({key})

    def box(self, rect, extend):
        inside = {l['id'] for l in self.items if rect.contains(QPointF(l['x'], l['y']))}
        self.choose((self.selected | inside) if extend else inside)

    def listed(self):
        self.selected = {item.data(Qt.UserRole) for item in self.list.selectedItems()}
        self.show_selection()

    def select_all(self):
        self.choose({l['id'] for l in self.items})

    def select_similar(self):
        lights = self.chosen()
        if not lights:
            return
        clip = dict(self.clip, glimmer=self.settings())
        found = set(self.selected)
        for light in lights:
            found.update(glimmer.similar(clip, light))
        self.choose(found)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.add.isChecked():
                self.add.setChecked(False)
                return
            if self.selected:
                self.choose(set())
                return
        super().keyPressEvent(event)

    # -------------------------------------------------------------- edits
    def set_field(self, key, field, value):
        """Store only a change from what the search chose for that light."""
        entry = self.data['lights'].setdefault(key, {})
        found = self.found.get(key)
        default = found[field] if found and field in found else (
            glimmer.LIGHT_FIELDS[field][0] if field in glimmer.LIGHT_FIELDS else None)
        if field == 'group' and not value:
            entry.pop('group', None)
        elif default is not None and value == default:
            entry.pop(field, None)
        else:
            entry[field] = value
        if not entry:
            self.data['lights'].pop(key)

    def apply(self, field, value, quick=False):
        if not self.selected:
            return
        for key in self.selected:
            self.set_field(key, field, value)
        if quick:
            # While a slider moves, update the moving preview only.
            self.items = self.merged()
            self.rescore()
        else:
            self.refresh()
        self.canvas.flash(self.selected, self.describe(field, value))

    def toggle_animate(self):
        lights = self.chosen()
        # From a mixed or still selection, animate them all; otherwise stop them all.
        self.apply('on', not all(l['on'] for l in lights))

    def toggle_step(self):
        lights = self.chosen()
        groups = {l['group'] for l in lights}
        if len(groups) == 1 and 0 not in groups:
            self.apply('group', 0)
            return
        used = {l['group'] for l in self.items}
        self.apply('group', next(n for n in range(1, glimmer.GROUPS + 1) if n not in used))

    def restore_found(self):
        for key in self.selected:
            if key in self.found and not key.startswith('a'):
                self.data['lights'].pop(key, None)
        self.refresh()

    def reset(self):
        self.data['lights'] = {k: v for k, v in self.data['lights'].items() if k.startswith('a')}
        self.refresh()

    def toggle_all(self, on):
        for w in (self.list, self.add):
            w.setEnabled(on)
        self.refresh()

    def markers(self, on):
        self.canvas.markers = on
        self.canvas.update()

    def adding(self, on):
        self.canvas.adding = on
        self.canvas.setCursor(Qt.CrossCursor if on else Qt.ArrowCursor)
        if on:
            self.status.setText('Click the centre of each flame or bulb to add it. New lights copy the '
                                'selected light, or follow the picture when nothing is selected.')
        self.refresh()

    def place(self, x, y, size=0.):
        if len(self.data['added']) >= glimmer.LIMIT or not (0 <= x <= 1 and 0 <= y <= 1):
            return
        measured, kind, tint = self.measure(x, y)
        size = min(.12, max(.012, size)) if size else measured
        model = next((l for l in self.chosen()), None)
        if model:
            kind = model['kind']
        self.data['added'].append(dict(x=round(x, 4), y=round(y, 4), size=round(size, 4), kind=kind,
                                       tint=[round(v, 3) for v in tint]))
        key = f"a{len(self.data['added']) - 1}"
        self.found = {l['id']: l for l in self.merged(edits=False)}
        if model:
            # Copy the character of the light it was modelled on, group included.
            for field in (*glimmer.LIGHT_FIELDS, 'group', 'on'):
                if model.get(field) not in (None, 0) or field == 'on':
                    self.set_field(key, field, model[field])
        self.selected = {key}
        self.refresh()

    def measure(self, x, y):
        """Estimate the size, kind and glow colour of a missed light."""
        image = self.image
        if image.isNull():
            return .03, 'flame', (1., .62, .25)
        px = min(int(x * image.width()), image.width() - 1)
        py = min(int(y * image.height()), image.height() - 1)
        level = QColor(image.pixel(px, py)).lightnessF()

        def bright(ix, iy):
            if not (0 <= ix < image.width() and 0 <= iy < image.height()):
                return False
            return QColor(image.pixel(ix, iy)).lightnessF() >= max(.55, level * .78)
        limit = max(4, image.height() // 10)
        top = bottom = py
        left = right = px
        while top > py - limit and bright(px, top - 1):
            top -= 1
        while bottom < py + limit and bright(px, bottom + 1):
            bottom += 1
        while left > px - limit and bright(left - 1, py):
            left -= 1
        while right < px + limit and bright(right + 1, py):
            right += 1
        tall, wide = bottom - top + 1, right - left + 1
        size = min(.12, max(.012, tall / image.height() * 1.15))
        # The glow colour from a ring just outside the bright core.
        reach = max(3, int(max(tall, wide) * .9))
        total, sums = 0., [0., 0., 0.]
        for angle in range(0, 360, 15):
            ix = int(px + math.cos(math.radians(angle)) * (wide / 2 + reach))
            iy = int(py + math.sin(math.radians(angle)) * (tall / 2 + reach))
            if 0 <= ix < image.width() and 0 <= iy < image.height():
                c = QColor(image.pixel(ix, iy))
                weight = max(c.redF(), c.greenF(), c.blueF()) ** 2
                total += weight
                for k, v in enumerate((c.redF(), c.greenF(), c.blueF())):
                    sums[k] += v * weight
        tint = (1., .62, .25)
        if total > 1e-4 and max(sums) > 1e-4:
            tint = tuple(v / max(sums) for v in sums)
        warm = tint[0] >= tint[1] >= tint[2] * .98 and tint[0] - tint[2] > .18
        saturated = 1 - min(tint) > .45
        kind = ('bulb' if saturated and not warm else 'flame' if tall >= wide * 1.25 else
                'bulb' if not warm else 'glow')
        return size, kind, tint

    def discard(self):
        doomed = sorted((int(l['id'][1:]) for l in self.chosen() if l['added']), reverse=True)
        if not doomed:
            return
        # Later added lights move up. Carry their edits to their new places.
        old = self.data['added']
        keep = [i for i in range(len(old)) if i not in doomed]
        edits = self.data['lights']
        moved = {f'a{i}': edits.pop(f'a{i}') for i in range(len(old)) if f'a{i}' in edits}
        self.data['added'] = [old[i] for i in keep]
        for new, i in enumerate(keep):
            if f'a{i}' in moved:
                edits[f'a{new}'] = moved[f'a{i}']
        self.selected = {k for k in self.selected if not k.startswith('a')}
        self.refresh()

    # ----------------------------------------------------------- feedback
    def describe(self, field, value):
        n = len(self.selected)
        whom = '' if n == 1 else f'  ·  {n} lights'
        if field == 'kind':
            text = glimmer.NAMES[value]
        elif field == 'on':
            text = 'Animated' if value else 'Still'
        elif field == 'group':
            text = 'Flicker in step' if value else 'Each its own rhythm'
        else:
            title = next(t for k, t, _ in CHARACTER if k == field)
            text = f'{title} {value:.2f}×' if field == 'speed' else f'{title} {round(value * 100)}%'
            if field == 'sway' and not any(l['kind'] in glimmer.FLAMES for l in self.chosen()):
                text += '  ·  only flames and torches sway'
        return text + whom

    def reach(self, key):
        """Say so when a whole-picture control touches none of the moving lights."""
        if not self.enable.isChecked():
            return '  ·  animation is off for this picture'
        if not self.drawn:
            return '  ·  no light is animated'
        kinds = {l['kind'] for l in self.drawn}
        if key in ('draft', 'haze') and not kinds & set(glimmer.FLAMES):
            return '  ·  only flames and torches feel it'
        if key == 'twinkle' and 'bulb' not in kinds:
            return '  ·  only bulbs twinkle'
        return ''

    def sync_presets(self):
        current = self.sliders['strength'].value()
        for value, button in self.presets.items():
            button.setChecked(round(value * 100) == current)

    def traced(self):
        """Trace the selected lights, or the first few animated ones."""
        numbers = {l['id']: i + 1 for i, l in enumerate(self.items)}
        rows = {l['id']: i for i, l in enumerate(self.drawn)}
        if self.selected:
            ids = [l['id'] for l in self.items if l['id'] in self.selected and l['id'] in rows]
        else:
            ids = [l['id'] for l in self.drawn]
        ids = ids[:TRACE_LIGHTS]
        by_id = {l['id']: l for l in self.items}
        self.trace.traced = [(rows[i], COLORS[by_id[i]['kind']], numbers[i]) for i in ids]
        self.trace.preview = self.preview
        if not self.enable.isChecked():
            caption = 'Animation is off for this picture'
        elif self.selected and not ids:
            caption = 'The selected lights are still. Turn on Animate to trace them'
        elif not ids:
            caption = 'No light is animated'
        else:
            names = ', '.join(str(numbers[i]) for i in ids)
            more = len(self.selected if self.selected else self.drawn) - len(ids)
            caption = (f"Brightness of light{'s' if len(ids) > 1 else ''} {names}"
                       + (f' and {more} more' if more > 0 else '')
                       + ('' if self.selected else '  ·  select lights to trace them'))
        self.trace.caption = caption
        self.trace.update()

    def closeup(self, on):
        self.canvas.closeup = on
        self.canvas.update()

    def show_changes(self, on):
        if on:
            self.compare.setChecked(False)
        self.help.setText('Warm: brighter or moved in  ·  blue: dimmer or moved away' if on else
                          'Shift-click or drag a box to select several')

    def prepare_changes(self):
        """Half-size arrays for the Changes view, which only needs to be legible."""
        if self.image.isNull():
            self.half = self.dim = None
            return
        rgb = self.pixels(self.image)[::2, ::2, :3]
        self.half = rgb.astype(np.int16)
        grey = rgb.astype(np.float32) @ np.array((.2126, .7152, .0722), np.float32)
        self.dim = np.repeat((grey * .32)[..., None], 3, 2)
        self._changes = None

    @staticmethod
    def pixels(image):
        rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
        return rows[:, :image.width() * 4].reshape(image.height(), image.width(), 4)

    def heat(self, frame):
        if self.half is None:
            return frame
        d = self.pixels(frame)[::2, ::2, :3].astype(np.int16) - self.half
        change = np.abs(d).max(2).astype(np.float32)
        # A square root lifts a candle's few code values into view.
        v = np.sqrt(np.clip(change * (1 / 60), 0, 1))[..., None]
        colour = np.where((d.sum(2) >= 0)[..., None], WARM, COOL)
        self._changes = np.ascontiguousarray((self.dim * (1 - v) + colour * v).astype(np.uint8))
        h, w = self._changes.shape[:2]
        return QImage(self._changes.data, w, h, w * 3, QImage.Format_RGB888).copy()

    def tick(self):
        clock = time.monotonic() - self.began
        if self.compare.isChecked() or self.preview is None:
            frame = self.image
            if self.changes.isChecked() and not self.compare.isChecked():
                frame = self.heat(self.image)
        else:
            frame = self.preview.render(clock)
            if self.changes.isChecked():
                frame = self.heat(frame)
        self.canvas.frame = frame
        self.canvas.update()
        self.trace.clock = clock
        self.trace.update()

    def done(self, result):
        self.timer.stop()
        self.trace.preview = None
        if self.preview:
            self.preview.close()
            self.preview = None
        super().done(result)
