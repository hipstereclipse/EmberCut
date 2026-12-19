#!/usr/bin/env python3
"""Embercut — native, non-destructive timeline editor."""
from copy import deepcopy
from pathlib import Path
import json, os, sys, traceback
from PySide6.QtCore import Qt, QTimer, QUrl, QSettings, QStandardPaths
from PySide6.QtWidgets import *
from PySide6.QtGui import QImage, QPixmap, QShortcut, QKeySequence, QDesktopServices, QAction, QPalette
import engine
import scenery
import scene_timing
import transitions
import equalizer
import flight
import gemini
from style import *
from util import *
from props import winter_scene
from timeline import Timeline
from player import Transport,Monitor
from sounds import Library,Playlist
from controls import Inspector,FormatDialog

class Studio(QMainWindow):
    def __init__(self,project=None):
        super().__init__()
        self.setWindowTitle('Embercut')
        self.resize(1520,956)
        self.setMinimumSize(1024,680)
        self.setAcceptDrops(True)
        self.p=winter_scene()
        self.original=deepcopy(self.p)
        self.idx=2
        self.t=0.
        self.path=None
        self.last=''
        self.back=[];self.next=[]
        self.dirty=False
        self.autosave=QTimer(self,interval=1800,singleShot=True)
        self.autosave.timeout.connect(self.backup)
        self.channel=None
        self.youtube_cache={}
        self.api={'key':'','text':'gpt-6.3-astra','image':'gpt-image-2.6-sunburst'}
        self.google=gemini.defaults()
        self.provider='OpenAI'
        outer,b=box(False,0,0)
        self.setCentralWidget(outer)
        self.timeline=Timeline()
        b.addWidget(self.header())
        self.split=QSplitter(Qt.Vertical)
        self.split.setChildrenCollapsible(False);self.split.setHandleWidth(6)
        self.top=QSplitter(Qt.Horizontal)
        self.top.setChildrenCollapsible(False);self.top.setHandleWidth(6)
        self.library=Library()
        self.insp=Inspector()
        self.top.addWidget(self.library);self.top.addWidget(self.viewer());self.top.addWidget(self.insp)
        self.top.setStretchFactor(1,1)
        self.top.setSizes([281,917,283])
        self.split.addWidget(self.top);self.split.addWidget(self.tracks())
        self.split.setSizes([574,302])
        self.split.setStretchFactor(0,2)
        self.split.setStretchFactor(1,1)
        area,v=box(False,(7,7,7,0),0)
        v.addWidget(self.split);b.addWidget(area,1)
        footer,h=box(True,(14,3,14,4),8)
        self.msg=label('Ready','hint')
        self.msg.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        h.addWidget(self.msg,1)
        self.summary=label('','hint');h.addWidget(self.summary)
        b.addWidget(footer)
        self.library.add.connect(self.add_asset)
        self.library.attach(self.player.audition)
        self.player.levels={r['path']:r['level'] for r in self.library.stock if 'level' in r}
        self.library.preview.connect(self.listen)
        self.library.files.connect(self.import_files)
        self.library.queue.connect(self.arrange)
        self.insp.edit.connect(self.edit)
        self.insp.clipAudio.connect(self.edit)
        self.insp.eqRequested.connect(self.edit_eq)
        self.insp.command.connect(self.command)
        self.insp.mixer.connect(self.mixer)
        self.timeline.seek.connect(self.seek)
        self.timeline.selected.connect(self.select)
        self.timeline.drop.connect(self.drop_asset)
        self.timeline.changed.connect(self.commit)
        self.timeline.command.connect(self.command)
        self.player.position.connect(self.go)
        self.player.stopped.connect(self.ended)
        self.player.error.connect(self.note)
        self.player.audition.playingChanged.connect(lambda on:self.note('Auditioning   ·   '+Path(self.player.audition.source().toLocalFile()).stem) if on else None)
        for seq,fn in [('Ctrl+N',self.new),('Ctrl+O',self.open),('Ctrl+S',self.save),
            ('Ctrl+Shift+S',lambda:self.save(True)),('Ctrl+I',self.import_files),('Ctrl+E',self.export),
            ('Ctrl+Z',self.undo),('Ctrl+Shift+Z',self.redo),('Ctrl+Y',self.redo),
            ('Ctrl+K',lambda:self.command('split')),('Ctrl+D',lambda:self.command('copy')),
            ('Ctrl+T',self.caption),('Ctrl+G',self.generate),('Ctrl+Shift+M',self.arrange),
            ('Ctrl+L',self.layers),('Ctrl+Shift+I',lambda:self.layers('image')),
            ('Ctrl+Shift+T',self.thumbnail)]:
            QShortcut(QKeySequence(seq),self,activated=fn)
        if not project:self.monitor.draw(QImage(str(LIB/'props'/'room-preview.jpg')))
        self.refresh()
        if project:self.read(project)
        if not project:self.note('Choose Layers to move the fireplace and candles. Add a soundtrack with Arrange music.')
    def header(self):
        w,h=box(True,(14,9,14,9),8,'bar')
        logo=QLabel()
        logo.setPixmap(QIcon(str(ROOT/'emblem.svg')).pixmap(31,31))
        h.addWidget(logo);h.addWidget(label('Embercut','word'))
        menu_button=tool('lines','Project menu',lambda:self.menu.exec(menu_button.mapToGlobal(menu_button.rect().bottomLeft())))
        h.addWidget(menu_button)
        self.menu=QMenu(self)
        for name,fn in [('New project    Ctrl+N',self.new),('Open project…    Ctrl+O',self.open),
            ('Save    Ctrl+S',self.save),('Save as…    Ctrl+Shift+S',lambda:self.save(True)),
            ('Restore local draft',self.restore),('Open castle example',self.example),
            ('Open scene sampler',self.scene_example),
            ('Open firelight example',self.firelight_example),
            ('Open night sky example',self.sky_example),
            ('Open 12-hour fire example',self.long_fire),
            ('Build editable winter room…',lambda:self.winter(True)),('Build alpine cabin…',lambda:self.winter(True,True)),
            ('Edit scene layers…    Ctrl+L',lambda:self.layers()),
            ('Project settings',self.settings),('Import media…    Ctrl+I',self.import_files),
            ('OpenAI connection…',self.connect_api),('Gemini connection  ·  Nano Banana…',self.connect_google),
            ('Thumbnail studio…',self.thumbnail),
            ('YouTube publishing…',self.publish),('Keyboard shortcuts',self.help),
            ('Sound library credits',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(LIB/'README.md'))))]:
            if name in ('Restore local draft','Project settings','OpenAI connection…','Keyboard shortcuts'):self.menu.addSeparator()
            self.menu.addAction(name,fn)
        h.addSpacing(9)
        h.addWidget(tool('folder','Open project   Ctrl+O',self.open))
        self.savebutton=tool('save','Save project   Ctrl+S',self.save)
        h.addWidget(self.savebutton)
        h.addSpacing(10)
        self.project=button('',self.settings,'flat',tip='Rename and edit project settings')
        self.project.setMaximumWidth(330)
        h.addWidget(self.project)
        h.addWidget(tool('down','Project settings',self.settings))
        h.addStretch()
        h.addWidget(button('Generate',self.generate,'ai','spark',tip='Create prompts, artwork and animated scenes   Ctrl+G'))
        self.analysisbutton=button('Insights',self.insights,'','chart',tip='YouTube account, trends and channel reports')
        h.addWidget(self.analysisbutton)
        h.addWidget(button('Publish',self.publish,'','publish'))
        h.addWidget(button('Export',self.export,'accent','export',tip='Export video   Ctrl+E'))
        return w
    def viewer(self):
        w,l=box(False,(10,7,10,8),6,'panel')
        top,b=box(True,(3,0,0,0),8)
        b.addWidget(label('Viewer','title'))
        self.format=label('','badge')
        b.addWidget(self.format)
        b.addStretch()
        b.addWidget(tool('Wind','Window and weather',self.weather))
        b.addWidget(button('Layers',self.layers,'flat','layers',tip='Select and edit props, images and titles   Ctrl+L'))
        b.addWidget(button('Thumbnail',self.thumbnail,'flat','camera',tip='Create a cover   Ctrl+Shift+T'))
        b.addWidget(tool('expand','Toggle large viewer   F',self.focus_view))
        l.addWidget(top)
        self.monitor=Monitor()
        self.player=Transport(self.monitor,realtime=True)
        self.tuning=False
        l.addWidget(self.monitor,1)
        bar,b=box(True,(4,3,4,0),6)
        self.tc=label('','time')
        b.addWidget(self.tc)
        self.duration=label('','hint');b.addWidget(self.duration)
        b.addStretch()
        b.addWidget(tool('prev','Previous frame   ←',lambda:self.step(-1)))
        self.play=tool('play','Play or pause   Space',self.toggle_play,'play')
        b.addWidget(self.play)
        b.addWidget(tool('next','Next frame   →',lambda:self.step(1)))
        b.addStretch()
        self.loop=tool('loop','Loop timeline');self.loop.setCheckable(True);self.loop.setChecked(True)
        b.addWidget(self.loop)
        self.speaker=tool('audio','Mute preview',self.mute);b.addWidget(self.speaker)
        self.vol=QSlider(Qt.Horizontal);self.vol.setRange(0,100);self.vol.setValue(78)
        self.vol.setMaximumWidth(72);self.vol.setMinimumWidth(25)
        self.vol.valueChanged.connect(self.set_volume)
        b.addWidget(self.vol)
        l.addWidget(bar)
        return w
    def tracks(self):
        w,l=box(False,0,1,'panel')
        bar,b=box(True,(12,5,11,5),6)
        b.addWidget(label('Timeline','title'))
        b.addSpacing(9)
        self.undoBtn=tool('undo','Undo   Ctrl+Z',self.undo);b.addWidget(self.undoBtn)
        self.redoBtn=tool('redo','Redo   Ctrl+Shift+Z',self.redo);b.addWidget(self.redoBtn)
        b.addSpacing(9)
        for sym,cmd,tip in [('cut','split','Split at playhead   Ctrl+K'),('copy','copy','Duplicate   Ctrl+D'),('bin','delete','Remove   Delete')]:
            b.addWidget(tool(sym,tip,lambda s=cmd:self.command(s)))
        b.addWidget(tool('marker','Toggle marker   M',lambda:self.command('marker')))
        self.snap=tool('snap','Snap to cuts, markers and playhead')
        self.snap.setCheckable(True);self.snap.setChecked(True)
        self.snap.toggled.connect(lambda v:setattr(self.timeline,'snap',v))
        b.addWidget(self.snap)
        b.addSpacing(8)
        b.addWidget(button('Text',self.caption,'flat','type'))
        b.addWidget(button('Image',lambda:self.layers('image'),'flat','image',tip='Add a logo, photo or transparent image   Ctrl+Shift+I'))
        b.addWidget(button('Props',lambda:self.layers('browse'),'flat','Fire',tip='Browse sky objects, lights, animals and room props'))
        b.addWidget(button('Music queue',self.arrange,'flat','Music'))
        b.addStretch()
        b.addWidget(tool('minus','Zoom out',lambda:self.zoom.setValue(self.zoom.value()-10)))
        self.zoom=QSlider(Qt.Horizontal);self.zoom.setRange(0,260);self.zoom.setFixedWidth(100)
        self.zoom.valueChanged.connect(self.timeline.set_zoom);b.addWidget(self.zoom)
        b.addWidget(tool('plus','Zoom in',lambda:self.zoom.setValue(self.zoom.value()+10)))
        b.addWidget(button('Fit',lambda:self.zoom.setValue(0),'flat'))
        l.addWidget(bar)
        l.addWidget(self.timeline,1)
        return w
    def help(self):
        QMessageBox.information(self,'Keyboard shortcuts','Space    Play / pause\nLeft / Right    Step one frame\nHome / End    Jump\nF    Enlarge viewer\nM    Toggle marker\nDelete    Remove clip\nCtrl+K    Split clip\nCtrl+D    Duplicate clip\nCtrl+Z / Ctrl+Shift+Z    Undo / redo\nCtrl+I    Import files\nCtrl+T    Add title\nCtrl+Shift+I    Add image\nCtrl+L    Scene layers\nCtrl+G    Generate\nCtrl+Shift+M    Music queue\nCtrl+Shift+T    Thumbnail\nCtrl+E    Export video\nCtrl+N / O / S    New / open / save')
    def keyPressEvent(self,e):
        if isinstance(self.focusWidget(),(QLineEdit,QPlainTextEdit,QDoubleSpinBox,QComboBox)):return super().keyPressEvent(e)
        actions={Qt.Key_Space:self.toggle_play,Qt.Key_Left:lambda:self.step(-1),Qt.Key_Right:lambda:self.step(1),
            Qt.Key_Home:lambda:self.seek(0),Qt.Key_End:lambda:self.seek(max(0,engine.length(self.p)-1/self.p['fps'])),
            Qt.Key_F:self.focus_view,Qt.Key_M:lambda:self.command('marker'),
            Qt.Key_Delete:lambda:self.command('delete'),Qt.Key_Backspace:lambda:self.command('delete')}
        if e.key() in actions:actions[e.key()]()
        else:super().keyPressEvent(e)
    def focus_view(self):
        on=self.insp.isHidden()
        self.insp.setVisible(on);self.library.setVisible(on)
    def note(self,msg):
        self.msg.setText(msg.replace('\n','  ')[:240])
        self.msg.setToolTip(msg)
    def set_volume(self,v):
        self.player.volume(v/100)
        self.speaker.setIcon(icon('audio' if v else 'mute'))
    def mute(self):
        v=self.vol.value()
        self.vol.setValue(0 if v else getattr(self,'prior',78))
        if v:self.prior=v
    def go(self,t):
        self.t=t;self.tc.setText(stamp(t,self.p['fps']))
        self.timeline.playhead(t)
    def stop(self):
        self.player.stop()
        self.play.setIcon(icon('play','#15151a'))
    def seek(self,t):
        self.stop()
        self.go(max(0,min(t,engine.length(self.p))))
        self.player.seek(mixed(self.p),self.t)
    def step(self,n):
        self.seek(round(self.t*self.p['fps']+n)/self.p['fps'])
    def listen(self,path):
        self.play.setIcon(icon('play','#15151a'))
        self.player.listen(path)
    def toggle_play(self):
        if self.player.stream or self.player.audition.isPlaying():self.stop();return
        if not self.p['clips']:self.note('Add a clip to play the timeline.');return
        if self.t>=engine.length(self.p)-.01:self.go(0)
        self.play.setIcon(icon('pause','#15151a'))
        self.player.play(mixed(self.p),self.t)
    def ended(self):
        if self.tuning:return
        self.stop()
        if self.loop.isChecked() and self.t>=engine.length(self.p)-.15:
            self.go(0)
            self.toggle_play()
    def refresh(self,inspect=True,*,keep_transport=False):
        self.idx=min(self.idx,len(self.p['clips'])-1)
        self.project.setText(self.project.fontMetrics().elidedText(self.p['title'],Qt.ElideRight,242)+('  •' if self.dirty else ''))
        self.duration.setText(' /   '+stamp(engine.length(self.p)))
        self.format.setText(f"{self.p['width']} × {self.p['height']}   ·   {self.p['fps']} fps")
        self.undoBtn.setEnabled(bool(self.back));self.redoBtn.setEnabled(bool(self.next))
        self.timeline.load(self.p,self.idx)
        if inspect:self.insp.load(self.p,self.idx)
        else:self.insp.p=self.p
        self.library.setmedia(self.p['media'])
        n=len(self.p['clips'])
        self.summary.setText(f"{n} clips     ·     {len(self.p['markers'])} markers     ·     48 kHz stereo")
        if not keep_transport:self.seek(self.t)
    def select(self,idx):
        self.idx=idx
        self.insp.tab.setChecked(True)
        self.insp.mixmode=False
        self.insp.load(self.p,idx)
    def commit(self,new,idx=None,inspect=True,*,keep_transport=False):
        if new==self.p:return
        self.back=(self.back+[(self.p,self.idx)])[-80:];self.next=[]
        self.p=deepcopy(new)
        if idx is not None:self.idx=idx
        self.modified(inspect,keep_transport=keep_transport)
    def modified(self,inspect=True,*,keep_transport=False):
        self.dirty=self.p!=self.original
        self.last=''
        self.autosave.start()
        self.refresh(inspect,keep_transport=keep_transport)
    def undo(self):
        if self.back:
            self.next.append((self.p,self.idx))
            self.p,self.idx=self.back.pop()
            self.modified()
    def redo(self):
        if self.next:
            self.back.append((self.p,self.idx))
            self.p,self.idx=self.next.pop()
            self.modified()
    def edit_eq(self,index):
        from eq_ui import edit_equalizer
        draft=deepcopy(self.p)
        self.tuning=True
        try:
            result=edit_equalizer(self,draft['clips'][index],self.player,self.t,
                                  project=draft,index=index)
        finally:
            self.tuning=False
            self.play.setIcon(icon('pause' if self.player.stream else 'play','#15151a'))
        if result is not None:
            equalizer.apply(draft['clips'][index],result)
            self.commit(draft,keep_transport=True)
    def edit(self,key,value,index=None):
        if index is None:index=self.idx
        if not 0<=index<len(self.p['clips']):return
        p=deepcopy(self.p)
        c=p['clips'][index]
        if key=='fire_sound':
            if c['path'] in p['media'] and value['path'] not in p['media']:
                p['media'].append(value['path'])
            c.update(path=value['path'],name=value['name'],bed=True)
            self.commit_audio(p,inspect=True)
            return
        c[key]=value
        if key in ('volume','muted'):
            self.commit_audio(p)
            return
        if key=='prop':
            from props import catalog
            r=next(r for r in catalog() if r['id']==value)
            c.update(name=r['name'],path=r['path'])
            if flight.enabled(c):
                c.update(w=r['w'],flight=flight.new_settings(value),offset=0)
                c.pop('phase',None)
                c.pop('phase_length',None)
                self.t=flight.reveal_time(c,self.t)
        if key in ('duration','fade','motion','effect') and not flight.enabled(c):
            c.pop('phase_length',None)
            c.pop('phase',None)
        refresh_joins=c['track'] in ('V1','V2') and key in ('track','start','duration')
        self.commit(p,inspect=key in ('color','prop') or refresh_joins)
    def commit_audio(self,new,inspect=False):
        # FFmpeg snapshots the project at playback start. Resume from the
        # current frame with the new balance when a fader is released.
        if new==self.p:return
        playing=self.player.stream is not None
        self.commit(new,inspect=inspect)
        if playing:self.toggle_play()
    def mixer(self,track,key,value):
        new=deepcopy(self.p)
        new['mix'].setdefault(track,{})[key]=value
        self.commit_audio(new,inspect=key=='off')
    def command(self,cmd):
        if cmd in ('extend_scene','transition','previous_transition','remove_transition'):
            if not 0<=self.idx<len(self.p['clips']):return
            if cmd=='extend_scene':
                self.extend_scene()
            elif cmd=='remove_transition':
                p=deepcopy(self.p)
                p['clips'][self.idx].pop('transition',None)
                self.commit(p)
            else:
                self.transition(previous=cmd=='previous_transition')
            return
        if cmd=='flight' and 0<=self.idx<len(self.p['clips']):
            from flight_ui import FlightDialog
            if not flight.enabled(self.p['clips'][self.idx]):return
            self.stop()
            dialog=FlightDialog(self,self.p,self.idx,self.t)
            if dialog.exec():
                p=deepcopy(self.p)
                c=p['clips'][self.idx]
                c['flight']=dialog.settings()
                self.t=flight.reveal_time(c,self.t)
                self.commit(p)
            dialog.deleteLater()
            return
        if cmd=='firelight' and 0<=self.idx<len(self.p['clips']):
            from firelight_ui import FirelightDialog
            self.stop()
            dialog=FirelightDialog(self,self.p,self.idx,self.t)
            if dialog.exec():
                p=deepcopy(self.p)
                dialog.edit(p)
                self.commit(p)
            dialog.deleteLater()
            return
        if cmd=='layers':self.layers();return
        if cmd=='scene':self.scene_settings(self.idx);return
        if cmd=='weather':self.weather();return
        if cmd in ('actions','burn'):self.layers(action=cmd);return
        if cmd=='queue':self.arrange();return
        p=deepcopy(self.p)
        if cmd=='marker':
            near=next((m for m in p['markers'] if abs(m-self.t)<.05),None)
            if near is None:p['markers'].append(self.t)
            else:p['markers'].remove(near)
            self.commit(p);return
        i=self.idx
        if i<0:return
        c=p['clips'][i];start=c['start'];end=start+c['duration']
        if cmd=='delete':
            p['clips'].pop(i)
            i=min(i,len(p['clips'])-1)
        elif cmd=='split':
            if not start+.01<=self.t<=end-.01:
                self.note('Move the playhead inside the selected clip to split it.');return
            b=deepcopy(c)
            # Only the second half still ends at the original cut.
            c.pop('transition',None)
            c['phase_length']=b['phase_length']=max(c.get('phase_length',0),c.get('phase',0)+c['duration'])
            b['phase']=c.get('phase',0)+self.t-start
            c['duration']=self.t-start;b['start']=self.t;b['duration']=end-self.t
            b['offset']=c.get('offset',0)+c['duration']*c.get('speed',1)
            p['clips'].insert(i+1,b);i+=1
        elif cmd=='copy':
            duplicate=dict(deepcopy(c),start=end)
            if duplicate.get('scene_id'):
                if scenery.spec_for(c):duplicate['scene_id']=uuid.uuid4().hex
                else:duplicate.pop('scene_id')
            p['clips'].insert(i+1,duplicate)
            i+=1
            p['clips'][i].pop('transition',None)
        elif cmd=='fill':c['duration']=max(c['duration'],engine.length(p)-start)
        elif cmd=='reset':
            if flight.enabled(c):
                for key in ('flight','phase','phase_length'):c.pop(key,None)
            for key in ['motion','effect','zoom','brightness','contrast','saturation','speed','fade','volume','muted','eq','offset','firelight']:c.pop(key,None)
            if c.get('layer'):
                from props import catalog
                asset=next((r for r in catalog() if r['id']==c.get('prop')),{})
                c.update(rotation=0,opacity=1,x=asset.get('x',.5),y=asset.get('y',.5),w=asset.get('w',.4))
                if c.get('prop')=='inset':
                    base=next((b for b in p['clips'] if scenery.spec_for(b)
                               and b.get('scene_id') and b.get('scene_id')==c.get('scene_id')),None)
                    if base:c.update(scenery.placement(base))
        elif cmd=='replace':
            path,_=QFileDialog.getOpenFileName(self,'Select replacement',str(Path.home()),'Media ('+ALLOW+')')
            if not path:return
            try:
                info=engine.probe(path)
                if not info['video' if c['track'][0]=='V' else 'audio']:raise ValueError('Choose a source compatible with the selected track.')
            except Exception as e:self.note(str(e));return
            c.update(path=path,name=Path(path).stem,offset=0)
            c.pop('playlist',None)
            c.pop('room',None)
            c.pop('window',None)
            for k in ('scene','scene_id','animation','mirror'):c.pop(k,None)
            if path not in p['media']:p['media'].append(path)
        self.commit(p,i)
    def extend_scene(self):
        from extend_ui import ExtendDialog
        i=self.idx
        if self.p['clips'][i]['track'] not in ('V1','V2'):return
        if scene_timing.max_duration(self.p,i)<=self.p['clips'][i]['duration']:
            self.note('The timeline has reached its 12-hour limit.')
            return
        self.stop()
        dialog=ExtendDialog(self,self.p,i)
        if dialog.exec() and dialog.project:
            self.t=scene_timing.map_time(self.p,i,dialog.seconds,self.t)
            self.commit(dialog.project,i)
            self.zoom.setValue(0)
            self.note(f'Scene extended to {stamp(dialog.seconds)}. Use Timeline only to export the full edit.')
        dialog.deleteLater()
    def transition(self,previous=False):
        from transition_ui import TransitionDialog
        edits=transitions.joins(self.p)
        i=next((k for k,v in edits.items() if v.right==self.idx),None) if previous else self.idx
        if i not in edits:
            self.note('Snap two video clips edge to edge on the same lane to add a transition.')
            return
        self.stop()
        dialog=TransitionDialog(self,self.p,i)
        if dialog.exec():
            self.t=edits[i].cut
            if dialog.project==self.p:self.seek(self.t)
            else:self.commit(dialog.project)
            self.note('Double-click the join on the timeline to preview or change its transition.')
        dialog.deleteLater()
    def extend_picture(self,p,new_end):
        end=self.picture_end()
        if not 0<end<new_end:return
        pictures=[k for k in p['clips'] if k['track'].startswith('V') and abs(k['start']+k['duration']-end)<.04]
        if not pictures:return
        last=min(pictures,key=lambda k:k['track'])
        for k in p['clips']:
            if k is last or ((k.get('bed') or k.get('layer')=='prop' or k.get('decoration')) and abs(k['start']+k['duration']-end)<.04):
                k['duration']=new_end-k['start']
    def insert(self,c,extra=None,extend=False):
        p=deepcopy(self.p)
        if extend:self.extend_picture(p,c['start']+c['duration'])
        if extra and extra not in p['media']:p['media'].append(extra)
        p['clips'].append(c)
        self.insp.tab.setChecked(True);self.insp.mixmode=False
        self.commit(p,len(p['clips'])-1)
    def caption(self):
        self.layers('text')
    def winter(self,replace=False,cabin=False):
        scene=winter_scene(cabin=cabin)
        if replace or not self.p['clips']:
            p=scene
            start=0
            idx=2
        else:
            start=engine.length(self.p)
            if start+engine.length(scene)>engine.MAX_REPEAT:
                self.note('The scene would exceed 12 hours. Choose Replace timeline for a fresh room.')
                return
            if abs(self.p['width']/self.p['height']-16/9)>.01:
                QMessageBox.information(self,'Wide scene','The room uses a 16∶9 frame. Choose Replace timeline or set this project to a wide format.')
                return
            for c in scene['clips']:c['start']=start
            p=deepcopy(self.p)
            idx=len(p['clips'])+2
            p['clips'].extend(scene['clips'])
            p['media'].extend(f for f in scene['media'] if f not in p['media'])
        self.layers('edit',p,start,idx)
    def scene_settings(self,idx):
        from scene_ui import SceneDialog
        self.stop()
        p=deepcopy(self.p)
        clip=p['clips'][idx]
        dialog=SceneDialog(self,scenery.spec_for(clip),clip=clip,layers=p['clips'])
        if dialog.exec():
            clip.update(dialog.clip)
            dialog.decorate(clip,p['clips'])
            for layer in scenery.room_layers(clip,p['clips']):
                if layer.get('decoration') and layer['path'] not in p['media']:
                    p['media'].append(layer['path'])
            self.commit(p,p['clips'].index(clip))
        dialog.deleteLater()
    def weather(self):
        from weather import WeatherDialog,room_for
        self.stop()
        ids=[i for i,c in enumerate(self.p['clips']) if room_for(c) or scenery.spec_for(c)]
        tag=self.p['clips'][self.idx].get('scene_id') if 0<=self.idx<len(self.p['clips']) else None
        linked=[i for i in ids if tag and self.p['clips'][i].get('scene_id')==tag]
        if linked:ids=linked
        idx=self.idx if self.idx in ids else next((i for i in reversed(ids)
            if self.p['clips'][i]['start']<=self.t<self.p['clips'][i]['start']+self.p['clips'][i]['duration']),
            linked[0] if linked else None)
        if idx is None:
            self.note('Select a photographic scene or move the playhead over one. Choose Generate to add a scene.')
            return
        if scenery.spec_for(self.p['clips'][idx]):
            self.scene_settings(idx)
            return
        dlg=WeatherDialog(self,self.p['clips'][idx])
        if dlg.exec():
            p=deepcopy(self.p)
            p['clips'][idx]=dlg.clip
            if dlg.clip['path'] not in p['media']:p['media'].append(dlg.clip['path'])
            self.commit(p,idx)
        dlg.deleteLater()
    def layers(self,mode='edit',project=None,seconds=None,idx=None,action=None):
        from layers import LayerEditor
        self.stop()
        p=deepcopy(project or self.p)
        if idx is None:
            idx=self.idx if mode=='edit' and self.idx>=0 and p['clips'][self.idx]['track']=='T1' else -1
        when=self.t if seconds is None else seconds
        if idx>=0:
            c=p['clips'][idx]
            if not c['start']<=when<c['start']+c['duration']:when=c['start']
        dlg=LayerEditor(self,p,when,mode,idx)
        if action:QTimer.singleShot(0,dlg,dlg.set_burn if action=='burn' else dlg.set_program)
        try:
            if not dlg.exec():return
            if 0<=dlg.idx<len(dlg.project['clips']):
                c=dlg.project['clips'][dlg.idx]
                if not c['start']<=when<c['start']+c['duration']:when=c['start']
                if flight.enabled(c):when=flight.reveal_time(c,when)
            self.t=when
            self.insp.tab.setChecked(True);self.insp.mixmode=False
            self.commit(dlg.project,dlg.idx)
            self.note('Layers updated. Double-click a layer on T1 to edit it.')
        finally:dlg.deleteLater()
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():e.acceptProposedAction()
    def dropEvent(self,e):
        self.add_media([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
    def import_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Import media',str(Path.home()),'Media ('+ALLOW+');;All files (*)')
        if paths:self.add_media(paths)
    def add_media(self,paths):
        p=deepcopy(self.p)
        count=0;errors=[]
        for path in paths:
            try:engine.probe(path)
            except Exception as ex:errors.append(str(ex));continue
            if path not in p['media']:p['media'].append(path);count+=1
        self.commit(p)
        self.library.showtab('Media')
        self.note(f'{count} imported. Drag onto a lane or choose + to add to the timeline.')
        if errors:QMessageBox.warning(self,'Import','\n'.join(errors[:8]))
    def add_asset(self,r):
        self.drop_asset(r['path'],'',self.t)
    def drop_asset(self,path,track,start):
        try:meta=engine.probe(path)
        except Exception as ex:self.note(str(ex));return
        data=self.library.index.get(path,{})
        name=data.get('name',Path(path).stem)
        length=meta['duration'] or 10
        if not track:
            if meta['video']:
                track='V1'
                start=max([start]+[c['start']+c['duration'] for c in self.p['clips'] if c['track']=='V1'])
            else:
                preference={'Music':'A3','Fire':'A1','Wind':'A2','Ambience':'A4','Effects':'A5'}.get(data.get('kind'),'A1')
                used={c['track'] for c in self.p['clips'] if c['start']+c['duration']>start}
                order=[preference,'A1','A2','A3','A4','A5']
                track=next((k for k in order if k not in used),preference)
                if track in used:start=max(c['start']+c['duration'] for c in self.p['clips'] if c['track']==track)
        if track[0]=='T' or not meta['video' if track[0]=='V' else 'audio']:
            self.note('Drop pictures on V1 or V2 and audio on A1 through A5.');return
        music=data.get('kind')=='Music'
        bed=data.get('kind') in ('Fire','Wind','Ambience')
        end=self.picture_end()
        if bed and end>start:length=end-start
        if music:length=data['duration']
        if start+length>engine.MAX_REPEAT and music:
            self.note('The complete song would exceed 12 hours. Move the playhead earlier or use Arrange music to fit the picture.')
            return
        c=dict(name=name,path=path,start=start,duration=length,track=track,bed=bed)
        if data:c['volume']=.6*data.get('level',1)
        self.insert(c,None if data else path,extend=music)
        suffix='Picture extended to fit the whole track.' if music and 0<end<start+length else (
            'Adjust this clip in Inspector or mix all sounds in Mixer → Clips.' if track.startswith('A') else 'Drag to move or extend either edge.')
        self.note(f'{name} added to {track}. {suffix}')
    def picture_end(self):
        return max([0]+[c['start']+c['duration'] for c in self.p['clips'] if c['track'].startswith('V')])
    def arrange(self):
        self.stop()
        idx=self.idx if self.idx>=0 and self.p['clips'][self.idx].get('playlist') else next((i for i,c in enumerate(self.p['clips']) if c.get('playlist')),-1)
        existing=self.p['clips'][idx] if idx>=0 else None
        end=self.picture_end()
        dlg=Playlist(self,self.library.stock+self.library.media,self.player,end,existing)
        if not dlg.exec():return
        c=dlg.clip
        p=deepcopy(self.p)
        new_end=c['duration']+c['start']
        if c['extend']:self.extend_picture(p,new_end)
        if existing:p['clips'][idx]=c
        else:idx=len(p['clips']);p['clips'].append(c)
        self.insp.tab.setChecked(True);self.insp.mixmode=False
        self.commit(p,idx)
        self.note(f"Music arranged on {c['track']}  ·  Double-click a song in the queue to audition it.")
    def backup(self):
        try:savejson(DATA/'last-draft.ember',self.p)
        except Exception as e:self.note('Draft unavailable. '+str(e))
    def save(self,as_new=False):
        path=self.path
        if as_new or not path:
            file,_=QFileDialog.getSaveFileName(self,'Save project',str(Path.home()/(self.p['title'].replace('/','-')+'.ember')),'Embercut projects (*.ember)')
            if not file:return False
            path=Path(file if file.endswith('.ember') else file+'.ember')
            if str(path)!=file and path.exists():self.note('That project already exists. Choose another name.');return False
        try:savejson(path,self.p)
        except Exception as ex:QMessageBox.warning(self,'Save failed',str(ex));return False
        self.path=path
        self.original=deepcopy(self.p)
        self.dirty=False
        self.project.setText(self.p['title'])
        self.note('Saved  ·  '+str(path))
        return True
    def confirm(self):
        if not self.dirty:return True
        ans=QMessageBox.question(self,'Embercut','Save changes to this project?',QMessageBox.Cancel|QMessageBox.Save|QMessageBox.Discard,QMessageBox.Save)
        return ans==QMessageBox.Discard or (ans==QMessageBox.Save and self.save())
    def switch(self,p,path=None):
        self.stop()
        self.autosave.stop()
        self.t=0;self.path=path
        self.original=deepcopy(p)
        self.p=p;self.idx=0 if p['clips'] else -1
        self.dirty=False;self.last=''
        self.back=[];self.next=[]
        self.zoom.setValue(0);self.refresh()
    def new(self):
        if self.confirm():
            self.switch(baseproject())
            self.library.showtab('Media')
            self.settings()
    def example(self):
        if self.confirm():
            self.switch(demo())
    def scene_example(self):
        if self.confirm():
            self.switch(scenery.sampler())
            self.timeline.select_clip(0)
            self.note('Press Space to play the sampler. Select V1 for the view and weather, or T1 for fire and décor.')
    def firelight_example(self):
        from firelight import example
        if self.confirm():
            self.switch(example())
            self.timeline.select_clip(3)
            self.note('Press Space to watch the gust. Open Firelight & wind to edit the candle and its smoke.')
    def sky_example(self):
        if self.confirm():
            self.switch(flight.example())
            self.timeline.select_clip(2)
            self.note('Press Space for the flyby. Choose Flight & timing to edit a path or shuffle visits.')
    def long_fire(self):
        if not self.confirm():return
        try:
            self.switch(loadproject(EXAMPLE/'Winter-Chamber-12h.ember'))
            self.timeline.select_clip(2)
            self.note('12-hour oak fire  ·  Edit the burn schedule in Layers. Export with Timeline only.')
        except Exception as exc:
            QMessageBox.warning(self,'Open fire example',str(exc))
    def read(self,path,restore=False):
        try:
            data=loadproject(path)
            self.switch(data,None if restore else Path(path))
            if restore:self.dirty=True
            self.note('Restored local draft' if restore else 'Opened '+str(path))
        except Exception as e:QMessageBox.warning(self,'Open project',str(e))
    def open(self):
        if not self.confirm():return
        path,_=QFileDialog.getOpenFileName(self,'Open project',str(Path.home()),'Embercut projects (*.ember)')
        if path:self.read(path)
    def restore(self):
        if self.confirm():self.read(DATA/'last-draft.ember',True)
    def settings(self):
        dlg=FormatDialog(self,self.p)
        if dlg.exec():self.commit(dlg.project)
    def closeEvent(self,e):
        if not self.confirm():e.ignore();return
        self.stop()
        if self.dirty:self.backup()
        if self.channel:self.channel.disconnect()
        self.youtube_cache.clear()
        self.api['key']=''
        self.google['key']=''
        e.accept()
    def connect_api(self):
        from creator import Connection
        dlg=Connection(self,self.api)
        dlg.exec()
        if self.api['key']:self.provider='OpenAI'
        dlg.deleteLater()
    def connect_google(self):
        self.stop()
        dlg=gemini.GeminiConnection(self,self.google)
        dlg.exec()
        if self.google['key']:self.provider='Gemini'
        dlg.deleteLater()
    def insights(self):
        from insights import Insights
        self.stop()
        dlg=Insights(self)
        result=dlg.exec()
        self.analysisbutton.setText('Insights')
        self.analysisbutton.setToolTip('Connected to '+self.channel.info['title'] if self.channel else 'YouTube account, trends and channel reports')
        self.analysisbutton.setIcon(icon('chart',ACCENT if self.channel else '#c2c6cf'))
        topic=dlg.idea
        dlg.deleteLater()
        if result and topic:self.generate(topic)
    def add_fireplace(self,room,replace):
        if replace or not self.p['clips']:
            project=room
            start=idx=0
        else:
            start=engine.length(self.p)
            if start+engine.length(room)>engine.MAX_REPEAT:
                self.note('The scene would exceed 12 hours. Choose Replace timeline to start fresh.')
                return
            if abs(self.p['width']/self.p['height']-16/9)>.01:
                QMessageBox.information(self,'Wide scene','Choose a 16∶9 project or Replace timeline to keep the fire aligned.')
                return
            project=deepcopy(self.p)
            idx=len(project['clips'])
            project['clips'].extend(dict(c,start=start) for c in room['clips'])
            project['media'].extend(path for path in room['media'] if path not in project['media'])
        self.t=start
        self.insp.tab.setChecked(True)
        self.insp.mixmode=False
        self.commit(project,idx)
        self.note('Select the room on V1 for the view and weather, or the fire on T1 for its burn schedule.')
    def generate(self,topic=None):
        from creator import Creator
        self.stop()
        dlg=Creator(self,self.api,self.p,self.google,self.provider)
        if topic:
            dlg.prompt.setPlainText('Create an original ambience scene inspired by '+topic+
                '. Frame a restful foreground, a clear central subject and a distant view. Use a fixed camera, balanced light and subtle details that can move in a seamless loop. No lettering or logos. Compose for '+dlg.ratio+' video.')
        result=dlg.exec()
        self.provider=dlg.provider.currentText()
        if not result:
            dlg.deleteLater()
            return
        dlg.deleteLater()
        if dlg.result_room:
            self.add_fireplace(dlg.result_room,dlg.replace)
            return
        if dlg.scene_action in ('room','cabin'):self.winter(dlg.replace,dlg.scene_action=='cabin');return
        if dlg.scene_action=='edit':self.layers();return
        p=deepcopy(self.p)
        p.update(dlg.updates)
        if dlg.result_clip:
            c=dlg.result_clip
            if dlg.replace:
                p['clips']=[];p['markers']=[];p['mix']={};self.t=0
            else:
                c['start']=self.picture_end()
                if c['start']+c['duration']>engine.MAX_REPEAT:
                    self.note('The scene would exceed 12 hours. Choose Replace timeline to start fresh.')
                    return
                self.t=c['start']
            if c['path'] not in p['media']:p['media'].append(c['path'])
            p['clips'].append(c)
            self.commit(p,len(p['clips'])-1)
            self.library.showtab('Media')
        else:self.commit(p)
    def thumbnail(self):
        from thumbnail import ThumbnailDialog
        self.stop()
        dlg=ThumbnailDialog(self,mixed(self.p),self.t)
        dlg.exec()
        if dlg.output:self.note('Thumbnail exported  ·  '+str(dlg.output))
    def export(self):
        if not self.p['clips']:self.note('Add a clip before exporting.');return
        self.stop()
        dlg=FormatDialog(self,mixed(self.p),True)
        if dlg.exec():
            self.last=dlg.output
            self.note('Video exported  ·  '+dlg.output)
            box=QMessageBox(self)
            box.setWindowTitle('Export complete')
            box.setText('Your video is ready.');box.setInformativeText(dlg.output)
            folder=box.addButton('Open folder',QMessageBox.ActionRole)
            upload=box.addButton('Publish…',QMessageBox.ActionRole)
            box.addButton(QMessageBox.Close);box.exec()
            if box.clickedButton()==folder:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(dlg.output).parent)))
            if box.clickedButton()==upload:self.publish()
    def publish(self):
        from publish import PublishDialog
        self.stop()
        dlg=PublishDialog(self,self.last,self.p['title'],self.p.get('description',''),self.p.get('tags',''),channel=self.channel)
        dlg.exec()
        dlg.deleteLater()

def app_init():
    app=QApplication.instance() or QApplication(sys.argv)
    app.setOrganizationName('Embercut')
    app.setApplicationName('Embercut')
    app.setStyle('Fusion')
    pal=app.palette()
    for role,color in [(QPalette.Window,'#191b20'),(QPalette.WindowText,'#f5f5fa'),(QPalette.Text,'#f5f5fa'),
        (QPalette.ButtonText,'#eff0f4'),(QPalette.Button,'#2b2e35'),(QPalette.Base,'#181a20'),
        (QPalette.Highlight,ACCENT),(QPalette.HighlightedText,'#17191e'),(QPalette.PlaceholderText,'#828894')]:
        pal.setColor(role,QColor(color))
    app.setPalette(pal);app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(ROOT/'emblem.svg')))
    QThreadPool.globalInstance().setMaxThreadCount(5)
    return app

if __name__=='__main__':
    app=app_init()
    win=Studio(sys.argv[1] if len(sys.argv)>1 else None)
    win.showMaximized()
    result=app.exec()
    QThreadPool.globalInstance().waitForDone()
    sys.exit(result)
