"""Browse scene objects by room, function, appearance or motion."""
from collections import OrderedDict
from functools import lru_cache
from itertools import zip_longest
import unicodedata

import numpy as np
from PySide6.QtCore import QByteArray, QEvent, QMimeData, QPoint, QRect, QSettings, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QFont, QIcon, QImage, QImageReader, QPainter, QPixmap, QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QComboBox, QLineEdit, QListWidget, QListWidgetItem, QSizePolicy, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

import style

PROP_MIME = 'application/x-embercut-prop'

# Each path fits the same 24-unit canvas as the tools in style.py.
_ROOMS = {
    'Living room': 'M4 11V8q0-3 3-3h10q3 0 3 3v3M6 14h12m-12 0v-2a2 2 0 0 0-4 0v6h20v-6a2 2 0 0 0-4 0v2M5 18v2m14-2v2M12 5v9',
    'Kitchen': 'M3 10h18M5 10v7q0 3 3 3h8q3 0 3-3v-7M2 13h3m14 0h3M5 7h14M10 7V4h4v3',
    'Dining room': 'M4 3v6a3 3 0 0 0 6 0V3M7 3v18M19 3q-5 2-5 10h5M19 3v18',
    'Bedroom': 'M3 20V6h18v14M3 17h18M3 12h18M6 12V9h5v3m2 0V9h5v3',
    'Study': 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14M5 9l4 1M5 13l4 1',
    'Hall': 'M3 21h18M6 21V3h12v18M14 21V6L6 3m5 10v1',
    'Garden': 'M12 21V10M12 19q-7 0-9-6 6 0 9 6m0-2q2-5 8-6-1 6-8 6M12 10q-5 0-5-7l5 3 5-3q0 7-5 7Z',
    'Outdoors': 'M2 19 9 6l7 13H2Zm12-5 3-5 5 10h-6M17 3a2 2 0 1 1-1 4',
}
_FUNCTIONS = {
    'Animal': 'M12 12q-3 0-6 5t6 3q9 2 6-3-3-5-6-5ZM4 8a1.5 2 0 1 0 .01 0m5-5a1.5 2 0 1 0 .01 0m6 0a1.5 2 0 1 0 .01 0m5 5a1.5 2 0 1 0 .01 0',
    'Beds': _ROOMS['Bedroom'],
    'Books': 'M3 4h5v16H3zM8 7h5v13H8zM13 5l4-1 4 15-4 1zM4 8h3m2 8h3',
    'Cameras': 'M3 8h4l2-3h6l2 3h4v12H3zM16 14a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
    'Candle': 'M9 18v-8h6v8M4 18h16l-3 3H7zM12 7q-4 0 0-5 4 5 0 5Z',
    'Clocks': 'M12 3a9 9 0 1 0 .01 0M12 7v5l4 2',
    'Collectibles': 'M2 9l5-5h10l5 5-10 12ZM2 9h20M12 21 8 9l4-5 4 5-4 12',
    'Curtain': 'M2 4h20M4 4v16h5l-3-7q5-3 5-9m9 0v16h-5l3-7q-5-3-5-9M4 13h3m10 0h3',
    'Fireplace': 'M2 5h20M4 5v15m16-15v15M2 20h20M12 9q-1 3-4 5-3 6 4 6t3-7l-1 2q0-4-2-6Z',
    'Floor': 'M3 4h18v16H3zM3 9h18M3 15h18M9 4v5m6 0v6m-6 0v5',
    'Food': 'M12 8C3 3 0 15 8 21l4-1 4 1c8-6 5-18-4-13ZM12 8l-2-5m2 5q0-5 6-5-1 5-6 5',
    'Hobbies': 'M12 21a9 9 0 1 1 9-9q0 4-5 3-4 0-2 3 2 3-2 3ZM7 12h1m1-4h1m4 0h1m1 3h1',
    'Kitchenware': 'M4 9h13v7q0 4-4 4H8q-4 0-4-4zM17 10h2a3 3 0 0 1 0 6h-2M8 6V3m5 3V3',
    'Lighting': 'M7 3h10l4 10H3ZM12 13v8m-4 0h8m1-8v4',
    'Outdoor': 'M4 5h16v6H4zM2 15h20M6 11v9m12-9v9',
    'Plants': 'M7 14h10l-1 7H8ZM12 14q0-10 9-11-1 9-9 9m0 2Q3 13 3 6q7 0 9 8',
    'Radios': 'M3 8h18v12H3zM5 8l13-5M6 12h6m-6 4h6m5-4a2 2 0 1 0 .01 0',
    'Seating': 'M6 14v-3a2 2 0 0 0-4 0v7h20v-7a2 2 0 0 0-4 0v3ZM5 9V7q0-4 4-4h6q4 0 4 4v2M5 18v3m14-3v3',
    'Sky': 'M11 3A9 9 0 1 0 21 14Q9 16 11 3ZM18 3v6m-3-3h6',
    'Speakers': 'M5 3h14v18H5zM12 11a3.5 3.5 0 1 1-.01 0M12 6a1 1 0 1 1-.01 0',
    'Storage': 'M4 3h16v16H4zM4 11h16M11 7h2m-2 8h2M6 19v2m12-2v2',
    'Tables': 'M2 6h20v4H2zM6 10 4 20m14-10 2 10M5 16h14',
    'Tabletop': 'M4 15h16m-8 0v6m-4-13v3q0 4 4 4t4-4V8Zm4 0V3m0 5L8 4m4 4 4-4',
    'Televisions': 'M3 5h18v13H3zM8 21h8m-4 0v-3',
    'Textiles': 'M5 3h14v15H5zM5 14h14M5 18v3m5-3v3m4-3v3m5-3v3M8 7h8',
    'Wall decor': 'M3 4h18v16H3zM3 17l5-6 5 5 3-3 5 5M15 7a1.5 1.5 0 1 0 .01 0',
}
_ALL_ROOMS = 'M2 11 12 3l10 8M5 9v12h14V9M10 21v-7h4v7'
_ALL_FUNCTIONS = style.D['grid']


