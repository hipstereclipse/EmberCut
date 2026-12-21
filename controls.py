"""Clip controls, track mixer, format settings, and rendering progress."""
from copy import deepcopy
from time import monotonic
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt, Signal, QSignalBlocker, QTimer, QObject, QEventLoop, QPoint, QUrl
from PySide6.QtGui import QDesktopServices
from style import *
from util import TRACKS,LIB,stock
import equalizer
import flight
import atelier
import nature
import engine
import rug
import scenery
import transitions

def row(layout,title,ctrl):
    w,b=box(True)
    caption=label(title,'muted')
    if not ctrl.accessibleName():
        ctrl.setAccessibleName(title)
    caption.setBuddy(ctrl)
    b.addWidget(caption)
    if isinstance(ctrl,QComboBox) and ctrl.minimumWidth()!=ctrl.maximumWidth():
        caption.setMinimumWidth(59)
        b.addWidget(ctrl,1)
    else:
        b.addStretch()
        if not isinstance(ctrl,QPushButton):ctrl.setMinimumWidth(max(107,ctrl.minimumWidth()))
        b.addWidget(ctrl)
    layout.addWidget(w)
    return ctrl

def fader_control(bar, title, value, low, high, suffix='%', scale=100):
    """One value shared by a draggable fader and a keyboard-editable readout."""
    fader = QSlider(Qt.Horizontal)
    fader.setAccessibleName(title)
    fader.setRange(round(low*scale), round(high*scale))
    fader.setValue(round(value*scale))
    percent = spin(fader.minimum(), fader.maximum(), fader.value(), 1, 0, suffix)
    percent.setAccessibleName(title + (' in percent' if suffix=='%' else ' value'))
    width = max(percent.fontMetrics().horizontalAdvance(f'{n}{suffix}')
                for n in (fader.minimum(), fader.maximum()))
    percent.setFixedWidth(max(55, width + 14))
    percent.setStyleSheet('padding:3px 4px')
    def readout(amount):
        with QSignalBlocker(percent):
            percent.setValue(amount)
    fader.sliderMoved.connect(readout)
    fader.valueChanged.connect(readout)
    percent.valueChanged.connect(lambda amount:fader.setValue(round(amount)))
    bar.addWidget(fader, 1)
    bar.addWidget(percent)
    return fader

def slider(layout,title,val,a,b,fn,suffix='%',scale=100):
    w,bar=box(True,gap=5)
    name=label(title,'muted')
    name.setMinimumWidth(66)
    bar.addWidget(name)
    s=fader_control(bar,title,val,a,b,suffix,scale)
    s.valueChanged.connect(lambda x:None if s.isSliderDown() else fn(x/scale))
    s.sliderReleased.connect(lambda:fn(s.value()/scale))
    layout.addWidget(w)
    return s

def has_audio(clip, media=None):
    if clip['track'].startswith('A'):return True
    if not clip['track'].startswith('V'):return False
    if clip.get('room_fires'):
        import room_fire
        return room_fire.sound(clip) is not None
    if media is not None:
        # Missing media remains mixable. Unknown videos appear once probed.
        path=clip['path']
        return path in media and (media[path] is None or media[path]['audio'])
    try:return engine.probe(clip['path'])['audio']
    except (ValueError,RuntimeError,OSError):return True  # Allow mixing offline media.

def clip_title(c):
    title=label('','title')
    title.setTextFormat(Qt.PlainText)
    title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    title.resizeEvent=lambda event:fit_clip_title(title)
    set_clip_title(title,c)
    return title

def fit_clip_title(title):
    title.setText(title.fontMetrics().elidedText(title.accessibleName(),Qt.ElideMiddle,title.width()))

def set_clip_title(title,c):
    name = c['name']
    title.setAccessibleName(name)
    title.setToolTip(name+'\n'+c.get('path',''))
    fit_clip_title(title)

def track_badge(track):
    badge = label(track, 'badge')
    badge.setStyleSheet('color:'+TRACK_COLORS[track[0]]+';')
    return badge

def guard_wheel(control):
    """Pass scrolling up to the panel until a field has keyboard focus."""
    control.setFocusPolicy(Qt.StrongFocus)
    original=control.wheelEvent
    def wheel(event):
        if control.hasFocus():
            original(event)
        else:
            event.ignore()
    control.wheelEvent=wheel

def living_lights(layout,c,emit):
    """Offer the per-light editor for a still with painted flames or bulbs."""
    import glimmer
    if not glimmer.eligible(c):return
    layout.addWidget(button('Living lights…',lambda:emit('glimmer'),'ai','spark',
                            tip='Flicker the candles, sconces and string lights painted into this picture'))
    try:
        found=glimmer.lights(c)
    except (OSError,ValueError):
        return
    data=glimmer.settings(c)
    lit=sum(l['on'] for l in found)
    if not data['on']:text='Off for this picture.'
    elif found:text=f'{lit} of {len(found)} lights animated.'
    else:text='No flames or bulbs found. You can add them by hand.'
    note=label(text,'hint')
    note.setWordWrap(True)
    layout.addWidget(note)

