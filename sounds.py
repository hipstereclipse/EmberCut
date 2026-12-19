"""Searchable local assets and circular music sequencing."""
import math, random, unicodedata
from pathlib import Path
from PySide6.QtCore import QTimer,QUrl,QMimeData,QSettings,QSignalBlocker,Signal
from PySide6.QtGui import QDrag
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import *
from style import *
from util import stock,fresh
import engine
import equalizer

PALETTE={'Effects':('#f7c25b','#423626'),'Fire':('#ff995f','#462f25'),'Wind':('#78cdfc','#213647'),
         'Music':('#ba9bff','#362e4f'),'Ambience':('#68d6bc','#1e3c39')}

def description(r):
    parts=[r.get('artist'),r.get('genre'),stamp(r['duration'])]
    return '\n'.join(filter(None,[r['name'],'  ·  '.join(filter(None,parts)),r.get('notes'),
        *[f"  {i+1}. {t['title']}" for i,t in enumerate(r.get('tracks',[]))],
        r.get('license'),r.get('source')]))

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
        self.setSpacing(1)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.details)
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
    def add(self,r,listen,place,fave=None):
        item=QListWidgetItem()
        item.setData(Qt.UserRole,r)
        item.setSizeHint(QSize(172,51))
        item.setToolTip(description(r)+'\nRight-click for details')
        self.addItem(item)
        w,b=box(True,(4,1,3,1),5)
        kind=r['kind']
        color,bg=PALETTE.get(kind,('#8eb5f7','#283549'))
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
        detail=label(r['genre']+'  ·  '+stamp(r['duration'])[3:] if r['duration'] else r['genre'],'hint')
        detail.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        v.addWidget(title);v.addWidget(detail)
        b.addWidget(group,1)
        def resize(e):
            title.setText(title.fontMetrics().elidedText(r['name'],Qt.ElideRight,group.width()))
            time=stamp(r['duration']) if r['duration']>=3600 else stamp(r['duration'])[3:]
            msg=detail.fontMetrics().elidedText(r['genre'],Qt.ElideRight,group.width()-52)
            detail.setText((msg+'  ·  '+time) if r['duration'] else r['genre'])
        group.resizeEvent=resize
        if fave is not None:
            star=button('★' if r['path'] in fave[0] else '☆',lambda:fave[1](r['path']),'flat',tip='Toggle favorite')
            star.setFixedSize(21,27)
            star.setStyleSheet('font-size:16px;color:'+('#ffb77f;' if r['path'] in fave[0] else '#9297a4;'))
            b.addWidget(star)
        hint='Add the complete track and extend the picture if needed' if fave and kind=='Music' else 'Add '+r['name']
        add=tool('plus',hint,lambda:place(r))
        add.setFixedSize(22,26)
        b.addWidget(add)
        self.setItemWidget(item,w)

def matches(row,text):
    if not text.strip():return True
    def plain(s):
        return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c)).replace('-','')
    terms=[row.get(k,'') for k in ('name','kind','genre','composer','work','artist','notes','album','original_title')]
    terms.extend(t['title'] for t in row.get('tracks',[]))
    if row.get('composer'):terms.append('classical')
    if row.get('kind')=='Fire':terms.append('fireplace crackle wood')
    if row.get('file'):terms.append(Path(row['file']).parent.name)
    haystack=plain(' '.join([*terms,Path(row['path']).stem]))
    return all(part in haystack for part in plain(text).split())

