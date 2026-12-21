"""Thumbnail composition for the desktop editor, with a 16:9 live preview."""
from __future__ import annotations

import copy
from pathlib import Path
import re
import tempfile

from PySide6.QtCore import (Qt, QTimer, QRectF, QPointF, QBuffer,
                            QIODevice, QSaveFile, Signal)
from PySide6.QtGui import (QColor, QImage, QImageReader, QPainter,
                           QLinearGradient, QRadialGradient, QFont, QFontMetricsF,
                           QPen, QPainterPath, QPixmap)
from PySide6.QtWidgets import (QDialog, QFileDialog, QVBoxLayout, QHBoxLayout,
                               QGridLayout, QLabel, QWidget, QPushButton, QLineEdit,
                               QSlider, QSizePolicy, QColorDialog, QMessageBox,
                               QScrollArea, QButtonGroup)

if __package__:
    from . import engine
    from .style import ACCENT, Job, box, button, combo, icon, label, line, stamp, tool
else:
    import engine
    from style import ACCENT, Job, box, button, combo, icon, label, line, stamp, tool


PRESETS = {
    # Typeface, title color, weight, default pixel size on a 1920-pixel canvas.
    "Atmospheric": ("Noto Serif", "#fff2d8", QFont.DemiBold, 144),
    "Modern": ("Fira Sans Condensed", "#ffffff", QFont.Black, 170),
    "Editorial": ("Liberation Serif", "#fffaf0", QFont.Bold, 166),
    "None": ("Adwaita Sans", "#ffffff", QFont.Bold, 140),
}
COLORS = ("#fff2d8", "#ffffff", "#ffc86b", "#ff996c", "#bdefff", "#172332")
POSITION_NAMES = ("Top left", "Top center", "Top right", "Center left",
                  "Center", "Center right", "Bottom left", "Bottom center", "Bottom right")


def _font(family, weight, px, italic=False, tracking=0):
    font = QFont(family)
    font.setPixelSize(max(1, int(px)))
    font.setWeight(weight)
    font.setItalic(italic)
    font.setHintingPreference(QFont.PreferNoHinting)
    if tracking:
        font.setLetterSpacing(QFont.AbsoluteSpacing, tracking)
    return font


def _typeset(text, family, weight, size, width, italic=False, subtitle=False):
    """Balance two title lines, then fit the longest line without cropping."""
    font = _font(family, weight, size, italic, 5 if subtitle else 0)
    metrics = QFontMetricsF(font)
    measure = metrics.horizontalAdvance
    lines = [text]
    words = text.split()
    if not subtitle and len(words) >= 2 and measure(text) > width * 1.08:
        options = [(' '.join(words[:i]), ' '.join(words[i:])) for i in range(1, len(words))]
        lines = min(options, key=lambda pair: max(measure(pair[0]), measure(pair[1])))
    factor = min(1, width / max(1, max(map(measure, lines))))
    font = _font(family, weight, size * factor, italic, 5 * factor if subtitle else 0)
    return font, lines


def _crop(size, zoom, fx, fy):
    """Crop to 16:9 at the chosen zoom and relative position in the available area."""
    scale = min(size.width() / 1920, size.height() / 1080) / zoom
    w, h = 1920 * scale, 1080 * scale
    return QRectF((size.width() - w) * fx, (size.height() - h) * fy, w, h)