class Inspector(QWidget):
    # Keep the number of live faders and spin boxes independent of project size.
    PAGE_SIZE = 12
    LANES = {'A1':'Fire', 'A2':'Wind', 'A3':'Music', 'A4':'Ambience',
             'A5':'Effects', 'V1':'Picture', 'V2':'Overlay'}
    preview=Signal(str,float)
    edit=Signal(str,object)
    command=Signal(str)
    mixer=Signal(str,str,object)
    clipAudio=Signal(str,object,int)
    eqRequested=Signal(int)
    roomCue=Signal(int)
    roomFire=Signal(int,bool)
    def __init__(self):
        super().__init__()
        self.setMinimumWidth(243)
        self.setObjectName('panel')
        self.setAttribute(Qt.WA_StyledBackground)
        l=QVBoxLayout(self)
        l.setContentsMargins(10,9,10,9);l.setSpacing(7)
        header,b=box(True,3,2,'rail')
        self.tab=button('Inspector',lambda:self.open(False),'tab','controls')
        self.mix=button('Mixer',lambda:self.open(True),'tab','sound')
        group=QButtonGroup(self)
        for btn in [self.tab,self.mix]:
            group.addButton(btn);btn.setCheckable(True)
            b.addWidget(btn,1)
        self.tab.setChecked(True)
        l.addWidget(header)
        self.selection,b=box(True,(3,0,0,0))
        self.track=track_badge('V1')
        self.name=clip_title({'name':''})
        b.addWidget(self.track)
        b.addWidget(self.name,1)
        self.reset=tool('undo','Reset clip adjustments',lambda:self.command.emit('reset'))
        b.addWidget(self.reset)
        l.addWidget(self.selection)
        l.addWidget(line())
        self.scope,bar=box(True,3,2,'rail')
        scopes=QButtonGroup(self)
        self.clips=button('Clips',lambda:self.open(True),'tab')
        self.lanes=button('Lanes',lambda:self.open(True),'tab')
        for btn in (self.clips,self.lanes):
            scopes.addButton(btn)
            btn.setCheckable(True)
            bar.addWidget(btn,1)
        self.clips.setChecked(True)
        self.scope.hide()
        l.addWidget(self.scope)
        self.search=QLineEdit()
        self.search.setPlaceholderText('Find a clip or lane')
        self.search.setAccessibleName('Filter mixer clips')
        self.search.setClearButtonEnabled(True)
        self.search.hide()
        self.filter_delay=QTimer(self, singleShot=True, interval=100)
        self.search.textChanged.connect(lambda:self.filter_delay.start())
        self.filter_delay.timeout.connect(lambda:self.show_page(0))
        l.addWidget(self.search)
        self.page=0
        self.pages,pager=box(True)
        self.prev_page=tool('prev','Previous mixer page',lambda:self.show_page(self.page-1))
        self.next_page=tool('next','Next mixer page',lambda:self.show_page(self.page+1))
        self.page_label=label('','hint')
        self.page_label.setAlignment(Qt.AlignCenter)
        pager.addWidget(self.prev_page)
        pager.addWidget(self.page_label,1)
        pager.addWidget(self.next_page)
        self.pages.hide()
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        l.addWidget(self.scroll,1)
        l.addWidget(self.pages)
        self.collapsed=set()
        self.view=None
        self.mixmode=False
        self.media_info=None
        self.stock=None
    def audio_ready(self,paths):
        # Never replace an active timing field when source metadata arrives.
        if self.mixmode and self.clips.isChecked():
            if any(c.get('path') in paths and c['track'].startswith('V') and has_audio(c,self.media_info)
                   for c in self.p['clips']):
                self.load(self.p,self.idx)
        elif not self.mixmode and self.idx>=0:
            c=self.p['clips'][self.idx]
            if c['track'].startswith('V') and c.get('path') in paths:
                self.video_audio.setVisible(has_audio(c,self.media_info))
    def open(self,mix):
        self.mixmode=mix
        self.load(self.p,self.idx)

    def show_page(self, page):
        if self.mixmode and self.clips.isChecked():
            self.page=max(0,page)
            self.load(self.p,self.idx)

    def load(self,p,idx):
        self.p=p;self.idx=idx
        clips_mode=self.mixmode and self.clips.isChecked()
        selected=not self.mixmode and 0<=idx<len(p['clips'])
        self.scope.setVisible(self.mixmode)
        self.selection.setVisible(selected)
        self.reset.setEnabled(selected)
        if not clips_mode:
            self.search.hide()
            self.pages.hide()
            self.page=0
            self.search.clear()
            self.filter_delay.stop()
        scroll=self.scroll.verticalScrollBar()
        offset=scroll.value()
        old=self.scroll.takeWidget()
        if old:old.deleteLater()
        w,b=box(False,(3,1,5,5),6 if self.mixmode else 7)
        if clips_mode:
            self.clip_mixer(b,p)
            view=('clips',self.search.text(),self.page)
        elif self.mixmode:
            self.lane_mixer(b,p)
            view=('lanes',)
        elif selected:
            c=p['clips'][idx]
            self.clip(c,b)
            view=('clip',idx,c['name'],c.get('path'))
        else:
            view=('empty',)
            b.addStretch()
            mark=label('')
            mark.setPixmap(icon('controls',MUTED,28).pixmap(28,28))
            b.addWidget(mark,0,Qt.AlignCenter)
            b.addWidget(label('No clip selected','title'),0,Qt.AlignCenter)
            note=label('Select a clip in Scene or on the timeline to edit it here.','muted')
            note.setAlignment(Qt.AlignCenter)
            note.setWordWrap(True)
            b.addWidget(note)
        b.addStretch()
        for kind in (QAbstractSpinBox,QComboBox,QSlider):
            for control in w.findChildren(kind):
                guard_wheel(control)
        self.scroll.setWidget(w)
        if self.view==view:
            scroll.setValue(offset)
        self.view=view

    def section(self,l,title):
        l.addSpacing(3)
        l.addWidget(label(title.upper(),'section'))

    def group(self,layout,title):
        """Keep disclosure choices across clip selection and undo."""
        layout.addWidget(line())
        toggle=QToolButton()
        toggle.setText(title.upper().replace('&','&&'))
        toggle.setAccessibleName(title)
        toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        toggle.setCursor(Qt.PointingHandCursor)
        toggle.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        toggle.setAutoRaise(True)
        toggle.setStyleSheet(f"QToolButton {{color:{ACCENT}; font-size:11px; font-weight:600;"
                             "letter-spacing:1px; padding:2px 0px;}")
        layout.addWidget(toggle)
        content,body=box(False,gap=6)
        layout.addWidget(content)
        def expand(yes):
            if yes:self.collapsed.discard(title)
            else:self.collapsed.add(title)
            toggle.setArrowType(Qt.DownArrow if yes else Qt.RightArrow)
            toggle.setToolTip(('Collapse ' if yes else 'Expand ')+title)
            content.setVisible(yes)
        toggle.clicked.connect(lambda:expand(title in self.collapsed))
        expand(title not in self.collapsed)
        return body

    def lane_mixer(self,layout,p):
        for track,name in self.LANES.items():
            c=p['mix'].get(track,{})
            off=c.get('off',False)
            lane,body=box(False,gap=1)
            head,row=box(True,gap=7)
            row.addWidget(track_badge(track))
            row.addWidget(label(name,'muted' if off else ''),1)
            if off:
                row.addWidget(label('Hidden' if track.startswith('V') else 'Muted','hint'))
            body.addWidget(head)
            strip,bar=box(True,gap=6)
            symbol=('hide' if off else 'eye') if track.startswith('V') else ('mute' if off else 'audio')
            tip=('Enable ' if off else 'Disable ')+name+' lane'
            mute=tool(symbol,tip,lambda tr=track,v=off:self.mixer.emit(tr,'off',not v),
                      color=ACCENT if off else GLYPH)
            mute.setCheckable(True)
            mute.setChecked(off)
            bar.addWidget(mute)
            gain=fader_control(bar,track+' '+name+' volume',c.get('level',1),0,1.5)
            gain.setTracking(False)
            gain.valueChanged.connect(lambda amount,tr=track:self.mixer.emit(tr,'level',amount/100))
            body.addWidget(strip)
            layout.addWidget(lane)
        note=label('Hiding a video lane also mutes it. Mute a clip in Clips to keep its picture.','hint')
        note.setWordWrap(True)
        layout.addWidget(note)

    def volume_strip(self,layout,c,index):
        """Bind both controls to one placement, even when several share a source."""
        strip,bar=box(True,gap=4)
        mute=tool('audio','Mute clip audio')
        mute.setCheckable(True)
        def show_mute(on):
            mute.setIcon(icon('mute' if on else 'audio',ACCENT if on else '#b6bcc9'))
            tip=('Unmute ' if on else 'Mute ')+c['name']
            mute.setAccessibleName(tip)
            mute.setToolTip(tip)
        mute.setChecked(c.get('muted',False))
        show_mute(mute.isChecked())
        mute.toggled.connect(show_mute)
        mute.toggled.connect(lambda on:self.clipAudio.emit('muted',on,index))
        bar.addWidget(mute)
        volume=fader_control(bar,'Clip volume · '+c['name'],c.get('volume',1),0,2)
        volume.setTracking(False)
        volume.valueChanged.connect(lambda value:self.clipAudio.emit('volume',value/100,index))
        status='On' if equalizer.active(c) else 'Bypassed' if c.get('eq') else 'Flat'
        eq=button('EQ',lambda:self.eqRequested.emit(index),'ai' if status=='On' else '',
                  tip=f"Equalizer · {c['name']} · {status}")
        eq.setAccessibleName('Equalizer · '+c['name'])
        eq.setStyleSheet('padding: 5px 6px')
        bar.addWidget(eq)
        layout.addWidget(strip)
    def clip_mixer(self,layout,p):
        sounds=[(i,c) for i,c in enumerate(p['clips']) if has_audio(c,self.media_info)]
        if len(sounds)<=self.PAGE_SIZE:
            with QSignalBlocker(self.search):self.search.clear()
            self.filter_delay.stop()
        self.search.setVisible(len(sounds)>self.PAGE_SIZE)
        words=self.search.text().casefold().split()
        if words:
            def match(pair):
                i,c=pair
                key=f"{c['track']} {self.LANES[c['track']]} {c['name']} {i+1}".casefold()
                return all(word in key for word in words)
            sounds=list(filter(match,sounds))
        count=len(sounds)
        sounds.sort(key=lambda pair:(pair[1]['track'],pair[1]['start']))
        opening=not self.view or self.view[0]!='clips'
        if opening:
            selected=next((j for j,(i,_) in enumerate(sounds) if i==self.idx),0)
            self.page=selected//self.PAGE_SIZE
        self.page=min(self.page,max(0,(count-1)//self.PAGE_SIZE))
        start=self.page*self.PAGE_SIZE
        end=min(count,start+self.PAGE_SIZE)
        self.pages.setVisible(count>self.PAGE_SIZE)
        self.page_label.setText(f'{start+1}–{end} of {count}')
        self.prev_page.setEnabled(start>0)
        self.next_page.setEnabled(end<count)
        if not sounds:
            note=label('No matching clips.' if words else
                       'Add a sound or a video with audio to mix individual clips.','muted')
            note.setWordWrap(True)
            layout.addWidget(note)
            return
        for i,c in sounds[start:end]:
            card,body=box(False,8,4,'card')
            if i==self.idx:
                card.setStyleSheet('QWidget#card {border:1px solid #78543a;}')
            head,bar=box(True)
            bar.addWidget(track_badge(c['track']))
            bar.addWidget(clip_title(c),1)
            if p['mix'].get(c['track'],{}).get('off'):
                bar.addWidget(label('Lane off','hint'))
            body.addWidget(head)
            body.addWidget(label(f"Clip {i+1}   ·   {stamp(c['start'],p['fps'])}",'hint'))
            self.volume_strip(body,c,i)
            layout.addWidget(card)
            if opening and i==self.idx:
                QTimer.singleShot(0,card,lambda w=card:self.scroll.ensureWidgetVisible(w,0,5))
    def clip(self,c,l):
        k=c['track'];video=k[0]=='V';title=k=='T1'
        self.track.setText(k)
        self.track.setStyleSheet('color:'+TRACK_COLORS[k[0]]+';')
        set_clip_title(self.name,c)
        groups=l
        if c.get('subtitle'):
            l.addWidget(button('Edit subtitles && SRT…',lambda:self.command.emit('subtitles'),'ai','type'))
        if video or nature.outside(c):
            l.addWidget(button('Edit outside scene',lambda:self.command.emit('outside_scene'),'ai','spark',
                               tip='Edit objects, sky animations and window masks for this shot'))
            l.addWidget(button('Foreground && depth…',lambda:self.command.emit('depth'),'flat','layers'))
        if title and c.get('layer') and not nature.placeable(c):
            l.addWidget(button('Move indoors' if nature.outside(c) else 'Move outside',
                               lambda:self.command.emit('transfer'),'flat','layers'))
        if nature.placeable(c) and not nature.seasonal(c.get('prop')):
            l.addWidget(button('Edit animal path…' if c.get('animal_path') else 'Animal path…',
                               lambda:self.command.emit('animal_path'),'ai','controls'))
        import motion_path
        if motion_path.available(c):
            sky=flight.enabled(c)
            text=('Edit flight path…' if sky else 'Edit motion path…') if c.get('motion_path') else (
                'Draw flight path…' if sky else 'Motion path…')
            l.addWidget(button(text,lambda:self.command.emit('motion_path'),'ai','controls',
                               tip='Drag waypoints across the screen and choose where it passes behind scenery'))
            if c.get('motion_path'):
                note=label(motion_path.describe(c),'hint')
                note.setWordWrap(True)
                l.addWidget(note)
        if not (title and not c.get('layer')):
            tools,actions=box(True,gap=4)
            actions.addWidget(button('Keyframes',lambda:self.command.emit('keys'),'flat','controls'))
            if k.startswith('A'):
                actions.addWidget(button('Spatial',lambda:self.command.emit('spatial'),'flat','audio'))
            elif not flight.enabled(c):actions.addWidget(button('Grade',lambda:self.command.emit('grade'),'flat','color'))
            l.addWidget(tools)
        def numeric(key,text,low,high,default=0,step=.1,digits=2,suffix=' s'):
            w=spin(low,high,c.get(key,default),step,digits,suffix)
            row(l,text,w)
            w.valueChanged.connect(lambda v:self.edit.emit(key,v))
        def choice(key,text,options,default):
            w=combo(options,c.get(key,default))
            w.setFixedWidth(107)
            row(l,text,w)
            if key=='track':w.currentTextChanged.connect(self.track.setText)
            w.currentTextChanged.connect(lambda v:self.edit.emit(key,v))
        def adjust(key,name,val,lo,hi):
            bar=slider(l,name,c.get(key,val),lo,hi,lambda v:self.edit.emit(key,v))
            bar.sliderMoved.connect(lambda n:self.preview.emit(key,n/100))
        if video:
            self.video_audio,audio=box(False)
            self.section(audio,'Clip volume')
            self.volume_strip(audio,c,self.idx)
            self.video_audio.setVisible(has_audio(c,self.media_info))
            l.addWidget(self.video_audio)
        elif has_audio(c,self.media_info):
            self.section(l,f'Clip volume   ·   #{self.idx+1}')
            self.volume_strip(l,c,self.idx)
            if k.startswith('A') and Path(c['path']).parent.resolve()==(LIB/'recordings').resolve():
                fires=[r for r in (self.stock or stock()) if r['kind']=='Fire']
                current=next((r for r in fires if Path(r['path']).name==Path(c['path']).name),None)
                if current:
                    l.addWidget(label('Fire sound','muted'))
                    pick=combo([r['name'] for r in fires],current['name'])
                    pick.setAccessibleName('Fire sound')
                    pick.setToolTip('Change this recording and keep the timing, volume and EQ.')
                    for i,r in enumerate(fires):pick.setItemData(i,r['genre'],Qt.ToolTipRole)
                    pick.currentIndexChanged.connect(lambda i:self.edit.emit('fire_sound',fires[i]))
                    l.addWidget(pick)
        if title and c.get('layer'):
            l.addWidget(button('Move && resize layers',lambda:self.command.emit('layers'),'ai','layers'))
            if c.get('scene_id'):
                l.addWidget(button('Window, weather && décor',lambda:self.command.emit('weather'),'','Wind'))
            if c['layer']=='prop':
                from props import catalog, exposure, relightable
                choices=catalog()
                animated=atelier.enabled(c)
                group=next((r['group'] for r in choices if r['id']==c.get('prop')),None)
                if group:
                    choices=[r for r in choices if r['group']==group and (r['id'] in atelier.ITEMS)==animated]
                    pick=combo([r['name'] for r in choices],c['name'])
                    pick.setMinimumWidth(112)
                    pick.setToolTip(c['name'])
                    if animated:
                        self.section(l,group)
                        pick.setAccessibleName('Object design')
                        l.addWidget(pick)
                    else:row(l,group,pick)
                    if hasattr(self.window(),'monitor'):
                        from prop_preview import MenuPreview
                        MenuPreview(pick, self.window().monitor,
                                    lambda i: dict(c,prop=choices[i]['id'],path=choices[i]['path']),
                                    lambda: self.p.get('wind'))
                    pick.currentIndexChanged.connect(lambda i:self.edit.emit('prop',choices[i]['id']))
                if nature.placeable(c):
                    placement=combo(['Scene object','Outside'],'Outside' if nature.outside(c) else 'Scene object')
                    placement.setAccessibleName('Nature placement')
                    placement.setToolTip('Outside layers appear through windows and behind the other props.')
                    placement.activated.connect(lambda i:self.edit.emit('outside',bool(i)))
                    row(l,'Place',placement)
                    if nature.seasonal(c['prop']):
                        season=combo(list(nature.SEASONS.values()),nature.SEASONS.get(c.get('season'),'Summer'))
                        season.setAccessibleName('Season')
                        season.activated.connect(lambda i:self.edit.emit('season',list(nature.SEASONS)[i]))
                        row(l,'Season',season)
                    adjust('exposure','Light',max(nature.tint(c)),0,1.5)
                elif animated or relightable(c):
                    adjust('exposure','Light',exposure(c),0,1.5)
                if animated:
                    if atelier.has_steam(c):
                        from prop_preview import steam_duration
                        strength,seconds=atelier.steam_settings(c)
                        slider(l,'Steam',strength,0,1.5,lambda v:self.edit.emit('steam_strength',v))
                        timer=row(l,'Steam duration',steam_duration(seconds))
                        timer.valueChanged.connect(lambda v:self.edit.emit('steam_seconds',v))
                    l.addWidget(button('Schedule cues…',lambda:self.command.emit('prop_cues'),'ai','marker',
                                       tip='Trigger animations at specific times on the timeline'))
                elif group in ('Fireplace','Candle'):
                    l.addWidget(button('Firelight && wind…',lambda:self.command.emit('firelight'),'ai','Wind',
                                       tip='Preview flame, room lighting, smoke and shared wind'))
                if group=='Fireplace' and not animated:
                    l.addWidget(button('Mantel, fire && sound…',lambda:self.command.emit('hearth'),'ai','Fire',
                                       tip='Preview mantel designs, flames, sound and logs in this room'))
                    l.addWidget(button('Burn schedule…',lambda:self.command.emit('burn'),'','Fire'))
            living_lights(l,c,self.command.emit)
            if flight.enabled(c):
                l.addWidget(button('Flight && timing…',lambda:self.command.emit('flight'),'ai','spark',
                                   tip='Edit the path, light and appearance schedule'))
                note=label(flight.description(c),'hint')
                note.setWordWrap(True)
                l.addWidget(note)
            elif not c.get('burn'):
                l.addWidget(button('Animation sequence…',lambda:self.command.emit('actions'),'','list'))
            l=self.group(groups,'Transform')
            adjust('x','Horizontal',.5,0,1)
            adjust('y','Vertical',.5,0,1)
            adjust('w','Width',.25,.01,2)
            adjust('opacity','Opacity',1,0,1)
            numeric('rotation','Rotation',-360,360,0,1,1,'°')
        elif title:
            field=QPlainTextEdit(c.get('text',''))
            field.setMaximumHeight(75)
            field.textChanged.connect(lambda:self.edit.emit('text',field.toPlainText()))
            l.addWidget(field)
            choice('position','Placement',['Top','Center','Bottom'],'Center')
            numeric('size','Text size',2,20,6,1,0,'%')
            col=c.get('color','#ffffff')
            def pick():
                chosen=QColorDialog.getColor(QColor(col),self)
                if chosen.isValid():self.edit.emit('color',chosen.name())
            row(l,'Color',button(col,pick))
        if c.get('playlist'):l.addWidget(button('Edit music queue',lambda:self.command.emit('queue'),'ai','Music'))
        if video:
            if c.get('room3d'):
                l.addWidget(button('Edit 3D room',lambda:self.command.emit('room3d'),'ai','layers',
                                   tip='Edit the floor plan, furniture, lighting and camera'))
                import room_cues, room_timeline
                def target(label_text, items):
                    if len(items)==1:
                        return lambda: items[0][0]
                    selector = combo([f"{i+1} · {obj['name']}" for i, obj in items])
                    selector.setAccessibleName(label_text)
                    row(l, label_text, selector)
                    return lambda: items[selector.currentIndex()][0]
                fires = list(room_timeline.hearths(c))
                if fires:
                    hearth = target('Hearth', fires)
                    l.addWidget(button('Wood && flame color…',lambda:self.roomFire.emit(hearth(),False),'ai','Fire'))
                    l.addWidget(button('Burn schedule…',lambda:self.roomFire.emit(hearth(),True),'','Fire'))
                models = list(room_cues.models(c))
                if models:
                    model = target('Model', models)
                    l.addWidget(button('Schedule cues…',lambda:self.roomCue.emit(model()),'ai','marker',
                                       tip='Trigger a 3D animal or plant animation at a timeline position'))
            from weather import room_for
            scene = scenery.spec_for(c)
            if scene:
                text = 'Window, weather && décor' if scene.fireplace else 'Motion && weather'
                tip = 'Adjust the scene, outside view and weather'
                if scene.tub:
                    text = 'Tub, bubbles && weather'
                    tip = 'Change the tub finish, water tint, ripples, bubbles, steam and outside view'
                elif scene.kitchen:
                    text = 'Steam && weather'
                    tip = 'Adjust the drink steam, fade duration, outside view and weather'
                l.addWidget(button(text,lambda:self.command.emit('scene'),'ai','Wind',tip=tip))
            if rug.key_for(c) is not None:
                l.addWidget(button('Rugs && carpets…',lambda:self.command.emit('rug'),'ai','rug',
                                   tip='Add or position a rug and edit its floor cutoff'))
            if room_for(c):l.addWidget(button('Window && weather',lambda:self.command.emit('weather'),'ai','Wind'))
            living_lights(l,c,self.command.emit)
        l=self.group(groups,'Timing')
        numeric('start','Start',0,43200)
        numeric('duration','Duration',1/60,43200,10)
        if not title or c.get('layer')=='prop':
            numeric('offset','Source in',0,43200)
        if not title:
            numeric('speed','Speed',.5,2,1,.05,2,'×')
        numeric('fade','Fade in / out',0,21600)
        if not title:
            choice('track','Track',[a for a in TRACKS if a[0]==k[0]],k)
        l.addWidget(button('Loop to end',lambda:self.command.emit('fill'),'','loop'))
        if video:
            l.addWidget(button('Extend to X hours…',lambda:self.command.emit('extend_scene'),'','expand',
                               tip='Grow this scene and move later clips together'))
            joins=transitions.joins(self.p)
            if self.idx in joins:
                l.addWidget(button('Transition to next…',lambda:self.command.emit('transition'),'ai','spark'))
            if any(j.right==self.idx for j in joins.values()):
                l.addWidget(button('Transition from previous…',lambda:self.command.emit('previous_transition'),'ai','spark'))
            l=self.group(groups,'Motion & effects')
            choice('motion','Camera',['None','Push in','Pull out','Drift'],'None')
            choice('effect','Effect',['None','Snow','Rain','Dust','Vignette','Grain','Mono'],'None')
            adjust('zoom','Zoom',1,1,3)
            l=self.group(groups,'Color')
            adjust('brightness','Exposure',0,-1,1)
            adjust('contrast','Contrast',1,0,2)
            adjust('saturation','Color',1,0,2)
        if not title:
            l=groups
            note=label('Drag a clip edge to trim it or extend it with automatic repeats.','hint')
            note.setWordWrap(True)
            l.addWidget(note)
            l.addWidget(button('Replace source…',lambda:self.command.emit('replace'),'flat','folder'))

FORMATS={'HD  ·  1280 × 720':(1280,720),'Full HD  ·  1920 × 1080':(1920,1080),'QHD  ·  2560 × 1440':(2560,1440),
         'UHD  ·  3840 × 2160':(3840,2160),'Vertical  ·  1080 × 1920':(1080,1920),'Square  ·  1080 × 1080':(1080,1080)}

class ExportProgress(QWidget):
    """Estimate one stage at a time. Encoding and stream copying run at very different rates."""
    def __init__(self):
        super().__init__()
        self.setObjectName('panel')
        layout=QVBoxLayout(self)
        layout.setContentsMargins(14,12,14,12)
        layout.setSpacing(9)
        top,header=box(True)
        self.stage=label('','title')
        self.percent=label('','time')
        header.addWidget(self.stage)
        header.addStretch()
        header.addWidget(self.percent)
        layout.addWidget(top)
        self.bar=QProgressBar()
        self.bar.setAccessibleName('Export progress')
        self.bar.setRange(0,1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(7)
        layout.addWidget(self.bar)
        bottom,detail=box(True)
        self.elapsed=label('','hint')
        self.remaining=label('','hint')
        detail.addWidget(self.elapsed)
        detail.addStretch()
        detail.addWidget(self.remaining)
        layout.addWidget(bottom)
        self.timer=QTimer(self,interval=1000)
        self.timer.timeout.connect(self.tick)
        self.hide()

    def start(self,repeat):
        self.repeat=repeat
        self.started=monotonic()
        self.phase=None
        self.timer.start()
        self.advance(0.)
        self.show()

    def stop(self):
        self.timer.stop()
        self.hide()

    def cancelling(self):
        self.timer.stop()
        self.stage.setText('Cancelling export…')
        self.remaining.clear()

    def tick(self):
        self.elapsed.setText('Elapsed  '+stamp(monotonic()-self.started))

    def advance(self,n):
        if not self.timer.isActive():return
        self.bar.setValue(round(n*1000))
        self.percent.setText(f'{n:.1%}')
        end=engine.TIMELINE_DONE if self.repeat else 1.
        if self.repeat and n>=engine.MIX_DONE:
            phase='Writing MP4'
            fraction=(n-engine.MIX_DONE)/(1-engine.MIX_DONE)
        elif self.repeat and n>=end:
            phase='Encoding audio loop'
            fraction=(n-end)/(engine.MIX_DONE-end)
        else:
            phase='Rendering timeline'
            fraction=n/end
        if not n:phase='Preparing timeline…'
        if fraction>=.995:phase='Finishing MP4…' if not self.repeat or n>=engine.MIX_DONE else 'Finishing stage…'
        now=monotonic()
        if self.phase!=phase:
            self.phase=phase
            self.stage.setText(phase)
            self.since,self.baseline=now,fraction
        self.tick()
        elapsed=now-self.since
        done=fraction-self.baseline
        if elapsed>=3 and done>0 and fraction<.995:
            seconds=round(elapsed*(1-fraction)/done)
            estimate='Est. left in stage' if self.repeat else 'Est. remaining'
            self.remaining.setText(estimate+'  '+stamp(seconds))
        else:
            self.remaining.clear()


class FormatDialog(QDialog):
    REPEAT=(('Timeline only',0),('30 minutes',1800),('1 hour',3600),
            *((f'{n} hours',n*3600) for n in (2,3,4,6,8,10,12)),('Custom length',None))
    QUALITY={'Draft':'Fast review copy with a smaller file size.',
             'High':'Balanced quality and file size for sharing.',
             'Master':'Highest detail. Allow more time and disk space.'}

    def __init__(self,parent,p,export=False):
        super().__init__(parent)
        title='Export video' if export else 'Project settings'
        self.setWindowTitle(title)
        self.setMinimumWidth(474)
        self.project=deepcopy(p)
        self.export=export
        self.output=None
        self.seconds=0
        layout=QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(22,20,22,20)
        head,header=box(True)
        header.addWidget(label(title,'head'),1)
        if export:
            header.addWidget(label('MP4','badge'))
        layout.addWidget(head)

        self.name=QLineEdit(p['title'])
        self.name.setAccessibleName('Video title' if export else 'Project name')
        self.name.setPlaceholderText(self.name.accessibleName())
        if export:
            source,info=box(True,gap=13)
            frame=getattr(getattr(parent,'monitor',None),'frame',None)
            if frame is not None and not frame.isNull():
                preview=label('','screen')
                preview.setFixedSize(112,63)
                preview.setAlignment(Qt.AlignCenter)
                preview.setToolTip('Current viewer frame')
                image=frame.scaled(224,126,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                image.setDevicePixelRatio(2)
                preview.setPixmap(QPixmap.fromImage(image))
                info.addWidget(preview)
            caption,details=box(False,gap=5)
            details.addWidget(self.name)
            details.addWidget(label('H.264   ·   AAC stereo   ·   48 kHz','hint'))
            info.addWidget(caption,1)
            layout.addWidget(source)
        else:
            layout.addWidget(self.name)

        # Preserve project-specific formats such as 720 × 1280 at 48 fps.
        # A change to the title alone must never switch to the first preset.
        self.formats=FORMATS.copy()
        size=p['width'],p['height']
        if size not in self.formats.values():
            self.formats[f'Project  ·  {size[0]} × {size[1]}']=size
        self.shape=combo(list(self.formats),next(k for k,v in self.formats.items() if v==size))
        rates=sorted({24,25,30,50,60,p['fps']})
        self.rate=combo([str(rate) for rate in rates],str(p['fps']))
        self.quality=combo(list(self.QUALITY),p.get('quality','High'))
        panel,settings=box(False,14,9,'panel')
        layout.addWidget(panel)
        def option(title,field):
            field.setFixedWidth(225)
            return row(settings,title,field)
        option('Frame size',self.shape)
        option('Frames per second',self.rate)
        if export:
            option('Quality',self.quality)
            hint=label(self.QUALITY[self.quality.currentText()],'hint')
            self.quality.currentTextChanged.connect(lambda quality:hint.setText(self.QUALITY[quality]))
            settings.addWidget(hint)
            settings.addWidget(line())
            self.repeat=option('Duration',combo([title for title,_ in self.REPEAT]))
            self.custom=option('Custom length',spin(1,43200,3600,1,0,' seconds'))
            self.duration=engine.length(p)
            self.burn=any(c.get('burn') or (c.get('room_fires') and any(
                o.get('fire',{}).get('burn') for o in c['room3d']['objects'])) for c in p['clips'])
            self.summary=label('','time')
            self.summary.setTextFormat(Qt.PlainText)
            settings.addWidget(self.summary)
            self.impact=label('','hint')
            self.impact.setWordWrap(True)
            settings.addWidget(self.impact)
            self.repeat.currentIndexChanged.connect(self.update_summary)
            self.custom.valueChanged.connect(self.update_summary)
            self.update_summary()
            background=label('The video renders in the background. Keep editing while it is made.','hint')
            background.setWordWrap(True)
            layout.addWidget(background)
        else:
            layout.addWidget(label('Description','muted'))
            self.description=QPlainTextEdit(p.get('description',''))
            self.description.setPlaceholderText('Video description')
            self.description.setAccessibleName('Video description')
            layout.addWidget(self.description)
            self.tags=QLineEdit(p.get('tags',''))
            self.tags.setCursorPosition(0)
            self.tags.setPlaceholderText('Tags, separated by commas')
            self.tags.setAccessibleName('Tags, separated by commas')
            tags,fields=box(True,gap=12)
            fields.addWidget(label('Tags','muted'))
            fields.addWidget(self.tags,1)
            layout.addWidget(tags)
        footer,actions=box(True)
        self.cancel_button=button('Cancel',self.reject,'flat')
        actions.addStretch()
        actions.addWidget(self.cancel_button)
        self.run=button('Choose destination…' if export else 'Apply',self.submit,'accent','folder' if export else None)
        self.run.setDefault(True)
        actions.addWidget(self.run)
        layout.addWidget(footer)

    def target(self):
        seconds=self.REPEAT[self.repeat.currentIndex()][1]
        return self.custom.value() if seconds is None else seconds

    def update_summary(self):
        self.custom.parentWidget().setVisible(self.REPEAT[self.repeat.currentIndex()][1] is None)
        target=self.target()
        detail='Timeline  '+stamp(self.duration)
        impact=''
        if target:
            mode='Trim to' if target<self.duration else 'Output'
            detail+=f'    ·    {mode}  {stamp(target)}'
            if target<self.duration:
                impact='The video ends early. Your timeline stays unchanged.'
            elif target>self.duration:
                impact=('The fire restarts with each loop. Choose Timeline only for a single burn.'
                        if self.burn else 'The timeline repeats to fill this duration.')
        self.summary.setText(detail)
        self.impact.setText(impact)
        self.impact.setVisible(bool(impact))
        if self.isVisible():
            self.adjustSize()

    def submit(self):
        w,h=self.formats[self.shape.currentText()]
        self.project.update(width=w,height=h,title=self.name.text().strip() or 'Untitled film',fps=int(self.rate.currentText()),quality=self.quality.currentText())
        if not self.export:
            self.project.update(description=self.description.toPlainText(),tags=self.tags.text())
            self.accept();return
        name=self.project['title'].replace('/','-').replace('\\','-')
        file,_=QFileDialog.getSaveFileName(self,'Render MP4',str(Path.home()/(name+'.mp4')),'MPEG-4 video (*.mp4)')
        if not file:return
        if not file.lower().endswith('.mp4'):
            file+='.mp4'
            if Path(file).exists():
                QMessageBox.warning(self,'Destination','That MP4 already exists. Choose another name.');return
        queue=getattr(self.parent(),'exports',None)
        if queue and str(Path(file).absolute()) in queue.reserved():
            QMessageBox.warning(self,'Destination','An export to that file is already queued. Choose another name.');return
        # Rendering happens in the studio's ExportQueue so editing can continue.
        self.output=file
        self.seconds=self.target()
        self.accept()


class ExportQueue(QObject):
    """Render exports one at a time on a worker thread while editing continues.

    Each entry keeps the project snapshot taken when it was queued, so later
    edits never change a video that is waiting or rendering."""
    ACTIVE=('Waiting','Rendering','Stopping')
    changed=Signal()
    started=Signal(object)
    progress=Signal(float)
    finished=Signal(object)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.entries=[]
        self.job=self.running=None

    def add(self,project,path,seconds=0,**extra):
        entry=dict(extra,project=project,path=str(Path(path).absolute()),seconds=seconds,
                   status='Waiting',detail='',progress=0.)
        self.entries.append(entry)
        self.changed.emit()
        self.start()
        return entry

    def active(self):
        return [e for e in self.entries if e['status'] in self.ACTIVE]

    def waiting(self):
        return sum(e['status']=='Waiting' for e in self.entries)

    def reserved(self):
        return {e['path'] for e in self.active()}

    def start(self):
        if self.job:return
        entry=next((e for e in self.entries if e['status']=='Waiting'),None)
        if entry is None:return
        self.running=entry
        entry.update(status='Rendering',detail='',progress=0.)
        self.job=Job(lambda j:engine.render(entry['project'],entry['path'],j.events.progress.emit,
                                            lambda:j.cancel,repeat_seconds=entry['seconds']))
        self.started.emit(entry)
        self.changed.emit()
        self.job.start(self.done,self.failed,self.advance)

    def advance(self,n):
        if self.running:
            self.running['progress']=n
            self.progress.emit(n)

    def done(self,_):
        self.finish('Done','')

    def failed(self,message):
        self.finish('Cancelled' if self.job.cancel else 'Failed',message)

    def finish(self,status,detail):
        entry=self.running
        self.job=self.running=None
        entry.update(status=status,detail=detail)
        self.changed.emit()
        self.finished.emit(entry)
        self.start()

    def cancel(self,entry):
        if entry is self.running:
            entry['status']='Stopping'
            self.job.cancel=True
        elif entry['status']=='Waiting':
            entry['status']='Cancelled'
        self.changed.emit()

    def retry(self,entry):
        if entry['status'] not in ('Cancelled','Failed'):return
        entry.update(status='Waiting',detail='',progress=0.)
        self.changed.emit()
        self.start()

    def clear_finished(self):
        self.entries=self.active()
        self.changed.emit()

    def close(self,parent=None):
        """Ask before quitting mid-export, then stop FFmpeg and remove its staging files."""
        pending=self.active()
        if not pending:return True
        text=('An export is still rendering.' if len(pending)==1 else f'{len(pending)} exports are not finished.')
        if QMessageBox.question(parent,'Export in progress',text+' Stop and quit? Finished videos are kept.',
                                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return False
        for entry in pending:
            if entry is not self.running:entry['status']='Cancelled'
        if self.job:
            self.job.cancel=True
            loop=QEventLoop()
            timer=QTimer(interval=40)
            timer.timeout.connect(lambda:None if self.job else loop.quit())
            timer.start()
            loop.exec()
            timer.stop()
        return True


class ExportStatus(QPushButton):
    """Toolbar button for background exports. It opens a panel with progress and actions."""
    publish=Signal(str)

    def __init__(self,queue,can_publish=lambda entry:True):
        super().__init__()
        self.queue=queue
        self.can_publish=can_publish
        self.notice=''
        self.setObjectName('flat')
        self.setAutoDefault(False)
        self.setIcon(icon('export'))
        self.setAccessibleName('Exports')
        self.panel=QFrame(self,Qt.Popup)
        self.panel.setObjectName('panel')
        self.panel.setMinimumWidth(400)
        layout=QVBoxLayout(self.panel)
        layout.setContentsMargins(14,12,14,12)
        layout.setSpacing(9)
        top,header=box(True)
        header.addWidget(label('Exports','title'))
        header.addStretch()
        self.clear=button('Clear finished',queue.clear_finished,'flat')
        header.addWidget(self.clear)
        layout.addWidget(top)
        current,row=box(True,gap=8)
        self.current=label('','muted')
        self.current.setMinimumWidth(0)
        self.current.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.stop=button('Cancel',lambda:self.queue.running and self.queue.cancel(self.queue.running),'flat')
        row.addWidget(self.current,1)
        row.addWidget(self.stop)
        self.current_row=current
        layout.addWidget(current)
        self.progress=ExportProgress()
        layout.addWidget(self.progress)
        self.rows,self.list=box(False,gap=6)
        layout.addWidget(self.rows)
        hint=label('Each export uses the project as it was when you queued it.','hint')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.clicked.connect(self.open)
        queue.started.connect(self.begin)
        queue.progress.connect(self.advance)
        queue.changed.connect(self.refresh)
        queue.finished.connect(self.ended)
        self.refresh()

    def begin(self,entry):
        self.progress.start(bool(entry['seconds']))

    def advance(self,n):
        self.progress.advance(n)
        self.caption()

    def ended(self,entry):
        if not self.queue.running:self.progress.stop()
        self.notice={'Done':'Video ready','Failed':'Export failed'}.get(entry['status'],self.notice)
        self.refresh()

    def open(self):
        self.notice=''
        self.refresh()
        self.panel.adjustSize()
        corner=self.mapToGlobal(QPoint(self.width(),self.height()+4))
        screen=self.screen().availableGeometry()
        self.panel.move(max(screen.left(),corner.x()-self.panel.width()),corner.y())
        self.panel.show()

    def caption(self):
        running=self.queue.running
        if running:
            text=('Stopping export…' if running['status']=='Stopping'
                  else f"Exporting  {running['progress']:.0%}")
            queued=self.queue.waiting()
            if queued:text+=f'  ·  {queued} queued'
        else:
            text=self.notice or 'Exports'
        self.setText(text)
        self.setToolTip(Path(running['path']).name if running else 'Background exports')

    def refresh(self):
        q=self.queue
        self.setVisible(bool(q.entries))
        self.caption()
        running=q.running
        self.current_row.setVisible(bool(running))
        if running:
            self.current.setText(Path(running['path']).name)
            self.current.setToolTip(running['path'])
            stopping=running['status']=='Stopping'
            self.stop.setEnabled(not stopping)
            if stopping:self.progress.cancelling()
        elif not q.active():
            self.progress.stop()
        while self.list.count():
            item=self.list.takeAt(0)
            if item.widget():item.widget().deleteLater()
        for entry in q.entries:
            if entry is running:continue
            self.list.addWidget(self.entry_row(entry))
        self.clear.setEnabled(any(e['status'] not in q.ACTIVE for e in q.entries))
        if self.panel.isVisible():self.panel.adjustSize()

    def entry_row(self,entry):
        w,row=box(True,gap=8)
        name=label(Path(entry['path']).name)
        name.setMinimumWidth(0)
        name.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        name.setToolTip(entry['path']+('\n'+entry['detail'] if entry['detail'] else ''))
        state=label({'Done':'Ready'}.get(entry['status'],entry['status']),'hint')
        state.setToolTip(entry['detail'])
        row.addWidget(name,1)
        row.addWidget(state)
        status=entry['status']
        if status=='Waiting':
            row.addWidget(button('Cancel',lambda:self.queue.cancel(entry),'flat'))
        elif status=='Done':
            row.addWidget(button('Show folder',lambda:QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(Path(entry['path']).parent))),'flat'))
            if self.can_publish(entry):
                row.addWidget(button('Publish…',lambda:self.send(entry),'flat'))
        elif status in ('Failed','Cancelled'):
            row.addWidget(button('Retry',lambda:self.queue.retry(entry),'flat'))
        return w

    def send(self,entry):
        self.panel.hide()
        self.publish.emit(entry['path'])
