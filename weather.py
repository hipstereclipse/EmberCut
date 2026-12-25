"""Offline window compositor and non-destructive room editor."""
from copy import deepcopy
from functools import lru_cache
import os
from pathlib import Path
import signal
import subprocess
import tempfile

from PySide6.QtCore import QByteArray, QRectF, QSize, QTimer, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QDialog, QFileDialog,
                               QGridLayout, QProgressBar, QSizePolicy, QSlider,
                               QSpinBox, QToolButton, QVBoxLayout, QWidget)

import media_runtime
import scenery
import aurora_palette
import backgrounds
import style
import util
import window_view
import exterior_views
from window_framing import Framing

ROOMS = {'room': 'Winter chamber', 'cabin': 'Alpine cabin'}
VIEWS = {**window_view.VIEWS, 'custom': 'Your image…'}
# These two older rooms take either a loop or one still plus moving weather.
PHOTOS = {key: scenery.BY_KEY[key] for key in window_view.VIEWS if key in scenery.BY_KEY}
GALLERIES = {
    'Classic views & import': [key for key in VIEWS if key not in PHOTOS and key not in exterior_views.VIEWS],
    'Forests & night skies': [key for key, s in PHOTOS.items() if s.group in ('Forests', 'Night skies')],
    'Christmas, land & water': [key for key, s in PHOTOS.items() if s.group in ('Christmas', 'Land & water') and s.index<=14],
    'City, countryside & coast': [key for key, s in PHOTOS.items() if s.index>=49],
    exterior_views.COLLECTION: list(exterior_views.VIEWS),
}
WEATHER = {'none': 'Clear', 'snow': 'Snow', 'rain': 'Rain', 'fog': 'Fog',
           'blizzard': 'Blizzard', 'storm': 'Storm'}
DEFAULTS = dict(view='original', weather='snow', intensity=54, custom='')
DEFAULT_AURORA_STRENGTH = 72
FRAMES = 384
RENDERER = 'compose.exe' if os.name == 'nt' else 'compose'


def room_for(clip):
    """Recognize previous renders by room ID and bundled base clips by path."""
    if not isinstance(clip, dict):
        return None
    if clip.get('room') in ('room', 'cabin'):
        return clip['room']
    path = Path(clip.get('path') or '')
    for name in ROOMS:
        if path in (util.LIB / 'props' / f'{name}.mp4', util.LIB / 'props' / f'{name}.png'):
            return name
    return None


def _custom(path):
    file = Path(backgrounds.prepare_window(path))
    if not file.is_absolute() or not file.is_file() or file.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
        raise ValueError('Choose an available local PNG or JPEG for the window.')
    reader = QImageReader(str(file))
    if bytes(reader.format()).lower() not in (b'png', b'jpeg', b'jpg') or not reader.canRead():
        raise ValueError('Could not read that image. Choose a PNG or JPEG file.')
    return str(file)


def _command(room, view, weather, intensity, custom, output, still, *,
             aurora=0, aurora_strength=DEFAULT_AURORA_STRENGTH, aurora_colors=None,
             view_zoom=1, view_x=0, view_y=0):
    if room not in ROOMS or view not in VIEWS or weather not in WEATHER:
        raise ValueError('Choose a room, view and weather condition from the available options.')
    if type(intensity) is not int or not 0 <= intensity <= 100:
        raise ValueError('Choose a weather intensity from 0 to 100.')
    if type(aurora) is not int or not 0 <= aurora < len(scenery.AURORAS):
        raise ValueError('Choose an available aurora color.')
    if type(aurora_strength) is not int or not 0 <= aurora_strength <= 100:
        raise ValueError('Choose an aurora brightness from 0 to 100.')
    if aurora_colors is not None and aurora_palette.normalize(aurora_colors) is None:
        raise ValueError('Choose one to four colors for each aurora curtain.')
    if (any(type(v) not in (int, float) for v in (view_zoom, view_x, view_y))
            or not 1 <= view_zoom <= 4 or not -1 <= view_x <= 1 or not -1 <= view_y <= 1):
        raise ValueError('Choose a zoom from 1× to 4× and offsets from −1 to 1.')
    renderer = util.LIB / 'window' / RENDERER
    if not renderer.is_file() or not os.access(renderer, os.X_OK):
        raise RuntimeError(f'Window renderer unavailable. Check the installation of library/window/{RENDERER}.')
    foreground = util.LIB / 'props' / f'{room}.png'
    if not foreground.is_file():
        raise RuntimeError('The room image is missing. Check the Embercut library.')
    background = '-'
    if view == 'custom':
        background = _custom(custom)
    elif view in PHOTOS or view in exterior_views.VIEWS:
        background = _custom(window_view.view_path(view))
    elif view != 'original':
        source = util.LIB / 'views' / f'{view}.mp4'
        if not source.is_file():
            raise RuntimeError('This landscape is missing. Choose another view or check the library.')
        background = str(source)
    args = [str(renderer), str(foreground), background, weather, str(intensity), str(output)]
    if aurora:
        args.extend(['--aurora', str(aurora), str(aurora_strength)])
        palette = aurora_palette.native(aurora, aurora_colors)
        if palette:
            args.extend(['--palette', aurora_palette.argument(palette)])
    if view != 'original' and (view_zoom, view_x, view_y) != (1, 0, 0):
        args.extend(['--framing', f'{view_zoom:.3f}', f'{view_x:.3f}', f'{view_y:.3f}'])
    if still:
        args.append('--still')
    return args


