"""Start a local project, add a scene, and find individual clips in the editor."""
import unicodedata
from PySide6.QtCore import (QEvent, QRect, QRectF, Qt, QSize, QSignalBlocker, Signal, QSettings,
                            Slot, QVariantAnimation, QEasingCurve, QAbstractAnimation)
from PySide6.QtGui import QFont, QIcon, QImageReader, QPixmap, QPainter, QPainterPath, QColor, QPen, QLinearGradient
from PySide6.QtWidgets import (QWidget, QLabel, QVBoxLayout, QListWidget, QListWidgetItem, QScrollArea,
                               QPushButton, QLineEdit, QSizePolicy, QAbstractItemView, QButtonGroup,
                               QStyle, QStyledItemDelegate)

from style import ROOT, box, button, icon, label, tool, combo, stamp, Job, brand, ACCENT, INK, MUTED, TRACK_COLORS
from util import DATA
from starters import catalog
import backgrounds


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
            p.fillRect(self.rect(), QColor('#141619'))
            if self.landscape.isNull():
                return
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            # Frame the light above the valley and keep the text area quiet.
            p.translate(w, 0)
            p.scale(-1, 1)
            width = round(w*.84)
            height = round(width*self.landscape.height()/self.landscape.width())
            p.drawPixmap(0, min(0, round(.18*h-.09*height)), width, height, self.landscape)
            p.resetTransform()
            shade = QLinearGradient(0, 0, w, 0)
            for stop, alpha in [(0,255),(.18,255),(.34,222),(.56,104),(.76,26),(1,22)]:
                shade.setColorAt(stop, QColor(16,18,21,alpha))
            p.fillRect(self.rect(),shade)
            base = QLinearGradient(0, 0, 0, h)
            for stop, alpha in [(0,28),(.43,0),(.77,32),(1,135)]:
                base.setColorAt(stop,QColor(14,16,19,alpha))
            p.fillRect(self.rect(),base)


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
        image = self.pixmap()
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
    """The whole picture starts editing. Star and preview have separate targets."""
    def __init__(self, page, preset, gallery):
        super().__init__(page.shelf)
        self.page, self.preset = page, preset
        layered = getattr(preset, 'layered', False)
        self.keywords = plain(preset.keywords+' '+preset.key)
        self.setAccessibleName(preset.name)
        self.setAccessibleDescription(preset.group+' · Click to edit this scene')
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName('starter')
        self.clicked.connect(lambda: page.studio.start_preset(self))
        self.art = Poster(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.art, 1)
        caption, row = box(True, (1, 6, 0, 0), 3)
        caption.setFixedHeight(50)
        texts, col = box(False, gap=0)
        col.addStretch()
        self.name = label(preset.name, 'sceneName')
        self.name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col.addWidget(self.name)
        subtitle = label(preset.group, 'hint')
        if layered:
            subtitle.setStyleSheet('color:#d8bc97;')
            from score_guide import ARRANGEMENTS, PICTURES, playable
            from score_sets import BY_KEY
            picks = playable(ARRANGEMENTS.get(preset.key, PICTURES[preset.spec.key]))
            hint = '\nSuggested score  ·  '+BY_KEY[picks[0]].name if picks else ''
            self.setToolTip(preset.mix.detail + hint)
        col.addWidget(subtitle)
        col.addStretch()
        row.addWidget(texts, 1)
        if preset.spec:
            self.customize = tool('controls', 'Preview and customize '+preset.name,
                                  lambda: page.studio.customize_preset(preset) if layered else gallery(preset.spec))
            row.addWidget(self.customize)
        layout.addWidget(caption)
        self.star = button('', style='star')
        self.star.setParent(self)
        self.star.setFixedSize(28, 28)
        self.star.setCheckable(True)
        self.star.setChecked(preset.key in page.favorites)
        self.star.clicked.connect(lambda: page.toggle_star(self))
        self.set_star()

    def set_star(self):
        saved = self.star.isChecked()
        self.star.setIcon(icon('star',ACCENT if saved else '#f1ece5',solid=saved))
        action = 'Remove from favorites' if saved else 'Add to favorites'
        self.star.setToolTip(action)
        self.star.setAccessibleName(action+' · '+self.preset.name)

    def event(self, event):
        changed = super().event(event)
        if event.type() in (QEvent.Enter, QEvent.Leave):
            self.art.hover(event.type() == QEvent.Enter)
        elif event.type() in (QEvent.FocusIn, QEvent.FocusOut, QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            self.art.update()
        return changed

    def resizeEvent(self, event):
        self.star.move(self.width()-38, 10)
        self.name.setText(self.name.fontMetrics().elidedText(
            self.preset.name, Qt.ElideRight, self.width()-(38 if self.preset.spec else 4)))
        super().resizeEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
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
    def __init__(self, studio, gallery=None):
        super().__init__()
        self.studio = studio
        self.favorites = set(QSettings().value('sceneFavorites', [], type=list))
        self.loader = self.chosen = None
        self.loaded = set()
        self.setObjectName('home')
        self.setStyleSheet("""
            #home QPushButton#starter {background:transparent;border:none;padding:0;}
            #home QPushButton#star {background:rgba(12,13,15,146);border:1px solid rgba(255,255,255,38);border-radius:14px;padding:0;}
            #home QPushButton#star:checked {background:rgba(25,22,19,225);border-color:#9d805a;}
            #home QPushButton#star:hover,#home QPushButton#star:focus {background:#252320;border-color:#e8c495;}
            #home QWidget#mast QLabel#word {font-size:16px;letter-spacing:3px;}
            #home QLabel#hero {font-family:"Liberation Serif","Georgia","Times New Roman","Noto Serif";font-size:52px;color:#faf2e7;}
            #home QLabel#lead {font-size:14px;color:#c1c1c0;}
            #home QLabel#sceneName {font-size:15px;font-weight:580;color:#f2eee7;}
            #home QPushButton#filter {background:transparent;color:#aaaeb3;border:0;border-bottom:2px solid transparent;
                border-radius:0;padding:7px 1px;font-weight:550;}
            #home QPushButton#filter:hover,#home QPushButton#filter:focus {color:white;border-bottom-color:#70614e;}
            #home QPushButton#filter:checked {color:#f0cfa5;border-bottom-color:#e8c495;}
            #home QLineEdit,#home QComboBox {background:#17191d;border-radius:6px;padding:7px 9px;}
            #home QLineEdit:focus {border-color:#7e6a52;}
            #home QComboBox {padding-right:20px;}
            #home QPushButton#glass {background:rgba(36,38,41,195);border-color:rgba(255,255,255,46);padding:7px 15px;}
            #home QPushButton#glass:hover {background:#353638;}
            #home QPushButton#glass:focus {border-color:#e8c495;}
            #home QPushButton#feature {background:rgba(12,14,16,160);border-color:rgba(255,255,255,50);
                padding:7px 12px;color:#fff6ea;font-size:12px;}
            #home QPushButton#feature:hover,#home QPushButton#feature:focus {background:#24221e;border-color:#daba8c;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        self.header, row = box(True, gap=12, style='mast')
        row.addWidget(brand())
        row.addStretch()
        self.restore = button('Restore draft',studio.restore,'flat','undo')
        row.addWidget(self.restore)
        self.recent = button('Recent',studio.show_recent,'flat','down',tip='Open a recent project')
        self.recent.setLayoutDirection(Qt.RightToLeft)
        row.addWidget(self.recent)
        self.open = button('Open project',studio.open,'','folder',tip='Open project   Ctrl+O')
        self.open.setFixedHeight(34)
        row.addWidget(self.open)
        self.back = button('Back to editor',studio.show_editor,'flat','back')
        row.addWidget(self.back)
        layout.addWidget(self.header)

        self.banner = Panorama()
        head = QVBoxLayout(self.banner)
        head.setSpacing(0)
        self.title = label('Start a scene','hero')
        self.description = label('', 'lead')
        head.addStretch()
        head.addWidget(self.title)
        head.addSpacing(2)
        head.addWidget(self.description)
        head.addSpacing(22)
        actions, row = box(True, gap=10)
        self.local = button('Choose photo or video',studio.choose_picture,'accent','import')
        self.blank = button('Start blank',studio.show_editor,'glass','plus')
        self.create = button('Generate',studio.generate,'glass','spark',tip='Generated artwork is saved locally in My backgrounds')
        self.builder = button('Build 3D room',lambda:studio.build_room(),'glass','layers',
                              tip='Browse furnished and holiday rooms or start blank, then customize and render a shot')
        for action in (self.local, self.builder, self.blank, self.create):
            action.setFixedHeight(39)
            row.addWidget(action)
        row.addStretch()
        self.feature = button('Forest at dawn',lambda:self.cards['dawn'].click(),'feature','open',
                              '#f6e5d0','Use the featured scene')
        self.feature.setLayoutDirection(Qt.RightToLeft)
        self.feature.setIconSize(QSize(15,15))
        row.addWidget(self.feature)
        head.addWidget(actions)
        head.addStretch()
        layout.addWidget(self.banner)
        # Mix collections on the first screen without changing stable scene IDs.
        presets = catalog(bool(gallery))
        featured = ('mix_piano','mix_ryokan','mix_shire','mix_mallard','room','mix_musicroom','mix_chalet',
                    'mix_dog','mix_robin','mix_tarn','mix_jardin','mix_captain','mix_deer','atrium','mix_study','fjord','fjordlodge',
                    'study','garden','chalet','tower','cabin','rose','shire','village','aurora','bellagio',
                    'nordic','arches','loft')
        order = {key:i for i,key in enumerate(featured)}
        presets = sorted(presets, key=lambda item: order.get(item.key, len(featured)))
        self.toolbar, row = box(True, gap=10)
        self.filters = QButtonGroup(self)
        tabs = [(0,'All scenes','grid'),(1,'Fireplaces','Fire'),(2,'Views','landscape'),
                (3,'Favorites','star'),(4,backgrounds.GROUP,'spark')]
        if gallery:
            tabs.insert(1, (5,'Layered','layers'))
        for i, text, symbol in tabs:
            tab = button(text, style='filter', symbol=symbol, tip=(
                'Editable scenes with ambient sound and motion' if i==5 else text))
            tab.setAccessibleName(text)
            tab.setCheckable(True)
            tab.toggled.connect(lambda on, t=tab, s=symbol: t.setIcon(icon(s, ACCENT if on else MUTED)))
            tab.setChecked(i==0)
            self.filters.addButton(tab, i)
            row.addWidget(tab)
            row.addSpacing(6)
        self.count = label('', 'hint')
        row.addWidget(self.count)
        row.addStretch()
        groups = sorted({p.group for p in presets}, key=lambda name: (name != 'Wide rooms', name))
        self.group = combo(['All collections', *groups])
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
        layout.addWidget(self.toolbar)
        gallery_area, self.gallery_layout = box()
        layout.addWidget(gallery_area, 1)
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
                self.loaded.discard(card)
                card.hide()
                card.deleteLater()
            self.backgrounds = entries
            for item in entries:
                self.cards[item.key] = SceneCard(self, item, None)
        self.filter()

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
        terms = plain(self.search.text()).split()
        self.matches = []
        for key, card in self.cards.items():
            preset = card.preset
            show = ((kind == 0 or kind == 1 and preset.fireplace or kind == 2 and not preset.fireplace
                     or kind == 3 and key in self.favorites or kind == 4 and preset.group == backgrounds.GROUP
                     or kind == 5 and getattr(preset,'layered',False))
                    and (not self.group.currentIndex() or preset.group == self.group.currentText())
                    and all(term in card.keywords for term in terms))
            card.setVisible(show)
            if show:
                self.matches.append(card)
        if terms:
            self.matches.sort(key=lambda card: not all(term in plain(card.preset.name) for term in terms))
        n = len(self.matches)
        self.count.setText(f'{n} scene' if n == 1 else f'{n} scenes')
        self.feature.setVisible(self.back.isHidden() and self.cards['dawn'] in self.matches)
        self.empty.setVisible(not n)
        self.notice.setText('Use Generate to make artwork. Your backgrounds will appear here.' if kind == 4 and not self.backgrounds
                            else 'Click the star on a scene to keep it here.' if kind == 3 and not self.favorites
                            else 'No scenes match these filters.')
        self.scroll.verticalScrollBar().setValue(0)
        self.reflow()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize and watched is self.scroll.viewport():
            self.reflow()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.count.setVisible(self.width() >= 1270)
        self.toolbar.layout().setSpacing(6 if self.width() < 1270 else 10)
        for i in (3,4):
            tab = self.filters.button(i)
            tab.setText('' if self.width() < 1150 else tab.accessibleName())
        inset = max(32, round(self.width()*.039), (self.width()-1760)//2)
        self.header.setFixedHeight(max(56, min(74, self.height()//14)))
        self.banner.setFixedHeight(max(174, min(252, round(self.height()*.242))))
        for area in (self.header,self.banner,self.toolbar):
            area.layout().setContentsMargins(inset,0,inset,0)
        self.toolbar.setFixedHeight(max(64,min(84,self.height()//12)))
        self.gallery_layout.setContentsMargins(inset,0,inset-16,0)
        self.reflow()

    def showEvent(self, event):
        super().showEvent(event)
        self.reflow()
        self.search.setFocus()

    def reflow(self):
        viewport = self.scroll.viewport()
        width = viewport.width()-8
        gap = 20
        self.columns = min(6 if len(self.cards)>6 else 3, max(3, (width+gap)//298))
        pitch = (width+gap)/self.columns
        height = round((pitch-gap)*9/16)+50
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
        # A single background job, at most one row ahead of the viewport.
        if self.loader:
            return
        batch = []
        if self.chosen and self.chosen not in self.loaded:
            batch.append(self.chosen)
        if self.isVisible():
            top = self.scroll.verticalScrollBar().value()
            bottom = top+self.scroll.viewport().height()
            for card in self.matches:
                if card.y() > bottom+card.height() or len(batch) >= 4:
                    break
                if card.y()+card.height() >= top and card not in self.loaded and card not in batch:
                    batch.append(card)
        if batch:
            paths = [c.preset.poster for c in batch]
            self.batch = batch
            self.loader = Job(lambda _: [scaled_art(p) for p in paths]).start(self.draw, self.load_failed)

    def load_failed(self, message):
        self.draw([None]*len(self.batch))

    def draw(self, images):
        self.loader = None
        for card, image in zip(self.batch, images):
            if self.cards.get(card.preset.key) is not card:
                continue
            self.loaded.add(card)
            if card is self.chosen:
                self.chosen = None
            if image is not None and not image.isNull():
                card.art.setPixmap(QPixmap.fromImage(image))
            else:
                card.art.setText('Preview unavailable')
                card.art.setAlignment(Qt.AlignCenter)
            self.posterReady.emit(card)
        self.load_more()

    def prepare(self,adding):
        self.refresh_backgrounds()
        self.title.setText('Add a scene' if adding else 'Start a scene')
        self.description.setText('Click a scene to add it after the current picture.' if adding else
                                 'Start with editable layers and sound, or bring your own photo or video.')
        self.blank.setVisible(not adding)
        self.open.setVisible(not adding)
        self.recent.setVisible(not adding and bool(self.studio.recents()))
        self.restore.setVisible(not adding and (DATA/'last-draft.ember').is_file())
        self.back.setVisible(adding)
        if adding:
            self.feature.hide()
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
        clips = project['clips']
        entries = [(c['track'],c['name'],c['start'],c.get('layer'),c.get('hidden'),c.get('muted'),
                    c.get('path'),c.get('prop')) for c in clips]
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
                            self.pictures.setdefault((c.get('path'),group),[]).append(item)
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
