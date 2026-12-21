"""Start a local project, add a scene, and find individual clips in the editor."""
from collections import OrderedDict
from functools import cached_property
from pathlib import Path
import unicodedata
from PySide6.QtCore import (QTimer, QEvent, QRect, QRectF, Qt, QSize, QSignalBlocker, Signal, QSettings,
                            Slot, QVariantAnimation, QEasingCurve, QAbstractAnimation)
from PySide6.QtGui import QFont, QIcon, QImageReader, QPixmap, QPainter, QPainterPath, QColor, QPen, QLinearGradient
from PySide6.QtWidgets import (QWidget, QLabel, QVBoxLayout, QListWidget, QListWidgetItem, QScrollArea,
                               QPushButton, QLineEdit, QSizePolicy, QAbstractItemView, QButtonGroup,
                               QHBoxLayout, QStyle, QStyledItemDelegate)

from style import ROOT, box, line, button, icon, label, tool, combo, stamp, Job, brand, ACCENT, INK, MUTED, TRACK_COLORS
from util import DATA
from starters import catalog
import backgrounds


# A single shortcut across the latest collections. Keep each card in its
# original collection so favorites and project references stay stable.
NEW_COLLECTIONS = frozenset(('In motion', 'Changing light', 'Slow burns', 'Estate escapes'))


def plain(text):
    text = unicodedata.normalize('NFKD', text.casefold().replace('’', "'"))
    return ''.join(c for c in text if not unicodedata.combining(c))


def scaled_art(path, width=640):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and (size.width() > width or size.height() > width*9/16):
        reader.setScaledSize(size.scaled(width, round(width*9/16), Qt.KeepAspectRatio))
    return reader.read()


class Panorama(QWidget):
    """A wide crop of a bundled scene, decoded off the UI thread."""
    def __init__(self):
        super().__init__()
        self.landscape = QPixmap()
        self.loader = Job(lambda _: scaled_art(ROOT/'library'/'views'/'dawn.png', 1920))
        self.loader.start(self.loaded, lambda _: None)

    @Slot(object)
    def loaded(self, image):
        if not image.isNull():
            self.landscape = QPixmap.fromImage(image)
            self.update()

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            edge = QPainterPath()
            edge.addRoundedRect(QRectF(self.rect()), 12, 12)
            p.setClipPath(edge)
            p.fillRect(self.rect(), QColor('#191b20'))
            if self.landscape.isNull():
                return
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            # Frame the light above the valley and keep the text area quiet.
            p.translate(w, 0)
            p.scale(-1, 1)
            width = round(w*.93)
            height = round(width*self.landscape.height()/self.landscape.width())
            p.drawPixmap(0, min(0, round(.22*h-.08*height)), width, height, self.landscape)
            p.resetTransform()
            shade = QLinearGradient(0, 0, w, 0)
            for stop, alpha in [(0,255),(.14,252),(.34,207),(.58,68),(.76,10),(1,5)]:
                shade.setColorAt(stop, QColor(28,29,35,alpha))
            p.fillRect(self.rect(),shade)
            base = QLinearGradient(0, 0, 0, h)
            for stop, alpha in [(0,28),(.43,0),(.77,32),(1,135)]:
                base.setColorAt(stop,QColor(14,16,19,alpha))
            p.fillRect(self.rect(),base)
            p.setClipping(False)
            p.setPen(QPen(QColor(255,255,255,34), 1))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),12,12)


class Poster(QLabel):
    """Clip only the displayed thumbnail. The editor receives the original pixmap."""
    def __init__(self, card):
        super().__init__()
        self.card = card
        self.zoom = QVariantAnimation(self)
        self.zoom.setStartValue(0.)
        self.zoom.setEndValue(.013)
        self.zoom.setDuration(180)
        self.zoom.setEasingCurve(QEasingCurve.InOutSine)
        self.zoom.valueChanged.connect(self.repaint_frame)
        self.bleed = 0.
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def repaint_frame(self, fraction):
        self.bleed = fraction
        self.update()

    def hover(self, entering):
        self.zoom.setDirection(QAbstractAnimation.Forward if entering else QAbstractAnimation.Backward)
        if self.zoom.state() == QAbstractAnimation.Stopped:
            self.zoom.start()

    def paintEvent(self, event):
        image = getattr(self,'moving',None) or self.pixmap()
        if image.isNull() and self.text():
            return super().paintEvent(event)
        bounds = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        edge = QPainterPath()
        edge.addRoundedRect(bounds, 8, 8)
        with QPainter(self) as p:
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            p.setClipPath(edge)
            if image.isNull():
                p.fillPath(edge, QColor('#1a1d21'))
            else:
                x, y = self.width()*self.bleed, self.height()*self.bleed
                target = QRectF(self.rect()).adjusted(-x, -y, x, y)
                source = QRectF(image.rect())
                if self.card.preset.group == backgrounds.GROUP and not target.isEmpty():
                    # Only crop for display. The editor receives the original aspect ratio.
                    scale = max(target.width()/source.width(), target.height()/source.height())
                    crop = QRectF(0, 0, target.width()/scale, target.height()/scale)
                    crop.moveCenter(source.center())
                    source = crop
                p.drawPixmap(target, image, source)
            if self.card.isDown():
                p.fillPath(edge,QColor(0,0,0,45))
            p.setClipping(False)
            active = self.card.hasFocus() or self.card.underMouse()
            p.setPen(QPen(QColor(ACCENT) if active else QColor(255,255,255,28), 2 if active else 1))
            p.drawPath(edge)


