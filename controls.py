"""Clip controls, track mixer, format settings, and rendering progress."""
from copy import deepcopy
import os
from time import monotonic
from PySide6.QtCore import QTimer
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt,Signal,QUrl,QSignalBlocker
from PySide6.QtGui import QDesktopServices
from style import *
from util import TRACKS,LIB,stock
import equalizer
import flight
import atelier
import nature
import engine
import scenery
import transitions

def row(layout,title,ctrl):
    w,b=box(True)
    caption=label(title,'muted')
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

def slider(layout,title,val,a,b,fn,suffix='%',scale=100):
    w,bar=box(True)
    name=label(title,'muted')
    name.setMinimumWidth(66)
    bar.addWidget(name)
    s=QSlider(Qt.Horizontal)
    s.setRange(round(a*scale),round(b*scale))
    s.setValue(round(val*scale))
    text=label(f'{s.value()}{suffix}','measure')
    text.setFixedWidth(46);text.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
    bar.addWidget(s,1);bar.addWidget(text)
    s.valueChanged.connect(lambda x:text.setText(f'{x}{suffix}'))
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
    name=c['name']
    title=label(name,'title')
    title.setTextFormat(Qt.PlainText)
    title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    title.setToolTip(name+'\n'+c.get('path',''))
    def fit(event):
        title.setText(title.fontMetrics().elidedText(name,Qt.ElideMiddle,title.width()))
    title.resizeEvent=fit
    return title

