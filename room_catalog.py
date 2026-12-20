"""Search the local Amazon Berkeley Objects index. Fetch only visible JPEGs and chosen GLBs."""
import csv
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
import gzip
from io import BytesIO
import os
from pathlib import Path
import re
import struct
import tempfile
import time

import requests
from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QDialog, QGridLayout,
                               QLabel, QLineEdit, QProgressBar, QPushButton, QSizePolicy,
                               QSpinBox, QVBoxLayout)

from style import Job, box, button, combo, icon, label, line, tool
from room_data import glb_header
from util import DATA


SOURCE = 'https://amazon-berkeley-objects.s3.amazonaws.com'
LICENSE = 'https://creativecommons.org/licenses/by/4.0/'
MODELS = DATA / 'Room models'
INDEX = Path(__file__).with_name('room_catalog_data.csv.gz')
MAX_MODEL = 96 * 1024**2
MAX_PHOTO = 256 * 1024
PAGE = 12
GROUPS = {
    'Chairs & stools': 'CHAIR STOOL_SEATING BENCH BEAN_BAG_CHAIR OTTOMAN',
    'Sofas': 'SOFA',
    'Tables & desks': 'TABLE DESK',
    'Lights': 'LAMP LIGHT_FIXTURE HOME_LIGHTING_AND_LAMPS',
    'Rugs & textiles': 'RUG PILLOW FURNITURE_COVER CURTAIN BLANKET',
    'Beds': 'BED BED_FRAME HEADBOARD MATTRESS HOME_BED_AND_BATH',
    'Storage': 'SHELF CABINET DRESSER BOTTLE_RACK STORAGE_BOX STORAGE_DRAWER STORAGE_RACK CLOTHES_RACK',
    'Art & mirrors': 'WALL_ART HOME_MIRROR CLOCK PICTURE_FRAME',
    'Planters & vases': 'PLANTER VASE ARTIFICIAL_PLANT',
    'More furnishings': 'HOME_FURNITURE_AND_DECOR HOME FURNITURE',
}
GROUP = {kind: title for title, kinds in GROUPS.items() for kind in kinds.split()}


@dataclass(frozen=True, slots=True)
class Model:
    asin: str
    kind: str
    name: str
    brand: str
    color: str
    image: str
    size: int
    etag: str
    dimensions: tuple
    texture: int
    faces: int
    keywords: str

    @property
    def group(self):
        return GROUP.get(self.kind, 'Other objects')

    @property
    def path(self):
        return MODELS / f'ABO-{self.asin}.glb'

    @property
    def url(self):
        return f'{SOURCE}/3dmodels/original/{self.asin[-1]}/{self.asin}.glb'

    @property
    def photo(self):
        return f'{SOURCE}/images/small/{self.image[:2]}/{self.image}.jpg'

    @property
    def credit(self):
        return (f'3D model {self.asin} © Amazon.com, Amazon Berkeley Objects '
                f'({SOURCE}/index.html), CC BY 4.0 ({LICENSE}). Arranged and rendered in Embercut.')

    @property
    def volume(self):
        return f'{self.size / 1_000_000:.1f} MB'

    @property
    def title(self):
        # Leave the full listing in the catalog. Objects in a room have a 128-character limit.
        return self.name if len(self.name) <= 128 else self.name[:127].rstrip() + '…'


@lru_cache(maxsize=1)
def catalog():
    with gzip.open(INDEX, 'rt', encoding='utf-8', newline='') as stream:
        items = []
        for r in csv.DictReader(stream):
            if (not re.fullmatch('[A-Z0-9]{10}', r['asin'])
                    or not re.fullmatch('[a-f0-9]{8}', r['image'])
                    or not re.fullmatch('[a-f0-9]{32}(-[0-9]+)?', r['etag'])
                    or not 20 <= int(r['size']) <= MAX_MODEL):
                raise ValueError('Invalid model index. Reinstall room_catalog_data.csv.gz.')
            words = ' '.join(r[k] for k in ('asin', 'kind', 'name', 'brand', 'color', 'material'))
            items.append(Model(
                r['asin'], r['kind'], r['name'], r['brand'], r['color'], r['image'],
                int(r['size']), r['etag'], tuple(int(r[k])/1000 for k in ('width','depth','height')),
                int(r['texture']), int(r['faces']), words.replace('_',' ').casefold()))
    return tuple(items)