def compose(image, width=1280, *, preset="Atmospheric", title="", subtitle="",
            family=None, color=None, position=7, size=1., zoom=1., fx=.5,
            fy=.5, shade=.76):
    """Use one vector layout for the monitor, preset samples and export."""
    canvas = QImage(width, width * 9 // 16, QImage.Format_RGB32)
    canvas.fill(QColor("#121318"))
    painter = QPainter(canvas)
    try:
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform |
                               QPainter.TextAntialiasing)
        painter.scale(width / 1920, width / 1920)
        full = QRectF(0, 0, 1920, 1080)
        if not image.isNull():
            painter.drawImage(full, image, _crop(image.size(), zoom, fx, fy))
        title, subtitle = title.strip(), subtitle.strip()
        if preset == "None" or not (title or subtitle):
            return canvas
        font_name, default_color, weight, px = PRESETS[preset]
        ink = QColor(color or default_color)
        row, col = divmod(position, 3)
        left, right = 113., 1807.
        modern, editorial = preset == "Modern", preset == "Editorial"
        if modern:
            title = title.upper()
        if not editorial:
            subtitle = subtitle.upper()
        title_font, lines = _typeset(title, family or font_name, weight, size * px,
                                    1640, italic=editorial)
        sub_font, _ = _typeset(subtitle, "Adwaita Sans", QFont.DemiBold,
                               52 * size ** .45, 1610, subtitle=not editorial)
        title_metrics, sub_metrics = QFontMetricsF(title_font), QFontMetricsF(sub_font)
        step = title_font.pixelSize() * (1.08 if not modern else .97)
        body = step * len(lines) if title else 0
        sub_h = sub_font.pixelSize() * 1.15 if subtitle else 0
        gap = 30 if subtitle and title else 0
        ornament = 46 if title and not editorial else 0
        block = body + sub_h + gap + ornament
        top = (103, (1080 - block) / 2, 965 - block)[row]
        center = top + block / 2
        accent = QColor("#ffb868" if modern else "#f4cb87")
        light = ink.lightness() > 118

        # A soft local contrast gradient keeps the opposite part of the image visible.
        grad = QLinearGradient(0, 0, 0, 1080)
        base = QColor("#08090f" if light else "#fff6e4")
        power = (.98, .66, .22, .03, 0.) if row != 1 else (.01, .58, .96, .58, .01)
        for i, opacity in enumerate(power if row != 2 else reversed(power)):
            base.setAlphaF(opacity * shade)
            grad.setColorAt(i / 4, base)
        painter.fillRect(full, grad)
        if col != 1:
            spot = QRadialGradient(QPointF((150, 960, 1770)[col], center), 1300)
            base.setAlphaF(shade * .48)
            spot.setColorAt(0, base)
            base.setAlpha(0)
            spot.setColorAt(1, base)
            painter.fillRect(full, spot)

        def origin(width):
            return (left, (1920 - width) / 2, right - width)[col]

        def lettering(text, font, metrics, y, height, fill):
            rect = metrics.tightBoundingRect(text)
            x = origin(rect.width()) - rect.left()
            baseline = y + (height - rect.height()) / 2 - rect.top()
            path = QPainterPath()
            path.addText(QPointF(x, baseline), font, text)
            if light:
                for spread, alpha in ((16, 26), (8, 45), (3, 76)):
                    color = QColor(0, 0, 0, alpha)
                    shadow = path.translated(1, 4)
                    painter.strokePath(shadow, QPen(color, spread, Qt.SolidLine,
                                                    Qt.RoundCap, Qt.RoundJoin))
            painter.fillPath(path, fill)

        if ornament:
            if modern:
                painter.fillRect(QRectF(origin(122), top, 122, 12), accent)
            else:
                x, y = origin(224), top + 8
                painter.setPen(QPen(accent, 3))
                painter.drawLine(QPointF(x, y), QPointF(x + 90, y))
                painter.drawLine(QPointF(x + 134, y), QPointF(x + 224, y))
                painter.save()
                painter.translate(x + 112, y)
                painter.rotate(45)
                painter.fillRect(QRectF(-8, -8, 16, 16), accent)
                painter.restore()
            top += ornament
        if title:
            for text in lines:
                lettering(text, title_font, title_metrics, top, step, ink)
                top += step
        if subtitle:
            lettering(subtitle, sub_font, sub_metrics, top + gap, sub_h, ink)
        return canvas
    finally:
        painter.end()


def _encode(image, format_name):
    """Keep a JPEG under 2 MB even for very detailed source frames."""
    for quality in ([96, 93, 89, 83, 76, 66, 54, 40] if format_name == "JPEG" else [-1]):
        device = QBuffer()
        device.open(QIODevice.WriteOnly)
        if not image.save(device, format_name, quality):
            raise RuntimeError(f"Couldn't encode a {format_name} thumbnail.")
        data = bytes(device.data())
        if format_name != 'JPEG' or len(data) <= 2_000_000:
            return data
    raise RuntimeError("Try the smaller JPEG size.")