class Inspector(QWidget):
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
        l.setContentsMargins(12,10,10,10);l.setSpacing(9)
        header,b=box(True)
        self.tab=button('Inspector',lambda:self.open(False),'tab','controls')
        self.mix=button('Mixer',lambda:self.open(True),'tab','sound')
        group=QButtonGroup(self)
        for btn in [self.tab,self.mix]:
            group.addButton(btn);btn.setCheckable(True)
            b.addWidget(btn)
        self.tab.setChecked(True)
        b.addStretch()
        self.reset=tool('undo','Reset clip adjustments',lambda:self.command.emit('reset'))
        b.addWidget(self.reset)
        l.addWidget(header)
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
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        l.addWidget(self.scroll,1)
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
    def load(self,p,idx):
        self.p=p;self.idx=idx
        self.scope.setVisible(self.mixmode)
        self.reset.setEnabled(idx>=0 and not self.mixmode)
        old=self.scroll.takeWidget()
        if old:old.deleteLater()
        w,b=box(False,(2,3,6,6),10)
        if self.mixmode and self.clips.isChecked():
            self.clip_mixer(b,p)
        elif self.mixmode:
            for track,name in [('A1','Fire'),('A2','Wind'),('A3','Music'),('A4','Ambience'),('A5','Effects'),('V1','Picture'),('V2','Overlay')]:
                c=p['mix'].get(track,{})
                self.section(b,track+'   '+name)
                strip,h=box(True,gap=7)
                off=c.get('off',False)
                bt=tool('mute' if off else 'audio','Toggle lane',lambda tr=track,v=off:self.mixer.emit(tr,'off',not v),color=ACCENT if off else '#9ca9b8')
                h.addWidget(bt)
                s=QSlider(Qt.Horizontal);s.setRange(0,150)
                s.setValue(round(c.get('level',1)*100))
                level=label(f'{s.value()}%');level.setFixedWidth(43)
                h.addWidget(s,1);h.addWidget(level)
                s.valueChanged.connect(lambda n,l=level:l.setText(f'{n}%'))
                s.valueChanged.connect(lambda n,k=track,a=s:None if a.isSliderDown() else self.mixer.emit(k,'level',n/100))
                s.sliderReleased.connect(lambda k=track,a=s:self.mixer.emit(k,'level',a.value()/100))
                b.addWidget(strip)
            note=label('Turning off a picture lane also hides its image. Use the clip inspector to mute only its audio.','hint')
            note.setWordWrap(True);b.addWidget(note)
        elif idx<0 or idx>=len(p['clips']):
            note=label('Select an item in Scene or on the timeline to edit its timing, look and sound.','muted');note.setWordWrap(True);b.addWidget(note)
        else:self.clip(p['clips'][idx],b)
        b.addStretch()
        self.scroll.setWidget(w)
    def section(self,l,title):
        l.addSpacing(3)
        l.addWidget(label(title.upper(),'section'))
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
        volume=QSlider(Qt.Horizontal)
        volume.setAccessibleName('Clip volume · '+c['name'])
        volume.setRange(0,200)
        volume.setValue(round(c.get('volume',1)*100))
        volume.setTracking(False)
        percent=spin(0,200,volume.value(),1,0,'%')
        percent.setAccessibleName('Clip volume in percent · '+c['name'])
        def readout(value):
            with QSignalBlocker(percent):percent.setValue(value)
        volume.sliderMoved.connect(readout)
        volume.valueChanged.connect(readout)
        volume.valueChanged.connect(lambda value:self.clipAudio.emit('volume',value/100,index))
        percent.valueChanged.connect(lambda value:volume.setValue(round(value)))
        bar.addWidget(mute)
        bar.addWidget(volume,1)
        bar.addWidget(percent)
        status='On' if equalizer.active(c) else 'Bypassed' if c.get('eq') else 'Flat'
        eq=button('EQ',lambda:self.eqRequested.emit(index),'ai' if status=='On' else '',
                  tip=f"Equalizer · {c['name']} · {status}")
        eq.setAccessibleName('Equalizer · '+c['name'])
        eq.setStyleSheet('padding: 5px 6px')
        bar.addWidget(eq)
        layout.addWidget(strip)
    def clip_mixer(self,layout,p):
        sounds=[(i,c) for i,c in enumerate(p['clips']) if has_audio(c,self.media_info)]
        if not sounds:
            note=label('Add a sound or a video with audio to mix individual clips.','muted')
            note.setWordWrap(True)
            layout.addWidget(note)
            return
        for i,c in sorted(sounds,key=lambda pair:(pair[1]['track'],pair[1]['start'])):
            card,body=box(False,8,4,'card')
            head,bar=box(True)
            bar.addWidget(label(c['track'],'badge'))
            bar.addWidget(clip_title(c),1)
            body.addWidget(head)
            status='   ·   Lane off' if p['mix'].get(c['track'],{}).get('off') else ''
            body.addWidget(label(f"Clip {i+1}   ·   {stamp(c['start'],p['fps'])}{status}",'hint'))
            self.volume_strip(body,c,i)
            layout.addWidget(card)
    def clip(self,c,l):
        k=c['track'];video=k[0]=='V';title=k=='T1'
        titlebar,b=box(True,gap=8)
        badge=label(k,'badge')
        badge.setStyleSheet('color:'+TRACK_COLORS[k[0]]+';')
        b.addWidget(badge)
        b.addWidget(clip_title(c),1)
        l.addWidget(titlebar)
        def numeric(key,text,low,high,default=0,step=.1,digits=2,suffix=' s'):
            w=spin(low,high,c.get(key,default),step,digits,suffix)
            row(l,text,w)
            w.valueChanged.connect(lambda v:self.edit.emit(key,v))
        def choice(key,text,options,default):
            w=combo(options,c.get(key,default))
            row(l,text,w)
            w.currentTextChanged.connect(lambda v:self.edit.emit(key,v))
        def adjust(key,name,val,lo,hi):
            bar=slider(l,name,c.get(key,val),lo,hi,lambda v:self.edit.emit(key,v))
            bar.setAccessibleName(name)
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
                from props import catalog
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
                if animated:
                    l.addWidget(button('Schedule cues…',lambda:self.command.emit('prop_cues'),'ai','marker',
                                       tip='Trigger animations at specific times on the timeline'))
                elif group in ('Fireplace','Candle'):
                    l.addWidget(button('Firelight && wind…',lambda:self.command.emit('firelight'),'ai','Wind',
                                       tip='Preview flame, room lighting, smoke and shared wind'))
                if group=='Fireplace' and not animated:
                    l.addWidget(button('Mantel, fire && sound…',lambda:self.command.emit('hearth'),'ai','Fire',
                                       tip='Preview mantel designs, flames, sound and logs in this room'))
                    l.addWidget(button('Burn schedule…',lambda:self.command.emit('burn'),'','Fire'))
            if flight.enabled(c):
                l.addWidget(button('Flight && timing…',lambda:self.command.emit('flight'),'ai','spark',
                                   tip='Edit the path, light and appearance schedule'))
                note=label(flight.description(c),'hint')
                note.setWordWrap(True)
                l.addWidget(note)
            elif not c.get('burn'):
                l.addWidget(button('Animation sequence…',lambda:self.command.emit('actions'),'','list'))
            self.section(l,'Transform')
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
                l.addWidget(button(text,lambda:self.command.emit('scene'),'ai','Wind',
                                   tip='Adjust the scene, outside view and weather'))
            if room_for(c):l.addWidget(button('Window && weather',lambda:self.command.emit('weather'),'ai','Wind'))
        self.section(l,'Timing')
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
            l.addWidget(line())
            self.section(l,'Motion & effects')
            choice('motion','Camera',['None','Push in','Pull out','Drift'],'None')
            choice('effect','Effect',['None','Snow','Rain','Dust','Vignette','Grain','Mono'],'None')
            adjust('zoom','Zoom',1,1,3)
            l.addWidget(line());self.section(l,'Color')
            adjust('brightness','Exposure',0,-1,1)
            adjust('contrast','Contrast',1,0,2)
            adjust('saturation','Color',1,0,2)
        if not title:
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
    def __init__(self,parent,p,export=False):
        super().__init__(parent)
        self.setWindowTitle('Export video' if export else 'Project settings')
        self.setMinimumWidth(460)
        self.project=deepcopy(p)
        self.job=None
        self.output=None
        l=QVBoxLayout(self);l.setSpacing(13);l.setContentsMargins(23,22,23,22)
        l.addWidget(label('Export video' if export else 'Project settings','head'))
        self.name=QLineEdit(p['title'])
        self.name.setAccessibleName('Project name')
        self.name.setPlaceholderText('Project name')
        l.addWidget(self.name)
        self.shape=combo(list(FORMATS),next((k for k,v in FORMATS.items() if v==(p['width'],p['height'])),None))
        self.shape.setFixedWidth(225)
        row(l,'Format',self.shape)
        self.rate=combo(['24','25','30','50','60'],str(p['fps']))
        self.rate.setFixedWidth(225)
        row(l,'Frames per second',self.rate)
        self.quality=combo(['Draft','High','Master'],p.get('quality','High'))
        if export:
            self.quality.setFixedWidth(225)
            row(l,'Quality',self.quality)
            self.repeat=combo(['Timeline only','30 minutes','1 hour','2 hours','3 hours','4 hours','6 hours','8 hours','10 hours','12 hours','Custom length'])
            self.repeat.setFixedWidth(225)
            row(l,'Repeat to',self.repeat)
            self.custom=spin(1,43200,3600,1,0,' seconds');self.custom.hide()
            self.repeat.currentIndexChanged.connect(lambda i:self.custom.setVisible(i==10))
            l.addWidget(self.custom)
            self.duration=engine.length(p)
            self.summary=label('','muted')
            self.summary.setWordWrap(True)
            l.addWidget(self.summary)
            self.repeat.currentIndexChanged.connect(self.update_summary)
            self.custom.valueChanged.connect(self.update_summary)
            self.update_summary()
            if any(c.get('burn') or (c.get('room_fires') and any(
                    o.get('fire',{}).get('burn') for o in c['room3d']['objects'])) for c in p['clips']):
                hint=label('Use Timeline only for one burn. Repeating the timeline will restart the fire.','hint')
                hint.setWordWrap(True)
                l.addWidget(hint)
            self.progress=ExportProgress()
            l.addWidget(self.progress)
        else:
            self.description=QPlainTextEdit(p.get('description',''))
            self.description.setPlaceholderText('Video description')
            l.addWidget(self.description)
            self.tags=QLineEdit(p.get('tags',''));self.tags.setPlaceholderText('Tags, separated by commas')
            l.addWidget(self.tags)
        self.export=export
        f,b=box(True)
        self.cancel_button=button('Cancel',self.reject,'flat')
        b.addStretch();b.addWidget(self.cancel_button)
        self.run=button('Choose destination…' if export else 'Apply',self.submit,'accent','folder' if export else None)
        b.addWidget(self.run);l.addWidget(f)
    def target(self):
        return (0,1800,3600,7200,10800,14400,21600,28800,36000,43200,self.custom.value())[self.repeat.currentIndex()]
    def update_summary(self):
        target=self.target()
        detail='MP4   /   H.264   /   Stereo AAC'
        if target:
            mode='Trim to' if target<self.duration else 'Output'
            detail=f'Timeline  {stamp(self.duration)}     ·     {mode}  {stamp(target)}\n'+detail
        else:
            detail='Timeline  '+stamp(self.duration)+'     ·     '+detail
        self.summary.setText(detail)
    def reject(self):
        if self.job:
            self.job.cancel=True
            self.cancel_button.setEnabled(False)
            self.progress.cancelling()
            return
        super().reject()
    def submit(self):
        if self.job:return
        w,h=FORMATS[self.shape.currentText()]
        self.project.update(width=w,height=h,title=self.name.text().strip() or 'Untitled film',fps=int(self.rate.currentText()),quality=self.quality.currentText())
        if not self.export:
            self.project.update(description=self.description.toPlainText(),tags=self.tags.text())
            self.accept();return
        name=self.project['title'].replace('/','-')
        file,_=QFileDialog.getSaveFileName(self,'Render MP4',str(Path.home()/(name+'.mp4')),'MPEG-4 video (*.mp4)')
        if not file:return
        if not file.lower().endswith('.mp4'):
            file+='.mp4'
            if Path(file).exists():
                QMessageBox.warning(self,'Destination','That MP4 already exists. Choose another name.');return
        seconds=self.target()
        self.output=file
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setText(self.fontMetrics().elidedText(Path(file).name,Qt.ElideMiddle,self.width()-48))
        self.summary.setToolTip(file)
        self.run.hide()
        self.cancel_button.setText('Cancel export')
        self.progress.start(bool(seconds))
        for w in [self.name,self.shape,self.rate,self.quality,self.repeat,self.custom,self.run]:w.setEnabled(False)
        self.job=Job(lambda j:engine.render(self.project,file,j.events.progress.emit,lambda:j.cancel,repeat_seconds=seconds))
        self.job.start(self.render_finished,self.failed,self.progress.advance)
    def render_finished(self,_):
        self.job=None
        self.progress.stop()
        self.accept()
    def failed(self,msg):
        self.job=None
        self.output=None
        self.progress.stop()
        if msg=='Export cancelled.':self.reject();return
        self.cancel_button.setEnabled(True)
        self.run.show()
        self.cancel_button.setText('Cancel')
        self.summary.setToolTip('')
        self.update_summary()
        for w in [self.name,self.shape,self.rate,self.quality,self.repeat,self.custom,self.run]:w.setEnabled(True)
        QMessageBox.warning(self,'Could not export',msg)
