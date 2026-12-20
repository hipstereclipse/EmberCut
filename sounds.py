"""Searchable local assets and circular music sequencing."""
import math, random, re, unicodedata
from functools import lru_cache
from pathlib import Path
from PySide6.QtCore import QPoint,QTimer,QUrl,QMimeData,QSettings,QSignalBlocker,Signal
from PySide6.QtGui import QDrag
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import *
from style import *
from util import stock,fresh
import engine
import media_runtime
import equalizer
from music_credits import queue_timing

PALETTE={'Effects':('#e4cf97','#383225'),'Fire':('#e4b287','#392e27'),'Wind':('#a7c5dc','#26343e'),
         'Music':('#c4b7d6','#332e3e'),'Ambience':('#8fc5b3','#243734')}

def description(r):
    parts=[r.get('artist'),r.get('genre'),stamp(r['duration'])]
    tags='  ·  '.join(filter(None,[r.get('category'),*r.get('moods',[])]))
    return '\n'.join(filter(None,[r['name'],r.get('composer'),r.get('work'),
        '  ·  '.join(filter(None,parts)),tags,r.get('notes'),
        *[f"  {i+1}. {t['title']}" for i,t in enumerate(r.get('tracks',[]))],
        r.get('license'),r.get('license_url'),r.get('source')]))

class SeekBar(QSlider):
    """Jump directly to any part of a preview on click or drag."""
    def __init__(self,player):
        super().__init__(Qt.Horizontal)
        self.setAccessibleName('Preview position')
        self.setToolTip('Click or drag to audition any section')
        self.setSingleStep(5000)
        self.setPageStep(30000)
        self.setRange(0,0)
        self.sliderReleased.connect(lambda:player.setPosition(self.value()))
        self.actionTriggered.connect(lambda _: None if self.isSliderDown() else player.setPosition(self.sliderPosition()))
    def jump(self,e):
        ratio=(e.position().x()-5)/max(1,self.width()-10)
        self.setValue(round(self.maximum()*ratio))
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.setSliderDown(True)
            self.jump(e)
    def mouseMoveEvent(self,e):
        if self.isSliderDown():self.jump(e)
    def mouseReleaseEvent(self,e):
        if e.button()==Qt.LeftButton:self.setSliderDown(False)

class AuditionBar(QWidget):
    def __init__(self,player,rows):
        super().__init__()
        self.setObjectName('card')
        self.setAttribute(Qt.WA_StyledBackground)
        self.player=player
        self.rows={r['path']:r for r in rows}
        v=QVBoxLayout(self)
        v.setContentsMargins(7,3,7,6)
        v.setSpacing(0)
        line,h=box(True,gap=3)
        self.toggle=tool('pause','Pause or resume preview',self.pause,color=ACCENT)
        self.toggle.setFixedSize(24,25)
        self.title=label('')
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.time=label('','hint')
        h.addWidget(self.toggle)
        h.addWidget(self.title,1)
        h.addWidget(self.time)
        stop=tool('close','Stop preview',player.stop)
        stop.setFixedSize(22,24)
        h.addWidget(stop)
        v.addWidget(line)
        self.slider=SeekBar(player)
        v.addWidget(self.slider)
        player.playbackStateChanged.connect(self.state)
        player.positionChanged.connect(self.tick)
        player.durationChanged.connect(self.duration)
        self.slider.valueChanged.connect(self.clock)
        self.state(player.playbackState())
    def pause(self):
        if self.player.isPlaying():self.player.pause()
        else:self.player.play()
    def state(self,state):
        self.setVisible(state!=QMediaPlayer.PlaybackState.StoppedState)
        self.toggle.setIcon(icon('pause' if state==QMediaPlayer.PlaybackState.PlayingState else 'play',ACCENT))
        path=self.player.source().toLocalFile()
        row=self.rows.get(path)
        self.title.setToolTip(description(row) if row else path)
        self._name=row['name'] if row else Path(path).stem
        self.duration(self.player.duration())
        self.tick(self.player.position())
        self.fit()
    def resizeEvent(self,event):
        self.fit()
    def fit(self):
        self.title.setText(self.title.fontMetrics().elidedText(self._name,Qt.ElideRight,self.title.width()))
    def duration(self,ms):
        self.slider.setMaximum(max(0,ms))
        self.clock(self.slider.value())
    def tick(self,ms):
        if not self.slider.isSliderDown():self.slider.setValue(ms)
    def clock(self,ms):
        d=self.slider.maximum()
        cut=3 if d<3600000 else 0
        self.time.setText(stamp(ms/1000)[cut:]+' / '+stamp(d/1000)[cut:])