def _fetch(job, url, limit, output, tag=''):
    """Enforce the published size and object version. Never follow a redirect."""
    headers = {'Accept-Encoding': 'identity'}
    if tag:
        headers['If-Match'] = f'"{tag}"'
    deadline = time.monotonic() + (300 if tag else 20)
    with requests.get(url, headers=headers, timeout=(5, 10), stream=True,
                      allow_redirects=False) as response:
        if response.status_code != 200:
            raise ValueError(f'Download unavailable (HTTP {response.status_code}).')
        if tag and response.headers.get('ETag') != headers['If-Match']:
            raise ValueError('The model changed. Update the catalog before downloading again.')
        announced = int(response.headers.get('Content-Length', 0))
        if announced > limit or (tag and announced != limit):
            raise ValueError('Unexpected download size.')
        count = percent = 0
        for chunk in response.iter_content(128*1024):
            if job.cancel:
                raise InterruptedError('Download canceled.')
            if time.monotonic() > deadline:
                raise TimeoutError('Download timed out. Check your connection and retry.')
            count += len(chunk)
            if count > limit:
                raise ValueError('Download exceeded its size limit.')
            output.write(chunk)
            if tag and (progress := count*100//limit) != percent:
                job.events.progress.emit(progress)
                percent = progress
        if tag and count != limit:
            raise ValueError('Incomplete model download.')


def _valid_model(path, size):
    try:
        if path.stat().st_size != size:
            return False
        glb_header(path)
        return True
    except (OSError, ValueError, AttributeError, TypeError, struct.error, RecursionError):
        return False


@contextmanager
def _staging(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    output = tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=path.suffix)
    part = Path(output.name)
    try:
        with output:
            yield output
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


def download(job, model):
    path = model.path
    if _valid_model(path, model.size):
        return str(path)
    with _staging(path) as output:
        _fetch(job, model.url, model.size, output, model.etag)
        output.close()
        if job.cancel:
            raise InterruptedError('Download canceled.')
        if not _valid_model(Path(output.name), model.size):
            raise ValueError('The download is not a self-contained GLB model.')
    return str(path)


def _jpeg(data):
    buf = QBuffer()
    buf.setData(data)
    buf.open(QIODevice.ReadOnly)
    reader = QImageReader(buf, b'jpeg')
    size = reader.size()
    if 0 < size.width() <= 512 and 0 < size.height() <= 512:
        image = reader.read()
        if not image.isNull():
            return image
    raise ValueError('Invalid catalog preview.')


def preview(job, model, offline):
    path = MODELS / 'Previews' / (model.image + '.jpg')
    try:
        if path.stat().st_size <= MAX_PHOTO:
            return _jpeg(path.read_bytes())
    except (OSError, ValueError):
        pass
    if offline or job.cancel:
        return None
    data = BytesIO()
    _fetch(job, model.photo, MAX_PHOTO, data)
    image = _jpeg(data.getvalue())
    try:
        with _staging(path) as output:
            output.write(data.getvalue())
    except OSError:
        pass  # Pictures can still be viewed with a full or read-only cache.
    return image


class Photo(QLabel):
    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.set_photo(None)

    def set_photo(self, image, message='Loading…'):
        self.original = QPixmap.fromImage(image) if image else QPixmap()
        if self.original.isNull():
            self.setStyleSheet('background:#1c1e23;color:#989eab;border-radius:5px;')
            self.setText(message)
        else:
            self.setStyleSheet('background:white;border-radius:5px;')
            self.rescale()

    def rescale(self):
        if not self.original.isNull():
            self.setPixmap(self.original.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        self.rescale()
        super().resizeEvent(event)


class Card(QPushButton):
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName('model')
        self.setMinimumSize(112, 100)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6,6,6,6)
        layout.setSpacing(2)
        self.photo = Photo()
        self.title = label('')
        self.subtitle = label('', 'hint')
        layout.addWidget(self.photo, 1)
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        for child in (self.title, self.subtitle):
            child.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            child.setTextFormat(Qt.PlainText)
        self.model = None

    def show_model(self, model, cached):
        self.model = model
        self.setAccessibleName(model.name)
        self.setToolTip(model.name)
        self.photo.set_photo(None)
        self.subtitle.setText(('On device' if cached else model.volume) + f'   ·   {model.texture//1024}K')
        self.elide()
        self.show()

    def elide(self):
        if self.model:
            self.title.setText(self.title.fontMetrics().elidedText(self.model.name, Qt.ElideRight,
                                                                   self.width()-14))

    def resizeEvent(self, event):
        self.elide()
        super().resizeEvent(event)


class RoomCatalog(QDialog):
    """On acceptance, path points at a durable local model, suitable for a saved room."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('3D model library · Embercut')
        self.resize(1060, 724)
        self.setMinimumSize(836, 604)
        self.setStyleSheet("""
            #model {background:#23252c;border:2px solid transparent;border-radius:8px;padding:0;}
            #model:hover, #model:focus {border-color:#956349;}
            #model:checked {border-color:#ff995e;background:#412e25;}
        """)
        self.path = self.title = self.credit = ''
        self.dimensions = ()
        self.current = self.worker = None
        self.closed = False
        self.loading = {}
        self.pending = []
        self.timer = QTimer(self, interval=160, singleShot=True)
        self.timer.timeout.connect(self.load_photos)
        self.cached = {p.stem[4:] for p in MODELS.glob('ABO-*.glb')}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18,16,18,15)
        layout.setSpacing(10)
        header, h = box(True)
        h.addWidget(label('3D model library', 'head'))
        self.summary = label('', 'muted')
        h.addSpacing(6)
        h.addWidget(self.summary)
        h.addStretch()
        h.addWidget(label('Amazon Berkeley Objects   ·   © Amazon.com   ·   CC BY 4.0', 'hint'))
        layout.addWidget(header)
        self.filters, h = box(True)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search by name, color, material or product ID')
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon('search'), QLineEdit.LeadingPosition)
        h.addWidget(self.search, 1)
        self.group = combo(['All categories', *GROUPS, 'Other objects'])
        self.sort = combo(['Featured', 'Smallest file', 'Largest texture', 'Name'])
        for w, name, width in ((self.group, 'Category', 170), (self.sort, 'Sort by', 151)):
            w.setAccessibleName(name)
            w.setFixedWidth(width)
            h.addWidget(w)
            w.currentIndexChanged.connect(self.filter)
        self.local = QCheckBox('On device')
        self.local.setToolTip('Show downloaded models and use cached photos only')
        h.addWidget(self.local)
        layout.addWidget(self.filters)
        self.search.textChanged.connect(self.filter)
        self.local.toggled.connect(self.filter)
        self.browse, row = box(True, gap=14)
        gallery, column = box()
        grid = QGridLayout()
        grid.setSpacing(8)
        self.choices = QButtonGroup(self)
        self.cards = []
        for i in range(PAGE):
            card = Card()
            self.cards.append(card)
            self.choices.addButton(card, i)
            grid.addWidget(card, i//4, i%4)
            grid.setRowStretch(i//4, 1)
            grid.setColumnStretch(i%4, 1)
        self.choices.idClicked.connect(self.select)
        column.addLayout(grid, 1)
        self.empty = label('No matches. Try a different search or category.', 'muted')
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        grid.addWidget(self.empty, 0, 0, 3, 4)
        self.pager, h = box(True)
        self.notice = label('', 'hint')
        self.notice.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h.addWidget(self.notice, 1)
        self.retry = button('Retry photos', self.retry_photos, 'flat', 'loop')
        h.addWidget(self.retry)
        self.back = tool('prev', 'Previous page', lambda: self.page.stepDown())
        self.next = tool('next', 'Next page', lambda: self.page.stepUp())
        self.page = QSpinBox()
        self.page.setAccessibleName('Page')
        self.page.setMinimum(1)
        self.page.setKeyboardTracking(False)
        self.page.setButtonSymbols(QSpinBox.NoButtons)
        self.page.setFixedWidth(54)
        self.page.setAlignment(Qt.AlignCenter)
        self.page.valueChanged.connect(self.show_page)
        self.total = label('', 'muted')
        for w in (self.back,self.page,self.total,self.next):
            h.addWidget(w)
        column.addWidget(self.pager)
        row.addWidget(gallery, 1)
        self.details, d = box(False, 14, 6, 'panel')
        self.details.setFixedWidth(250)
        self.art = Photo()
        self.art.setMaximumHeight(222)
        d.addWidget(self.art, 1)
        self.name = label('', 'title')
        self.name.setWordWrap(True)
        self.name.setTextFormat(Qt.PlainText)
        d.addWidget(self.name)
        self.brand = label('', 'hint')
        self.brand.setTextFormat(Qt.PlainText)
        d.addWidget(self.brand)
        d.addWidget(line())
        self.info = label('')
        self.info.setWordWrap(True)
        d.addWidget(self.info)
        d.addSpacing(4)
        self.copy = button('Copy credit', self.copy_credit, '', 'copy')
        d.addWidget(self.copy)
        note = label('Include the credit and describe edits when sharing your render.', 'hint')
        note.setWordWrap(True)
        d.addWidget(note)
        row.addWidget(self.details)
        layout.addWidget(self.browse, 1)
        layout.addWidget(line())
        footer, h = box(True)
        self.message = label('', 'muted')
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.PlainText)
        h.addWidget(self.message, 1)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(122)
        self.progress.hide()
        h.addWidget(self.progress)
        self.cancel = button('Cancel', self.reject)
        self.submit = button('Download', self.accept, 'accent', 'import')
        h.addWidget(self.cancel)
        h.addWidget(self.submit)
        layout.addWidget(footer)
        self.search.setFocus()
        self.filter()

    def filter(self):
        words = self.search.text().casefold().split()
        group = self.group.currentText() if self.group.currentIndex() else ''
        local = self.local.isChecked()
        try:
            self.matches = [m for m in catalog() if (not group or m.group == group)
                            and (not local or m.asin in self.cached)
                            and all(word in m.keywords for word in words)]
        except (OSError, ValueError, EOFError, csv.Error, KeyError):
            self.matches = []
            self.empty.setText('The model index could not be read. Reinstall room_catalog_data.csv.gz.')
            self.filters.setEnabled(False)
        order = self.sort.currentIndex()
        if order:
            self.matches.sort(key=(lambda m:m.size, lambda m:-m.texture, lambda m:m.name.casefold())[order-1])
        count = len(self.matches)
        self.summary.setText(f'{count:,} result' + ('s' if count != 1 else ''))
        self.page.blockSignals(True)
        self.page.setMaximum(max(1, (count+PAGE-1)//PAGE))
        self.page.setValue(1)
        self.page.blockSignals(False)
        self.show_page()

    def show_page(self):
        self.timer.stop()
        for job, _ in self.loading.values():
            job.cancel = True
        self.pending.clear()
        self.current = None
        self.retry.hide()
        self.notice.clear()
        self.message.clear()
        n = self.page.value()
        self.total.setText(f'of {self.page.maximum()}')
        self.back.setEnabled(n > 1)
        self.next.setEnabled(n < self.page.maximum())
        self.page.setEnabled(self.page.maximum() > 1)
        page = self.matches[(n-1)*PAGE:n*PAGE]
        self.empty.setVisible(not page)
        self.details.setEnabled(bool(page))
        self.submit.setEnabled(bool(page))
        for i, card in enumerate(self.cards):
            if i < len(page):
                card.show_model(page[i], page[i].asin in self.cached)
                self.pending.append(card)
            else:
                card.hide()
        if page:
            self.cards[0].setChecked(True)
            self.select(0)
            self.timer.start()
        else:
            self.name.clear()
            self.brand.clear()
            self.info.clear()
            self.art.set_photo(None, 'No selection')
            if self.filters.isEnabled():
                self.empty.setText('No downloaded models match. Clear “On device” to browse all models.'
                                   if self.local.isChecked() else 'No matches. Try a different search or category.')

    def select(self, index):
        card = self.cards[index]
        m = self.current = card.model
        self.name.setText(m.name)
        self.brand.setText(self.brand.fontMetrics().elidedText(f'{m.brand}  ·  {m.asin}', Qt.ElideRight, 221))
        dimensions = ' × '.join(f'{v*100:g}' for v in m.dimensions)
        self.info.setText(f'{dimensions} cm\nWidth × depth × height\n\n'
                          f'{m.texture:,} px texture  ·  {m.volume}\n{m.faces:,} triangles')
        self.copy.setText('Copy credit')
        self.art.set_photo(card.photo.original.toImage(), card.photo.text())
        local = m.asin in self.cached
        self.message.setText('Catalog photos may show a different variant or extra accessories.'
                             if local else 'Photos from Amazon may show a different variant or extra accessories.')
        self.submit.setText('Use model' if local else f'Download  ·  {m.volume}')

    def copy_credit(self):
        if self.current:
            QApplication.clipboard().setText(self.current.credit)
            self.copy.setText('Credit copied')

    def retry_photos(self):
        self.retry.hide()
        self.notice.clear()
        self.pending = [card for card in self.cards if not card.isHidden()
                        and card.photo.text() == 'No preview']
        self.load_photos()

    def load_photos(self):
        # Bound concurrent requests, including stale pages still winding down.
        while self.pending and not self.closed and len(self.loading) < 3:
            self.start_photo(self.pending.pop(0))

    def start_photo(self, card):
        model = card.model
        offline = self.local.isChecked()
        job = Job(lambda worker: preview(worker, model, offline))
        # Use bound Qt slots. A callback closing over its own Job would retain
        # the dialog and every downloaded image after a page change.
        self.loading[job.events] = job, card
        job.start(self.photo_ready, self.photo_failed)

    def photo_failed(self, reason):
        self.photo_ready(None)

    def photo_ready(self, image):
        job, card = self.loading.pop(self.sender())
        if self.closed:
            return
        if not job.cancel:
            card.photo.set_photo(image, 'No preview')
            if self.current == card.model:
                self.art.set_photo(image, 'No preview')
            if not image and not self.local.isChecked():
                self.notice.setText('Some previews unavailable.')
                self.retry.show()
        if not self.timer.isActive():
            self.load_photos()

    def accept(self):
        if not self.current or self.worker or self.closed:
            return
        model = self.current
        self.filters.setEnabled(False)
        self.browse.setEnabled(False)
        self.submit.setEnabled(False)
        self.progress.setValue(0)
        self.progress.show()
        self.message.setText('Opening model…' if model.asin in self.cached else 'Downloading model…')
        self.worker = Job(lambda worker: download(worker, model))
        self.worker.start(self.model_ready, self.model_failed, self.model_progress)

    def model_ready(self, path):
        if not self.closed:
            self.path, self.title = path, self.current.title
            self.dimensions, self.credit = self.current.dimensions, self.current.credit
            self.worker = None
            self.done(QDialog.Accepted)

    def model_failed(self, message):
        if not self.closed:
            self.worker = None
            self.progress.hide()
            self.message.setText('Download failed. Check your connection and retry.'
                                 if 'HTTPSConnection' in message else message[:140])
            self.filters.setEnabled(True)
            self.browse.setEnabled(True)
            self.submit.setEnabled(True)

    def model_progress(self, percent):
        if not self.closed:
            self.progress.setValue(round(percent))
            self.message.setText(f'Downloading {self.current.volume}   ·   {percent:.0f}%')

    def done(self, result):
        self.closed = True
        self.timer.stop()
        self.pending.clear()
        for job, _ in self.loading.values():
            job.cancel = True
        if self.worker:
            self.worker.cancel = True
        super().done(result)
