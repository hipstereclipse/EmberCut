"""Browse local score arrangements without changing the user's queue."""
from functools import lru_cache
import re

from PySide6.QtCore import QRectF, QSettings, QSize, Qt, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath
from PySide6.QtWidgets import (QAbstractItemView, QLineEdit, QListWidget, QListWidgetItem,
                               QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from music_credits import queue_timing
from score_guide import COVERS, for_picture, playable
from score_sets import SCORES
from style import ACCENT, INK, MUTED, ROOT, box, button, combo, icon, label, line, stamp, tool


@lru_cache(maxsize=64)
def cover(key):
    reader = QImageReader(str(ROOT/'scenes'/'posters'/(COVERS[key]+'.jpg')))
    reader.setScaledSize(QSize(192,108))
    return reader.read()


class ScoreRow(QStyledItemDelegate):
    def paint(self, painter, option, index):
        selected = option.state & QStyle.State_Selected
        hot = option.state & QStyle.State_MouseOver
        key = index.data(Qt.UserRole)
        group, duration, count, suggested, favorite = index.data(Qt.UserRole+1)
        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        area = QRectF(option.rect).adjusted(0,1,-3,-1)
        if selected or hot:
            painter.setBrush(QColor('#382f26' if selected else '#24282d'))
            painter.setPen(QColor('#785e40') if selected else Qt.NoPen)
            painter.drawRoundedRect(area.adjusted(.5,.5,-.5,-.5),6,6)
        art = area.adjusted(8,8,0,-8)
        art.setWidth(85)
        path = QPainterPath()
        path.addRoundedRect(art,4,4)
        painter.setClipPath(path)
        painter.drawImage(art,cover(key))
        painter.setClipping(False)
        text = area.toRect().adjusted(104,0,-8,0)
        for sym, on in (('star',favorite),('spark',suggested)):
            if on:
                icon(sym,ACCENT,16,sym=='star').paint(painter,text.right()-16,text.top()+11,16,16)
                text.adjust(0,0,-22,0)
        font = painter.font()
        for title, top, size, color in ((index.data(),9,14,INK),
                                         (f'{group}   ·   {count} tracks   ·   {duration}',32,12,
                                          '#edcfa7' if selected else MUTED)):
            font.setPixelSize(size)
            font.setBold(size==14)
            painter.setFont(font)
            painter.setPen(QColor(color))
            row = text.translated(0,top)
            row.setHeight(20)
            painter.drawText(row, Qt.AlignVCenter | Qt.AlignLeft,
                             painter.fontMetrics().elidedText(title, Qt.ElideRight, row.width()))
        painter.restore()


class ScoreBrowser(QWidget):
    use = Signal(object, list, bool)

    def __init__(self, stock, project, seconds, transport):
        super().__init__()
        from sounds import plain
        self.transport = transport
        self.starred = set(QSettings().value('scoreFavorites', [], type=list))
        self.available = {}
        self.terms = {}
        for score in SCORES:
            rows = score.rows(stock)
            if not rows:
                continue
            self.available[score.key] = (score, rows)
            terms = [score.name,score.group,score.description]
            for r in rows:
                terms.extend([r['name'], r.get('artist',''), r.get('composer',''),
                              r.get('genre',''), r.get('work',''), *r.get('moods',[])])
                terms.extend(t['title'] for t in r.get('tracks',[]))
            self.terms[score.key] = plain(' '.join(terms))
        picture, picks = for_picture(project,seconds)
        self.picks = playable(picks, self.available)
        self.order = list(dict.fromkeys([*self.picks,*self.available]))
        self.queued = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(6)
        filters, row = box(True)
        layout.addWidget(filters)
        self.search = QLineEdit(placeholderText='Score, artist or mood')
        self.search.addAction(icon('search'), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName('Search suggested scores')
        row.addWidget(self.search,1)
        groups = dict.fromkeys(s.group for s, _ in self.available.values())
        self.group = combo(['All styles', 'Favorites', *groups])
        self.group.setFixedWidth(150)
        self.group.setAccessibleName('Score style')
        row.addWidget(self.group)
        self.status = label('', 'hint')
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.picture = picture
        layout.addWidget(self.status)
        self.listing = QListWidget()
        self.listing.setAccessibleName('Suggested scores')
        self.listing.setItemDelegate(ScoreRow(self.listing))
        self.listing.setUniformItemSizes(True)
        self.listing.setMouseTracking(True)
        self.listing.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.listing.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        layout.addWidget(self.listing,1)
        self.empty = label('','muted')
        self.empty.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.empty,1)
        self.detail, bottom = box(False,gap=6)
        layout.addWidget(self.detail)
        bottom.addWidget(line())
        self.description = label('','muted')
        self.description.setWordWrap(True)
        bottom.addWidget(self.description)
        preview, row = box(True)
        self.listen = tool('play','Preview selected track',self.preview,color='#c4b7d6')
        row.addWidget(self.listen)
        self.songs = combo([])
        self.songs.setAccessibleName('Preview a track from this score')
        self.songs.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        row.addWidget(self.songs,1)
        self.star = tool('star','Save this score to favorites',self.favorite)
        row.addWidget(self.star)
        bottom.addWidget(preview)
        actions, row = box(True)
        self.settings = label('','hint')
        row.addWidget(self.settings,1)
        self.replace = button('Replace queue',lambda:self.load(True),'flat',
                              tip='Use this score and its mix settings in place of the current queue')
        self.add = button('',lambda:self.load(False),'ai','plus')
        row.addWidget(self.replace)
        row.addWidget(self.add)
        bottom.addWidget(actions)
        self.listing.currentItemChanged.connect(self.select)
        self.search.textChanged.connect(self.filter)
        self.group.currentIndexChanged.connect(self.filter)
        self.filter()

    def filter(self):
        from sounds import plain
        terms = re.sub(r'\blo +fi\b','lofi',plain(self.search.text())).split()
        group = self.group.currentText()
        previous = self.key()
        with QSignalBlocker(self.listing):
            self.listing.clear()
            selected = 0
            for key in self.order:
                score, rows = self.available[key]
                if group=='Favorites' and key not in self.starred:
                    continue
                if self.group.currentIndex()>1 and score.group!=group:
                    continue
                if not all(term in self.terms[key] for term in terms):
                    continue
                if key==previous:
                    selected = self.listing.count()
                item = QListWidgetItem(score.name,self.listing)
                item.setSizeHint(QSize(160,66))
                item.setData(Qt.UserRole,key)
                duration = stamp(queue_timing(rows,score.fade)[2])
                item.setData(Qt.UserRole+1,(score.group,duration,len(rows),key in self.picks,key in self.starred))
                item.setToolTip(score.description+'\n\n'+'\n'.join(r['name'] for r in rows))
            self.listing.setCurrentRow(selected)
        count = self.listing.count()
        status = f"{count} score" + ('' if count==1 else 's')
        if self.picks and self.group.currentIndex()==0 and not terms:
            status += '   ·   Top picks for '+self.picture
        self.status.setTextFormat(Qt.PlainText)
        self.status.setText(status)
        self.status.setToolTip(status)
        self.listing.setVisible(bool(count))
        self.detail.setVisible(bool(count))
        self.empty.setVisible(not count)
        self.empty.setText('Star a score to save it here.' if group=='Favorites' and not self.starred
                           else 'No matches. Try a different style or search.')
        self.select()

    def key(self):
        item = self.listing.currentItem()
        return item.data(Qt.UserRole) if item else None

    def select(self):
        key = self.key()
        if not key:
            return
        score, rows = self.available[key]
        self.description.setText(score.description)
        self.songs.clear()
        for i, r in enumerate(rows,1):
            duration = stamp(r['duration'])
            self.songs.addItem(f"{i:02}    {r['name']}    ·    {duration[3:] if duration.startswith('00:') else duration}")
            self.songs.setItemData(i-1,r['name']+'\n'+r.get('artist',''),Qt.ToolTipRole)
        self.settings.setText(f'{score.fade:g} s fade   ·   {score.volume:.0%} mix')
        starred = key in self.starred
        self.star.setIcon(icon('star',ACCENT if starred else INK,solid=starred))
        self.star.setToolTip('Remove from favorites' if starred else 'Save this score to favorites')
        self.star.setAccessibleName(self.star.toolTip())
        self.queue_state(self.queued)

    def queue_state(self, queued):
        self.queued = queued
        self.replace.setVisible(queued)
        self.add.setText('Append' if queued else 'Use score')
        self.add.setToolTip('Add these tracks after your songs and keep your mix settings' if queued else
                            'Load the songs, crossfade and mix level into the editable queue')

    def favorite(self):
        if key := self.key():
            self.starred.symmetric_difference_update({key})
            QSettings().setValue('scoreFavorites', sorted(self.starred))
            self.filter()

    def preview(self):
        from sounds import song_level
        if key := self.key():
            score, rows = self.available[key]
            r = rows[self.songs.currentIndex()]
            self.transport.listen(r['path'],trim=song_level(r)*score.volume)

    def load(self,replace):
        if key := self.key():
            score, rows = self.available[key]
            self.use.emit(score,rows,replace)
