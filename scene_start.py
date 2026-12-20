"""Start a local project, add a scene, and find individual clips in the editor."""
import unicodedata
from PySide6.QtCore import Qt, QSize, QSignalBlocker, Signal, QSettings
from PySide6.QtGui import QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QListWidget, QListWidgetItem, QScrollArea,
                               QPushButton, QLineEdit, QSizePolicy, QAbstractItemView, QButtonGroup)

from style import ROOT, box, button, icon, label, tool, combo, stamp, Job
from util import DATA
from starters import catalog


def plain(text):
    text = unicodedata.normalize('NFKD', text.casefold().replace('’', "'"))
    return ''.join(c for c in text if not unicodedata.combining(c))


def scaled_art(path):
    reader = QImageReader(str(path))
    size = reader.size()
    if size.isValid() and size.width() > 512:
        reader.setScaledSize(size.scaled(512, 288, Qt.KeepAspectRatio))
    return reader.read()


class SceneCard(QPushButton):
    """The whole picture starts editing. Star and preview have separate targets."""
    def __init__(self, page, preset, gallery):
        super().__init__(page.shelf)
        self.page, self.preset = page, preset
        self.keywords = plain(preset.keywords+' '+preset.key)
        self.setAccessibleName(preset.name)
        self.setAccessibleDescription(preset.group+' · Click to edit this scene')
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName('starter')
        self.clicked.connect(lambda: page.studio.start_preset(self))
        self.art = label('', 'screen')
        self.art.setScaledContents(True)
        self.art.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(0)
        layout.addWidget(self.art, 1)
        caption, row = box(True, (8, 1, 4, 1), 3)
        caption.setFixedHeight(51)
        texts, col = box(False, gap=0)
        col.addStretch()
        self.name = label(preset.name, 'title')
        self.name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col.addWidget(self.name)
        col.addWidget(label(preset.group, 'hint'))
        col.addStretch()
        row.addWidget(texts, 1)
        if preset.spec:
            self.customize = tool('tune', 'Preview and customize '+preset.name,
                                  lambda: gallery(preset.spec))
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
        self.star.setText('★' if saved else '☆')
        action = 'Remove from favorites' if saved else 'Add to favorites'
        self.star.setToolTip(action)
        self.star.setAccessibleName(action+' · '+self.preset.name)

    def resizeEvent(self, event):
        self.star.move(self.width()-40, 12)
        self.name.setText(self.name.fontMetrics().elidedText(
            self.preset.name, Qt.ElideRight, self.width()-(57 if self.preset.spec else 24)))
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
            #home QPushButton#starter {background:#202228;border:1px solid #34373f;border-radius:9px;padding:0;}
            #home QPushButton#starter:hover,#home QPushButton#starter:focus {border:2px solid #ff995e;background:#302723;}
            #home QPushButton#starter:pressed {background:#513a2e;}
            #home QPushButton#star {background:rgba(18,18,23,175);border-radius:14px;font-size:18px;color:white;padding:0;}
            #home QPushButton#star:checked {color:#ffad76;background:#302520;}
            #home QPushButton#star:hover {color:#ffb884;background:#18191c;}
            #home QPushButton:focus {border:1px solid #ff995e;}
            #home QLabel#hero {font-size:28px;font-weight:720;letter-spacing:-.6px;}
            #home QLabel#lead {font-size:14px;color:#abb1bd;}
            #home QPushButton#filter {background:transparent;border:1px solid #383b43;border-radius:16px;color:#c2c7d1;padding:7px 14px;}
            #home QPushButton#filter:hover {background:#282b32;}
            #home QPushButton#filter:checked {background:#402e24;color:#ffac78;border-color:#825037;}
            #home QPushButton#filter:focus {border:1px solid #ff995e;}
            #home QLineEdit,#home QComboBox {background:#1d1f24;border-radius:7px;padding:7px 9px;}
            #home QComboBox {padding-right:22px;}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 16, 25, 4)
        panel, layout = box(False, gap=16)
        panel.setMaximumWidth(1660 if gallery else 1140)
        root.addWidget(panel)
        header, row = box(True, (0,0,12,0), 9)
        logo = label('')
        logo.setPixmap(QIcon(str(ROOT/'emblem.svg')).pixmap(33,33))
        row.addWidget(logo)
        row.addWidget(label('Embercut','word'))
        row.addStretch()
        self.restore = button('Restore draft',studio.restore,'flat','undo')
        row.addWidget(self.restore)
        self.open = button('Open project',studio.open,'','folder')
        row.addWidget(self.open)
        self.back = button('Back to editor',studio.show_editor,'flat','back')
        row.addWidget(self.back)
        layout.addWidget(header)
        actions, row = box(True, (0,0,12,0), 10)
        heading, col = box(False, gap=3)
        self.title = label('Start a scene','hero')
        self.description = label('', 'lead')
        col.addWidget(self.title)
        col.addWidget(self.description)
        row.addWidget(heading, 1)
        self.local = button('Choose photo or video',studio.choose_picture,'accent','import')
        self.blank = button('Start blank',studio.show_editor,'','layers')
        self.create = button('Generate',studio.generate,'','spark',tip='Generate artwork or video')
        for action in (self.local, self.blank, self.create):
            action.setMinimumHeight(38)
            row.addWidget(action)
        layout.addWidget(actions)
        # Mix collections on the first screen without changing stable scene IDs.
        presets = catalog(bool(gallery))
        featured = ('room','fjord','study','garden','chalet','tower','cabin','rose',
                    'shire','village','aurora','bellagio','nordic','arches','loft')
        order = {key:i for i,key in enumerate(featured)}
        presets = sorted(presets, key=lambda item: order.get(item.key, len(featured)))
        filters, row = box(True, (0,0,12,0), 8)
        self.filters = QButtonGroup(self)
        for i, text in enumerate(('All scenes','Fireplaces','Views','★  Favorites')):
            tab = button(text, style='filter')
            tab.setCheckable(True)
            tab.setChecked(i==0)
            self.filters.addButton(tab, i)
            row.addWidget(tab)
        self.count = label('', 'muted')
        row.addSpacing(4)
        row.addWidget(self.count)
        row.addStretch()
        self.group = combo(['All collections', *sorted({p.group for p in presets})])
        self.group.setAccessibleName('Scene collection')
        self.group.setFixedWidth(176)
        if gallery:
            row.addWidget(self.group)
        self.search = QLineEdit()
        self.search.addAction(icon('search'), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName('Search scenes')
        self.search.setPlaceholderText('Search scenes or weather' if gallery else 'Search scenes')
        self.search.setMinimumWidth(211)
        self.search.setMaximumWidth(340)
        row.addWidget(self.search, 2)
        layout.addWidget(filters)
        self.scroll = QScrollArea()
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.scroll.verticalScrollBar().setSingleStep(42)
        self.shelf = QWidget()
        self.scroll.setWidget(self.shelf)
        layout.addWidget(self.scroll, 1)
        self.cards = {p.key:SceneCard(self, p, gallery) for p in presets}
        self.room, self.cabin, self.sky = [self.cards[k] for k in ('room','cabin','aurora')]
        self.empty, col = box(False, gap=14)
        self.empty.setParent(self.shelf)
        self.notice = label('', 'lead')
        col.addWidget(self.notice, 0, Qt.AlignCenter)
        col.addWidget(button('Show all scenes', self.reset, 'ai'), 0, Qt.AlignCenter)
        self.filters.idClicked.connect(self.filter)
        self.group.currentIndexChanged.connect(self.filter)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.choose_first)
        self.scroll.verticalScrollBar().valueChanged.connect(self.load_more)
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
        with QSignalBlocker(self.group), QSignalBlocker(self.search):
            self.group.setCurrentIndex(0)
            self.search.clear()
        self.filter()

    def filter(self):
        kind = self.filters.checkedId()
        terms = plain(self.search.text()).split()
        self.matches = []
        for key, card in self.cards.items():
            preset = card.preset
            show = ((kind == 0 or kind == 1 and preset.fireplace or kind == 2 and not preset.fireplace
                     or kind == 3 and key in self.favorites)
                    and (not self.group.currentIndex() or preset.group == self.group.currentText())
                    and all(term in card.keywords for term in terms))
            card.setVisible(show)
            if show:
                self.matches.append(card)
        if terms:
            self.matches.sort(key=lambda card: not all(term in plain(card.preset.name) for term in terms))
        n = len(self.matches)
        self.count.setText(f'{n} scene' if n == 1 else f'{n} scenes')
        self.empty.setVisible(not n)
        self.notice.setText('Click the star on a scene to keep it here.' if kind == 3 and not self.favorites
                            else 'No scenes match these filters.')
        self.scroll.verticalScrollBar().setValue(0)
        self.reflow()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()

    def showEvent(self, event):
        super().showEvent(event)
        self.reflow()
        self.search.setFocus()

    def reflow(self):
        viewport = self.scroll.viewport()
        width = viewport.width()-5
        gap = 13
        self.columns = min(6 if len(self.cards)>6 else 3, max(3, (width+gap)//238))
        pitch = (width+gap)/self.columns
        height = round((pitch-gap-8)*9/16)+59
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
        self.title.setText('Add a scene' if adding else 'Start a scene')
        self.description.setText('Click a scene to add it after the current picture.' if adding else
                                 'Choose a scene to edit, or start with your own media.')
        self.blank.setVisible(not adding)
        self.open.setVisible(not adding)
        self.restore.setVisible(not adding and (DATA/'last-draft.ember').is_file())
        self.back.setVisible(adding)
        if not adding:
            self.reset()
        self.search.setFocus()


class SceneList(QWidget):
    """One named item per clip, including layers obscured on the timeline."""
    def __init__(self,studio):
        super().__init__()
        self.studio = studio
        self.entries = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(8)
        self.rows = QListWidget()
        self.rows.setAccessibleName('Scene contents')
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rows.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.rows.setIconSize(QSize(17,17))
        self.rows.setStyleSheet('QListWidget {background:transparent;border:none;}'
                                'QListWidget::item {padding:3px 6px;} QListWidget::item:disabled {color:#989eab;font-size:11px;}'
                                'QListWidget::item:selected {background:#47362d;}')
        self.rows.currentItemChanged.connect(self.choose)
        self.rows.itemActivated.connect(self.edit)
        self.rows.itemClicked.connect(self.reselect)
        layout.addWidget(self.rows,1)
        self.tip = label('','hint')
        self.tip.setWordWrap(True)
        layout.addWidget(self.tip)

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
        elif c.get('room') or c.get('scene'):
            self.studio.weather()
        elif c.get('playlist'):
            self.studio.arrange()
        elif c['track'].startswith('A'):
            self.studio.insp.mix.click()

    def sync(self,project,selected):
        clips = project['clips']
        entries = [(c['track'],c['name'],c['start'],c.get('layer'),c.get('hidden'),c.get('muted')) for c in clips]
        with QSignalBlocker(self.rows):
            if entries!=self.entries:
                self.entries = entries
                self.rows.clear()
                self.items = {}
                for group,title,color in (('V','Picture','#8abff5'),('T','Layers','#c6a3ff'),('A','Audio','#75d6be')):
                    indices = [i for i,c in enumerate(clips) if c['track'].startswith(group)]
                    if not indices:
                        continue
                    head = QListWidgetItem(title.upper())
                    head.setFlags(Qt.NoItemFlags)
                    head.setSizeHint(QSize(0,22))
                    self.rows.addItem(head)
                    for i in sorted(indices,key=lambda i:clips[i]['start']):
                        c = clips[i]
                        glyph = 'video' if group=='V' else 'sound' if group=='A' else (
                            'type' if c.get('layer','text')=='text' else 'image' if c.get('layer')=='image' else 'layers')
                        if c.get('hidden'):glyph = 'hide'
                        elif c.get('muted'):glyph = 'mute'
                        item = QListWidgetItem(icon(glyph,color),c['name'])
                        item.setSizeHint(QSize(0,31))
                        item.setData(Qt.UserRole,i)
                        item.setToolTip(f"{c['name']}  ·  {c['track']}  ·  {stamp(c['start'])}")
                        self.items[i] = item
                        self.rows.addItem(item)
                self.tip.setText('Click an object or window in the preview, or select an item here.' if clips else
                                 'Add a scene or use Media to bring in your own files.')
            if self.rows.currentItem() != self.items.get(selected):
                self.rows.setCurrentItem(self.items.get(selected))