class Cancelled(RuntimeError):
    def __init__(self):
        super().__init__('Window render cancelled.')


def _run(args, cancelled, progress):
    """Run the packaged executable with argv only. It owns the FFmpeg children."""
    if cancelled():
        raise Cancelled()
    # Open a separate reader so polling never moves the child's stderr cursor.
    # Windows has no pread and its anonymous temporary files cannot be reopened.
    with (tempfile.TemporaryDirectory() as folder,
          (Path(folder) / 'render.log').open('wb') as log,
          (Path(folder) / 'render.log').open('rb') as reader):
        process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=log, start_new_session=os.name != 'nt', **media_runtime.CHILD)
        pending, last = b'', 0
        errors = []
        try:
            while True:
                if cancelled():
                    raise Cancelled()
                try:
                    process.wait(timeout=.09)
                except subprocess.TimeoutExpired:
                    pass
                chunk = reader.read(65536)
                complete = process.returncode is not None and len(chunk) < 65536
                *lines, pending = (pending + chunk + (b'\n' if complete else b'')).split(b'\n')
                for line in lines:
                    line = line.rstrip(b'\r')
                    if line.startswith(b'frame=') and line[6:].isdigit():
                        frame = int(line[6:])
                        if frame > last:
                            last = frame
                            progress(min(frame / FRAMES, .995))
                    elif line:
                        errors.append(line.decode(errors='replace').strip())
                        del errors[:-4]
                if complete:
                    break
            if cancelled():
                raise Cancelled()
            if process.returncode:
                reason = ' '.join(errors)[-520:] or 'Check available disk space, FFmpeg and local media.'
                raise RuntimeError('Window renderer failed. ' + reason)
        finally:
            if process.poll() is None:
                # The Windows renderer owns a job that also terminates FFmpeg.
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    if os.name == 'nt':
                        process.kill()
                    else:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    process.wait()


def compose(room, view='original', weather='snow', intensity=54, custom='', *,
            aurora=0, aurora_strength=DEFAULT_AURORA_STRENGTH, aurora_colors=None,
            view_zoom=1, view_x=0, view_y=0,
            still=False, cancelled=lambda: False, progress=lambda value: None):
    """Produce a preview QImage or an absolute path to a new 16-second video."""
    final = None if still else Path(util.fresh('Window', 'mp4'))
    with tempfile.TemporaryDirectory(prefix='.embercut-window-', dir=None if still else final.parent) as folder:
        output = Path(folder) / ('preview.png' if still else 'loop.mp4')
        args = _command(room, view, weather, intensity, custom, output, still,
                        aurora=aurora, aurora_strength=aurora_strength, aurora_colors=aurora_colors,
                        view_zoom=view_zoom, view_x=view_x, view_y=view_y)
        _run(args, cancelled, progress)
        if cancelled():
            raise Cancelled()
        if not output.is_file() or not output.stat().st_size:
            raise RuntimeError('The window renderer produced no output.')
        if still:
            frame = QImage(str(output), 'PNG')
            if frame.isNull():
                raise RuntimeError('Could not open the preview. Try a different view.')
            return frame
        # Same filesystem and exclusive creation. A cancelled job cannot leave
        # temporary encoder files or replace an older project's video.
        if os.name == 'nt':
            os.rename(output, final)  # Fails if occupied, also works on exFAT.
        else:
            os.link(output, final)
    return str(final)