def _store(path, data):
    output = QSaveFile(str(path))
    if not output.open(QIODevice.WriteOnly):
        raise OSError(output.errorString())
    if output.write(data) != len(data) or not output.commit():
        raise OSError(output.errorString())


class _Canvas(QWidget):
    moved = Signal(float, float)
    reset = Signal()

    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.setMinimumSize(320, 180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Drag to reframe the image. Double-click to reset.")
        self.last = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0f1013"))
        if self.image.isNull():
            painter.setPen(QColor("#a3a7b1"))
            painter.drawText(self.rect(), Qt.AlignCenter, "Choose a frame or import an image")
        else:
            rect = self.image.rect()
            rect.setSize(self.image.size().scaled(self.size(), Qt.KeepAspectRatio))
            rect.moveCenter(self.rect().center())
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(rect, self.image)
        painter.end()

    def mousePressEvent(self, event):
        self.last = event.position()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.last is not None and not self.image.isNull():
            delta = event.position() - self.last
            shown = self.image.size().scaled(self.size(), Qt.KeepAspectRatio)
            self.moved.emit(delta.x()/shown.width(), delta.y()/shown.height())
            self.last = event.position()

    def mouseReleaseEvent(self, event):
        self.last = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, event):
        self.reset.emit()


class _Sample(QPushButton):
    def __init__(self, title):
        super().__init__()
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.title, self.thumb = title, QPixmap()
        self.setAccessibleName(title)
        self.setFixedHeight(74)
        self.setMinimumWidth(55)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        area = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        clip = QPainterPath()
        clip.addRoundedRect(area, 5, 5)
        painter.setClipPath(clip)
        painter.fillRect(self.rect(), QColor("#262830"))
        if not self.thumb.isNull():
            source = _crop(self.thumb.size(), 1, .5, .5)
            aspect = self.width()/self.height()
            if aspect < 16/9:
                width = source.height()*aspect
                source.adjust((source.width()-width)/2, 0, -(source.width()-width)/2, 0)
            else:
                height = source.width()/aspect
                source.adjust(0, (source.height()-height)/2, 0, -(source.height()-height)/2)
            painter.drawPixmap(area, self.thumb, source)
        painter.fillRect(0, self.height()-22, self.width(), 22, QColor(0,0,0,165))
        painter.setPen(QColor("white"))
        painter.setFont(_font("Adwaita Sans", QFont.Medium, 11))
        painter.drawText(self.rect().adjusted(0, 0, 0, -5),
                         Qt.AlignHCenter | Qt.AlignBottom, self.title)
        painter.setClipping(False)
        color = ACCENT if self.isChecked() else "#898e9b" if self.underMouse() else "#34363e"
        painter.setPen(QPen(QColor(color), 2 if self.isChecked() else 1))
        painter.drawPath(clip)
        painter.end()


