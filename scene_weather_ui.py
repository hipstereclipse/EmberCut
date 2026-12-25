"""Stacked scene weather: up to four layers, each outside, in the room or in front."""
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QSlider, QVBoxLayout, QWidget

import scenery
import style

# Windowed rooms have glass to stand behind. Open landscapes only have the
# traced foreground shapes, so outside and in the room look the same there.
DEPTHS = {True: ((0, 'Outside'), (1, 'In the room'), (2, 'In front')),
          False: ((0, 'Background'), (2, 'Foreground'))}
DEPTH_TIPS = {
    0: 'Behind the glass and any shapes traced in Foreground & depth.',
    1: 'Fills the room but passes behind shapes traced in Foreground & depth.',
    2: 'Closest to the camera: larger, faster and over everything in the picture.',
}


class _Row(QWidget):
    def __init__(self, stack, primary):
        super().__init__()
        self.stack, self.primary = stack, primary
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(7)
        names = scenery.WEATHER if primary else scenery.WEATHER[1:]
        self.kind = style.combo(list(names))
        self.kind.setAccessibleName('Weather' if primary else 'Added weather')
        self.kind.setMinimumWidth(118)
        self.kind.currentIndexChanged.connect(stack.edited)
        line.addWidget(self.kind, 3)
        self.amount = QSlider(Qt.Horizontal)
        self.amount.setRange(0, 100)
        self.amount.setAccessibleName('Intensity' if primary else 'Added weather intensity')
        self.amount.setToolTip('Intensity')
        self.readout = style.label('', 'measure')
        self.readout.setFixedWidth(38)
        self.readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.amount.valueChanged.connect(lambda n: self.readout.setText(f'{n}%'))
        self.amount.valueChanged.connect(stack.edited)
        self.amount.sliderReleased.connect(stack.edited)
        line.addWidget(self.amount, 4)
        line.addWidget(self.readout)
        self.depth = style.combo([])
        self.depth.setAccessibleName('Weather depth')
        self.depth.setMinimumWidth(104)
        self.depth.currentIndexChanged.connect(stack.edited)
        line.addWidget(self.depth, 2)
        symbol = style.label('')
        symbol.setPixmap(style.icon('Wind', style.GLYPH).pixmap(16, 16))
        symbol.setToolTip('Wind: drag left or right to blow this weather sideways')
        line.addWidget(symbol)
        self.wind = QSlider(Qt.Horizontal)
        self.wind.setRange(-100, 100)
        self.wind.setFixedWidth(62)
        self.wind.setAccessibleName('Weather wind, left to right')
        self.wind.valueChanged.connect(self.show_wind)
        self.wind.valueChanged.connect(stack.edited)
        self.wind.sliderReleased.connect(stack.edited)
        line.addWidget(self.wind)
        if primary:
            # Keeps the columns aligned with the remove buttons below.
            spacer = QWidget()
            spacer.setFixedSize(30, 30)
            line.addWidget(spacer)
        else:
            line.addWidget(style.tool('bin', 'Remove this weather', lambda: stack.remove(self)))
        self.show_wind(0)

    def show_wind(self, value):
        side = 'left' if value < 0 else 'right'
        self.wind.setToolTip(f'Wind {abs(value)}% to the {side}' if value else 'Wind: still air')

    def set_depths(self, windows, depth):
        with QSignalBlocker(self.depth):
            self.depth.clear()
            for value, name in DEPTHS[windows]:
                self.depth.addItem(name, value)
                self.depth.setItemData(self.depth.count()-1, DEPTH_TIPS[value], Qt.ToolTipRole)
            index = self.depth.findData(depth)
            self.depth.setCurrentIndex(index if index >= 0 else 0)

    def load(self, kind, amount, depth, wind, windows):
        for widget in (self.kind, self.amount, self.wind):
            widget.blockSignals(True)
        self.kind.setCurrentIndex(kind if self.primary else max(0, kind-1))
        self.amount.setValue(round(amount*100))
        self.readout.setText(f'{self.amount.value()}%')
        self.wind.setValue(round(wind*100))
        self.show_wind(self.wind.value())
        for widget in (self.kind, self.amount, self.wind):
            widget.blockSignals(False)
        self.set_depths(windows, depth)

    def value(self):
        kind = self.kind.currentIndex() + (0 if self.primary else 1)
        return kind, self.amount.value()/100, self.depth.currentData() or 0, self.wind.value()/100

    def refresh(self):
        active = bool(self.value()[0])
        for widget in (self.amount, self.readout, self.depth, self.wind):
            widget.setEnabled(active)
        self.depth.setToolTip(DEPTH_TIPS[self.depth.currentData() or 0])


