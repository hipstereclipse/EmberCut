"""A camera gallery for starting a room or trying new finishes on the current one."""
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from PySide6.QtCore import QRectF, QSettings, QSize, Qt, Slot
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QLineEdit, QListView, QListWidget,
                               QListWidgetItem, QStyle, QStyledItemDelegate,
                               QVBoxLayout)

import room_data as data
import room_look
import room_looks as looks
import room_starters as starters
import room_life
import room_view
from scene_start import plain
from style import ACCENT, INK, MUTED, Job, box, button, combo, icon, label, line, tool


def preview(room):
    """Never render timeline media or write to disk while browsing."""
    mode = 'camera' if room['objects'] else 'orbit'
    view = room_view.Projection(room, mode, 480, 270)
    image, _ = room_view.draw(room, view, mode)
    return room_look.grade(image, room) if mode == 'camera' else image


def layout_id(room):
    """Ignore stale factory thumbnails if a layout or its opening shot changes."""
    return hashlib.sha256(json.dumps(room, sort_keys=True).encode()).hexdigest()


@lru_cache(maxsize=len(starters.STARTERS))
def poster(key):
    room = starters.make(key)
    path = Path(__file__).parent/'scenes'/'posters'/'rooms'/(key+'.jpg')
    image = QImage(str(path))
    if not image.isNull() and image.text('layout') == layout_id(room):
        return image
    return preview(room)


class _Cards(QListWidget):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = self.viewport().width()
        stride = max(160, (width-10)//max(2, width//222))
        self.setGridSize(QSize(stride, round((stride-16)*9/16)+68))


class _Delegate(QStyledItemDelegate):
    def __init__(self, gallery):
        super().__init__(gallery.cards)
        self.gallery = gallery

    def sizeHint(self, option, index):
        return self.gallery.cards.gridSize()

    def paint(self, painter, option, index):
        key = index.data(Qt.UserRole)
        name, group = self.gallery.entries[key][:2]
        selected = option.state & QStyle.State_Selected
        hovered = option.state & QStyle.State_MouseOver
        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        bounds = QRectF(option.rect).adjusted(6,6,-6,-6)
        edge = QPainterPath()
        edge.addRoundedRect(bounds, 8, 8)
        painter.setClipPath(edge)
        background = '#372e24' if selected else '#282b30' if hovered else '#191c20'
        painter.fillPath(edge, QColor(background))
        frame = bounds.adjusted(0,0,0,-53).toRect()
        image = self.gallery.images.get(key)
        if image:
            painter.drawImage(frame, image)
        else:
            painter.setPen(QColor(MUTED))
            painter.drawText(frame, Qt.AlignCenter,
                             'Preview unavailable' if key in self.gallery.errors else 'Preparing view…')
        if key in self.gallery.favorites:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(14,16,18,210))
            x, y = frame.right()-31, frame.top()+6
            painter.drawEllipse(x,y,26,26)
            icon('star',ACCENT,16,True).paint(painter,x+5,y+5,16,16)
        font = painter.font()
        for i, text in enumerate((name,group)):
            font.setPixelSize(12 if i else 14)
            font.setBold(not i)
            painter.setFont(font)
            painter.setPen(QColor(ACCENT if selected else MUTED if i else INK))
            area = frame.adjusted(11,0,-9,0)
            area.setTop(frame.bottom()+6+20*i)
            area.setHeight(19)
            painter.drawText(area, Qt.AlignVCenter | Qt.AlignLeft,
                             painter.fontMetrics().elidedText(text, Qt.ElideRight, area.width()))
        painter.setClipping(False)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(ACCENT if selected else '#9b8262' if hovered else '#32353a'),
                            2 if selected else 1))
        painter.drawPath(edge)
        painter.restore()