class Library(QWidget):
    add=Signal(dict)
    preview=Signal(str)
    files=Signal()
    queue=Signal()
    def __init__(self):
        super().__init__()
        self.setObjectName('panel')
        self.setMinimumWidth(240)
        self.stock=stock()
        self.index={r['path']:r for r in self.stock}
        self.fav=set(QSettings().value('stars',[],type=list))
        self.media=[]
        self.mode='Sounds'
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
        for tab in ('Media','Sounds','Favorites'):
            button_=button(tab,lambda name=tab:self.showtab(name),'tab')
            button_.setCheckable(True)
            button_.setChecked(tab==self.mode)
            button_.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            group.addButton(button_)
            row.addWidget(button_,2 if tab!='Favorites' else 3)
            self.buttons[tab]=button_
        l.addWidget(tabs)
        self.search=QLineEdit()
        self.search.setPlaceholderText('Sound, artist, mood or genre')
        self.search.addAction(icon('search'),QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        l.addWidget(self.search)
        self.filter=combo(['All sounds','Fire','Wind','Music','Ambience','Effects'])
        self.filter.currentIndexChanged.connect(self.refresh)
        options,filters=box(True,gap=5)
        filters.addWidget(self.filter,1)
        self.longest=button('Longest',None,'tab',tip='Show longest recordings first')
        self.longest.setCheckable(True)
        self.longest.toggled.connect(self.refresh)
        filters.addWidget(self.longest)
        l.addWidget(options)
        self.options=options
        self.rows=Rows()
        self.rows.itemDoubleClicked.connect(lambda item:self.add.emit(item.data(Qt.UserRole)))
        l.addWidget(self.rows,1)
        self.action=button('Arrange music',lambda:self.files.emit() if self.mode=='Media' else self.queue.emit(),'','list')
        l.addWidget(self.action)
        self.refresh()
    def attach(self,player):
        self.bar=AuditionBar(player,self.stock)
        self.layout().insertWidget(self.layout().count()-1,self.bar)
    def showtab(self,name):
        self.mode=name
        self.buttons[name].setChecked(True)
        self.search.clear()
        self.options.setVisible(name!='Media')
        self.filter.setCurrentIndex(0)
        self.action.setText('Import media' if name=='Media' else 'Arrange music')
        self.action.setIcon(icon('import' if name=='Media' else 'list'))
        self.refresh()
    def toggle(self,path):
        self.fav.symmetric_difference_update({path})
        QSettings().setValue('stars',list(self.fav))
        QTimer.singleShot(0,self.refresh)
    def refresh(self):
        old=self.rows.verticalScrollBar().value()
        self.rows.clear()
        group=self.filter.currentText()
        rows=self.media if self.mode=='Media' else self.stock
        if self.mode!='Media' and self.longest.isChecked():rows=sorted(rows,key=lambda r:-r['duration'])
        for r in rows:
            if self.mode=='Favorites' and r['path'] not in self.fav:continue
            if self.mode!='Media' and group!='All sounds' and r['kind']!=group:continue
            if matches(r,self.search.text()):
                self.rows.add(r,self.preview.emit,self.add.emit,None if self.mode=='Media' else (self.fav,self.toggle))
        n=self.rows.count()
        duration=sum(self.rows.item(i).data(Qt.UserRole)['duration'] for i in range(n))
        self.total.setText(f'{n}  ·  {stamp(duration)}' if group in ('Fire','Music') and n else f'{n} items')
        if not n:
            item=QListWidgetItem('No matches' if self.search.text() else ('Star a sound to save it here' if self.mode=='Favorites' else 'Import files to get started'))
            item.setFlags(Qt.NoItemFlags);self.rows.addItem(item)
        self.rows.verticalScrollBar().setValue(old)
    def setmedia(self,paths):
        if paths==[i['path'] for i in self.media]:return
        self.media=[]
        for path in paths:
            try:meta=engine.probe(path)
            except Exception:continue
            kind='Video' if meta['video'] else 'Audio'
            self.media.append(dict(path=path,name=Path(path).stem,kind=kind,
                duration=meta['duration'],genre=f"{meta['width']} × {meta['height']}" if meta['video'] else 'Audio'))
        self.refresh()

def song_level(row):
    """Combine the recording's catalog trim with this queue entry's volume."""
    trim=min(4,max(0,float(row.get('level',1))))
    return trim*min(2,max(0,float(row.get('volume',1))))

def sequence(rows,fade,job):
    """Crossfade a circular queue. The opening overlap is heard at the end."""
    lengths=[r['duration'] for r in rows]
    if not rows:raise ValueError('Add at least one track.')
    fade=min(fade,min(lengths)*.4)
    args=['ffmpeg','-v','error','-nostdin','-filter_complex_threads','2']
    lines=[]
    for i,r in enumerate(rows):
        if not Path(r['path']).is_file():raise ValueError('Missing audio file '+r['path'])
        args+=['-protocol_whitelist','file,pipe','-i',r['path']]
        level=song_level(r)
        chain=['aresample=48000','aformat=sample_fmts=fltp:channel_layouts=stereo',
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
        engine._run(args,None,sum(lengths)-len(rows)*fade,job.events.progress.emit,lambda:job.cancel)
        duration=engine.probe(dest)['duration']
        if abs(sum(lengths)-len(rows)*fade-duration)>.5:raise ValueError('Unexpected playlist length. Check the source files.')
    except Exception:
        Path(dest).unlink(missing_ok=True)
        raise
    return dest,duration,[sum(lengths[:i])-i*fade for i in range(1,len(rows))]

class Playlist(QDialog):
    def __init__(self,parent,rows,transport,seconds,existing=None):
        super().__init__(parent)
        self.setWindowTitle('Embercut   /   Music arrangement')
        self.resize(882,615)
        self.rows=[r for r in rows if r['kind']=='Music' or r['kind']=='Audio']
        self.player=transport
        self.existing=existing or {}
        self.seconds=max(0,seconds-self.existing.get('start',0))
        self.job=None
        self.clip=None
        l=QVBoxLayout(self)
        l.setContentsMargins(22,22,22,20)
        l.setSpacing(12)
        l.addWidget(label('Arrange music','head'))
        l.addWidget(label('Add songs with +, drag to reorder and select a song to adjust its volume and EQ. The queue repeats to fill the picture.','muted'))
        panel,p=box(True,gap=15)
        l.addWidget(panel,1)
        left,v=box(False,10,6,'panel')
        p.addWidget(left,1)
        self.search=QLineEdit(placeholderText='Search music and imported audio')
        self.search.addAction(icon('search'),QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self.refresh)
        v.addWidget(self.search)
        self.songs=Rows()
        self.songs.itemDoubleClicked.connect(lambda item:self.append(item.data(Qt.UserRole)))
        v.addWidget(self.songs,1)
        self.bar=AuditionBar(transport.audition,self.rows)
        v.addWidget(self.bar)
        self.refresh()
        right,v=box(False,10,6,'panel')
        p.addWidget(right,1)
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
        b.addWidget(button('Shuffle',self.shuffle,'flat'))
        b.addWidget(tool('bin','Remove selected song',self.remove))
        v.addWidget(header)
        v.addWidget(self.queue,1)
        self.volume_row,b=box(True)
        self.volume_row.setEnabled(False)
        b.addWidget(tool('play','Preview the selected song with its volume and EQ',self.preview_song,color='#c0a1ff'))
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
        for r in self.existing.get('playlist',[]):self.append(r)
        self.summarize()
    def refresh(self):
        self.songs.clear()
        for r in self.rows:
            if matches(r,self.search.text()):self.songs.add(r,self.player.listen,self.append)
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
    def append(self,r):
        item=QListWidgetItem(icon('Music','#c0a1ff'),'')
        self.write_song(item,dict(r,volume=r.get('volume',1.)))
        item.setSizeHint(QSize(150,38))
        self.queue.addItem(item)
        self.queue.setCurrentItem(item)
        self.summarize()
    def entries(self):
        return [self.queue.item(i).data(Qt.UserRole) for i in range(self.queue.count())]
    def destination(self,cycle):
        if not self.seconds or not cycle:return cycle
        if not self.extend.isChecked():return self.seconds
        if self.align.isChecked():return math.ceil(self.seconds/cycle-1e-8)*cycle
        return max(self.seconds,cycle)
    def summarize(self):
        rows=self.entries()
        if not rows:
            self.count.setText('Queue')
            self.summary.setText('Choose a song to begin.')
            self.ok.setEnabled(False)
            return
        f=min(self.fade.value(),min(r['duration'] for r in rows)*.4)
        t=sum(r['duration']-f for r in rows)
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
        rows=self.entries()
        fade=self.fade.value()
        self.info.setText('Mixing…')
        self.job=Job(lambda job:sequence(rows,fade,job)).start(self.finish,self.fail,
            lambda x:self.info.setText(f'Mixing   {x:.0%}'))
    def fail(self,msg):
        self.job=None
        self.ok.setEnabled(True);self.right.setEnabled(True);self.left.setEnabled(True)
        self.info.setText('')
        if 'cancel' not in msg.lower():QMessageBox.warning(self,'Playlist',msg)
    def finish(self,result):
        self.job=None
        path,length,cuts=result
        rows=self.entries()
        length/=self.existing.get('speed',1)
        duration=self.destination(length)
        self.clip=dict(self.existing,path=path,duration=duration,name=f'Music queue  ·  {len(rows)} tracks',playlist=rows,
            crossfade=self.fade.value(),track=self.lane.currentText(),cuts=cuts,start=self.existing.get('start',0),extend=self.extend.isChecked(),
            align=self.align.isChecked(),volume=self.existing.get('volume',.6))
        if abs(duration/length-round(duration/length))>.00001:
            self.clip.setdefault('fade',min(.6,duration*.1))
        self.accept()