class WeatherStack(QWidget):
    """The first row is the scene's own weather, which timeline cues animate."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.windows = True
        self.masks = 0
        self.loading = False
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(4)
        head = style.box(True, gap=8)
        self.column.addWidget(head[0])
        title = style.label('Weather', 'muted')
        head[1].addWidget(title)
        self.note = style.label('', 'hint')
        self.note.setTextFormat(Qt.PlainText)
        self.note.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        head[1].addWidget(self.note, 1)
        self.add = style.button('Add weather', self.add_layer, 'flat', 'plus',
                                tip='Layer another weather over this one, such as fog under falling snow.')
        head[1].addWidget(self.add)
        self.rows = [_Row(self, True)]
        self.column.addWidget(self.rows[0])
        self.weather, self.intensity = self.rows[0].kind, self.rows[0].amount

    def sliders(self):
        return [s for row in self.rows for s in (row.amount, row.wind)]

    def load(self, settings, windows, masks=0):
        """Show the settings from scenery.settings for a scene."""
        self.loading = True
        self.windows, self.masks = bool(windows), masks
        layers = scenery.weather_layers(settings)
        while len(self.rows) > 1:
            self.drop(self.rows[-1])
        self.rows[0].load(*layers[0], self.windows)
        for layer in layers[1:]:
            self.append().load(*layer, self.windows)
        self.loading = False
        self.refresh()

    def append(self):
        row = _Row(self, False)
        self.rows.append(row)
        self.column.addWidget(row)
        return row

    def drop(self, row):
        self.rows.remove(row)
        self.column.removeWidget(row)
        row.hide()
        row.deleteLater()

    def add_layer(self):
        if len(self.rows) >= scenery.MAX_WEATHER:
            return
        used = {row.value()[0] for row in self.rows}
        # Suggest a companion: fog under precipitation, else snow.
        kind = next(k for k in (3, 1, 2, 9) if k not in used)
        depth = 1 if self.windows and self.rows[0].value()[0] else 2
        self.loading = True
        self.append().load(kind, .45, depth, 0, self.windows)
        self.loading = False
        self.edited()

    def remove(self, row):
        self.drop(row)
        self.edited()

    def edited(self, *_):
        if self.loading:
            return
        self.refresh()
        self.changed.emit()

    def refresh(self):
        for row in self.rows:
            row.refresh()
        self.add.setEnabled(len(self.rows) < scenery.MAX_WEATHER)
        layers = [row.value() for row in self.rows if row.value()[0] and row.value()[1]]
        behind = any(depth == 1 or depth == 0 and not self.windows for _, _, depth, _ in layers)
        if len(self.rows) >= scenery.MAX_WEATHER:
            text = f'{scenery.MAX_WEATHER} layers, the most a scene can hold.'
        elif behind and not self.masks:
            text = 'Trace furniture in Foreground & depth to keep weather behind it.'
        elif len(layers) > 1:
            text = f'{len(layers)} layers  ·  Intensity, depth and wind'
        else:
            text = 'Intensity, depth and wind'
        self.note.setText(text)
        self.note.setToolTip(text)

    def settings(self):
        """Keys for the clip's animation settings, the first row kept as before."""
        kind, amount, depth, wind = self.rows[0].value()
        data = dict(weather=kind, intensity=amount)
        if depth:
            data['weather_depth'] = depth
        if wind:
            data['weather_wind'] = wind
        more = [dict(weather=k, intensity=a, depth=d, wind=w)
                for k, a, d, w in (row.value() for row in self.rows[1:])]
        if more:
            data['weather_layers'] = more
        return data