def already_rendered(clip, room, settings):
    # A custom photo can change on disk even if its path stayed the same.
    return (settings['view'] != 'custom' and clip.get('window') == settings
            and room_for(clip) == room and Path(clip.get('path') or '').is_file())


@lru_cache(maxsize=12)
def _thumbnail(path, modified):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if max(size.width(), size.height()) > 640:
        reader.setScaledSize(size.scaled(640, 640, Qt.KeepAspectRatio))
    return reader.read()


def _framing(image, room, tile=False):
    if tile:
        left, top, width, height = ((.52, .04, .43, .55) if room == 'cabin' else (.574, .08, .30, .48))
    else:
        left, top, width, height = ((.24, 0, .76, .76) if room == 'cabin' else (.36, .01, .64, .64))
    return QRectF(image.width()*left, image.height()*top, image.width()*width, image.height()*height)


class _Preview(QWidget):
    def __init__(self):
        super().__init__()
        self.frame = self.placeholder = QImage()
        self.room = 'room'
        self.detail = False
        self.setMinimumSize(310, 205)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName('Window preview')

    def aperture_size(self):
        # The compositor's gate in the 1920 × 1080 plate. Window detail
        # enlarges the preview only, so account for its crop when dragging.
        w, h = (880, 752) if self.room == 'cabin' else (600, 690)
        src = _framing(QSize(1920, 1080), self.room) if self.detail else QSize(1920, 1080)
        scale = min(self.width() / src.width(), self.height() / src.height())
        return w * scale, h * scale

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor('#101115'))
        frame = self.frame if not self.frame.isNull() else self.placeholder
        if not frame.isNull():
            src = _framing(frame, self.room) if self.detail else QRectF(frame.rect())
            scale = min(self.width() / src.width(), self.height() / src.height())
            target = QRectF(0, 0, src.width() * scale, src.height() * scale)
            target.moveCenter(QRectF(self.rect()).center())
            p.drawImage(target, frame, src)
        else:
            p.setPen(QColor('#a8adb9'))
            p.drawText(self.rect(), Qt.AlignCenter, 'Preparing the room…')
        p.end()


class _Tile(QAbstractButton):
    """A focusable, keyboard-selectable landscape thumbnail."""
    def __init__(self, name):
        super().__init__()
        self.setText(name)
        self.setAccessibleName(name)
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.image = QImage()
        self.job = None
        self.room = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMinimumHeight(88)
        self.setMaximumHeight(118)

    def sizeHint(self):
        return QSize(138, 112)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        border = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(border, 7, 7)
        p.save()
        p.setClipPath(clip)
        p.fillRect(self.rect(), QColor('#202229'))
        cover = border.adjusted(0, 0, 0, -27)
        if not self.image.isNull():
            src = _framing(self.image, self.room, True) if self.room else QRectF(self.image.rect())
            scale = max(cover.width()/src.width(), cover.height()/src.height())
            crop = QRectF(0, 0, cover.width()/scale, cover.height()/scale)
            crop.moveCenter(src.center())
            p.drawImage(cover, self.image, crop)
        elif self.job:
            p.setPen(QColor('#a8adb9'))
            p.drawText(cover, Qt.AlignCenter, 'Loading…')
        else:
            rect = QRectF(0, 0, 24, 24)
            rect.moveCenter(cover.center())
            style.icon('import', style.ACCENT, 24).paint(p, rect.toRect())
        label = border.adjusted(5, border.height()-27, -5, 0)
        p.setPen(QColor(style.ACCENT if self.isChecked() else style.INK))
        p.drawText(label, Qt.AlignCenter, self.fontMetrics().elidedText(self.text(), Qt.ElideRight, int(label.width())))
        p.restore()
        color = style.ACCENT if self.isChecked() else '#bcc1cd' if self.underMouse() or self.hasFocus() else '#343740'
        p.setPen(QPen(QColor(color), 2 if self.isChecked() else 1))
        p.drawPath(clip)
        p.end()