def _capture(project, time, job, small=False):
    with tempfile.TemporaryDirectory() as d:
        path = str(Path(d)/'frame.jpg')
        engine.still(project, time, path, full=not small, cancelled=lambda: job.cancel)
        image = QImage(path)
        if image.isNull():
            raise ValueError("Could not decode this frame.")
        if small:
            return image.scaled(320, 180, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        return image


def _slider(lo, hi, initial):
    control = QSlider(Qt.Horizontal)
    control.setRange(lo, hi)
    control.setValue(initial)
    return control


def _sample_frames(project, playhead, last, fps):
    """Spread four suggestions across visible footage, skipping gaps in the edit."""
    intervals = sorted((max(0, c.get("start", 0)), c.get("start", 0) + c.get("duration", 0))
                       for c in project.get("clips", ())
                       if c.get("track", "V1") in ("V1", "V2") and not c.get("hidden"))
    merged = []
    for start, end in intervals:
        if end <= start:
            continue
        if merged and merged[-1][1] >= start:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    if not merged:
        merged = [[0, (last+1)/fps]]
    length = sum(end - start for start, end in merged)
    values = [playhead]
    for fraction in (.0625, 1/3, 2/3, .917, .5, .8, .2, .98):
        at = fraction * length
        for start, end in merged:
            if at < end - start:
                seconds = start + at
                if end - start > 12:
                    seconds = min(end - .25, max(start + .1, round(seconds/2)*2))
                frame = max(0, min(last, round(seconds * fps)))
                if frame not in values:
                    values.append(frame)
                break
            at -= end - start
        if len(values) >= 5:
            break
    return values[:1] + sorted(values[1:])


class ThumbnailDialog(QDialog):
    """Create a standalone image without altering the video project."""

    def __init__(self, parent, project: dict, seconds: float):
        super().__init__(parent)
        self.setWindowTitle("Thumbnail studio")
        self.output = None
        self.project = copy.deepcopy(project)
        self.fps = int(project.get('fps', 30))
        last = max(0, int(engine.length(project) * self.fps - .000001))
        self.playhead = max(0, min(last, round(seconds * self.fps)))
        self.background = QImage()
        self.custom_path = None
        self.fx = self.fy = .5
        self.selected_color = PRESETS["Atmospheric"][1]
        self.closed = False
        self.pending = None
        self.contacts = None
        self.generation = 0
        self.resize(1100, 720)
        self.setMinimumSize(820, 560)
        self.debounce = QTimer(self, singleShot=True, interval=125)
        self.debounce.timeout.connect(self._request_frame)
        self.redraw = QTimer(self, singleShot=True, interval=30)
        self.redraw.timeout.connect(self._redraw)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 15)
        layout.setSpacing(13)
        header = QHBoxLayout()
        glyph = QLabel()
        glyph.setPixmap(icon("camera", ACCENT, 23).pixmap(24, 24))
        header.addWidget(glyph)
        header.addWidget(label("Thumbnail studio", "head"))
        header.addSpacing(6)
        header.addWidget(label("16:9", "badge"))
        header.addStretch()
        self.back = button("Use playhead", self._playhead, "flat", "snap")
        header.addWidget(self.back)
        header.addWidget(button("Import image", self.import_image, "", "folder"))
        layout.addLayout(header)
        content = QHBoxLayout()
        content.setSpacing(16)
        layout.addLayout(content, 1)
        left, body = box(gap=10)
        content.addWidget(left, 1)
        self.canvas = _Canvas()
        self.canvas.moved.connect(self.pan)
        self.canvas.reset.connect(self.reset_crop)
        body.addWidget(self.canvas, 1)
        crop = QHBoxLayout()
        self.status = label("Loading frame…", "hint")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status.setTextFormat(Qt.PlainText)
        crop.addWidget(self.status, 1)
        crop.addWidget(label("Zoom", "muted"))
        self.zoom = _slider(100, 320, 100)
        self.zoom.setAccessibleName("Image zoom")
        self.zoom.setMaximumWidth(140)
        self.zoom.valueChanged.connect(self.refresh)
        self.zoom_label = label("100%", "hint")
        self.zoom_label.setFixedWidth(40)
        crop.addWidget(self.zoom)
        crop.addWidget(self.zoom_label)
        crop.addWidget(tool("undo", "Reset crop", self.reset_crop))
        body.addLayout(crop)
        divider = line()
        body.addWidget(divider)
        scrub = QHBoxLayout()
        self.seek = _slider(0, last, self.playhead)
        self.seek.setAccessibleName("Timeline frame")
        self.seek.setPageStep(self.fps)
        self.seek.valueChanged.connect(self._seek)
        self.prev = tool('prev', 'Previous frame', lambda: self.seek.setValue(self.seek.value() - 1))
        self.next = tool('next', 'Next frame', lambda: self.seek.setValue(self.seek.value() + 1))
        self.clock = label(stamp(self.playhead / self.fps, self.fps), "time")
        frame_label = label("FRAME", "section")
        scrub.addWidget(frame_label)
        for widget in (self.prev, self.seek, self.next, self.clock):
            scrub.addWidget(widget)
        body.addLayout(scrub)
        self.samples = []
        cards = QHBoxLayout()
        self.points = _sample_frames(project, self.playhead, last, self.fps)
        show_frames = len({stamp(f / self.fps) for f in self.points[1:]}) < len(self.points) - 1
        for index, frame in enumerate(self.points):
            time_label = stamp(frame / self.fps, self.fps if show_frames else 0)
            if show_frames and frame < 3600 * self.fps:
                time_label = time_label[3:]
            card = _Sample('Playhead' if index == 0 else time_label)
            card.setToolTip(stamp(frame / self.fps, self.fps))
            card.clicked.connect(lambda _, value=frame: self.choose_frame(value))
            card.setChecked(index == 0)
            cards.addWidget(card, 1)
            self.samples.append(card)
        body.addLayout(cards)

        self._inspector(content)
        layout.addWidget(line())
        footer = QHBoxLayout()
        footer.setSpacing(9)
        self.resolution = combo(["1280 × 720", "1920 × 1080"])
        self.resolution.setMinimumWidth(136)
        self.resolution.setAccessibleName("Thumbnail dimensions")
        self.format = combo(["JPEG", "PNG"])
        self.format.setMinimumWidth(90)
        self.format.setAccessibleName("Image format")
        footer.addWidget(label("Image size", "muted"))
        footer.addWidget(self.resolution)
        footer.addWidget(self.format)
        footer.addStretch()
        footer.addWidget(button("Cancel", self.reject, "flat"))
        self.export_button = button("Export thumbnail", self.export_image, "accent", "export")
        self.export_button.setEnabled(False)
        footer.addWidget(self.export_button)
        layout.addLayout(footer)
        self._preset_changed()
        visible = any(c.get('track', 'V1') in ('V1','V2','T1') and not c.get('hidden')
                      for c in project.get("clips", ()))
        if visible:
            QTimer.singleShot(0, self._request_frame)
        else:
            for w in (self.seek, self.back, self.next, self.prev, self.clock,
                      divider, frame_label, *self.samples):
                w.setEnabled(False)
                w.hide()
            self.status.setText("Import an image to start.")

    def _inspector(self, content):
        right, settings = box(margin=(15, 14, 15, 14), gap=10, style='panel')
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(322)
        scroll.setWidget(right)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content.addWidget(scroll)
        settings.addWidget(label("STYLE", "section"))
        self.preset = combo(list(PRESETS))
        self.preset.setAccessibleName("Style preset")
        self.preset.currentTextChanged.connect(self._preset_changed)
        settings.addWidget(self.preset)
        self.text_panel, form = box(gap=8)
        settings.addWidget(self.text_panel)
        name = self.project.get("title", "") or ""
        self.title = QLineEdit("" if name == "Untitled film" else name)
        self.subtitle = QLineEdit()
        for field, title, placeholder in ((self.title, "Title", "Add a headline"),
                                          (self.subtitle, "Subtitle", "Optional second line")):
            field.setPlaceholderText(placeholder)
            field.setMaxLength(160)
            field.setAccessibleName(title)
            field.textChanged.connect(self.refresh)
            form.addWidget(label(title, "muted"))
            form.addWidget(field)
        form.addWidget(line())
        form.addWidget(label("TYPOGRAPHY", "section"))
        self.family = combo(["Preset font", "Noto Serif", "Adwaita Sans", "Fira Sans Condensed",
                             "Liberation Serif", "DejaVu Sans"])
        self.family.setAccessibleName("Title font")
        self.family.currentTextChanged.connect(self.refresh)
        form.addWidget(self.family)

        self.scale = _slider(50, 155, 100)
        self.shade = _slider(0, 100, 78)
        self.size_label, self.shade_label = label("", "hint"), label("", "hint")
        for name, slider, value in (("Text size", self.scale, self.size_label),
                                    ("Shading", self.shade, self.shade_label)):
            slider.setAccessibleName(name)
            slider.valueChanged.connect(self.refresh)
            row = QHBoxLayout()
            caption = label(name, "muted")
            caption.setFixedWidth(62)
            value.setFixedWidth(38)
            row.addWidget(caption)
            row.addWidget(slider)
            row.addWidget(value)
            form.addLayout(row)
        form.addWidget(line())
        form.addWidget(label("TEXT COLOR", "section"))
        swatches = QHBoxLayout()
        self.swatches = []
        for code in COLORS:
            swatch = button("", lambda value=code: self._set_color(value))
            swatch.setToolTip(code.upper())
            swatch.setAccessibleName(f'Text color {code}')
            swatch.setFixedSize(25, 25)
            swatches.addWidget(swatch)
            self.swatches.append(swatch)
        swatches.addStretch()
        self.color_button = button("Custom", self._pick_color, "flat")
        swatches.addWidget(self.color_button)
        form.addLayout(swatches)
        form.addWidget(line())
        position = QHBoxLayout()
        position.addWidget(label("PLACEMENT", "section"))
        position.addStretch()
        anchors = QGridLayout()
        anchors.setSpacing(3)
        self.anchor = QButtonGroup(self)
        for i, location in enumerate(POSITION_NAMES):
            control = QPushButton()
            control.setCursor(Qt.PointingHandCursor)
            control.setAutoDefault(False)
            control.setCheckable(True)
            control.setFixedSize(33, 21)
            control.setToolTip(location)
            control.setAccessibleName(location)
            control.setStyleSheet("QPushButton{background:#383b44;padding:0;border:0;border-radius:3px;}"
                                  "QPushButton:hover{background:#626775;} QPushButton:checked{background:#e8c495;}")
            self.anchor.addButton(control, i)
            anchors.addWidget(control, *divmod(i, 3))
        self.anchor.button(7).setChecked(True)
        self.anchor.idClicked.connect(self.refresh)
        position.addLayout(anchors)
        form.addLayout(position)
        self.clean_note = label("Export the frame without adding text or shading.", "muted")
        self.clean_note.setWordWrap(True)
        settings.addWidget(self.clean_note)
        settings.addStretch()

    def _preset_changed(self, *_):
        preset = self.preset.currentText()
        clean = preset == 'None'
        self.clean_note.setVisible(clean)
        self.text_panel.setVisible(not clean)
        self.family.setCurrentIndex(0)
        self.anchor.button(6 if preset == 'Modern' else 7).setChecked(True)
        self._set_color(PRESETS[preset][1])

    def _pick_color(self):
        color = QColorDialog.getColor(QColor(self.selected_color), self, "Text color")
        if color.isValid():
            self._set_color(color.name())

    def _set_color(self, code):
        self.selected_color = code
        for item, value in zip(self.swatches, COLORS):
            border = f'3px solid {ACCENT}' if value == code else '1px solid #454955'
            item.setStyleSheet(f"background:{value};border:{border};border-radius:12px;padding:0;")
        self.color_button.setText("Custom" if code in COLORS else code.upper())
        self.refresh()

    def _playhead(self):
        self.choose_frame(self.playhead)

    def choose_frame(self, frame):
        self.seek.blockSignals(True)
        self.seek.setValue(frame)
        self.seek.blockSignals(False)
        self._seek()

    def _seek(self, *_):
        self.custom_path = None
        self._cancel()
        frame = self.seek.value()
        for card, sample in zip(self.samples, self.points):
            card.setChecked(sample == frame)
        self.clock.setText(stamp(frame / self.fps, self.fps))
        self.status.setText("Loading frame…")
        self.export_button.setEnabled(False)
        self.debounce.start()

    def _cancel(self):
        self.generation += 1
        self.debounce.stop()
        if self.pending:
            self.pending.cancel = True

    def _request_frame(self):
        if self.closed or self.custom_path:
            return
        frame = self.seek.value()
        token, t, project = self.generation, frame / self.fps, self.project

        def success(image):
            if self.closed or token != self.generation:
                return
            self.pending = None
            self._loaded(image)
            if frame in self.points:
                self._set_sample(self.points.index(frame), image)
            if not self.contacts:
                self._next_sample()

        def failure(message):
            if not self.closed and token == self.generation:
                self.pending = None
                self.status.setText("Cannot load frame. Try another or import an image.")
                self.status.setToolTip(message)
                if not self.contacts:
                    self._next_sample()

        self.pending = Job(lambda job: _capture(project, t, job)).start(success, failure)

    def _next_sample(self, i=0):
        if self.closed:
            return
        while i < len(self.samples) and not self.samples[i].thumb.isNull():
            i += 1
        if i == len(self.samples):
            self.contacts = None
            return
        project, t = self.project, self.points[i] / self.fps

        def complete(image):
            if not self.closed:
                if image is not None:
                    self._set_sample(i, image)
                self._next_sample(i + 1)

        self.contacts = Job(lambda job: _capture(project, t, job, True)).start(
            complete, lambda _: complete(None))

    def _set_sample(self, index, image):
        card = self.samples[index]
        card.thumb = QPixmap.fromImage(image.scaled(320, 180, Qt.KeepAspectRatioByExpanding,
                                                   Qt.SmoothTransformation))
        card.update()

    def _loaded(self, image):
        self.background = image
        self.status.setText(Path(self.custom_path).name if self.custom_path else "Drag to reframe the image")
        self.status.setToolTip(str(self.custom_path) if self.custom_path else self.canvas.toolTip())
        self.export_button.setEnabled(True)
        self.refresh()

    def import_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import background", "", "Image files (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)")
        if not path:
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            QMessageBox.warning(self, "Import image", reader.errorString())
            return
        self._cancel()
        self.custom_path = path
        for card in self.samples:
            card.setChecked(False)
        self.reset_crop()
        self._loaded(image)

    def reset_crop(self):
        self.fx = self.fy = .5
        self.zoom.setValue(100)
        self.refresh()

    def pan(self, dx, dy):
        if self.background.isNull():
            return
        rect = _crop(self.background.size(), self.zoom.value()/100, self.fx, self.fy)
        def moved(value, delta, span, original):
            if original - span < .01:
                return .5
            return min(1., max(0., value - delta * span / (original - span)))
        self.fx = moved(self.fx, dx, rect.width(), self.background.width())
        self.fy = moved(self.fy, dy, rect.height(), self.background.height())
        self.refresh()

    def image(self, width):
        return compose(self.background, width, preset=self.preset.currentText(),
                       title=self.title.text(), subtitle=self.subtitle.text(),
                       family=self.family.currentText() if self.family.currentIndex() else None,
                       color=self.selected_color, position=self.anchor.checkedId(),
                       size=self.scale.value()/100, shade=self.shade.value()/100,
                       zoom=self.zoom.value()/100, fx=self.fx, fy=self.fy)

    def refresh(self, *_):
        self.zoom_label.setText(f'{self.zoom.value()}%')
        self.size_label.setText(f'{self.scale.value()}%')
        self.shade_label.setText(f'{self.shade.value()}%')
        # Typing and slider drags change settings faster than a titled preview
        # renders. Draw at most once per interval, always ending with the latest
        # settings. Exports compose their own image.
        if not self.redraw.isActive():
            self.redraw.start()

    def _redraw(self):
        if not self.background.isNull():
            self.canvas.image = self.image(1280)
            self.canvas.update()

    def export_image(self):
        if self.background.isNull() or not self.export_button.isEnabled():
            return
        fmt = self.format.currentText()
        ext = '.jpg' if fmt == "JPEG" else '.png'
        name = re.sub(r'[^\w -]', '', self.title.text()).strip()[:70] or "Video"
        directory = Path.home() / "Pictures"
        if not directory.exists():
            directory = Path.home()
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export thumbnail", str(directory / f"{name} thumbnail{ext}"),
            "JPEG image (*.jpg *.jpeg)" if fmt == "JPEG" else "PNG image (*.png)")
        if not filename:
            return
        dest = Path(filename)
        if dest.suffix.lower() not in (('.jpg', '.jpeg') if fmt == "JPEG" else ('.png',)):
            dest = dest.with_suffix(ext)
            if dest.exists() and QMessageBox.question(
                    self, "Replace thumbnail?", f"Replace {dest.name}?") != QMessageBox.Yes:
                return
        originals = [c.get("path") for c in self.project.get("clips", [])] + [self.custom_path]
        if any(p and Path(p).resolve() == dest.resolve() for p in originals):
            QMessageBox.warning(self, "Export thumbnail", "Choose a different name to keep your original image.")
            return
        try:
            data = _encode(self.image((1280, 1920)[self.resolution.currentIndex()]), fmt)
            if fmt == "PNG" and len(data) > 2_000_000:
                if QMessageBox.question(
                    self, "Large PNG", "This PNG exceeds 2 MB. JPEG gives a smaller file. "
                    "Save the PNG anyway?") != QMessageBox.Yes:
                    self.format.setCurrentText('JPEG')
                    return
            _store(dest, data)
        except (OSError, RuntimeError) as exc:
            QMessageBox.warning(self, "Export thumbnail", str(exc))
            return
        self.output = str(dest)
        self.accept()

    def done(self, result):
        self.closed = True
        self._cancel()
        if self.contacts:
            self.contacts.cancel = True
        super().done(result)