class SceneCard(QPushButton):
    """A focusable scene. Only cards near the viewport need artwork and controls."""
    CAPTION = 52

    def __init__(self, page, preset, gallery):
        super().__init__(page.shelf)
        self.page, self.preset, self.gallery = page, preset, gallery
        self.layered = getattr(preset, 'layered', False)
        self.keywords = plain(preset.keywords+' '+preset.key)
        self.sort_name = plain(preset.name)
        self.setAccessibleName(preset.name)
        self.setAccessibleDescription(preset.group+' · Enter to use, S to favorite'+
                                      (', Space to preview' if preset.spec else ''))
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName('starter')
        self.clicked.connect(lambda: page.studio.start_preset(self))
        if self.layered:
            from score_guide import ARRANGEMENTS, PICTURES, playable
            from score_sets import BY_KEY
            # Suggest only a score the installed recordings can play.
            picks = playable(ARRANGEMENTS.get(preset.key, PICTURES[preset.spec.key]))
            hint = '\nSuggested score  ·  '+BY_KEY[picks[0]].name if picks else ''
            self.setToolTip(preset.mix.detail + hint)
        else:
            self.setToolTip(preset.name+'  ·  '+preset.group)

    @cached_property
    def art(self):
        art = Poster(self)
        art.setParent(self)
        art.setGeometry(0, 0, self.width(), self.height()-self.CAPTION)
        art.show()
        return art

    @cached_property
    def customize(self):
        control = tool('controls', 'Preview and customize '+self.preset.name+'   Space',
                       lambda: self.page.studio.customize_preset(self.preset)
                       if self.layered else self.gallery(self.preset.spec))
        control.setParent(self)
        control.move(self.width()-31, self.height()-39)
        control.show()
        return control

    @cached_property
    def star(self):
        control = button('', style='star')
        control.setParent(self)
        control.setFixedSize(28, 28)
        control.setCheckable(True)
        control.setChecked(self.preset.key in self.page.favorites)
        control.clicked.connect(lambda: self.page.toggle_star(self))
        control.move(self.width()-37, 9)
        control.show()
        return control

    def mount(self):
        if getattr(self, '_mounted', False):
            return
        self._mounted = True
        self.art.lower()
        if self.preset.spec:
            self.customize.raise_()
        self.set_star()

    def set_star(self):
        saved = self.star.isChecked()
        self.star.setIcon(icon('star',ACCENT if saved else '#f1ece5',solid=saved))
        action = 'Remove from favorites' if saved else 'Add to favorites'
        self.star.setToolTip(action+'   S')
        self.star.setAccessibleName(action+' · '+self.preset.name)

    def enterEvent(self, event):
        self.mount()
        self.art.hover(True)
        self.page.hover_preview(self)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if 'art' in self.__dict__:
            self.art.hover(False)
        if self.page.hover_card is self:self.page.hover_preview(None)
        super().leaveEvent(event)

    def resizeEvent(self, event):
        if 'art' in self.__dict__:
            self.art.resize(self.width(), self.height()-self.CAPTION)
        if 'star' in self.__dict__:
            self.star.move(self.width()-37, 9)
        if 'customize' in self.__dict__:
            self.customize.move(self.width()-31, self.height()-39)
        super().resizeEvent(event)

    def paintEvent(self, event):
        # Paint both captions directly. Long names never widen a column.
        with QPainter(self) as painter:
            rect = QRect(2, self.height()-46, self.width()-(38 if self.preset.spec else 4), 23)
            font = QFont(self.font())
            font.setPixelSize(15)
            font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(ACCENT if self.hasFocus() or self.underMouse() else INK))
            name = painter.fontMetrics().elidedText(self.preset.name, Qt.ElideRight, rect.width())
            painter.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, name)
            rect.translate(0, 19)
            font.setPixelSize(12)
            font.setWeight(QFont.Normal)
            painter.setFont(font)
            painter.setPen(QColor(MUTED))
            if self.layered:
                icon('layers', ACCENT, 14).paint(painter, rect.x(), rect.center().y()-7, 14, 14)
                rect.adjust(20, 0, 0, 0)
            subtitle = painter.fontMetrics().elidedText(self.preset.group, Qt.ElideRight, rect.width())
            painter.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, subtitle)

    def keyPressEvent(self, event):
        if event.modifiers() == Qt.NoModifier:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.click()
                return
            if event.key() == Qt.Key_S:
                self.mount()
                self.star.click()
                return
            if event.key() == Qt.Key_Space:
                if self.preset.spec:
                    self.customize.click()
                else:
                    self.page.studio.note('Press Enter to use this scene. Preview is available on scenes with a sliders icon.')
                return
            n = self.page.columns
            step = {Qt.Key_Left:-1, Qt.Key_Right:1, Qt.Key_Up:-n, Qt.Key_Down:n}.get(event.key())
            if step:
                items = self.page.matches
                index = items.index(self)+step
                if 0 <= index < len(items):
                    items[index].setFocus()
                    self.page.scroll.ensureWidgetVisible(items[index], 0, 8)
                elif index < 0:
                    self.page.search.setFocus()
                return
        super().keyPressEvent(event)