@lru_cache(None)
def _line_icon(path, color=style.GLYPH):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" '
           f'fill="none" stroke="{color}" stroke-width="1.65" stroke-linecap="round" '
           'stroke-linejoin="round"/></svg>')
    stamp = QPixmap(36, 36)
    stamp.fill(Qt.transparent)
    painter = QPainter(stamp)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    stamp.setDevicePixelRatio(2)
    return QIcon(stamp)


class _Category(QComboBox):
    """Retain icons in popup menus even where the closed label needs all the width."""
    def __init__(self, label, values, icons, default):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setIconSize(QSize(17, 17))
        self.addItem(_line_icon(default, style.ACCENT), label)
        for name in values:
            self.addItem(_line_icon(icons.get(name, default)), name)

    def initStyleOption(self, option):
        super().initStyleOption(option)
        if self.width() < self.fontMetrics().horizontalAdvance(option.currentText)+54:
            option.currentIcon = QIcon()


# The original clips predate searchable finish metadata. Keep their saved IDs.
_ORIGINALS = {
    'stone': ('Living room', 'Brown', 'Stone', 'fire mantel chimney christmas'),
    'gothic': ('Living room', 'Brown', 'Stone', 'fire mantel chimney'),
    'beeswax': ('Dining room', 'Cream', 'Wax', 'lighting candle brass flame'),
    'candlestick': ('Dining room', 'Red', 'Wax', 'lighting candle brass flame'),
    'lodge': ('Living room', 'Gray', 'Stone', 'fire mantel granite cabin'),
    'cat': ('Living room', 'Orange', 'Fur', 'kitten pet nap sleeping ear twitch tail flick nestle'),
    'timber': ('Living room', 'Brown', 'Chestnut', 'wood fire mantel brick'),
    'marble': ('Living room', 'White', 'Marble', 'fire mantel stone'),
    'walnut': ('Living room', 'Brown', 'Walnut', 'wood fire mantel tile'),
    'verdigris': ('Living room', 'Green', 'Copper', 'mantel iris hearth fire'),
    'rocaille': ('Living room', 'Gold', 'Marble', 'mantel rococo hearth fire'),
    'dragonoak': ('Living room', 'Brown', 'Oak', 'mantel dragon hearth fire'),
    'artdeco': ('Living room', 'Black', 'Marble', 'mantel art deco hearth fire'),
    'delft': ('Living room', 'Blue', 'Porcelain', 'mantel tile hearth fire'),
    'alhambra': ('Living room', 'Cream', 'Stone', 'mantel lace hearth fire'),
    'curtain': ('Living room', 'Red', 'Velvet', 'fabric drapes window wind'),
    'cloth': ('Bedroom', 'Cream', 'Linen', 'fabric curtain drapes window wind'),
    'evergreen': ('Living room', 'Green', 'Fir', 'tree evergreen winter holiday wind'),
    'flowers': ('Dining room', 'Red', 'Glass', 'floral vase wind'),
    'books': ('Study', 'Brown', 'Leather', 'library reading clock'),
    'lantern': ('Hall', 'Gold', 'Brass', 'lighting lamp'),
    'kettle': ('Kitchen', 'Copper', 'Copper', 'teapot tea pot'),
    'logs': ('Living room', 'Brown', 'Willow', 'basket firewood hearth'),
    'gifts': ('Living room', 'Red', 'Paper', 'christmas presents packages winter'),
    'inset': ('Living room', 'Black', 'Iron', 'hearth grate fire coals embers'),
    'ufo': ('Outdoors', 'Silver', 'Metal', 'flying saucer alien ship hover'),
    'meteor': ('Outdoors', 'Orange', 'Stone', 'shooting star comet streak'),
    'sky-lantern': ('Outdoors', 'Orange', 'Paper', 'lighting flying flame drift'),
}