class RoomGallery(QDialog):
    """The chosen document is detached from the editor until the user accepts."""

    def __init__(self, parent=None, current=None):
        super().__init__(parent)
        self.current = current
        self.styling = current is not None
        self.key = self.room = self.job = None
        self.pending = self.rendering = None
        self.closed = False
        self.images, self.errors = {}, set()
        self.favorites = set() if self.styling else set(QSettings().value('roomFavorites', [], type=list))
        title = 'Style this room' if self.styling else 'Start a 3D room'
        self.setWindowTitle(title+' · Embercut')
        self.resize(1240, 776)
        self.setMinimumSize(880, 590)
        root = QVBoxLayout(self)
        root.setContentsMargins(20,16,20,18)
        root.setSpacing(12)
        head,row = box(True, gap=12)
        root.addWidget(head)
        row.addWidget(label(title,'head'))
        row.addStretch()
        if self.styling:
            self.entries = {key:(looks.STYLES[key].name, reason or 'More styles',
                                 looks.STYLES[key].description, key)
                            for key,reason in looks.ranked(current)}
            row.addWidget(label('Closest matches first   ·   Your layout and cameras stay in place','hint'))
        else:
            featured = ('sunburst','yuletide','tidal','duvet','inkfire','matinee','florist','beacon',
                        'prairie','moons','riviera','vinyl','whiteout','marais','lesson',
                        'estate','wedding','observatory','gambit','larch','library','palace','silver',
                        'halloween','coast','archive','thanksgiving','breakfast','diwali','skyline','easter','storybook')
            order = {k:i for i,k in enumerate(featured)}
            self.entries = dict(sorted(starters.STARTERS.items(),
                                       key=lambda pair:order.get(pair[0],len(order))))
            row.addWidget(button('Open room…', self.open_room, '', 'folder'))
            row.addWidget(button('Start blank', self.blank, '', 'plus'))
        row.addWidget(button('Cancel', self.reject, 'flat'))
        body, columns = box(True, gap=15)
        root.addWidget(body,1)
        left,col = box(False,gap=7)
        columns.addWidget(left,1)
        filters,row = box(True,(6,0,6,0),9)
        col.addWidget(filters)
        self.search = QLineEdit()
        self.search.setAccessibleName('Find styles' if self.styling else 'Find starter rooms')
        self.search.setPlaceholderText('Search palettes and styles' if self.styling else
                                       'Search rooms, holidays, objects or weather')
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon('search'),QLineEdit.LeadingPosition)
        row.addWidget(self.search,1)
        self.group = combo(['All rooms','Favorites',*dict.fromkeys(s[1] for s in self.entries.values())])
        self.group.setFixedWidth(152)
        self.group.setAccessibleName('Room collection')
        self.group.setVisible(not self.styling)
        row.addWidget(self.group)
        self.count = label('', 'hint')
        row.addWidget(self.count)
        self.cards = _Cards()
        self.cards.setAccessibleName('Room styles' if self.styling else 'Starter rooms')
        self.cards.setViewMode(QListView.IconMode)
        self.cards.setResizeMode(QListView.Adjust)
        self.cards.setMovement(QListView.Static)
        self.cards.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.cards.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cards.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.cards.setMouseTracking(True)
        self.cards.setItemDelegate(_Delegate(self))
        self.cards.setGridSize(QSize(224,185))
        col.addWidget(self.cards,1)
        self.empty = label('','muted')
        self.empty.setAlignment(Qt.AlignCenter)
        col.addWidget(self.empty,1)
        self.items, self.terms = {}, {}
        for key,(name,group,desc,style) in self.entries.items():
            item = QListWidgetItem(name,self.cards)
            item.setToolTip(desc)
            item.setData(Qt.UserRole,key)
            self.items[key] = item
            words = [key,name,group,desc]
            if style:
                words.extend((style,looks.STYLES[style].name,looks.STYLES[style].description))
            if not self.styling:
                room = starters.make(key)
                words.extend((room.get('weather','Clear'),data.VIEWS[room['outside']],room.get('sky','')))
                words.extend(c['name'] for c in room['cameras'])
                if data.outdoor_motion(room):
                    words.append('animated outdoors')
                if room.get('fire_loop'):
                    words.append('animated fire crackle')
                if room_life.has_cues(room):
                    words.append('animation cues')
                if room.get('garden'):
                    import nature
                    words.extend(('plants wildlife outdoors',))
                    for item in room['garden']:
                        words.extend((nature.ITEMS[item['key']]['name'], item.get('season','')))
                if group in ('Christmas','Holidays'):
                    words.extend(('holiday','holidays'))
                if group=='Christmas':
                    words.append('xmas')
                for obj in room['objects']:
                    words.extend((obj['name'],obj['kind'],room_life.tags(obj['kind']),obj.get('season','')))
                    words.extend(obj[k] for k in data.DECOR.get(obj['kind'],{}) if k in obj)
                    words.extend((obj.get('textile',''), obj.get('finish','')))
                    if fire := obj.get('fire'):
                        words.extend((fire.get('wood',''), fire.get('flame_color',''), 'mantel'))
                        if fire.get('burn'):
                            words.append('burn schedule coals')
                    if obj.get('rug_outline'):
                        words.append('shaped rug cut outline')
                    if obj['kind']=='rug':
                        from rug_catalog import DESIGNS
                        words.append(DESIGNS.get(obj.get('rug_pattern'), ''))
                    for cue in room_life.cues(obj):
                        words.append(room_life.ACTIONS[obj['kind']][cue['state']])
                if any(o.get('throw','None') != 'None' for o in room['objects']):
                    words.extend(('throw','blanket','couch'))
            self.terms[key] = plain(' '.join(words)).replace("'","")

        panel,side = box(False,16,9,'panel')
        panel.setFixedWidth(354)
        self.panel = panel
        columns.addWidget(panel)
        top,row = box(True)
        row.addWidget(label('DRAFT PREVIEW','section'))
        row.addStretch()
        self.star = tool('star','Add to favorites',self.toggle_favorite)
        self.star.setVisible(not self.styling)
        row.addWidget(self.star)
        side.addWidget(top)
        self.photo = label('','hint')
        self.photo.setFixedSize(322,181)
        self.photo.setAlignment(Qt.AlignCenter)
        self.photo.setStyleSheet('background:#101215;border-radius:6px;')
        side.addWidget(self.photo)
        self.name = label('', 'head')
        self.name.setStyleSheet('font-size:23px')
        side.addWidget(self.name)
        self.description = label('','muted')
        self.description.setWordWrap(True)
        side.addWidget(self.description)
        self.details = label('','hint')
        self.details.setWordWrap(True)
        side.addWidget(self.details)
        side.addWidget(line())
        if self.styling:
            self.finishes = QCheckBox('Include walls, floor and furniture')
            self.lighting = QCheckBox('Include lighting and camera look')
            for control in (self.finishes,self.lighting):
                control.setChecked(True)
                control.toggled.connect(self.scope_changed)
                side.addWidget(control)
            note = label('Throws, pillows, tree decorations and other accents change with the palette.','hint')
            note.setWordWrap(True)
            side.addWidget(note)
        else:
            self.camera = combo([])
            self.weather = combo(list(data.WEATHER))
            self.style_choice = combo([])
            self.style_choice.setToolTip('Styles that suit this starter appear first.')
            self.pairing = label('','hint')
            self.pairing.setWordWrap(True)
            self.pairing.setStyleSheet('color:#d8bc97;')
            self.pairing.setToolTip('Open Music queue after placing the shot to hear or edit this suggestion.')
            side.addWidget(self.pairing)
            for title,control in (('Camera',self.camera),('Weather',self.weather),('Style',self.style_choice)):
                field,row = box(True)
                row.addWidget(label(title))
                control.setAccessibleName('Starter '+title.lower())
                control.setFixedWidth(222)
                row.addWidget(control)
                side.addWidget(field)
                control.activated.connect(self.configure)
        side.addStretch()
        self.use = button('Apply style' if self.styling else 'Create room',self.accept,
                          'accent','spark' if self.styling else 'layers')
        self.use.setMinimumHeight(39)
        side.addWidget(self.use)
        self.search.textChanged.connect(self.filter)
        self.group.currentIndexChanged.connect(self.filter)
        self.cards.currentItemChanged.connect(self.select)
        self.cards.itemActivated.connect(self.accept)
        self.filter()

    def filter(self):
        query = plain(self.search.text()).replace("'","").replace(".","").split()
        group = self.group.currentText()
        first = None
        count = 0
        for key,item in self.items.items():
            match = (self.group.currentIndex()==0 or
                     (key in self.favorites if group=='Favorites' else group==self.entries[key][1]))
            match = match and all(word in self.terms[key] for word in query)
            item.setHidden(not match)
            if match:
                first = first or item
                count += 1
        self.count.setText(str(count)+' of '+str(len(self.items)))
        self.cards.setVisible(bool(first))
        self.empty.setVisible(not first)
        self.empty.setText('Star a room to save it here.' if group=='Favorites' and not self.favorites
                           else 'No matches. Try another search or collection.')
        self.panel.setVisible(bool(first))
        if not first or self.key is None or self.items[self.key].isHidden():
            self.cards.setCurrentItem(first)
        self.cards.scrollToTop()
        self.load_next()

    def toggle_favorite(self):
        self.favorites.symmetric_difference_update({self.key})
        QSettings().setValue('roomFavorites', sorted(self.favorites))
        self.show_star()
        self.filter()
        self.cards.viewport().update()

    def show_star(self):
        saved = self.key in self.favorites
        self.star.setIcon(icon('star',ACCENT if saved else INK,solid=saved))
        action = 'Remove from favorites' if saved else 'Add to favorites'
        self.star.setToolTip(action)
        self.star.setAccessibleName(action)

    def styled(self, key):
        room = deepcopy(self.current)
        looks.apply(room,key,finishes=self.finishes.isChecked(),lighting=self.lighting.isChecked())
        return room

    def scope_changed(self):
        self.images.clear()
        self.errors.clear()
        self.cards.viewport().update()
        if self.key:
            self.configure()

    def select(self,item):
        self.pending = self.key = self.room = None
        if not item:
            return
        self.key = item.data(Qt.UserRole)
        name, group, desc, style = self.entries[self.key]
        self.name.setText(name)
        self.description.setText(desc)
        if self.styling:
            self.details.setText('Matches your '+group if group!='More styles' else 'More styles to try')
        else:
            from score_guide import ROOMS, playable
            from score_sets import BY_KEY
            picks = playable(ROOMS.get(self.key, ()))
            self.pairing.setVisible(bool(picks))
            if picks:
                self.pairing.setText('Suggested score   ·   '+BY_KEY[picks[0]].name)
            self.show_star()
            self.base = starters.make(self.key)
            self.camera.clear()
            self.camera.addItems([c['name'] for c in self.base['cameras']])
            self.camera.setCurrentIndex(self.base['active'])
            self.weather.setCurrentText(self.base.get('weather','Clear'))
            self.style_choice.clear()
            self.style_choice.addItem('As designed')
            for i,(key,reason) in enumerate(looks.ranked(self.base),1):
                style = looks.STYLES[key]
                self.style_choice.addItem(style.name,key)
                self.style_choice.setItemData(i,style.description+'\n'+reason,Qt.ToolTipRole)
                if i==1 and reason:
                    self.style_choice.setItemIcon(i,icon('spark',ACCENT))
        self.configure()

    def configure(self):
        if not self.key:
            return
        if self.styling:
            self.room = self.styled(self.key)
        else:
            self.room = deepcopy(self.base)
            self.room.update(active=self.camera.currentIndex(),weather=self.weather.currentText())
            if style := self.style_choice.currentData():
                looks.apply(self.room,style)
            shots = len(self.room['cameras'])
            camera_label = '1 camera' if shots == 1 else f'{shots} cameras'
            self.details.setText(f"{len(self.room['objects'])} objects   ·   {camera_label}   ·   "
                                 f"{data.VIEWS[self.room['outside']]}")
        self.photo.setText('Preparing view…')
        if self.key in self.images and (self.styling or self.room==self.base):
            self.show_image(self.images[self.key])
            self.pending = None
        else:
            self.pending = self.room
        self.load_next()

    def show_image(self, image):
        self.photo.setPixmap(QPixmap.fromImage(image).scaled(self.photo.size(), Qt.KeepAspectRatio,
                                                             Qt.SmoothTransformation))

    def load_next(self):
        """One worker at a time. Selected shots always take priority over the grid."""
        if self.closed or self.job is not None:
            return
        if self.pending:
            room, self.pending = self.pending, None
            key = self.key
            card = self.styling or room==self.base
        else:
            missing = [k for k,i in self.items.items() if not i.isHidden() and
                       k not in self.images and k not in self.errors]
            if not missing:
                return
            viewport = self.cards.viewport().rect()
            key = next((k for k in missing if viewport.intersects(self.cards.visualItemRect(self.items[k]))),
                       missing[0])
            room = self.styled(key) if self.styling else None
            card = True
        self.rendering = key, room, card
        self.job = Job((lambda _:poster(key)) if card and not self.styling else (lambda _:preview(room)))
        self.job.start(self.loaded, self.failed)

    @Slot(object)
    def loaded(self, image):
        if self.closed:
            return
        key, room, card = self.rendering
        self.job = None
        if room is self.room and self.room is not None:
            self.show_image(image)
        if card and (not self.styling or room==self.styled(key)):
            self.images[key] = image
            self.cards.viewport().update()
        self.load_next()

    @Slot(str)
    def failed(self, message):
        if self.closed:
            return
        key, room, card = self.rendering
        self.job = None
        if room is self.room and self.room is not None:
            self.photo.setText('Preview unavailable')
            self.photo.setToolTip(message)
        if card and (not self.styling or room==self.styled(key)):
            self.errors.add(key)
            self.cards.viewport().update()
        self.load_next()

    def blank(self):
        self.room = starters.make('empty')
        self.accept()

    def open_room(self):
        from room_ui import read_room
        room = read_room(self)
        if room:
            self.room = room
            self.accept()

    def accept(self):
        if self.room:
            super().accept()

    def done(self, result):
        self.closed = True
        super().done(result)