class SceneStart(QWidget):
    posterReady = Signal(object)
    POSTER_LIMIT = 36

    def hover_preview(self,card):
        self.hover_timer.stop()
        if self.hover_player:self.hover_player.stop()
        if self.hover_card:
            self.hover_card.art.moving=None
            self.hover_card.art.update()
        self.hover_card=card
        if card and QSettings().value('hoverPlayback',True,type=bool):self.hover_timer.start()

    def hideEvent(self,event):
        self.hover_preview(None)
        super().hideEvent(event)

    def draw(self,image):
        if self.hover_card and not image.isNull():
            self.hover_card.art.moving=QPixmap.fromImage(image)
            self.hover_card.art.update()

    def preview_scene(self):
        from player import Transport
        from util import mixed
        card=self.hover_card
        if not card or not card.isVisible() or not card.underMouse():return
        try:
            p=card.preset.project()
            if not p:return
            view=mixed(p)
            view['clips']=[dict(c,muted=True,duration=min(c['duration'],5)) for c in view['clips']
                           if c['start']<5 and not c['track'].startswith('A')]
            if not view['clips']:return
            scale=min(1.,384/max(view['width'],view['height']))
            for axis in ('width','height'):view[axis]=max(32,2*round(view[axis]*scale/2))
            view['fps']=10
            if not self.hover_player:self.hover_player=Transport(self,silent=True)
            self.hover_player.play(view,0)
        except (RuntimeError,ValueError,OSError,KeyError):
            self.hover_preview(None)

    def __init__(self, studio, gallery=None):
        super().__init__()
        self.studio = studio
        self.hover_card=self.hover_player=None
        self.hover_timer=QTimer(self,interval=460,singleShot=True)
        self.hover_timer.timeout.connect(self.preview_scene)
        self.favorites = set(QSettings().value('sceneFavorites', [], type=list))
        self.loader = self.chosen = None
        self.loaded = OrderedDict()
        self.matches = []
        self.adding = False
        self.setObjectName('home')
        self.setStyleSheet("""
            #home QWidget#navigation {background:#16181d;border-right:1px solid #282b32;}
            #home QPushButton#starter {background:transparent;border:none;padding:0;}
            #home QPushButton#star {background:rgba(12,13,15,120);border:1px solid rgba(255,255,255,36);border-radius:14px;padding:0;}
            #home QPushButton#star:checked {background:rgba(35,25,18,225);border-color:#bd7d50;}
            #home QPushButton#star:hover,#home QPushButton#star:focus {background:#252320;border-color:#ffb779;}
            #home QLabel#word {font-size:16px;letter-spacing:2.6px;}
            #home QLabel#hero {font-family:"Liberation Serif","Georgia","Times New Roman","Noto Serif";font-size:49px;color:#fff6eb;}
            #home QLabel#append {font-size:25px;font-weight:650;letter-spacing:-0.5px;color:#fff6eb;}
            #home QLabel#lead {font-size:14px;color:#dad9da;}
            #home QLabel#browserTitle {font-size:21px;font-weight:650;letter-spacing:-0.4px;}
            #home QLabel#kicker {font-size:11px;font-weight:650;letter-spacing:1.35px;color:#969ba6;padding:0 9px;}
            #home QLabel#total {font-size:13px;font-weight:550;color:#a0a5b0;}
            #home QPushButton#filter, #home QPushButton#recentPath {
                background:transparent;color:#c5c8d0;border:1px solid transparent;text-align:left;
                border-radius:6px;padding:6px 9px;font-size:14px;font-weight:520;}
            #home QPushButton#recentPath {font-size:13px;padding:4px 9px;}
            #home QPushButton#filter:hover,#home QPushButton#recentPath:hover {color:white;background:#23262d;}
            #home QPushButton#filter:checked {background:#382a22;color:#ffc391;font-weight:610;}
            #home QPushButton#filter:focus,#home QPushButton#recentPath:focus {border-color:#c98755;}
            #home QLineEdit,#home QComboBox {background:#191b20;border-radius:6px;padding:7px 9px;}
            #home QLineEdit:focus {border-color:#b78156;}
            #home QComboBox {padding-right:20px;}
            #home QPushButton#glass {background:rgba(34,36,42,205);border-color:rgba(255,255,255,52);padding:7px 13px;}
            #home QPushButton#glass:hover {background:#393c44;}
            #home QPushButton#glass:focus {border-color:#ffb779;}
            #home QPushButton#feature {background:rgba(12,14,16,150);border-color:rgba(255,255,255,44);
                padding:7px 10px;color:#fff6ea;font-size:12px;}
            #home QPushButton#feature:hover,#home QPushButton#feature:focus {background:#24221e;border-color:#ffb779;}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        self.nav, side = box(False, (14,21,14,12), 5, 'navigation')
        self.nav.setAttribute(Qt.WA_StyledBackground)
        self.nav.setFixedWidth(222)
        layout.addWidget(self.nav)
        mark, mark_row = box(True, (8,0,0,0))
        mark_row.addWidget(brand())
        mark_row.addStretch()
        side.addWidget(mark)
        side.addSpacing(18)
        self.open = button('Open project', studio.open, '', 'folder', tip='Open project   Ctrl+O')
        self.blank = button('Start blank', studio.show_editor, 'filter', 'plus', tip='Open an empty timeline')
        self.restore = button('Restore draft', studio.restore, 'filter', 'undo')
        self.back = button('Back to editor', studio.show_editor, 'ai', 'back', tip='Return without adding a scene   Esc')
        for action in (self.open, self.blank, self.restore, self.back):
            action.setFixedHeight(36)
            side.addWidget(action)
        side.addSpacing(10)
        side.addWidget(line())
        side.addSpacing(13)
        side.addWidget(label('LIBRARY', 'kicker'))
        side.addSpacing(2)
        self.filters = QButtonGroup(self)
        tabs = [(0,'All scenes','grid'), (1,'Fireplaces','Fire'), (2,'Views','landscape'),
                (3,'Favorites','star'), (4,backgrounds.GROUP,'image')]
        if gallery:
            tabs.insert(1, (5,'Layered','layers'))
        self.totals = {}
        for i, text, symbol in tabs:
            tab = button('  '+text, style='filter', symbol=symbol,
                         tip='Editable scenes with ambient sound and motion' if i==5 else text)
            tab.setAccessibleName(text)
            tab.setCheckable(True)
            tab.setFixedHeight(37)
            tab.toggled.connect(lambda on, t=tab, s=symbol: t.setIcon(icon(s, ACCENT if on else MUTED)))
            tab.setChecked(i==0)
            self.filters.addButton(tab, i)
            count = label('', 'hint')
            count.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.totals[i] = count
            slot = QHBoxLayout(tab)
            slot.setContentsMargins(0,0,11,0)
            slot.addWidget(count, 0, Qt.AlignRight | Qt.AlignVCenter)
            side.addWidget(tab)
        self.recent_box, recent_col = box(False, gap=1)
        recent_col.addSpacing(10)
        recent_col.addWidget(line())
        recent_col.addSpacing(9)
        self.recent = button('Recent projects  ▾', studio.show_recent, 'filter', 'clock', tip='Show all recent projects')
        recent_col.addWidget(self.recent)
        self.paths = []
        for i in range(3):
            path = button('', style='recentPath', symbol='video')
            path.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            path.clicked.connect(lambda checked=False, b=path: studio.open_recent(Path(b.toolTip())))
            self.paths.append(path)
            recent_col.addWidget(path)
        side.addWidget(self.recent_box)
        side.addStretch(1)
        self.commands = button('Commands', lambda: studio.find_command(), 'recentPath', 'keys',
                               tip='Find a command or shortcut   Ctrl+P')
        keys = QHBoxLayout(self.commands)
        keys.setContentsMargins(0,0,8,0)
        keys.addWidget(label('Ctrl+P', 'hint'), 0, Qt.AlignRight)
        side.addWidget(self.commands)
        self.body, main = box(False, (28,26,28,0), 0)
        layout.addWidget(self.body, 1)
        self.banner = Panorama()
        head = QVBoxLayout(self.banner)
        head.setContentsMargins(32, 0, 24, 0)
        head.setSpacing(0)
        self.title = label('Start a scene','hero')
        self.append_title = label('Add a scene', 'append')
        self.append_title.hide()
        self.description = label('', 'lead')
        head.addStretch()
        head.addWidget(self.title)
        head.addWidget(self.append_title)
        head.addWidget(self.description)
        self.actions, row = box(True, (0,18,0,0), 9)
        self.local = button('Photo or video',studio.choose_picture,'accent','import',tip='Choose a local photo or video')
        self.create = button('Generate',studio.generate,'glass','spark',tip='Generate artwork   Ctrl+G')
        self.builder = button('Build 3D room',lambda:studio.build_room(),'glass','cube',
                              tip='Browse furnished rooms or start blank, then customize and render a shot')
        for action in (self.local, self.builder, self.create):
            action.setFixedHeight(38)
            row.addWidget(action)
        row.addStretch()
        self.feature = button('Forest at dawn',lambda:self.cards['dawn'].click(),'feature','open',
                              '#f6e5d0','Use the featured scene')
        self.feature.setLayoutDirection(Qt.RightToLeft)
        self.feature.setIconSize(QSize(15,15))
        row.addWidget(self.feature)
        head.addWidget(self.actions)
        head.addStretch()
        main.addWidget(self.banner)
        # Mix collections on the first screen without changing stable scene IDs.
        presets = catalog(bool(gallery))
        featured = ('mix_bluehour','mix_piano','mix_sprucewalk','mix_fjordlodge','room',
                    'mix_dunes','mix_comobath','mix_kyotokitchen','mix_maplepond','mix_ryokan','mix_afterglow','mix_foxrun',
                    'mix_shire','comokitchen','comobath','mix_mallard','mix_musicroom','mix_chalet','mix_stonebridge','mix_dungeon',
                    'mix_dog','mix_robin','mix_tarn','mix_jardin','mix_captain','mix_deer','atrium','mix_study','fjord','fjordlodge',
                    'study','garden','chalet','tower','cabin','rose','shire','village','aurora','bellagio',
                    'nordic','arches','loft')
        order = {key:i for i,key in enumerate(featured)}
        presets = sorted(presets, key=lambda item: order.get(item.key, len(featured)))
        self.toolbar, row = box(True, gap=10)
        self.heading = label('All scenes', 'browserTitle')
        row.addWidget(self.heading)
        self.count = label('', 'total')
        row.addWidget(self.count)
        row.addStretch()
        groups = sorted({p.group for p in presets}, key=lambda name: (name != 'Wide rooms', name))
        self.group = combo(['All collections', *(['New starters'] if gallery else []), *groups])
        self.group.setAccessibleName('Scene collection')
        self.group.setFixedWidth(169)
        if gallery:
            row.addWidget(self.group)
        self.search = QLineEdit()
        self.search.addAction(icon('search'), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName('Search scenes')
        self.search.setPlaceholderText('Search scenes or weather' if gallery else 'Search scenes')
        self.search.setMinimumWidth(158)
        self.search.setMaximumWidth(308)
        row.addWidget(self.search, 2)
        self.search.installEventFilter(self)
        self.order = tool('sort', 'Sort by name')
        self.order.setCheckable(True)
        self.order.toggled.connect(self.filter)
        row.addWidget(self.order)
        self.density = tool('dense', 'Show smaller thumbnails')
        self.density.setCheckable(True)
        self.density.setChecked(QSettings().value('compactGallery', False, type=bool))
        self.density.toggled.connect(self.change_density)
        row.addWidget(self.density)
        main.addWidget(self.toolbar)
        gallery_area, self.gallery_layout = box()
        main.addWidget(gallery_area, 1)
        self.scroll = QScrollArea()
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.scroll.verticalScrollBar().setSingleStep(42)
        self.shelf = QWidget()
        self.scroll.setWidget(self.shelf)
        self.gallery_layout.addWidget(self.scroll, 1)
        self.cards = {p.key:SceneCard(self, p, gallery) for p in presets}
        self.backgrounds = []
        self.room, self.cabin, self.sky = [self.cards[k] for k in ('room','cabin','aurora')]
        self.empty, col = box(False, gap=14)
        self.empty.setParent(self.shelf)
        self.notice = label('', 'lead')
        col.addWidget(self.notice, 0, Qt.AlignCenter)
        col.addWidget(button('Show all scenes', self.reset, 'ai'), 0, Qt.AlignCenter)
        self.filters.idClicked.connect(self.change_filter)
        self.group.currentIndexChanged.connect(self.filter)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.choose_first)
        self.scroll.verticalScrollBar().valueChanged.connect(self.load_more)
        self.scroll.viewport().installEventFilter(self)
        self.refresh_backgrounds()

    def refresh_backgrounds(self):
        # A generation can finish after this page was built, and another
        # running edition can have added artwork to the same local profile.
        entries = backgrounds.catalog()
        if entries != self.backgrounds:
            for item in self.backgrounds:
                card = self.cards.pop(item.key)
                if card is self.chosen:
                    self.chosen = None
                self.loaded.pop(card, None)
                card.hide()
                card.deleteLater()
            self.backgrounds = entries
            for item in entries:
                self.cards[item.key] = SceneCard(self, item, None)
                self.cards[item.key].hide()
        self.update_totals()
        self.filter()

    def update_totals(self):
        n = len(self.cards)
        fires = sum(c.preset.fireplace for c in self.cards.values())
        values = [n, fires, n-fires, len(self.favorites.intersection(self.cards)),
                  len(self.backgrounds), sum(c.layered for c in self.cards.values())]
        for i, count in self.totals.items():
            count.setText(str(values[i]))

    def change_density(self, compact):
        QSettings().setValue('compactGallery', compact)
        scroll = self.scroll.verticalScrollBar()
        first = next((card for card in self.matches if card.y()+card.height()>scroll.value()), None)
        self.reflow()
        if first:
            scroll.setValue(first.y())

    def change_filter(self, kind):
        if kind == 4 or not self.group.isEnabled():
            with QSignalBlocker(self.group):
                self.group.setCurrentIndex(0)
            if self.search.text():
                self.search.clear()
                return
        self.filter()

    def choose_first(self):
        if self.matches:
            self.matches[0].click()

    def toggle_star(self, card):
        self.favorites.symmetric_difference_update({card.preset.key})
        QSettings().setValue('sceneFavorites', sorted(self.favorites))
        card.set_star()
        self.update_totals()
        if self.filters.checkedId() == 3:
            self.filter()

    def reset(self):
        self.filters.button(0).setChecked(True)
        with QSignalBlocker(self.group):
            self.group.setCurrentIndex(0)
        if self.search.text():
            self.search.clear()  # Also resets Qt's inline clear button and triggers filter().
        else:
            self.filter()

    def filter(self):
        kind = self.filters.checkedId()
        self.group.setEnabled(kind != 4)
        group = self.group.currentText()
        terms = plain(self.search.text()).split()
        previous = set(self.matches)
        self.matches = []
        for key, card in self.cards.items():
            preset = card.preset
            show = ((kind == 0 or kind == 1 and preset.fireplace or kind == 2 and not preset.fireplace
                     or kind == 3 and key in self.favorites or kind == 4 and preset.group == backgrounds.GROUP
                     or kind == 5 and getattr(preset,'layered',False))
                    and (not self.group.currentIndex() or preset.group == group
                         or group == 'New starters' and preset.group in NEW_COLLECTIONS)
                    and all(term in card.keywords for term in terms))
            if show:
                if card not in previous:
                    card.show()
                self.matches.append(card)
            elif card in previous:
                card.hide()
        if self.order.isChecked():
            self.matches.sort(key=lambda c: c.sort_name)
        self.order.setToolTip('Restore curated order' if self.order.isChecked() else 'Sort by name')
        self.order.setAccessibleName(self.order.toolTip())
        if terms:
            self.matches.sort(key=lambda card: not all(term in card.sort_name for term in terms))
        n = len(self.matches)
        self.heading.setText(self.filters.checkedButton().accessibleName())
        self.count.setText(str(n))
        self.feature.setVisible(not self.adding and self.cards['dawn'] in self.matches)
        self.empty.setVisible(not n)
        self.notice.setText('Use Generate to make artwork. Your backgrounds will appear here.' if kind == 4 and not self.backgrounds
                            else 'Click the star on a scene to keep it here.' if kind == 3 and not self.favorites
                            else 'No scenes match these filters.')
        self.scroll.verticalScrollBar().setValue(0)
        self.reflow()

    def eventFilter(self, watched, event):
        if watched is self.search and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Down and self.matches:
                self.matches[0].setFocus()
                self.scroll.ensureWidgetVisible(self.matches[0], 0, 8)
                return True
            if event.key() == Qt.Key_Escape and self.search.text():
                self.search.clear()
                return True
        if event.type() == QEvent.Resize and watched is self.scroll.viewport():
            self.reflow()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < 1180
        self.nav.setFixedWidth(204 if compact else 222)
        self.totals[4].setVisible(not compact)
        self.toolbar.layout().setSpacing(6 if compact else 10)
        self.group.setFixedWidth(155 if compact else 178)
        self.search.setMaximumWidth(225 if compact else 310)
        self.search.setPlaceholderText('Search scenes' if compact else 'Search scenes or weather    Ctrl+F')
        inset = max(19, min(42, round(self.width()*.021)), (self.width()-2040)//2)
        self.body.layout().setContentsMargins(inset,min(28,inset),inset,0)
        self.banner.layout().setContentsMargins(22 if compact else 34, 0, 20, 0)
        self.fit_banner()
        self.toolbar.setFixedHeight(max(62, min(80,self.height()//12)))
        self.fit_recents()
        self.reflow()

    def fit_banner(self):
        self.title.setVisible(not self.adding)
        self.append_title.setVisible(self.adding)
        self.banner.setFixedHeight(134 if self.adding else max(168, min(234, round(self.height()*.232))))
        self.actions.layout().setContentsMargins(0,12 if self.adding else 18,0,0)

    def fit_recents(self):
        # Keep recent projects reachable from the menu on short displays.
        capacity = min(3, max(0,(self.height()-600)//34))
        for i, control in enumerate(self.paths):
            name = Path(control.toolTip()).stem
            control.setVisible(bool(name) and i < capacity)
            control.setText(control.fontMetrics().elidedText(name, Qt.ElideMiddle,
                                                            self.nav.width()-79).replace('&', '&&'))

    def update_recents(self):
        paths = self.studio.recents()
        self.recent_box.setVisible(not self.adding and bool(paths))
        for i, control in enumerate(self.paths):
            control.setToolTip(paths[i] if i < len(paths) else '')
        self.fit_recents()

    def showEvent(self, event):
        super().showEvent(event)
        self.reflow()
        self.search.setFocus()

    def reflow(self):
        viewport = self.scroll.viewport()
        width = viewport.width()-8
        compact = self.density.isChecked()
        self.density.setToolTip('Show larger thumbnails' if compact else 'Show smaller thumbnails')
        self.density.setAccessibleName(self.density.toolTip())
        gap = 14 if compact else 18
        limit = (8 if compact else 6) if len(self.cards)>6 else 3
        self.columns = min(limit, max(4 if compact else 3, (width+gap)//(200 if compact else 278)))
        pitch = (width+gap)/self.columns
        height = round((pitch-gap)*9/16)+SceneCard.CAPTION
        for i, card in enumerate(self.matches):
            row, col = divmod(i, self.columns)
            left = round(col*pitch)
            card.setGeometry(left, row*(height+gap), round((col+1)*pitch)-gap-left, height)
        rows = (len(self.matches)+self.columns-1)//self.columns
        self.shelf.setMinimumHeight(max(0, rows*(height+gap)-gap))
        self.empty.setGeometry(0, max(0, viewport.height()//2-70), width, 104)
        self.load_more()

    def load_chosen(self, card):
        self.chosen = card
        self.load_more()

    def load_more(self):
        # Decode only the viewport and one row ahead, prioritizing the user's choice.
        if self.loader:
            return
        batch = []
        if self.chosen and self.chosen not in self.loaded:
            batch.append(self.chosen)
        if self.isVisible():
            top = self.scroll.verticalScrollBar().value()
            bottom = top+self.scroll.viewport().height()
            for card in self.matches:
                if card.y() > bottom+card.height():
                    break
                if card.y()+card.height() < top:
                    continue
                if card in self.loaded:
                    self.loaded.move_to_end(card)
                elif len(batch) < 6 and card not in batch:
                    batch.append(card)
        if batch:
            for card in batch:
                card.mount()
            paths = [c.preset.poster for c in batch]
            self.batch = batch
            self.loader = Job(lambda _: [scaled_art(p) for p in paths]).start(self.draw_posters, self.load_failed)

    def load_failed(self, message):
        self.draw_posters([None]*len(self.batch))

    def draw_posters(self, images):
        self.loader = None
        for card, image in zip(self.batch, images):
            if self.cards.get(card.preset.key) is not card:
                continue
            self.loaded[card] = None
            if card is self.chosen:
                self.chosen = None
            if image is not None and not image.isNull():
                card.art.setPixmap(QPixmap.fromImage(image))
            else:
                card.art.setText('Preview unavailable')
                card.art.setAlignment(Qt.AlignCenter)
            self.posterReady.emit(card)
        # Never evict a visible item, including large monitors at compact density.
        height = self.matches[0].height() if self.matches else 1
        capacity = max(self.POSTER_LIMIT, (self.scroll.viewport().height()//max(height,1)+4)*self.columns)
        while len(self.loaded) > capacity:
            old, _ = self.loaded.popitem(last=False)
            old.art.clear()
        self.load_more()

    def prepare(self,adding):
        scroll = self.scroll.verticalScrollBar()
        offset = scroll.value()
        self.adding = adding
        self.fit_banner()
        self.refresh_backgrounds()
        if adding:
            when = stamp(self.studio.picture_end(), self.studio.p['fps'])
            self.description.setText('The next picture starts at '+when+'.')
        else:
            self.description.setText('Choose an editable scene or drop in your own footage.')
        self.blank.setVisible(not adding)
        self.open.setVisible(not adding)
        self.update_recents()
        self.restore.setVisible(not adding and ((DATA/'last-draft.ember').is_file() or (DATA/'recovery').is_dir()))
        self.back.setVisible(adding)
        if adding:
            scroll.setValue(offset)
        else:
            self.reset()
        self.search.setFocus()


class ClipRow(QStyledItemDelegate):
    """Keep the name and its track aligned even when the artwork changes shape."""
    def paint(self, painter, option, index):
        track = index.data(Qt.UserRole+1)
        if not track:
            return super().paint(painter, option, index)
        selected = option.state & QStyle.State_Selected
        bounds = option.rect.adjusted(0, 1, -2, -1)
        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if selected or option.state & QStyle.State_MouseOver:
            painter.setBrush(QColor('#362e26' if selected else '#22252a'))
            painter.setPen(QColor('#65533e') if selected else Qt.NoPen)
            painter.drawRoundedRect(QRectF(bounds).adjusted(.5,.5,-.5,-.5), 5, 5)
        well = QRect(bounds.x()+7, bounds.center().y()-11, 40, 24)
        painter.save()
        rounded = QPainterPath()
        rounded.addRoundedRect(QRectF(well), 4, 4)
        painter.setClipPath(rounded, Qt.IntersectClip)
        painter.fillRect(well, QColor('#101215'))
        index.data(Qt.DecorationRole).paint(painter, well)
        painter.restore()
        title = bounds.adjusted(56,0,-34,0)
        painter.setPen(QColor('#f6dbb7' if selected else INK))
        painter.setFont(option.font)
        name = painter.fontMetrics().elidedText(index.data(), Qt.ElideRight, title.width())
        painter.drawText(title, Qt.AlignVCenter | Qt.AlignLeft, name)
        font = QFont(option.font)
        font.setPixelSize(11)
        font.setWeight(QFont.Medium)
        painter.setFont(font)
        painter.setPen(QColor(TRACK_COLORS[track[0]]))
        painter.drawText(bounds.adjusted(0,0,-9,0), Qt.AlignVCenter | Qt.AlignRight, track)
        painter.restore()


class SceneList(QWidget):
    """One named item per clip, including layers obscured on the timeline."""
    def __init__(self,studio):
        super().__init__()
        self.studio = studio
        self.entries = None
        self.pictures = {}
        self.props = {}
        self.loader = None
        self.studio.timeline.pictureReady.connect(self.refresh_icons)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(8)
        self.rows = QListWidget()
        self.rows.setAccessibleName('Scene contents')
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rows.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.rows.setItemDelegate(ClipRow(self.rows))
        self.rows.setMouseTracking(True)
        self.rows.setStyleSheet('QListWidget::item:disabled {padding:3px 7px;color:#aaa9a8;}')
        self.rows.currentItemChanged.connect(self.choose)
        self.rows.itemActivated.connect(self.edit)
        self.rows.itemClicked.connect(self.reselect)
        layout.addWidget(self.rows,1)
        self.tip = label('','hint')
        self.tip.setWordWrap(True)
        layout.addWidget(self.tip)
        self.music = button('Suggested scores',studio.arrange,'ai','Music',
                            tip='Preview playlists for the current scene or build your own music queue')
        layout.addWidget(self.music)

    def reselect(self,item):
        # The selected clip can be offscreen after scrubbing or opening Mixer.
        i = item.data(Qt.UserRole)
        if i is not None:
            c = self.studio.p['clips'][i]
            if self.studio.insp.mixmode or not c['start'] <= self.studio.t < c['start']+c['duration']:
                self.choose(item)

    def choose(self,item):
        if not item or item.data(Qt.UserRole) is None:
            return
        index = item.data(Qt.UserRole)
        self.studio.timeline.select_clip(index)
        c = self.studio.p['clips'][index]
        if not c['start'] <= self.studio.t < c['start']+c['duration']:
            self.studio.seek(c['start'])

    def edit(self,item):
        i = item.data(Qt.UserRole)
        if i is None:
            return
        c = self.studio.p['clips'][i]
        if c.get('layer'):
            self.studio.layers()
        elif c.get('room3d'):
            self.studio.build_room(i)
        elif c.get('room') or c.get('scene'):
            self.studio.weather()
        elif c.get('playlist'):
            self.studio.arrange()
        elif c['track'].startswith('A'):
            self.studio.insp.mix.click()

    def refresh_icons(self, changed=None):
        # Use the same frames as the timeline, without decoding a second time.
        targets = (changed,) if changed is not None else self.pictures
        for key in targets:
            if key not in self.pictures:
                continue
            image = self.studio.timeline.cache.get(key) if key[1]=='V' else self.props.get(key[0])
            if image is not None and not image.isNull():
                art = QIcon(QPixmap.fromImage(image))
                for item in self.pictures[key]:
                    item.setIcon(art)

    @Slot(object)
    def props_ready(self, images):
        self.props.update(images)
        self.loader = None
        for key in images:
            self.refresh_icons((key,'T'))
        self.load_props()

    def load_props(self):
        if self.loader:
            return
        missing = [key for key, kind in self.pictures if kind=='T' and key not in self.props]
        if not missing:
            return
        from props import catalog
        from prop_preview import thumbnail
        paths = {row['id']:row['preview'] for row in catalog()}
        def read(job):
            return {key:thumbnail(paths[key]) if key in paths else None for key in missing}
        self.loader = Job(read).start(self.props_ready, lambda _:self.props_ready(dict.fromkeys(missing)))

    def sync(self,project,selected):
        from timeline import preview_key
        clips = project['clips']
        entries = [(c['track'],c['name'],c['start'],c.get('layer'),c.get('hidden'),c.get('muted'),
                    preview_key(c),c.get('prop')) for c in clips]
        with QSignalBlocker(self.rows):
            if entries!=self.entries:
                self.entries = entries
                self.rows.clear()
                self.items = {}
                self.pictures = {}
                for group,title in (('V','Picture'),('T','Layers'),('A','Audio')):
                    color = TRACK_COLORS[group]
                    indices = [i for i,c in enumerate(clips) if c['track'].startswith(group)]
                    if not indices:
                        continue
                    head = QListWidgetItem(title.upper())
                    head.setFlags(Qt.NoItemFlags)
                    font = self.font()
                    font.setPixelSize(10)
                    font.setWeight(font.Weight.DemiBold)
                    font.setLetterSpacing(font.SpacingType.AbsoluteSpacing,1.2)
                    head.setFont(font)
                    head.setSizeHint(QSize(0,27))
                    self.rows.addItem(head)
                    for i in sorted(indices,key=lambda i:clips[i]['start']):
                        c = clips[i]
                        glyph = 'video' if group=='V' else 'sound' if group=='A' else (
                            'type' if c.get('layer','text')=='text' else 'image' if c.get('layer')=='image' else 'layers')
                        if c.get('hidden'):glyph = 'hide'
                        elif c.get('muted'):glyph = 'mute'
                        item = QListWidgetItem(icon(glyph,color),c['name'])
                        item.setSizeHint(QSize(0,38))
                        item.setData(Qt.UserRole+1,c['track'])
                        if glyph == 'video':
                            self.pictures.setdefault(preview_key(c),[]).append(item)
                        elif glyph == 'layers' and c.get('prop'):
                            self.pictures.setdefault((c['prop'],group),[]).append(item)
                        item.setData(Qt.UserRole,i)
                        item.setToolTip(f"{c['name']}  ·  {c['track']}  ·  {stamp(c['start'])}")
                        self.items[i] = item
                        self.rows.addItem(item)
                self.refresh_icons()
                self.load_props()
                self.tip.setText('Click an object or window in the preview, or select an item here.' if clips else
                                 'Add a scene or use Media to bring in your own files.')
                self.music.setVisible(any(c['track'].startswith('V') for c in clips))
                self.music.setText('Edit music queue' if any(c.get('playlist') for c in clips) else 'Suggested scores')
            if self.rows.currentItem() != self.items.get(selected):
                self.rows.setCurrentItem(self.items.get(selected))