def _plain(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))


def _entry(p):
    room, color, material, tags = _ORIGINALS.get(p['id'], ('', '', '', ''))
    entry = dict(room=room, color=color, material=material, tags=tags, animations=[])
    entry.update(p)
    if entry['group'] == 'Plant':
        entry['group'] = 'Plants'
    details = [entry[k] for k in ('name', 'group', 'room', 'color', 'material') if entry[k]]
    entry['summary'] = '  ·  '.join([*details, *entry['animations']])
    entry['keywords'] = _plain(' '.join((entry['summary'], p['id'], entry['tags'])))
    return entry


def _featured(matches, entries):
    """Mix functions and forms before showing all finishes of the same piece."""
    matches.sort(key=lambda i: not entries[i]['animations'])
    for field in ('tags', 'group'):
        buckets = {}
        for i in matches:
            buckets.setdefault(entries[i][field], []).append(i)
        if field == 'tags':
            # Adjacent series often have identical palettes in catalog order.
            for n, bucket in enumerate(buckets.values()):
                start = n * 3 % len(bucket)
                bucket[:] = bucket[start:] + bucket[:start]
        matches = [i for row in zip_longest(*buckets.values()) for i in row if i is not None]
    return matches


def _thumbnail(path, fallback=None):
    reader = QImageReader(str(path))
    size = reader.size()
    if size.isValid():
        reader.setScaledSize(size.scaled(264, 184, Qt.KeepAspectRatio))
    image = reader.read()
    if image.isNull() and fallback and fallback != path:
        return _thumbnail(fallback)
    if image.isNull() or not image.hasAlphaChannel():
        return image
    # Animation plates reserve space for flames and other movement. Use the
    # visible bounds for the shelf without changing the actual layer size.
    mask = image.convertToFormat(QImage.Format_Alpha8)
    pixels = np.frombuffer(mask.constBits(), np.uint8).reshape(mask.height(), mask.bytesPerLine())
    y, x = np.nonzero(pixels[:, :mask.width()] > 4)
    if not x.size:
        return image
    return image.copy(int(x.min()), int(y.min()), int(x.max()-x.min()+1), int(y.max()-y.min()+1))


def _swatch(name):
    tones = dict(cream='#ffe1aa', copper='#c47b4d', gold='#deab56', orange='#e18d40',
                 brown='#915738', red='#bc4242', green='#539168', blue='#477799')
    color = QColor(tones.get(name.casefold(), name))
    if not color.isValid():
        return QIcon()
    stamp = QPixmap(32, 32)
    stamp.fill(Qt.transparent)
    painter = QPainter(stamp)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QColor(style.GLYPH))
    painter.setBrush(color)
    painter.drawEllipse(3, 3, 26, 26)
    painter.end()
    stamp.setDevicePixelRatio(2)
    return QIcon(stamp)