_WEATHER_PATHS = {
    'none': 'M16 8a8 8 0 1 0 8 8 9 9 0 0 1-8-8ZM23 3v6m-3-3h6',
    'snow': 'M16 3v26M5 9.5l22 13M5 22.5l22-13M12 6l4 4 4-4M12 26l4-4 4 4M5 14l5-2-1-5M23 25l-1-5 5-2M9 25l1-5-5-2M27 14l-5-2 1-5',
    'fog': 'M4 10h16m4 0h4M7 16h21M3 22h6m5 0h10',
    'rain': 'M5 17a5 5 0 0 1 3-9 7 7 0 0 1 14 2 4 4 0 0 1 3 8M11 17l-3 7m10-7-4 11m10-7-2 5',
    'blizzard': 'M3 10h18a3 3 0 1 0-3-3M6 15h19a3 3 0 1 1-3 3M4 20h10a3 3 0 1 1-3 3M24 25h4M26 23v4',
    'storm': 'M8 19a6 6 0 0 1 1-11 7 7 0 0 1 14 2 5 5 0 0 1 1 10M16 13l-5 8h6l-1 7 7-11h-6l2-4',
}


def _weather_icon(kind):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
           '<path d="' + _WEATHER_PATHS[kind] + '" fill="none" stroke="#edc7ad" '
           'stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pm = QPixmap(56, 56)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