class Rows(QListWidget):
    def __init__(self):
        super().__init__()
        self.setDragEnabled(True)
        self.setResizeMode(QListView.Adjust)
        self.setSpacing(1)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.details)
        # Keep every result selectable, but only create controls for nearby rows.
        self._controls=[]
        self._mounted=set()
        self._update=QTimer(self)
        self._update.setSingleShot(True)
        self._update.timeout.connect(self._show_rows)
        self.verticalScrollBar().valueChanged.connect(self._schedule)
    def _schedule(self):
        self._update.start(0)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._schedule()
    def showEvent(self,event):
        super().showEvent(event)
        self._schedule()
    def clear(self):
        self._controls.clear()
        self._mounted.clear()
        super().clear()
    def _show_rows(self):
        if not self.isVisible() or not self._controls:return
        # The first pixel can be in the gap between rows.
        first=max(self.indexAt(self.viewport().rect().topLeft()+QPoint(4,y)).row() for y in (2,6))
        first=max(0,first)
        wanted=set(range(max(0,first-5),min(len(self._controls),first+self.viewport().height()//50+8)))
        for i in self._mounted-wanted:
            self.removeItemWidget(self.item(i))
        for i in wanted-self._mounted:
            self._mount(self.item(i),*self._controls[i])
        self._mounted=wanted
    def details(self,pos):
        item=self.itemAt(pos)
        if not item or not (r:=item.data(Qt.UserRole)):return
        popup=QMessageBox(self)
        popup.setWindowTitle('Recording details')
        popup.setTextFormat(Qt.PlainText)
        popup.setText(description(r))
        popup.setDetailedText(r['path']+'\n'+'\n'.join(t['source'] for t in r.get('tracks',[])))
        copy=popup.addButton('Copy details',QMessageBox.ActionRole)
        popup.addButton(QMessageBox.Close)
        popup.exec()
        if popup.clickedButton()==copy:QApplication.clipboard().setText(description(r))
    def startDrag(self,actions):
        item=self.currentItem()
        if not item or not item.data(Qt.UserRole):return
        drag=QDrag(self)
        mime=QMimeData()
        mime.setUrls([QUrl.fromLocalFile(item.data(Qt.UserRole)['path'])])
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)
    def add(self,r,listen,place,fave=None,order='',mood=''):
        item=QListWidgetItem()
        item.setData(Qt.UserRole,r)
        tags=music_summary(r,order,mood)
        item.setSizeHint(QSize(172,64 if tags else 51))
        item.setToolTip(description(r)+'\nRight-click for details')
        self.addItem(item)
        self._controls.append((r,listen,place,fave,tags))
        if not self._update.isActive():self._schedule()
    def _mount(self,item,r,listen,place,fave,tags):
        w,b=box(True,(4,1,3,1),5)
        kind=r['kind']
        color,bg=PALETTE.get(kind,('#9ebed9','#293540'))
        h=tool(kind if kind in PALETTE else ('video' if kind=='Video' else 'sound'),
               'Play or stop preview' if kind!='Video' else 'Add to timeline',
               (lambda:listen(r['path'])) if kind!='Video' else (lambda:place(r)),color=color)
        h.setFixedSize(33,33)
        h.setStyleSheet(f'QPushButton#flat {{background:{bg};border-radius:7px;}} QPushButton#flat:hover {{background:#535663;}}')
        orig=h.icon()
        if kind!='Video':
            h.enterEvent=lambda e:h.setIcon(icon('play',color))
            h.leaveEvent=lambda e:h.setIcon(orig)
        b.addWidget(h)
        group,v=box(gap=0)
        group.setAttribute(Qt.WA_TransparentForMouseEvents)
        title=label(r['name']);title.setStyleSheet('font-weight:600;')
        title.setMinimumWidth(26)
        title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        subtitle=r.get('artist',r['genre']) if tags else r['genre']
        detail=label(subtitle,'hint')
        detail.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        v.addWidget(title);v.addWidget(detail)
        if tags:
            info=label('','hint')
            info.setStyleSheet('color:#c4b7d6;')
            info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            v.addWidget(info)
        b.addWidget(group,1)
        def resize(e):
            fm=title.fontMetrics()
            text=r['name']
            width=group.width()
            if r.get('composer') and fm.horizontalAdvance(text)>width:
                # The artist already appears below. Keep movement numbers in view.
                text=text.removesuffix(' (Katz)').removesuffix(' (Ishizaka)')
                text=text.replace('Goldberg Variation ','Goldberg ').replace(' No. ',' ')
                if fm.horizontalAdvance(text)>width:
                    text=text.replace(' — ',' · ').replace('Symphony ','Sym. ').replace('Quartet ','Qt. ')
                if fm.horizontalAdvance(text)>width and text.count(' · ')>1:
                    text=text.rsplit(' · ',1)[0]
            title.setText(fm.elidedText(text,Qt.ElideRight,width))
            time=stamp(r['duration']) if r['duration']>=3600 else stamp(r['duration'])[3:]
            suffix='  ·  '+time if r['duration'] else ''
            fm=detail.fontMetrics()
            msg=fm.elidedText(subtitle,Qt.ElideRight,group.width()-fm.horizontalAdvance(suffix))
            detail.setText(msg+suffix)
            if tags:
                fm=info.fontMetrics()
                text=tags[0]
                for tag in tags[1:]:
                    more=text+' · '+tag
                    if fm.horizontalAdvance(more)>group.width():break
                    text=more
                info.setText(fm.elidedText(text,Qt.ElideRight,group.width()))
        group.resizeEvent=resize
        actions=b
        if tags and fave is not None:
            tools,actions=box(gap=0)
            b.addWidget(tools)
        if fave is not None:
            star=button('★' if r['path'] in fave[0] else '☆',lambda:fave[1](r['path']),'flat',tip='Toggle favorite')
            star.setFixedSize(21,27)
            star.setStyleSheet('font-size:16px;color:'+('#e8c495;' if r['path'] in fave[0] else '#a3a5aa;'))
            actions.addWidget(star)
        hint='Add the complete track and extend the picture if needed' if fave and kind=='Music' else 'Add '+r['name']
        add=tool('plus',hint,lambda:place(r))
        add.setFixedSize(22,26)
        actions.addWidget(add)
        self.setItemWidget(item,w)

@lru_cache(maxsize=8192)
def plain(s):
    folded=unicodedata.normalize('NFKD',s.casefold())
    return ''.join(c for c in folded if not unicodedata.combining(c) and c not in '-‑–—')

def matches(row,text):
    if not text.strip():return True
    terms=[row.get(k,'') for k in ('name','kind','genre','composer','work','artist','notes','album',
                                   'original_title','category','license')]
    terms.extend(row.get('moods',[]))
    for track in row.get('tracks',[]):
        terms.extend([track['title'],track.get('album','')])
    if row.get('composer'):terms.append('classical')
    if row.get('category')=='Lo-fi':terms.append('lofi beats')
    if row.get('kind')=='Fire':terms.append('fireplace crackle wood')
    if row.get('file'):terms.append(Path(row['file']).parent.name)
    haystack=plain(' '.join([*terms,Path(row['path']).stem]))
    query=re.sub(r'\\blo +fi\\b','lofi',plain(text))
    return all(part in haystack for part in query.split())

def category(row):
    return row.get('category') or ('Imported' if row['kind']=='Audio' else row['kind'])

def music_summary(row,order,mood):
    if not row.get('category'):return []
    moods=row.get('moods',[])
    if order=='Mood' and moods:return [moods[0],category(row),*moods[1:]]
    if mood in moods:moods=[mood,*[m for m in moods if m!=mood]]
    return [category(row),*moods]

def sort_control(refresh):
    sort=combo(['Sort by','Title A–Z','Artist','Composer','Category','Mood','Longest','Shortest'])
    sort.setAccessibleName('Sort results by')
    sort.setToolTip('Sort results by title, artist, composer, category, first mood or duration')
    sort.currentIndexChanged.connect(refresh)
    return sort

def ordered(rows,order):
    if order=='Sort by':return rows
    if order in ('Longest','Shortest'):
        return sorted(rows,key=lambda r:r['duration'],reverse=order=='Longest')
    def key(r):
        primary=None
        if order=='Artist':primary=r.get('artist')
        elif order=='Composer' and r.get('composer'):
            # Musopen filenames begin with the work and include the movement
            # number. The other releases provide their own album track order.
            primary=plain(r['composer'].split()[-1])
            release=plain(r.get('artist','')+' '+r.get('album',''))
            if 'MusopenCollectionAsFlac/' in r.get('source',''):
                return (False,primary,plain(r['source']))
            return (False,primary,release,r.get('track_number',0),plain(r['name']))
        elif order=='Category':primary=category(r)
        elif order=='Mood' and r.get('moods'):primary=r['moods'][0]
        return (not primary,plain(primary or ''),plain(r['name']))
    return sorted(rows,key=key)

class MusicFilters(QWidget):
    """Classical piano belongs in both the instrument and repertoire filters."""
    @staticmethod
    def in_style(row,style):
        return (category(row)==style
                or (style=='Classical' and bool(row.get('composer')))
                or (style=='Piano' and 'piano' in row.get('genre','').lower()))
    def __init__(self,rows,refresh):
        super().__init__()
        layout=QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(5)
        categories={category(r) for r in rows if r['kind'] in ('Music','Audio')}
        moods={m for r in rows for m in r.get('moods',[])}
        self.category=combo(['All styles',*sorted(categories)])
        self.mood=combo(['All moods',*sorted(moods)])
        self.by_category={c:{m for r in rows if self.in_style(r,c) for m in r.get('moods',[])}
                          for c in categories}
        self.category.currentIndexChanged.connect(self.available_moods)
        for control,name in [(self.category,'Music category'),(self.mood,'Music mood')]:
            control.setAccessibleName(name)
            control.setStyleSheet('QComboBox {padding-right:13px; padding-left:5px;font-size:12px;}')
            control.setToolTip(name+' · Choose the first option to clear this filter')
            control.currentIndexChanged.connect(refresh)
            layout.addWidget(control,1)
    def available_moods(self):
        available=self.by_category.get(self.category.currentText())
        with QSignalBlocker(self.mood):
            for i in range(1,self.mood.count()):
                self.mood.model().item(i).setEnabled(available is None or self.mood.itemText(i) in available)
            if available is not None and self.mood.currentText() not in available:
                self.mood.setCurrentIndex(0)
            self.mood.setEnabled(available is None or bool(available))
    def accepts(self,r):
        return ((not self.category.currentIndex() or self.in_style(r,self.category.currentText()))
                and (not self.mood.currentIndex() or self.mood.currentText() in r.get('moods',[])))

class Library(QWidget):
    add=Signal(dict)
    preview=Signal(str)
    files=Signal()
    queue=Signal()
    def __init__(self,scene=None):
        super().__init__()
        self.setObjectName('panel')
        self.setAttribute(Qt.WA_StyledBackground)
        self.setMinimumWidth(240)
        self.stock=stock()
        self.index={r['path']:r for r in self.stock}
        self.fav=set(QSettings().value('stars',[],type=list))
        self.media=[]
        self.scene_count=0
        self.scene=scene
        self.mode='Scene' if scene else 'Sounds'
        l=QVBoxLayout(self)
        l.setContentsMargins(11,10,11,10)
        l.setSpacing(9)
        head,b=box(True)
        b.addWidget(label('Library','title'))
        b.addStretch()
        self.total=label('','hint')
        b.addWidget(self.total)
        b.addWidget(tool('import','Import files   Ctrl+I',self.files.emit))
        l.addWidget(head)
        tabs,row=box(True,3,2,'rail')
        group=QButtonGroup(self)
        self.buttons={}
        for tab in (['Scene'] if scene else [])+['Media','Sounds','Favorites']:
            caption='★' if scene and tab=='Favorites' else tab
            button_=button(caption,lambda name=tab:self.showtab(name),'tab',tip=tab)
            button_.setAccessibleName(tab)
            if scene:
                button_.setStyleSheet('padding:6px 2px;')
                if tab=='Favorites':
                    button_.setText('')
                    button_.setIcon(icon('star'))
                    button_.toggled.connect(lambda on,btn=button_:btn.setIcon(icon('star',ACCENT if on else GLYPH,solid=on)))
            button_.setCheckable(True)
            button_.setChecked(tab==self.mode)
            button_.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            group.addButton(button_)
            row.addWidget(button_,(1 if tab=='Favorites' else 3) if scene else (2 if tab!='Favorites' else 3))
            self.buttons[tab]=button_
        l.addWidget(tabs)
        if scene:l.addWidget(scene,1)
        self.browser,l=box(False,gap=8)
        self.layout().addWidget(self.browser,1)
        self.browser.setVisible(not scene)
        self.search=QLineEdit()
        self.search.setPlaceholderText('Sound, artist, mood or genre')
        self.search.addAction(icon('search'),QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        l.addWidget(self.search)
        self.filter=combo(['All sounds','Fire','Wind','Music','Ambience','Effects'])
        self.filter.setAccessibleName('Sound type')
        self.filter.currentIndexChanged.connect(self.refresh)
        options,filters=box(True,gap=5)
        filters.addWidget(self.filter,1)
        self.sort=sort_control(self.refresh)
        filters.addWidget(self.sort,1)
        l.addWidget(options)
        self.options=options
        self.music=MusicFilters(self.stock,self.refresh)
        l.addWidget(self.music)
        self.rows=Rows()
        self.rows.itemDoubleClicked.connect(lambda item:self.add.emit(item.data(Qt.UserRole)) if item.data(Qt.UserRole) else None)
        l.addWidget(self.rows,1)
        self.action=button('Arrange music',lambda:self.files.emit() if self.mode=='Media' else self.queue.emit(),'','list')
        l.addWidget(self.action)
        self.refresh()
    def attach(self,player):
        self.bar=AuditionBar(player,self.stock)
        self.browser.layout().insertWidget(self.browser.layout().count()-1,self.bar)
    def showtab(self,name):
        self.mode=name
        if self.scene:
            self.scene.setVisible(name=='Scene')
            self.browser.setVisible(name!='Scene')
        self.search.setPlaceholderText('Search imported media' if name=='Media' else 'Sound, artist, mood or genre')
        self.buttons[name].setChecked(True)
        with QSignalBlocker(self.search), QSignalBlocker(self.filter):
            self.search.clear()
            self.filter.setCurrentIndex(0)
        self.options.setVisible(name!='Media')
        self.action.setText('Import media' if name=='Media' else 'Arrange music')
        self.action.setIcon(icon('import' if name=='Media' else 'list'))
        self.refresh()
    def toggle(self,path):
        self.fav.symmetric_difference_update({path})
        QSettings().setValue('stars',list(self.fav))
        QTimer.singleShot(0,self.refresh)
    def refresh(self):
        if self.mode=='Scene':
            self.total.setText(f'{self.scene_count} items')
            return
        old=self.rows.verticalScrollBar().value() if self.sender() is None else 0
        self.rows.clear()
        group=self.filter.currentText()
        music=self.mode!='Media' and group=='Music'
        self.music.setVisible(music)
        rows=self.media if self.mode=='Media' else self.stock
        order='Sort by' if self.mode=='Media' else self.sort.currentText()
        text=self.search.text()
        rows=[r for r in rows if (self.mode!='Favorites' or r['path'] in self.fav)
              and (self.mode=='Media' or group=='All sounds' or r['kind']==group)
              and (not music or self.music.accepts(r)) and matches(r,text)]
        for r in ordered(rows,order):
            self.rows.add(r,self.preview.emit,self.add.emit,None if self.mode=='Media' else (self.fav,self.toggle),
                          order,self.music.mood.currentText() if music else '')
        n=len(rows)
        duration=sum(r['duration'] for r in rows)
        self.total.setText(f'{n}  ·  {stamp(duration)}' if group in ('Fire','Music') and n else f'{n} items')
        if not n:
            message='No matches'
            if self.mode=='Favorites' and not self.fav:message='Star a sound to save it here'
            if self.mode=='Media' and not self.media:message='Reading media…' if getattr(self,'scanning',False) else 'Import files to get started'
            item=QListWidgetItem(message)
            item.setFlags(Qt.NoItemFlags);self.rows.addItem(item)
        self.rows.verticalScrollBar().setValue(old)
    def setmedia(self,rows,scanning=False):
        if self.media==rows and getattr(self,'scanning',False)==scanning:return
        self.media=rows
        self.scanning=scanning
        if self.mode=='Media':self.refresh()

def song_level(row):
    """Combine the recording's catalog trim with this queue entry's volume."""
    trim=min(4,max(0,float(row.get('level',1))))
    return trim*min(2,max(0,float(row.get('volume',1))))

def sequence(rows,fade,job):
    """Crossfade a circular queue. The opening overlap is heard at the end."""
    if not rows:raise ValueError('Add at least one track.')
    fade,starts,cycle=queue_timing(rows,fade)
    args=[media_runtime.tool('ffmpeg'),'-v','error','-nostdin','-filter_complex_threads','2']
    lines=[]
    for i,r in enumerate(rows):
        if not Path(r['path']).is_file():raise ValueError('Missing audio file '+r['path'])
        args+=['-threads','1','-protocol_whitelist','file,pipe','-i',r['path']]
        level=song_level(r)
        # Some FLACs use just 47 samples per packet. Batch them before the
        # resampler and EQ. p=0 preserves the exact partial block at the end.
        chain=['asetnsamples=n=4096:p=0','aresample=48000','aformat=sample_fmts=fltp:channel_layouts=stereo',
               *equalizer.filters(r.get('eq')),f'volume={level}','asetpts=N/SR/TB']
        lines.append(f'[{i}:a:0]'+','.join(chain)+f'[s{i}]')
    if fade:
        lines+=['[s0]asplit=2[front][rest]',f'[front]atrim=end={fade},asetpts=PTS-STARTPTS[head]',
                f'[rest]atrim=start={fade},asetpts=PTS-STARTPTS[tail]']
        last='tail'
        for i,part in enumerate([f's{i}' for i in range(1,len(rows))]+['head']):
            lines.append(f'[{last}][{part}]acrossfade=d={fade}:c1=qsin:c2=qsin[m{i}]')
            last=f'm{i}'
    else:
        lines+=[''.join(f'[s{i}]' for i in range(len(rows)))+f'concat=n={len(rows)}:v=0:a=1[all]']
        last='all'
    dest=fresh('Playlist','flac')
    lines.append(f'[{last}]alimiter=limit=.96:level=0:latency=1[out]')
    args+=['-filter_complex',';'.join(lines),'-map','[out]','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',dest]
    try:
        engine._run(args,None,cycle,job.events.progress.emit,lambda:job.cancel)
        duration=engine.probe(dest)['duration']
        if abs(cycle-duration)>.5:raise ValueError('Unexpected playlist length. Check the source files.')
    except Exception:
        Path(dest).unlink(missing_ok=True)
        raise
    return dest,duration,starts[1:]

def mix_queue(rows, fade, previous, job):
    """Lane and repeat edits can use the same audio. Check files in the worker."""
    if (rows and rows==previous.get('playlist') and fade==previous.get('crossfade')
            and len(previous.get('cuts',()))==len(rows)-1 and previous.get('path')):
        path=previous['path']
        try:
            mixed_at=Path(path).stat().st_mtime_ns
            if all(Path(row['path']).stat().st_mtime_ns <= mixed_at for row in rows):
                meta=engine.probe(path)
                if meta['audio'] and meta['duration']>0:
                    if job.cancel:raise engine.Cancelled('Mix canceled')
                    return path,meta['duration'],previous['cuts']
        except (OSError,ValueError,RuntimeError):
            # Regenerate a missing, moved or unreadable queue from its sources.
            pass
    if job.cancel:raise engine.Cancelled('Mix canceled')
    return sequence(rows,fade,job)


class Playlist(QDialog):
    def __init__(self,parent,rows,transport,seconds,existing=None):
        super().__init__(parent)
        self.setWindowTitle('Embercut   /   Music arrangement')
        area=self.screen().availableGeometry()
        self.resize(min(1040,area.width()-24),min(710,area.height()-48))
        self.rows=[r for r in rows if r['kind']=='Music' or r['kind']=='Audio']
        self.player=transport
        self.existing=existing or {}
        self.seconds=max(0,seconds-self.existing.get('start',0))
        self.job=None
        self.clip=None
        self.previous_queue=None
        l=QVBoxLayout(self)
        l.setContentsMargins(22,22,22,20)
        l.setSpacing(12)
        title,b=box(True)
        b.addWidget(label('Arrange music','head'))
        b.addStretch()
        self.restore=button('Restore queue',self.restore_queue,'flat','undo',
                            tip='Restore the queue from before the last score change or clear')
        self.restore.hide()
        self.blank=button('Start blank',self.start_blank,'','plus',
                          tip='Clear this draft and pick individual songs')
        b.addWidget(self.restore)
        b.addWidget(self.blank)
        l.addWidget(title)
        l.addWidget(label('Choose a score or add individual songs. Drag tracks to reorder them and select a track to adjust its volume or EQ.','muted'))
        panel,p=box(True,gap=15)
        l.addWidget(panel,1)
        left,v=box(False,10,6,'panel')
        p.addWidget(left,11)
        from score_browser import ScoreBrowser
        self.scores=ScoreBrowser(self.rows,getattr(parent,'p',{}),getattr(parent,'t',0),transport)
        self.scores.use.connect(self.load_score)
        tabs,b=box(True,3,3,'rail')
        self.tabs=QButtonGroup(self)
        for i,(title,symbol) in enumerate((('Suggested scores','spark'),('Individual songs','Music'))):
            tab=button(title,style='tab',symbol=symbol)
            tab.setCheckable(True)
            self.tabs.addButton(tab,i)
            b.addWidget(tab,1)
        tabs.setVisible(bool(self.scores.available))
        v.addWidget(tabs)
        self.sources=QStackedWidget()
        self.sources.addWidget(self.scores)
        manual,source=box(False,gap=6)
        self.sources.addWidget(manual)
        self.tabs.idClicked.connect(self.sources.setCurrentIndex)
        self.tabs.button(int(bool(existing) or not self.scores.available)).click()
        v.addWidget(self.sources,1)
        self.bar=AuditionBar(transport.audition,self.rows)
        v.addWidget(self.bar)
        v=source
        self.search=QLineEdit(placeholderText='Search music and imported audio')
        self.search.addAction(icon('search'),QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        v.addWidget(self.search)
        options,filters=box(True,gap=5)
        self.music=MusicFilters(self.rows,self.refresh)
        self.sort=sort_control(self.refresh)
        filters.addWidget(self.music,2)
        filters.addWidget(self.sort,1)
        v.addWidget(options)
        self.results=label('','hint')
        v.addWidget(self.results)
        self.songs=Rows()
        self.songs.itemDoubleClicked.connect(lambda item:self.append(item.data(Qt.UserRole)))
        v.addWidget(self.songs,1)
        self.refresh()
        right,v=box(False,10,6,'panel')
        p.addWidget(right,10)
        self.right=right
        self.left=left
        self.queue=QListWidget()
        self.queue.setDragDropMode(QAbstractItemView.InternalMove)
        self.queue.setDefaultDropAction(Qt.MoveAction)
        self.queue.setSelectionMode(QAbstractItemView.SingleSelection)
        self.queue.setTextElideMode(Qt.ElideMiddle)
        self.queue.setToolTip('Drag songs into order. Double-click to listen.')
        self.queue.itemDoubleClicked.connect(self.preview_song)
        header,b=box(True)
        self.count=label('Queue','title')
        b.addWidget(self.count);b.addStretch()
        self.credits=button('Credits…',self.show_credits,'flat','copy',tip='Preview and copy YouTube credits for this queue')
        b.addWidget(self.credits)
        b.addWidget(button('Shuffle',self.shuffle,'flat'))
        b.addWidget(tool('bin','Remove selected song',self.remove))
        v.addWidget(header)
        v.addWidget(self.queue,1)
        self.empty_queue,empty=box(gap=8)
        empty.addStretch()
        glyph=label('')
        glyph.setPixmap(icon('Music','#a89bbc',30).pixmap(30,30))
        empty.addWidget(glyph,0,Qt.AlignHCenter)
        empty.addWidget(label('Your queue is empty','title'),0,Qt.AlignHCenter)
        self.empty_hint=label('','muted')
        self.empty_hint.setAlignment(Qt.AlignCenter)
        empty.addWidget(self.empty_hint)
        empty.addStretch()
        v.addWidget(self.empty_queue,1)
        self.sources.currentChanged.connect(self.show_empty_hint)
        self.show_empty_hint()
        self.volume_row,b=box(True)
        self.volume_row.setEnabled(False)
        b.addWidget(tool('play','Preview the selected song with its volume and EQ',self.preview_song,color='#c4b7d6'))
        b.addWidget(label('Song volume','muted'))
        self.song_volume=QSlider(Qt.Horizontal)
        self.song_volume.setAccessibleName('Selected song volume')
        self.song_volume.setRange(0,200)
        self.song_volume.setValue(100)
        self.percent=spin(0,200,100,1,0,'%')
        self.percent.setAccessibleName('Selected song volume in percent')
        self.percent.valueChanged.connect(lambda n:self.song_volume.setValue(round(n)))
        self.song_volume.valueChanged.connect(self.set_song_volume)
        b.addWidget(self.song_volume,1)
        b.addWidget(self.percent)
        self.song_eq=button('EQ',self.edit_song_eq,'','tune',tip='Edit the equalizer for this song only')
        self.song_eq.setFixedWidth(88)
        b.addWidget(self.song_eq)
        v.addWidget(self.volume_row)
        self.queue.currentItemChanged.connect(self.select_song)
        r,b=box(True)
        b.addWidget(label('Crossfade','muted'))
        self.fade=spin(0,12,self.existing.get('crossfade',2),.5,1,' s')
        self.fade.setMinimumWidth(74)
        self.fade.valueChanged.connect(self.summarize)
        b.addWidget(self.fade);b.addStretch()
        b.addWidget(label('Mix','muted'))
        self.mix_level=spin(0,200,100*self.existing.get('volume',.6),1,1,'%')
        self.mix_level.setAccessibleName('Music queue volume')
        self.mix_level.setToolTip('Volume of the complete queue on the timeline')
        b.addWidget(self.mix_level);b.addStretch()
        b.addWidget(label('Lane','muted'))
        self.lane=combo(['A1','A2','A3','A4','A5'],self.existing.get('track','A3'))
        b.addWidget(self.lane);v.addWidget(r)
        self.extend=QCheckBox('Extend picture to include every song')
        self.extend.setChecked(self.existing.get('extend',True))
        self.extend.toggled.connect(self.summarize)
        v.addWidget(self.extend)
        self.align=QCheckBox('End on a complete music cycle')
        self.align.setChecked(self.existing.get('align',False))
        self.align.toggled.connect(self.summarize)
        self.extend.toggled.connect(self.align.setEnabled)
        self.align.setEnabled(self.extend.isChecked())
        v.addWidget(self.align)
        self.summary=label('','hint');self.summary.setWordWrap(True)
        v.addWidget(self.summary)
        foot,b=box(True)
        self.info=label('','muted');b.addWidget(self.info,1)
        self.cancel=button('Cancel',self.reject)
        self.ok=button('Apply to timeline',self.start,'accent','plus')
        b.addWidget(self.cancel);b.addWidget(self.ok)
        l.addWidget(foot)
        with QSignalBlocker(self.queue):
            for r in self.existing.get('playlist',[]):self.append(r,refresh=False)
        self.select_song(self.queue.currentItem())
        self.summarize()

    def show_empty_hint(self):
        self.empty_hint.setText('Select “Use score” to edit your own copy.' if not self.sources.currentIndex()
                                else 'Use + to add a song or double-click its title.')

    def remember_queue(self):
        self.previous_queue=(self.entries(),self.queue.currentRow(),self.fade.value(),self.mix_level.value())
        self.restore.show()

    def set_queue(self,rows,index,fade,volume):
        self.player.stop()
        with QSignalBlocker(self.queue),QSignalBlocker(self.fade):
            self.queue.clear()
            for row in rows:self.append(row,refresh=False)
            self.queue.setCurrentRow(index)
            self.fade.setValue(fade)
            self.mix_level.setValue(volume)
        self.select_song(self.queue.currentItem())
        self.summarize()

    def load_score(self,score,rows,replace):
        self.remember_queue()
        if replace or not self.queue.count():
            self.set_queue(rows,0,score.fade,100*score.volume)
        else:
            self.set_queue(self.entries()+rows,self.queue.count(),self.fade.value(),self.mix_level.value())
        self.queue.scrollToItem(self.queue.currentItem())

    def restore_queue(self):
        if self.previous_queue is not None:
            self.set_queue(*self.previous_queue)
            self.previous_queue=None
            self.restore.hide()

    def start_blank(self):
        if self.queue.count():
            self.remember_queue()
            self.set_queue([],-1,2,60)
        self.tabs.button(1).click()
        self.search.setFocus()

    def refresh(self):
        self.songs.clear()
        order=self.sort.currentText()
        text=self.search.text()
        rows=[r for r in self.rows if self.music.accepts(r) and matches(r,text)]
        for r in ordered(rows,order):
            self.songs.add(r,self.player.listen,self.append,order=order,mood=self.music.mood.currentText())
        self.results.setText(f"{len(rows)} {'track' if len(rows)==1 else 'tracks'}  ·  "+
                             stamp(sum(r['duration'] for r in rows)) if rows else 'No matches')
    def write_song(self,item,r):
        item.setData(Qt.UserRole,r)
        status='   ·   EQ' if equalizer.active(r) else '   ·   EQ off' if r.get('eq') else ''
        item.setText(f"{r['name']}     {stamp(r['duration'])}   ·   {r['volume']:.0%}{status}")
        item.setToolTip(item.text()+'\nDouble-click to preview with this volume and EQ.')
    def select_song(self,item):
        self.volume_row.setEnabled(item is not None)
        r=item.data(Qt.UserRole) if item else {}
        active=equalizer.active(r)
        self.song_eq.setText('EQ on' if active else 'EQ off' if r.get('eq') else 'EQ')
        self.song_eq.setIcon(icon('tune',ACCENT if active else '#c2c6cf'))
        self.song_eq.setAccessibleName('Equalizer · '+r.get('name','Selected song'))
        value=round(100*r.get('volume',1))
        with QSignalBlocker(self.song_volume):
            self.song_volume.setValue(value)
            self.percent.setValue(value)
    def set_song_volume(self,value):
        item=self.queue.currentItem()
        if not item:return
        self.percent.setValue(value)
        r=dict(item.data(Qt.UserRole),volume=value/100)
        self.write_song(item,r)
        if item is self.player.audition_entry:self.player.set_trim(song_level(r))
    def edit_song_eq(self,autoplay=False):
        from eq_ui import edit_equalizer
        item=self.queue.currentItem()
        if not item:return
        r=item.data(Qt.UserRole)
        clip=dict(path=r['path'],name=r['name'],track=self.lane.currentText(),start=0,
                  duration=r['duration'],volume=song_level(r),eq=r.get('eq'))
        start=self.player.audition.position()/1000 if item is self.player.audition_entry else 0
        settings=edit_equalizer(self,clip,self.player,start=start,autoplay=autoplay)
        if settings is not None:
            equalizer.apply(r,settings)
            self.write_song(item,r)
            self.select_song(item)
    def preview_song(self):
        item=self.queue.currentItem()
        if item:
            r=item.data(Qt.UserRole)
            if equalizer.active(r):return self.edit_song_eq(autoplay=True)
            self.player.listen(r['path'],entry=item,trim=song_level(r))
    def append(self,r,refresh=True):
        item=QListWidgetItem(icon('Music','#c4b7d6'),'')
        self.write_song(item,dict(r,volume=r.get('volume',1.)))
        item.setSizeHint(QSize(150,38))
        self.queue.addItem(item)
        self.queue.setCurrentItem(item)
        if refresh:self.summarize()
    def entries(self):
        return [self.queue.item(i).data(Qt.UserRole) for i in range(self.queue.count())]
    def destination(self,cycle):
        if not self.seconds or not cycle:return cycle
        if not self.extend.isChecked():return self.seconds
        if self.align.isChecked():return math.ceil(self.seconds/cycle-1e-8)*cycle
        return max(self.seconds,cycle)
    def show_credits(self):
        from credits_ui import MusicCreditsDialog
        rows=self.entries()
        if not rows:return
        fade,starts,cycle=queue_timing(rows,self.fade.value())
        speed=self.existing.get('speed',1)
        clip=dict(playlist=rows,track=self.lane.currentText(),crossfade=fade,cuts=starts[1:],
                  start=self.existing.get('start',0),offset=self.existing.get('offset',0),
                  speed=speed,duration=self.destination(cycle/speed))
        MusicCreditsDialog(self,{'clips':[clip]},self.rows,queue=True).exec()
    def summarize(self):
        rows=self.entries()
        self.scores.queue_state(bool(rows))
        self.queue.setVisible(bool(rows))
        self.empty_queue.setVisible(not rows)
        self.credits.setEnabled(bool(rows))
        if not rows:
            self.count.setText('Queue')
            self.summary.setText('The queue repeats to fill the picture.')
            self.ok.setEnabled(False)
            return
        _,_,t=queue_timing(rows,self.fade.value())
        t/=self.existing.get('speed',1)
        dest=self.destination(t)
        self.count.setText(f'{len(rows)} queued')
        self.summary.setText(f'One cycle  {stamp(t)}     •     On timeline  {stamp(dest)}\n'+
            ('Complete cycles with a circular join.' if t>0 and abs(dest/t-round(dest/t))<.00001 else 'Partial cycle with a soft fade at the timeline ends.' if dest>t else 'Picture ends before this queue finishes.'))
        too_long=dest+self.existing.get('start',0)>engine.MAX_REPEAT
        if too_long:self.summary.setText('This edit exceeds 12 hours. Shorten the queue or disable extension.')
        self.ok.setEnabled(t>0 and not too_long)
    def remove(self):
        if self.queue.currentRow()>=0:
            if self.queue.currentItem() is self.player.audition_entry:self.player.stop()
            self.queue.takeItem(self.queue.currentRow())
        self.summarize()
    def shuffle(self):
        if self.player.audition_entry is not None:self.player.stop()
        rows=self.entries()
        random.shuffle(rows)
        self.queue.clear()
        for r in rows:self.append(r)
    def reject(self):
        if self.job:self.job.cancel=True;return
        self.player.stop();super().reject()
    def start(self):
        self.player.stop()
        self.ok.setEnabled(False);self.right.setEnabled(False);self.left.setEnabled(False)
        self.restore.setEnabled(False);self.blank.setEnabled(False)
        rows=self.entries()
        fade=self.fade.value()
        self.info.setText('Mixing…')
        previous=self.existing
        self.job=Job(lambda job:mix_queue(rows,fade,previous,job)).start(self.finish,self.fail,
            lambda x:self.info.setText(f'Mixing   {x:.0%}'))
    def fail(self,msg):
        self.job=None
        self.ok.setEnabled(True);self.right.setEnabled(True);self.left.setEnabled(True)
        self.restore.setEnabled(True);self.blank.setEnabled(True)
        self.info.setText('')
        if 'cancel' not in msg.lower():QMessageBox.warning(self,'Playlist',msg)
    def finish(self,result):
        self.job=None
        path,length,cuts=result
        rows=self.entries()
        length/=self.existing.get('speed',1)
        duration=self.destination(length)
        files=tuple(r.get('file') for r in rows)
        title=next((s.name for s,_ in self.scores.available.values() if s.files==files),'Music queue')
        self.clip=dict(self.existing,path=path,duration=duration,name=f'{title}  ·  {len(rows)} tracks',playlist=rows,
            crossfade=self.fade.value(),track=self.lane.currentText(),cuts=cuts,start=self.existing.get('start',0),extend=self.extend.isChecked(),
            align=self.align.isChecked(),volume=self.mix_level.value()/100)
        if abs(duration/length-round(duration/length))>.00001:
            self.clip.setdefault('fade',min(.6,duration*.1))
        self.accept()