class _Card(QStyledItemDelegate):
    """One delegate paints all visible cells, including the two corner buttons."""
    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        grid = self.parent()
        i = index.data(Qt.UserRole)
        entry = grid.shelf.entries[i]
        hover = bool(option.state & QStyle.State_MouseOver)
        focus = bool(option.state & QStyle.State_HasFocus)
        active = hover or focus
        starred = entry['id'] in grid.shelf.favorites
        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        rect = option.rect.adjusted(3, 3, -3, -3)
        card = QRadialGradient(rect.center(), rect.width()*.75)
        card.setColorAt(0, QColor('#574836' if active else '#3a3c3e'))
        card.setColorAt(1, QColor('#302922' if active else '#1d2024'))
        painter.setBrush(card)
        painter.setPen(QColor(style.ACCENT if active else '#33363a'))
        painter.drawRoundedRect(rect, 7, 7)

        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(QFont.Medium)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        caption = rect.adjusted(6, 0, -6, -5)
        lines = [entry['name']]
        if rect.height() >= 86 and metrics.horizontalAdvance(lines[0]) > caption.width()-3:
            words = lines[0].split()
            split = len(words)-1
            while split > 1 and metrics.horizontalAdvance(' '.join(words[:split])) > caption.width():
                split -= 1
            if split:
                lines = [' '.join(words[:split]), ' '.join(words[split:])]
        caption.setTop(caption.bottom()+1 - metrics.height()*len(lines))
        art = rect.adjusted(6, 6, -6, 0)
        art.setBottom(caption.top()-4)
        pix = grid.images.get(i)
        if pix is not None and not pix.isNull():
            box = QRect(art)
            box.setSize(pix.size().scaled(art.size(), Qt.KeepAspectRatio))
            box.moveCenter(art.center())
            painter.drawPixmap(box, pix)
        elif pix is not None:
            style.icon('image', style.MUTED).paint(painter, art, Qt.AlignCenter)
        painter.setPen(QColor('#f2d1a8' if active else style.INK))
        caption.setHeight(metrics.height())
        for line in lines:
            painter.drawText(caption, Qt.AlignCenter, metrics.elidedText(line, Qt.ElideRight, caption.width()))
            caption.translate(0, metrics.height())

        # Keep controls legible on both light and dark objects.
        painter.setPen(QColor(255, 255, 255, 28))
        painter.setBrush(QColor(12, 13, 15, 156))
        play = QRect(rect.left()+3, rect.top()+3, 20, 20)
        star = play.translated(rect.width()-26, 0)
        painter.drawEllipse(play)
        if starred:
            painter.setPen(QColor('#9d805a'))
            painter.setBrush(QColor(25, 22, 19, 225))
        painter.drawEllipse(star)
        style.icon('play', style.ACCENT if active else style.GLYPH, 11).paint(painter, play.adjusted(5, 4, -3, -4))
        tint = style.ACCENT if starred else style.INK if active else style.GLYPH
        style.icon('star', tint, 14, solid=starred).paint(painter, star.adjusted(3, 3, -3, -3))
        painter.restore()