class WeatherDialog(QDialog):
    def __init__(self, parent, clip, *, background=False, project=None, seconds=0):
        super().__init__(parent)
        self.background = background
        # A snapshot of the visible props belongs to the temporary preview only.
        project = project or {}
        start = clip.get('start', 0)
        self.seconds = seconds if start <= seconds < start+clip.get('duration', 0) else start
        self.wind = deepcopy(project.get('wind'))
        self.foreground = [] if project.get('mix', {}).get('T1', {}).get('off') else [
            deepcopy(c) for c in project.get('clips', ()) if c.get('track') == 'T1'
            and not c.get('hidden') and c['start'] <= self.seconds < c['start']+c['duration']]
        self.resume_edits = False
        self.stills = {}
        self.clip = deepcopy(clip)
        self.room = room_for(clip) or 'room'
        current = clip.get('window')
        current = current if isinstance(current, dict) else {}
        self.view = current.get('view', DEFAULTS['view'])
        if not isinstance(self.view, str) or self.view not in VIEWS:
            self.view = DEFAULTS['view']
        self.weather = current.get('weather', DEFAULTS['weather'])
        if not isinstance(self.weather, str) or self.weather not in WEATHER:
            self.weather = DEFAULTS['weather']
        self.custom = current.get('custom') if isinstance(current.get('custom'), str) else ''
        self.generated = backgrounds.window_images()
        self.galleries = dict(GALLERIES)
        paths = list(self.generated)
        for index in range(0, len(paths), 6):
            name = backgrounds.GROUP + (f' · {index//6+1}' if index else '')
            self.galleries[name] = paths[index:index+6]
        self.preview_job = self.job = None
        self.closed = False
        self.ticket = 0
        self.timer = QTimer(self, singleShot=True, interval=100)
        self.timer.timeout.connect(self.render_preview)
        self.setWindowTitle('Window view & weather  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.build(current)
        area = self.screen().availableGeometry()
        self.resize(min(1140, area.width()-22), min(704, area.height()-60))
        self.update_room()
        self.show_gallery()
        self.update_custom()
        self.schedule(now=True)

    def build(self, current):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        header, bar = style.box(True)
        bar.addWidget(style.label('Window view & weather', 'head'))
        bar.addStretch()
        self.rooms = {}
        self.room_group = QButtonGroup(self)
        tabs, row = style.box(True, margin=3, gap=3, style='rail')
        for key, name in ROOMS.items():
            button = style.button(name, lambda k=key: self.set_room(k), 'tab')
            button.setCheckable(True)
            self.room_group.addButton(button)
            self.rooms[key] = button
            row.addWidget(button)
        self.tabs = tabs
        bar.addWidget(tabs)
        layout.addWidget(header)

        body, line = style.box(True, gap=11)
        layout.addWidget(body, 1)
        left, column = style.box()
        line.addWidget(left, 1)
        self.preview = _Preview()
        column.addWidget(self.preview, 1)
        self.framing = Framing()
        self.framing.load(current)
        self.framing.attach(self.preview, self.preview.aperture_size, travel=self.travel)
        self.framing_tip = self.preview.toolTip()
        self.framing.changed.connect(self.reframe)
        column.addWidget(self.framing)
        self.panel, stack = style.box(margin=12, gap=8, style='panel')
        self.panel.setFixedWidth(238)
        self.panel.setStyleSheet('QSlider::sub-page:horizontal:disabled{background:#545965;}'
                                 'QSlider::handle:horizontal:disabled{background:#777f8c;}'
                                 'QSpinBox:disabled{color:#858b97;}')
        line.addWidget(self.panel)
        stack.addWidget(style.label('Weather', 'title'))
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        self.conditions = {}
        self.condition_group = QButtonGroup(self)
        for i, (kind, name) in enumerate(WEATHER.items()):
            button = QToolButton()
            button.setText(name)
            button.setIcon(_weather_icon(kind))
            button.setIconSize(QSize(26, 26))
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setCheckable(True)
            button.setStyleSheet('QToolButton{background:#26292e;padding:4px;border:1px solid transparent;}'
                                 'QToolButton:hover{background:#313439;}'
                                 'QToolButton:checked{background:#3b3127;color:#f2d1a8;border-color:#ac875f;}')
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            button.setMinimumHeight(53)
            button.setMaximumHeight(70)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked, k=kind: self.set_weather(k))
            self.condition_group.addButton(button)
            self.conditions[kind] = button
            grid.addWidget(button, i//3, i%3)
        self.conditions[self.weather].setChecked(True)
        stack.addLayout(grid, 1)

        def percent(label, name, key, default):
            controls, row = style.box(True)
            row.addWidget(style.label(label))
            row.addStretch()
            spin = QSpinBox()
            spin.setAccessibleName(name + ' percent')
            spin.setRange(0, 100)
            spin.setSuffix('%')
            spin.setButtonSymbols(QSpinBox.NoButtons)
            spin.setAlignment(Qt.AlignRight)
            spin.setFixedWidth(76)
            spin.setKeyboardTracking(False)
            value = current.get(key)
            spin.setValue(min(100, max(0, value)) if type(value) is int else default)
            row.addWidget(spin)
            stack.addWidget(controls)
            slider = QSlider(Qt.Horizontal)
            slider.setAccessibleName(name)
            slider.setRange(0, 100)
            slider.setValue(spin.value())
            slider.valueChanged.connect(spin.setValue)
            spin.valueChanged.connect(slider.setValue)
            spin.valueChanged.connect(lambda _: self.schedule())
            stack.addWidget(slider)
            return spin, slider

        self.intensity, self.slider = percent('Intensity', 'Weather intensity', 'intensity', DEFAULTS['intensity'])
        stack.addWidget(style.line())
        colors, row = style.box(True)
        row.addWidget(style.label('Aurora', 'title'))
        self.aurora = style.combo(list(scenery.AURORAS))
        self.aurora.setAccessibleName('Aurora')
        self.aurora.setToolTip('Animate northern lights behind the weather in any window view')
        palette = current.get('aurora')
        if type(palette) is int and 0 <= palette < self.aurora.count():
            self.aurora.setCurrentIndex(palette)
        self.aurora.currentIndexChanged.connect(lambda _: self.schedule())
        row.addWidget(self.aurora, 1)
        stack.addWidget(colors)
        from aurora_ui import AuroraBuilder
        self.aurora_builder = AuroraBuilder(self.aurora, self.aurora.currentIndex(),
                                            current.get('aurora_colors'), compact=True)
        self.aurora_builder.changed.connect(self.schedule)
        stack.addWidget(self.aurora_builder)
        self.aurora_strength, self.aurora_slider = percent(
            'Brightness', 'Aurora brightness', 'aurora_strength', DEFAULT_AURORA_STRENGTH)
        stack.addWidget(style.line())
        self.detail = style.button('Window detail', self.zoom, 'flat', 'expand',
                                   tip='Look closely at the window in the preview')
        self.detail.setCheckable(True)
        stack.addWidget(self.detail)
        titles, row = style.box(True)
        row.addWidget(style.label('OUTSIDE VIEW', 'section'))
        self.collection = style.combo(list(self.galleries))
        self.collection.setAccessibleName('Outside view collection')
        self.collection.setToolTip('Browse landscapes, saved backgrounds or your own image')
        self.collection.setFixedWidth(224)
        self.collection.setVisible(len(self.galleries) > 1)
        self.collection.currentTextChanged.connect(lambda name: self.set_view(self.galleries[name][0]))
        row.addWidget(self.collection)
        self.caption = style.label('', 'muted')
        self.caption.setTextFormat(Qt.PlainText)
        self.caption.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.caption, 1)
        self.restore = style.button('Reset', self.reset, 'flat', 'undo',
                                    tip='Restore original view and snow, turn off aurora')
        row.addWidget(self.restore)
        layout.addWidget(titles)
        self.gallery, gallery = style.box(True, gap=8)
        self.tiles = {}
        self.gallery_group = QButtonGroup(self)
        for key, name in {**VIEWS, **self.generated}.items():
            tile = _Tile(name)
            tile.clicked.connect(lambda checked, k=key: self.set_view(k))
            self.gallery_group.addButton(tile)
            self.tiles[key] = tile
            gallery.addWidget(tile, 1)
        layout.addWidget(self.gallery)
        footer, row = style.box(True, gap=8)
        row.addWidget(style.label('16 s loop', 'badge'))
        self.status = style.label('', 'hint')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.status, 1)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(153)
        self.progress.setTextVisible(False)
        self.progress.hide()
        row.addWidget(self.progress)
        self.cancel = style.button('Cancel', self.reject, 'flat')
        self.apply = style.button('Apply in background' if self.background else 'Apply view',
                                  self.accept, 'accent')
        self.revise = style.button('Edit settings', self.revise_render, 'flat')
        self.revise.hide()
        row.addWidget(self.revise)
        row.addWidget(self.cancel)
        row.addWidget(self.apply)
        layout.addWidget(footer)

    def note(self, text, error=False):
        self.status.setToolTip(text)
        self.status.setStyleSheet('color:#ffaf90;' if error else '')
        self.status.setText(self.status.fontMetrics().elidedText(text, Qt.ElideRight, max(200, self.status.width())))

    def load_tile(self, key, path):
        tile = self.tiles[key]
        if tile.job:
            tile.job.cancel = True
        tile.image = QImage()

        def load(job):
            if job.cancel:
                return QImage()
            source = backgrounds.window_source(path)
            return _thumbnail(source, source.stat().st_mtime_ns)

        def show(image):
            if self.closed or tile.job is not job:
                return
            tile.job = None
            tile.image = image
            if key == 'original':
                self.preview.placeholder = image
                self.preview.update()
            if key == 'custom':
                tile.setText('Your image…' if image.isNull() else 'Your image')
            tile.update()

        job = tile.job = style.Job(load)
        job.start(show, lambda _: show(QImage()))
        tile.update()

    def update_room(self):
        self.rooms[self.room].setChecked(True)
        self.tiles['original'].room = self.room
        self.load_tile('original', util.LIB / 'props' / f'{self.room}.png')
        self.preview.frame, self.preview.room = QImage(), self.room
        self.preview.placeholder = QImage()
        self.preview.update()

    def update_custom(self):
        tile = self.tiles['custom']
        if self.custom and self.custom not in self.generated:
            self.load_tile('custom', self.custom)
        tile.setToolTip('Choose a local PNG or JPEG. Click the selected image again to replace it.')
        tile.update()

    def show_gallery(self):
        """Keep the current choice visible and load thumbnails only as needed."""
        active = self.custom if self.view == 'custom' and self.custom in self.generated else self.view
        name = next(name for name, keys in self.galleries.items() if active in keys)
        self.collection.blockSignals(True)
        self.collection.setCurrentText(name)
        self.collection.blockSignals(False)
        for key, tile in self.tiles.items():
            visible = key in self.galleries[name]
            if visible and tile.image.isNull() and not tile.job and key not in ('original', 'custom'):
                # The scene browser ships small JPEG posters. Avoid decoding
                # the full PNG landscape just to display a 140 px tile.
                poster = scenery.ART / 'posters' / (key+'.jpg')
                if key in self.generated:
                    self.load_tile(key, key)
                elif key in PHOTOS and poster.is_file():
                    tile.image = _thumbnail(poster, poster.stat().st_mtime_ns)
                else:
                    source = window_view.view_path(key) if key in exterior_views.VIEWS or key in PHOTOS else util.LIB / 'views' / f'{key}.png'
                    self.load_tile(key, source)
                tile.setToolTip(self.generated.get(key) or VIEWS[key])
            tile.setVisible(visible)
        self.tiles[active].setChecked(True)
        self.enable_framing()

    def set_room(self, key):
        if self.room == key:
            return
        self.room = key
        self.update_room()
        self.schedule(now=True)

    def set_view(self, key):
        if key in self.generated:
            # Persist as a normal local-image view, compatible with old projects.
            self.custom, key = key, 'custom'
        elif key == 'custom' and (self.view == key or not self.custom or self.custom in self.generated
                                  or not Path(self.custom).is_file()):
            path = QFileDialog.getOpenFileName(self, 'View outside the window', '',
                                               'Landscape images (*.png *.jpg *.jpeg *.PNG *.JPG *.JPEG)')[0]
            if not path:
                self.show_gallery()
                return
            try:
                self.custom = _custom(str(Path(path).resolve()))
            except ValueError as error:
                self.show_gallery()
                self.note(str(error), True)
                return
            self.update_custom()
        self.view = key
        self.show_gallery()
        self.schedule(now=True)

    def set_weather(self, key):
        self.weather = key
        self.conditions[key].setChecked(True)
        self.schedule()

    def reset(self):
        self.view, self.weather = DEFAULTS['view'], DEFAULTS['weather']
        self.framing.load({})
        self.show_gallery()
        self.conditions[self.weather].setChecked(True)
        self.intensity.setValue(DEFAULTS['intensity'])
        self.aurora.setCurrentIndex(0)
        self.aurora_strength.setValue(DEFAULT_AURORA_STRENGTH)
        self.schedule(now=True)

    def zoom(self):
        self.preview.detail = self.detail.isChecked()
        self.preview.update()

    def travel(self, zoom):
        width, height = self.preview.aperture_size()
        view = self.custom if self.view == 'custom' else self.view
        return window_view.travel(view, round(width), round(height), zoom)

    def enable_framing(self, busy=False):
        editable = self.view != 'original'
        self.framing.setEnabled(editable and not busy)
        tip = self.framing_tip if editable else 'Choose another outside view to move or resize it.'
        self.preview.setToolTip('' if busy else tip)

    def settings(self):
        settings = dict(view=self.view, weather=self.weather, intensity=self.intensity.value(),
                        custom=self.custom if self.view == 'custom' else '')
        if self.aurora.currentIndex():
            settings.update(aurora=self.aurora.currentIndex(), aurora_strength=self.aurora_strength.value())
            colors = self.aurora_builder.colors()
            if colors:
                settings['aurora_colors'] = colors
        if self.view != 'original':
            settings.update(self.framing.settings())
        return settings

    def cancel_preview(self):
        self.ticket += 1
        self.timer.stop()
        if self.preview_job:
            self.preview_job.cancel = True
            self.preview_job = None

    def schedule(self, now=False):
        if self.job or self.closed:
            return
        self.cancel_preview()
        self.slider.setEnabled(self.weather != 'none')
        self.intensity.setEnabled(self.weather != 'none')
        self.aurora_strength.setEnabled(self.aurora.currentIndex() > 0)
        self.aurora_slider.setEnabled(self.aurora.currentIndex() > 0)
        label = Path(self.custom).name if self.view == 'custom' else VIEWS[self.view]
        if self.view == 'original':
            label += '   ·   Choose a different view to move or resize it'
        elif self.view == 'custom' and self.custom in self.generated:
            label = self.generated[self.custom]
        elif self.view == 'custom':
            label += '   ·   Click the image again to replace it'
        elif self.view in PHOTOS or self.view in exterior_views.VIEWS:
            label += '   ·   Still photo'
        self.caption.setText(label)
        self.caption.setToolTip(label)
        self.note('Updating preview…')
        self.apply.setEnabled(True)
        if self.preview_key() in self.stills:
            self.render_preview()
        else:
            self.timer.start(0 if now else 100)

    def preview_key(self):
        # A built aurora palette is a nested dict. Compare its exact contents.
        return self.room, repr(tuple(self.settings().items()))

    def reframe(self):
        # Keep one frame in flight throughout a drag. The callback picks up
        # the latest position without restarting FFmpeg on every mouse move.
        if not self.preview_job and not self.timer.isActive():
            self.schedule(now=True)

    def render_preview(self):
        ticket, room, settings = self.ticket, self.room, self.settings()
        key = self.preview_key()
        base = dict(self.clip, room=room, track='V1', hidden=False, zoom=1, motion='None')
        base.setdefault('start', 0)
        base.setdefault('duration', 1)

        def done(image):
            if self.closed or self.ticket != ticket:
                return
            self.preview_job = None
            self.preview.room, self.preview.frame = room, image
            self.preview.update()
            if settings['view'] != 'custom' and key not in self.stills:
                if len(self.stills) >= 3:
                    del self.stills[next(iter(self.stills))]
                self.stills[key] = image
            if key != self.preview_key():
                self.render_preview()
            elif self.view != 'original':
                self.note('Drag the preview to move the view. Scroll to zoom. Apply to keep changes.')
            else:
                self.note('Preview only. Apply to keep this view.')

        def failed(error):
            if self.closed or self.ticket != ticket:
                return
            self.preview_job = None
            if key != self.preview_key():
                self.render_preview()
                return
            self.apply.setEnabled(False)
            self.note(error, True)

        if key in self.stills:
            done(self.stills[key])
            return
        def render(job):
            image = compose(room, **settings, still=True, cancelled=lambda: job.cancel)
            if not job.cancel:
                from scene_overlay import paint_layers
                if base.get('mirror'):
                    image = image.mirrored(True, False)
                image = paint_layers(image, [base, *self.foreground], self.seconds, self.wind, base)
            return image

        self.preview_job = style.Job(render).start(done, failed)

    def busy(self, on):
        for control in (self.tabs, self.panel, self.collection, self.gallery, self.restore, self.apply):
            control.setEnabled(not on)
        self.enable_framing(busy=on)
        self.progress.setVisible(on)
        self.revise.setVisible(on)
        self.revise.setEnabled(on)
        self.cancel.setText('Stop render' if on else 'Cancel')

    def revise_render(self):
        if self.job:
            self.resume_edits = True
            self.revise.setEnabled(False)
            self.job.cancel = True
            self.note('Returning to settings…')

    def render_stopped(self):
        if self.resume_edits:
            self.resume_edits = False
            self.busy(False)
            self.schedule(now=True)
        else:
            self.reject()

    def accept(self):
        if self.closed or self.job or not self.apply.isEnabled():
            return
        self.cancel_preview()
        if self.background or already_rendered(self.clip, self.room, self.settings()):
            super().accept()
            return
        self.busy(True)
        self.progress.setValue(0)
        self.note('Rendering window…')
        room, settings = self.room, self.settings()

        def done(path):
            if self.job.cancel:
                Path(path).unlink(missing_ok=True)
                self.job = None
                self.render_stopped()
                return
            self.job = None
            self.clip.update(room=room, path=path, window=settings)
            super(WeatherDialog, self).accept()

        def failed(error):
            stopped = self.job.cancel
            self.job = None
            if stopped:
                self.render_stopped()
            else:
                self.busy(False)
                self.note(error, True)

        def advance(value):
            if self.job and not self.job.cancel:
                self.progress.setValue(int(value*100))
                self.note(f'Rendering window   ·   {int(value*100)}%')

        self.job = style.Job(lambda job: compose(room, **settings, cancelled=lambda: job.cancel,
                                                progress=job.events.progress.emit)).start(done, failed, advance)

    def reject(self):
        if self.job:
            self.job.cancel = True
            self.resume_edits = False
            self.note('Stopping render…')
            self.cancel.setEnabled(False)
            return
        super().reject()

    def done(self, result):
        self.closed = True
        for tile in self.tiles.values():
            if tile.job:
                tile.job.cancel = True
                tile.job = None
        self.stills.clear()
        self.cancel_preview()
        super().done(result)
