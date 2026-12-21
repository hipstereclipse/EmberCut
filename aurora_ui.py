"""Build an aurora from foreground and background colour arrangements.

The preset menu stays the caller's widget. Choosing a preset fills the
swatches, much like a rug design sets its field and trim. Editing any swatch
switches the menu to Custom, or back to a preset with identical colours.
"""
from copy import deepcopy

from PySide6.QtCore import QMimeData, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QDrag
from PySide6.QtWidgets import (QColorDialog, QComboBox, QGridLayout, QHBoxLayout, QMenu,
                               QToolButton, QWidget)

import aurora_palette as palettes
import style

MIME = 'application/x-embercut-aurora-stop'
LAYERS = {'front': 'Foreground', 'back': 'Background'}


class _Swatch(QToolButton):
    """One colour. Click to change it, drag to rearrange, right-click for more."""
    def __init__(self, builder, layer, index):
        super().__init__()
        self.builder, self.layer, self.index = builder, layer, index
        self.press = None
        size = builder.swatch
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setAcceptDrops(layer != 'crown')
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)
        self.clicked.connect(lambda: builder.pick(layer, index))
        color = builder.color(layer, index)
        self.setStyleSheet(f'QToolButton{{background:{color};border:2px solid #3a3d43;border-radius:{size//2}px;}}'
                           'QToolButton:hover{border-color:#ffdfb3;}')
        name = 'Crown' if layer == 'crown' else f'{LAYERS[layer]} color {index+1}'
        self.setAccessibleName(name)
        self.setToolTip(f'{name}: {color.upper()}\nClick to change.' +
                        ('' if layer == 'crown' else ' Drag to rearrange or move to the other curtain. '
                         'Right-click for more.'))

    def menu(self, position):
        if self.layer == 'crown':
            return
        stops = self.builder.palette[self.layer]
        menu = QMenu(self)
        actions = [('Change color…', lambda: self.builder.pick(self.layer, self.index), True),
                   ('Move left', lambda: self.builder.move(self.layer, self.index, self.layer, self.index-1),
                    self.index > 0),
                   ('Move right', lambda: self.builder.move(self.layer, self.index, self.layer, self.index+1),
                    self.index < len(stops)-1),
                   ('Duplicate', lambda: self.builder.duplicate(self.layer, self.index),
                    len(stops) < palettes.STOPS),
                   ('Remove', lambda: self.builder.remove(self.layer, self.index), len(stops) > 1)]
        for text, callback, enabled in actions:
            action = menu.addAction(text, callback)
            action.setEnabled(enabled)
        menu.exec(self.mapToGlobal(position))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self.layer != 'crown' and self.press is not None and event.buttons() & Qt.LeftButton
                and (event.position().toPoint()-self.press).manhattanLength() > 6):
            self.press = None
            self.setDown(False)
            data = QMimeData()
            data.setData(MIME, f'{self.layer}:{self.index}'.encode())
            drag = QDrag(self)
            drag.setMimeData(data)
            drag.setPixmap(self.grab())
            drag.setHotSpot(QPoint(self.width()//2, self.height()//2))
            drag.exec(Qt.MoveAction)
            return
        super().mouseMoveEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    def dropEvent(self, event):
        layer, index = bytes(event.mimeData().data(MIME)).decode().split(':')
        event.acceptProposedAction()
        self.builder.move(layer, int(index), self.layer, self.index)


class AuroraBuilder(QWidget):
    """Swatches for the foreground and background curtains, crown and flow."""
    changed = Signal()

    def __init__(self, presets: QComboBox, index=0, colors=None, compact=False, wide=False):
        """Compact suits a narrow side panel. Wide lays the rows out in two columns."""
        super().__init__()
        self.presets = presets
        self.swatch = 22 if compact else 24
        self.palette = palettes.spec(index, colors) or palettes.preset('Emerald')
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setVerticalSpacing(4)
        layout.setHorizontalSpacing(8)
        # Captions get their own grid columns, so Qt sizes them in the
        # final, styled font and the swatches line up underneath each other.
        if wide:
            layout.setColumnMinimumWidth(2, 16)
            layout.setColumnStretch(1, 1)
            layout.setColumnStretch(4, 1)
        cells = ((0, 0), (0, 3), (1, 0), (1, 3)) if wide else ((0, 0), (1, 0), (2, 0), (3, 0))
        tips = {'front': 'Colors along the bright foreground curtain, left to right',
                'back': 'Colors along the dimmer curtain behind it, left to right',
                'crown': 'Color of the faint rays high above the curtains'}
        self.rows = {}
        for layer, (y, x) in zip(('front', 'back', 'crown'), cells):
            caption = style.label('Crown' if layer == 'crown' else LAYERS[layer], 'muted')
            caption.setToolTip(tips[layer])
            layout.addWidget(caption, y, x)
            row = QHBoxLayout()
            row.setSpacing(5)
            holder = QHBoxLayout()
            holder.setSpacing(4)
            row.addLayout(holder)
            row.addStretch()
            layout.addLayout(row, y, x+1)
            self.rows[layer] = (row, holder)
        self.add = {}
        for layer in LAYERS:
            add = style.tool('plus', f'Add a {LAYERS[layer].lower()} color', lambda l=layer: self.extend(l))
            add.setFixedSize(self.swatch, self.swatch)
            self.add[layer] = add
            self.rows[layer][0].insertWidget(self.rows[layer][0].count()-1, add)
        self.swap = style.tool('sort', 'Swap the foreground and background colors', self.exchange)
        self.swap.setFixedSize(self.swatch, self.swatch)
        # Beside the crown swatch, not pushed to the far edge by the stretch.
        self.rows['crown'][0].insertWidget(self.rows['crown'][0].count()-1, self.swap)
        y, x = cells[3]
        layout.addWidget(style.label('Flow', 'muted'), y, x)
        self.flow = style.combo(list(palettes.FLOWS))
        self.flow.setAccessibleName('Aurora color flow')
        self.flow.setToolTip('Fixed keeps each color in place. Drift and Flow carry the colors along '
                             'the curtains, once or twice per 16-second loop.')
        self.flow.activated.connect(self.set_flow)
        layout.addWidget(self.flow, y, x+1)
        presets.currentIndexChanged.connect(self.choose)
        self.refresh()
        self.setVisible(presets.currentIndex() > 0)

    # Model -----------------------------------------------------------------
    def color(self, layer, index):
        return self.palette['crown'] if layer == 'crown' else self.palette[layer][index]

    def colors(self):
        """The stored palette, only for the Custom entry."""
        if self.presets.currentIndex() != palettes.CUSTOM_INDEX:
            return None
        return deepcopy(self.palette)

    def load(self, index, colors=None):
        self.palette = palettes.spec(index, colors) or self.palette
        self.refresh()
        self.setVisible(index > 0)

    def choose(self, index):
        # A preset fills the swatches. Custom keeps the current arrangement.
        if 0 < index < palettes.CUSTOM_INDEX:
            self.palette = palettes.preset(palettes.NAMES[index])
            self.refresh()
        self.setVisible(index > 0)

    def edited(self):
        index = palettes.match(self.palette)
        if self.presets.currentIndex() != index:
            self.presets.blockSignals(True)
            self.presets.setCurrentIndex(index)
            self.presets.blockSignals(False)
        self.refresh()
        self.changed.emit()

    # Edits -----------------------------------------------------------------
    def pick(self, layer, index):
        chosen = QColorDialog.getColor(QColor(self.color(layer, index)), self,
                                       'Crown color' if layer == 'crown' else f'{LAYERS[layer]} color')
        if not chosen.isValid():
            return
        if layer == 'crown':
            self.palette['crown'] = chosen.name()
        else:
            self.palette[layer][index] = chosen.name()
        self.edited()

    def extend(self, layer):
        stops = self.palette[layer]
        if len(stops) < palettes.STOPS:
            # Start from the far end, ready to be recoloured.
            stops.append(stops[-1])
            self.edited()
            self.pick(layer, len(stops)-1)

    def duplicate(self, layer, index):
        stops = self.palette[layer]
        if len(stops) < palettes.STOPS:
            stops.insert(index+1, stops[index])
            self.edited()

    def remove(self, layer, index):
        if len(self.palette[layer]) > 1:
            del self.palette[layer][index]
            self.edited()

    def move(self, layer, index, target, position):
        source, dest = self.palette[layer], self.palette[target]
        if not 0 <= index < len(source):
            return
        if layer == target:
            position = max(0, min(position, len(source)-1))
            if position == index:
                return
            source.insert(position, source.pop(index))
        else:
            # Moving between curtains keeps at least one colour on each.
            if len(dest) >= palettes.STOPS:
                return
            color = source[index]
            if len(source) > 1:
                del source[index]
            dest.insert(max(0, min(position, len(dest))), color)
        self.edited()

    def exchange(self):
        self.palette['front'], self.palette['back'] = self.palette['back'], self.palette['front']
        self.edited()

    def set_flow(self, index):
        self.palette['flow'] = index
        self.edited()

    # View ------------------------------------------------------------------
    def refresh(self):
        for layer in ('front', 'back', 'crown'):
            holder = self.rows[layer][1]
            while holder.count():
                widget = holder.takeAt(0).widget()
                # Hide it now. A modal dialog's event loop does not run
                # deferred deletes, and a leftover swatch would show at the
                # panel's top-left corner, over the Foreground caption.
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
            count = 1 if layer == 'crown' else len(self.palette[layer])
            for i in range(count):
                holder.addWidget(_Swatch(self, layer, i))
        for layer, add in self.add.items():
            add.setEnabled(len(self.palette[layer]) < palettes.STOPS)
        self.flow.setCurrentIndex(self.palette['flow'])