class _Grid(QListWidget):
    def __init__(self, shelf):
        super().__init__(shelf)
        self.shelf = shelf
        self.job = self.pressed_target = None
        self.images = OrderedDict()
        self.setAccessibleName('Scene objects')
        self.setAccessibleDescription('Enter to add, Space to preview, F to favorite. Drag onto the scene to position.')
        self.setViewMode(QListWidget.IconMode)
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static)
        self.setSelectionMode(QListWidget.SingleSelection)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet('QListWidget {border:none;background:transparent;}')
        self.setDragDropMode(QListWidget.DragOnly)
        self.setUniformItemSizes(True)
        self.setItemDelegate(_Card(self))
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(94)
        self.verticalScrollBar().valueChanged.connect(self.load_visible)
        self.currentRowChanged.connect(self.describe_selection)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width, height = self.viewport().width(), self.viewport().height()
        # QListView wraps on exact fits, so leave a single pixel at the right.
        columns = max(1, (width-1)//124)
        rows = max(1, height//94)
        self.setGridSize(QSize((width-1)//columns, min(152, height//rows)))
        self.load_visible()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_visible()

    def load_visible(self):
        """Decode just the visible rows and one ahead, including after a fast scroll."""
        size = self.gridSize()
        if self.job or not self.isVisible() or min(size.width(), size.height()) <= 0:
            return
        columns = max(1, self.viewport().width()//size.width())
        first = self.verticalScrollBar().value()//size.height()*columns
        stop = first + (self.viewport().height()//size.height()+2)*columns
        self.cache_limit = max(128, stop-first)
        paths = []
        for row in range(first, min(stop, self.count())):
            i = self.item(row).data(Qt.UserRole)
            if i in self.images:
                self.images.move_to_end(i)
            elif len(paths) < 8:
                entry = self.shelf.entries[i]
                paths.append((i, entry.get('thumbnail') or entry['preview'], entry['preview']))
        if paths:
            self.job = style.Job(lambda _: [(i, _thumbnail(p, full)) for i, p, full in paths]).start(self.install)

    def install(self, images):
        self.job = None
        for i, image in images:
            self.images[i] = QPixmap.fromImage(image)
        while len(self.images) > self.cache_limit:
            self.images.popitem(last=False)
        self.viewport().update()
        self.load_visible()

    def describe_selection(self):
        self.shelf.describe(self.shelf.selected_index() if self.hasFocus() else -1)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.describe_selection()

    def target(self, event):
        pos = event.position().toPoint()
        item = self.itemAt(pos)
        if item is None:
            return None
        rect = self.visualItemRect(item)
        part = 'add'
        if pos.y() - rect.top() < 29:
            if pos.x() - rect.left() < 29:
                part = 'preview'
            elif rect.right() - pos.x() < 29:
                part = 'star'
        return item.data(Qt.UserRole), part

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        target = self.target(event)
        if target:
            self.shelf.describe(*target)
        else:
            self.describe_selection()

    def mousePressEvent(self, event):
        self.pressed_target = self.target(event) if event.button() == Qt.LeftButton else None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        target, self.pressed_target = self.pressed_target, None
        super().mouseReleaseEvent(event)
        if target and target == self.target(event) and event.button() == Qt.LeftButton:
            self.shelf.activate(*target)

    def keyPressEvent(self, event):
        action = {Qt.Key_Enter: 'add', Qt.Key_Return: 'add', Qt.Key_Space: 'preview', Qt.Key_F: 'star'}
        if event.key() in action:
            self.shelf.activate(self.shelf.selected_index(), action[event.key()])
        else:
            super().keyPressEvent(event)

    def mimeData(self, items):
        data = QMimeData()
        if items:
            i = items[0].data(Qt.UserRole)
            data.setData(PROP_MIME, self.shelf.entries[i]['id'].encode('utf-8'))
        return data

    def startDrag(self, actions):
        self.pressed_target = None
        if not self.currentItem():
            return
        drag = QDrag(self)
        drag.setMimeData(self.mimeData([self.currentItem()]))
        image = self.images.get(self.shelf.selected_index())
        if image is not None and not image.isNull():
            icon = image.scaled(28, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            drag.setPixmap(icon)
            drag.setHotSpot(QPoint(-12, -10))
        drag.exec(Qt.CopyAction)


class Catalog(QWidget):
    """The signals always identify the original props.catalog index, even after sorting."""
    added = Signal(int)
    preview = Signal(int)

    def __init__(self, parent, catalog):
        super().__init__(parent)
        self.entries = [_entry(p) for p in catalog]
        self.favorites = set(QSettings().value('propFavorites', [], type=list))
        self.recent = QSettings().value('propRecent', [], type=list)
        self.setObjectName('panel')
        self.setAttribute(Qt.WA_StyledBackground)
        self.setMinimumSize(510, 205)
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 7, 8, 6)
        root.setSpacing(5)
        head, row = style.box(True, gap=5)
        root.addWidget(head)
        self.search = QLineEdit()
        self.search_icon = self.search.addAction(style.icon('search'), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName('Search objects by name, room, function, finish or animation')
        self.search.setPlaceholderText('Search objects')
        self.search.installEventFilter(self)
        self.search.returnPressed.connect(lambda: self.activate(self.selected_index()))
        self.search.textChanged.connect(self.filter)
        row.addWidget(self.search, 3)

        def picker(label, values, layout=row, category=None):
            combo = _Category(label, values, *category) if category else style.combo([label, *values])
            combo.setStyleSheet('QComboBox {padding-right:2px;} QComboBox::drop-down {width:17px;}')
            combo.setAccessibleName(label)
            combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            combo.setMinimumWidth(80)
            combo.view().setMinimumWidth(180)
            combo.currentIndexChanged.connect(self.filter)
            layout.addWidget(combo, 2)
            return combo

        def choices(field):
            return sorted({p[field] for p in self.entries if p[field]}, key=_plain)

        self.room = picker('All rooms', choices('room'), category=(_ROOMS, _ALL_ROOMS))
        self.shortcuts, rooms = style.box(True, gap=1)
        self.shortcuts.hide()
        self.room_buttons = {}
        for name, path in _ROOMS.items():
            if self.room.findText(name) < 0:
                continue
            tip = 'Show objects for '+name.lower()
            button = style.button('', lambda n=name: self.choose_room(n), 'flat', tip=tip)
            button.setAccessibleName(tip)
            button.setFixedSize(28, 29)
            button.setCheckable(True)
            button.setIcon(_line_icon(path))
            button.setIconSize(QSize(18, 18))
            rooms.addWidget(button)
            self.room_buttons[name] = button
        row.addWidget(self.shortcuts)
        self.function = picker('All functions', choices('group'), category=(_FUNCTIONS, _ALL_FUNCTIONS))
        self.sort = picker('Featured', ['Name A–Z', 'Name Z–A', 'Smallest first', 'Largest first', 'Recent first',
                                        'By room', 'By function', 'By color', 'By material'])
        for w, minimum in ((self.room, 106), (self.function, 109), (self.sort, 111)):
            w.setMinimumWidth(minimum)
        self.sort.setAccessibleName('Sort objects')
        self.sort.setToolTip('Sort objects. Size uses the default width in the scene.')
        self.stars = style.tool('star', 'Favorites only')
        self.stars.setCheckable(True)
        self.stars.toggled.connect(self.filter)
        row.addWidget(self.stars)
        self.more = style.button('', style='flat', symbol='controls', tip='Filter by color, material or animation')
        self.more.setAccessibleName('More filters')
        self.more.setCheckable(True)
        row.addWidget(self.more)
        self.extra, fields = style.box(True, gap=5)
        self.extra.hide()
        root.addWidget(self.extra)
        self.more.toggled.connect(self.extra.setVisible)
        self.color = picker('All colors', choices('color'), fields)
        for index in range(1, self.color.count()):
            self.color.setItemIcon(index, _swatch(self.color.itemText(index)))
        self.material = picker('All materials', choices('material'), fields)
        motions = sorted({a for p in self.entries for a in p['animations']}, key=_plain)
        self.animation = picker('All animations', motions, fields)

        self.grid = _Grid(self)
        root.addWidget(self.grid, 1)
        self.no_matches = style.label('', 'muted')
        self.no_matches.setAlignment(Qt.AlignCenter)
        root.addWidget(self.no_matches, 1)
        footer, bar = style.box(True, (3, 0, 2, 0), 10)
        root.addWidget(footer)
        self.count = style.label('', 'badge')
        bar.addWidget(self.count)
        self.status = style.label('', 'hint')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.status, 1)
        self.clear = style.button('Clear filters', self.reset, 'flat', 'close', style.ACCENT)
        bar.addWidget(self.clear)
        self.filter()

    def selected_index(self):
        item = self.grid.currentItem()
        return item.data(Qt.UserRole) if item else -1

    def choose_room(self, name):
        index = self.room.findText(name)
        self.room.setCurrentIndex(0 if self.room.currentIndex() == index else index)

    def eventFilter(self, sender, event):
        if sender == self.search and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Down:
            if self.grid.count():
                self.grid.setFocus()
                self.grid.describe_selection()
            return True
        return super().eventFilter(sender, event)

    def activate(self, i, part='add'):
        if i < 0:
            return
        if part == 'star':
            self.favorites.symmetric_difference_update({self.entries[i]['id']})
            QSettings().setValue('propFavorites', sorted(self.favorites))
            if self.stars.isChecked():
                self.filter()
            else:
                self.grid.viewport().update()
                self.describe(i, part)
        elif part == 'preview':
            self.preview.emit(i)
        else:
            self.added.emit(i)

    def record_add(self, index):
        """Call after a successful add, including drops and the preview dialog."""
        key = self.entries[index]['id']
        self.recent = [key] + [k for k in self.recent if k != key][:49]
        QSettings().setValue('propRecent', self.recent)
        if self.sort.currentIndex() == 5:
            self.filter()

    def describe(self, i=-1, part='add'):
        if i < 0:
            text = 'Click to add  ·  Drag to place  ·  Space to preview  ·  F to favorite'
        else:
            p = self.entries[i]
            if part == 'star':
                text = ('Remove from favorites' if p['id'] in self.favorites else 'Add to favorites')+'  ·  '+p['name']
            elif part == 'preview':
                text = 'Preview  ·  '+p['summary']
            else:
                text = p['summary']
        self.status.setText(self.status.fontMetrics().elidedText(text, Qt.ElideRight, self.status.width()))
        self.status.setToolTip(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.shortcuts.setVisible(self.width() >= 1020 and len(self.room_buttons) >= 3)
        self.search_icon.setVisible(self.width() >= 550)
        self.search.setPlaceholderText('Search objects' if self.width() >= 590 else 'Search')
        self.room.setItemText(0, 'All rooms' if self.width() >= 770 else 'Room')
        self.function.setItemText(0, 'All functions' if self.width() >= 770 else 'Function')
        self.update_filters()
        self.describe()

    def update_filters(self):
        for name, button in self.room_buttons.items():
            active = self.room.currentText() == name
            button.setChecked(active)
            button.setIcon(_line_icon(_ROOMS[name], style.ACCENT if active else style.GLYPH))
        saved = self.stars.isChecked()
        self.stars.setIcon(style.icon('star', style.ACCENT if saved else style.GLYPH, solid=saved))
        count = sum(w.currentIndex() > 0 for w in (self.color, self.material, self.animation))
        title = 'Filters' if self.width() >= 710 else ''
        self.more.setIcon(style.icon('controls', style.ACCENT if count else style.GLYPH))
        self.more.setText((title + (f' ({count})' if count and self.width() >= 590 else '')).strip())

    def reset(self):
        for w in (self.room, self.function, self.color, self.material, self.animation, self.stars, self.search):
            with QSignalBlocker(w):
                if w is self.search:
                    w.clear()
                elif w is self.stars:
                    w.setChecked(False)
                else:
                    w.setCurrentIndex(0)
        self.filter()

    def filter(self):
        terms = _plain(self.search.text()).split()
        criteria = [(k, w.currentText()) for k, w in (
            ('room', self.room), ('group', self.function), ('color', self.color), ('material', self.material))
                    if w.currentIndex() > 0]
        stars = self.stars.isChecked()
        animation = self.animation.currentText() if self.animation.currentIndex() else None
        matches = [i for i, p in enumerate(self.entries)
                   if (not stars or p['id'] in self.favorites)
                   and (not animation or animation in p['animations'])
                   and all(p[k] == value for k, value in criteria)
                   and all(term in p['keywords'] for term in terms)]
        order = self.sort.currentIndex()
        if order in (1, 2):
            matches.sort(key=lambda i: _plain(self.entries[i]['name']), reverse=order == 2)
        elif order in (3, 4):
            matches.sort(key=lambda i: self.entries[i]['w'], reverse=order == 4)
        elif order == 5:
            positions = {key: j for j, key in enumerate(self.recent)}
            matches.sort(key=lambda i: positions.get(self.entries[i]['id'], len(positions)))
        elif order >= 6:
            field = ('room', 'group', 'color', 'material')[order-6]
            matches.sort(key=lambda i: (_plain(self.entries[i][field]), _plain(self.entries[i]['name'])))
        elif not terms:
            matches = _featured(matches, self.entries)

        with QSignalBlocker(self.grid):
            self.grid.clear()
            for i in matches:
                p = self.entries[i]
                item = QListWidgetItem(p['name'])
                item.setData(Qt.UserRole, i)
                item.setToolTip(p['summary']+'\nClick to add or drag onto the scene. Space previews, F saves a favorite.')
                self.grid.addItem(item)
            if matches:
                self.grid.setCurrentRow(0)
        self.grid.setVisible(bool(matches))
        self.grid.scrollToTop()
        self.grid.load_visible()
        self.no_matches.setVisible(not matches)
        self.no_matches.setText('Star an object to save it here.' if stars and not self.favorites
                                else 'No objects match these filters.')
        self.count.setText('1 object' if len(matches) == 1 else f'{len(matches)} objects')
        self.clear.setVisible(bool(terms or criteria or stars or animation))
        self.update_filters()
        self.describe()
