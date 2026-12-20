#!/usr/bin/env python3
"""Embercut — native, non-destructive timeline editor."""
from copy import deepcopy
from pathlib import Path
import json, os, sys, traceback
from PySide6.QtCore import Qt, QTimer, QUrl, QSettings, QStandardPaths
from PySide6.QtWidgets import *
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtGui import QImage, QPixmap, QShortcut, QKeySequence, QDesktopServices, QAction, QPalette
import engine
import behavior
import nature
import scenery
import scene_timing
import transitions
import equalizer
import flight
import prop_cues
import gemini
from style import *
from util import *
from props import winter_scene
from timeline import Timeline
from player import Transport
from scene_viewer import SceneMonitor
from sounds import Library,Playlist
from controls import Inspector,FormatDialog

from scene_start import SceneStart,SceneList
from media_tasks import MediaTasks
from weather_tasks import WeatherTasks
from embercut_plugins import PluginHost
import plugin_ui


def picture_state(p):
    """Exclude audio gain, bin contents and project metadata from still requests."""
    clips=[{k:v for k,v in c.items() if k not in ('volume','muted','eq')}
           for c in p['clips'] if not c['track'].startswith('A')]
    hidden={k for k,m in p['mix'].items() if not k.startswith('A') and m.get('off')}
    return (p['width'],p['height'],p['fps'],p.get('wind'),p.get('color_grade'),hidden,clips)


class Studio(QMainWindow):
    def __init__(self,project=None):
        super().__init__()
        self.setWindowTitle('Embercut')
        self.resize(1520,956)
        self.setMinimumSize(1024,680)
        self.setAcceptDrops(True)
        self.p=baseproject()
        self.original=deepcopy(self.p)
        self.idx=-1
        self.previewing=False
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
        self.workspace=QStackedWidget()
        b.addWidget(self.workspace,1)
        self.editor,body=box(False,0,0)
        self.workspace.addWidget(self.editor)
        self.timeline=Timeline()
        self.plugins=PluginHost(self)
        body.addWidget(self.header())
        self.split=QSplitter(Qt.Vertical)
        self.split.setChildrenCollapsible(False);self.split.setHandleWidth(6)
        self.top=QSplitter(Qt.Horizontal)
        self.top.setChildrenCollapsible(False);self.top.setHandleWidth(6)
        self.scene_list=SceneList(self)
        self.library=Library(self.scene_list)
        self.media_tasks=MediaTasks(self)
        self.weather_tasks=WeatherTasks(self)
        self.insp=Inspector()
        self.insp.media_info=self.media_tasks.index
        self.insp.stock=self.library.stock
        self.insp.preview.connect(self.preview_edit)
        self.top.addWidget(self.library);self.top.addWidget(self.viewer());self.top.addWidget(self.insp)
        self.top.setStretchFactor(1,1)
        self.top.setSizes([281,917,283])
        self.split.addWidget(self.top);self.split.addWidget(self.tracks())
        self.split.setSizes([574,302])
        self.split.setStretchFactor(0,2)
        self.split.setStretchFactor(1,1)
        area,v=box(False,(7,7,7,0),0)
        v.addWidget(self.split);body.addWidget(area,1)
        self.start_page=SceneStart(self,self.gallery)
        self.workspace.addWidget(self.start_page)
        self.pending_card=None
        self.start_page.posterReady.connect(self.show_poster)
        self.workspace.currentChanged.connect(lambda _:self.summary.setVisible(self.workspace.currentWidget()==self.editor))
        footer,h=box(True,(18,5,18,5),8,'status')
        self.msg=label('Ready','hint')
        self.msg.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        h.addWidget(self.msg,1)
        h.addWidget(self.media_tasks)
        h.addWidget(self.weather_tasks)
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
        self.timeline.drop.connect(self.drop_assets)
        self.timeline.changed.connect(self.commit)
        self.timeline.command.connect(self.command)
        self.timeline.triggerCue.connect(self.trigger_cue)
        self.timeline.editCue.connect(self.schedule_cues)
        self.timeline.roomCue.connect(self.room_cue)
        self.timeline.roomTrigger.connect(self.room_trigger)
        self.timeline.roomFire.connect(self.room_fire)
        self.insp.roomCue.connect(self.room_cue)
        self.insp.roomFire.connect(self.room_fire)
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
            ('Ctrl+Shift+T',self.thumbnail),('Ctrl+Shift+C',self.color_studio),('Ctrl+J',self.jump)]:
            QShortcut(QKeySequence(seq),self,activated=fn)
        self.refresh()
        self.plugins.rescan()
        if project:self.read(project)
        else:
            self.start_page.prepare(False)
            self.workspace.setCurrentWidget(self.start_page)
            self.note('Press Enter to open the first matching scene.')
    def show_editor(self):
        self.workspace.setCurrentWidget(self.editor)
        self.timeline.setFocus()
        if not self.p['clips']:
            self.note('Choose a picture, add a scene, or drag files into the editor.')

    def add_scene(self):
        self.stop()
        self.start_page.prepare(True)
        self.workspace.setCurrentWidget(self.start_page)
        self.note('Choose a scene or press Esc to go back.')

    def show_poster(self,card):
        if self.pending_card==(card,self.player.generation) and self.monitor.frame.isNull():
            self.monitor.draw(card.art.pixmap().toImage())
        if self.pending_card and self.pending_card[0] is card:self.pending_card=None

    def start_preset(self,card):
        project=card.preset.project()
        if project is None:
            self.note('This background is unavailable. Choose another scene.')
            self.start_page.refresh_backgrounds()
            return
        self.pending_card=None
        self.place_scene(project,poster=card.art.pixmap().toImage())
        if self.workspace.currentWidget()==self.editor and card.art.pixmap().isNull():
            self.pending_card=(card,self.player.generation)
            self.start_page.load_chosen(card)

    def customize_preset(self,preset):
        """Preview the complete arrangement privately, before adding it as one edit."""
        self.stop()
        project=preset.project()
        frame=self.edit_scenery(project,0,starter=True)
        if frame is not None:
            self.place_scene(project,poster=frame)

    def place_scene(self,scene,replace=False,poster=None):
        """One undo step, including any synchronized sounds and props."""
        start=0 if replace else self.picture_end()
        if start+engine.length(scene)>engine.MAX_REPEAT:
            self.note('The scene would exceed 12 hours. Shorten the timeline first.')
            return
        if self.p==baseproject() and self.path is None:
            p=scene
            idx=0
        else:
            if any(c.get('layer') for c in scene['clips']) and abs(self.p['width']/self.p['height']-16/9)>.01:
                QMessageBox.information(self,'Wide scene','Choose a 16∶9 project to keep the room and its layers aligned.')
                return
            p=deepcopy(self.p)
            if replace:
                p.update(clips=[],mix={},markers=[])
                p.pop('wind',None)
            idx=len(p['clips'])
            p['clips'].extend(dict(c,start=start+c['start']) for c in scene['clips'])
            p['media'].extend(f for f in scene['media'] if f not in p['media'])
        self.t=start
        if poster is not None and not poster.isNull():
            self.monitor.draw(poster)
        self.insp.tab.setChecked(True)
        self.insp.mixmode=False
        self.library.showtab('Scene')
        self.show_editor()
        if p==self.p:
            self.timeline.select_clip(idx)
            self.seek(start)
        else:
            self.commit(p,idx)
        self.note('Click an object, window, mantel or fire to edit it. Press Space to play.')

    def room_fire(self, item, schedule=False):
        import room_timeline
        room_timeline.edit(self, item, fire=True, schedule=schedule)

    def room_cue(self, item, selected_start=None):
        import room_timeline
        room_timeline.edit(self, item, selected_start=selected_start)

    def room_trigger(self, item, state, seconds):
        import room_timeline
        room_timeline.edit(self, item, state=state, seconds=seconds)

    def build_room(self, index=None):
        from room_ui import RoomBuilder
        clip = None
        if index is not None:
            if not 0 <= index < len(self.p['clips']):
                return
            clip = self.p['clips'][index]
            if not clip.get('room3d'):
                return
        self.stop()
        dialog = RoomBuilder(self, clip, engine.dimensions(self.p, False))
        try:
            if not dialog.exec() or not dialog.result_scene:
                return
            scene = dialog.result_scene
            first = scene['clips'][0]
            if clip is None:
                if self.picture_end()+engine.length(scene) > engine.MAX_REPEAT:
                    self.note('These shots would exceed the 12-hour timeline limit.')
                    return
                poster = None if first.get('room_fires') else QImage(first['path'])
                self.place_scene(scene, poster=poster)
            else:
                if index >= len(self.p['clips']) or self.p['clips'][index] != clip:
                    self.note('The shot changed while rendering. Open it again.')
                    return
                p = deepcopy(self.p)
                import room_timeline
                room_timeline.replace_shot(p, index, first)
                self.commit(p, index)
            self.note('3D room ready. Select a shot and choose Edit 3D room to make changes.')
        finally:
            dialog.deleteLater()

    def choose_picture(self):
        path,_=QFileDialog.getOpenFileName(self,'Choose a photo or video',str(Path.home()),
            'Pictures and video (*.mp4 *.mkv *.avi *.mov *.webm *.png *.jpeg *.jpg *.webp *.bmp *.gif);;All files (*)')
        if path:self.add_media([path],place=True,picture=True)

    def preview_busy(self,busy):
        if busy:
            self.busy_delay.start()
        else:
            self.busy_delay.stop()
            self.loading.hide()

    def preview_edit(self,key,value):
        if self.idx<0:return
        draft=mixed(self.p)
        clip=draft['clips'][self.idx]
        if key=='w' and nature.placeable(clip):
            clip.update(nature.resize(clip,value,draft['width']/draft['height']))
        draft['clips'][self.idx][key]=value
        self.play.setIcon(icon('play','#15151a'))
        self.player.seek(draft,self.t)
        self.previewing=True

    def pick_object(self,idx):
        self.stop()
        if self.library.mode!='Scene':self.library.showtab('Scene')
        self.timeline.select_clip(idx)
        self.note(self.p['clips'][idx]['name']+' selected. Use the Inspector or open Layers to move it.')

    def pick_hearth(self,idx,mode='mantel'):
        from hearth_ui import HearthDialog
        self.pick_object(idx)
        dialog=HearthDialog(self,self.p,idx,self.t,mode)
        try:
            if dialog.exec() and dialog.project!=self.p:
                self.commit(dialog.project,dialog.index)
                self.note('Fireplace updated. Use Undo to restore it.')
        finally:
            dialog.deleteLater()

    def pick_window(self,idx):
        self.stop()
        if scenery.spec_for(self.p['clips'][idx]):
            self.scene_settings(idx)
            return
        self.weather_tasks.open(idx)

    def update_scene(self):
        self.monitor.clear_hover()
        self.scene_list.sync(self.p,self.idx)
        self.library.scene_count=len(self.p['clips'])
        if self.library.mode=='Scene':
            self.library.total.setText(f'{len(self.p["clips"])} items')

    def gallery(self,spec=None):
        from scene_ui import SceneDialog
        self.stop()
        dialog=SceneDialog(self,spec or scenery.SCENES[0])
        if not self.p['clips']:dialog.replace.hide()
        try:
            if dialog.exec():
                p=dialog.room
                if not p:
                    p=baseproject(dialog.clip['name'])
                    p['clips']=[dialog.clip]
                    p['media']=[dialog.clip['path']]
                self.place_scene(p,dialog.replace.isChecked(),dialog.preview.screen.frame)
        finally:
            dialog.deleteLater()

    def header(self):
        w=QWidget()
        w.setObjectName('bar')
        layout=QGridLayout(w)
        layout.setContentsMargins(16,11,16,11)
        layout.setHorizontalSpacing(8)
        layout.setColumnStretch(0,2)
        layout.setColumnStretch(1,1)
        layout.setColumnStretch(2,2)
        left,h=box(True,gap=5)
        layout.addWidget(left,0,0)
        h.addWidget(brand(compact=True))
        h.addSpacing(10)
        h.addWidget(divider())
        h.addSpacing(6)
        menu_button=button('Project',lambda:self.menu.exec(menu_button.mapToGlobal(menu_button.rect().bottomLeft())),'flat','lines')
        menu_button.setAccessibleName('Project menu')
        h.addWidget(menu_button)
        self.menu=QMenu(self)
        for name,fn in [('New project    Ctrl+N',self.new),('Open project…    Ctrl+O',self.open),
            ('Save    Ctrl+S',self.save),('Save as…    Ctrl+Shift+S',lambda:self.save(True)),
            ('Restore local draft',self.restore),('Project settings',self.settings),('Import media…    Ctrl+I',self.import_files),
            ('Keyboard shortcuts',self.help),('Open castle example',self.example),
            ('3D room builder…',lambda:self.build_room()),
            ('Open scene sampler',self.scene_example),
            ('Open firelight example',self.firelight_example),
            ('Open night sky example',self.sky_example),
            ('Open 12-hour fire example',self.long_fire),
        ]:
            if name in ('Restore local draft','Open castle example'):self.menu.addSeparator()
            self.menu.addAction(name,fn)
            if fn==self.open:
                self.recent_menu=self.menu.addMenu('Open recent')
                self.recent_menu.aboutToShow.connect(self.fill_recent)
        tools=button('Tools',lambda:more.exec(tools.mapToGlobal(tools.rect().bottomLeft())),'flat')
        more=QMenu(self)
        for name,fn in [
            ('OpenAI connection…',self.connect_api),('Gemini connection  ·  Nano Banana…',self.connect_google),
            ('Color studio…    Ctrl+Shift+C',self.color_studio),
            ('Go to time or clip…    Ctrl+J',self.jump),
            ('Thumbnail studio…',self.thumbnail),
            ('YouTube music credits…',self.music_credits),
            ('Sound library credits',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(LIB/'README.md'))))]:
            more.addAction(name,fn)
        plugin_ui.add_menu(self,more)
        h.addWidget(tools)
        h.addSpacing(5)
        h.addWidget(divider())
        h.addSpacing(5)
        new_button=button('New',self.new,'flat','plus',tip='New project   Ctrl+N')
        new_button.setAccessibleName('New project')
        h.addWidget(new_button)
        h.addWidget(tool('folder','Open project   Ctrl+O',self.open))
        self.savebutton=tool('save','Save project   Ctrl+S',self.save)
        h.addWidget(self.savebutton)
        h.addStretch()
        self.project=button('',self.settings,'project','down',tip='Rename and edit project settings')
        self.project.setLayoutDirection(Qt.RightToLeft)
        self.project.setIconSize(QSize(14,14))
        self.project.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.project.setMinimumWidth(80)
        self.project.setMaximumWidth(260)
        self.project.resizeEvent=lambda event:self.fit_title()
        layout.addWidget(self.project,0,1)
        right,h=box(True,gap=6)
        layout.addWidget(right,0,2)
        h.addStretch()
        h.addWidget(button('Scenes',self.add_scene,'flat','grid',ACCENT,tip='Choose a scene to add to the timeline'))
        h.addWidget(button('Generate',self.generate,'flat','spark',tip='Create prompts, artwork and animated scenes   Ctrl+G'))
        h.addWidget(divider())
        self.analysisbutton=button('Insights',self.insights,'flat','chart',tip='YouTube account, trends and channel reports')
        h.addWidget(self.analysisbutton)
        publish=button('Publish',self.publish,'flat','publish',tip='Publish to YouTube')
        h.addWidget(publish)
        h.addWidget(button('Export',self.export,'accent','export',tip='Export video   Ctrl+E'))
        publish.setAccessibleName('Publish')
        self.analysisbutton.setAccessibleName('Insights')
        def compact_header(event):
            compact=w.width()<1160
            for control,text in ((new_button,'New'),(self.analysisbutton,'Insights'),(publish,'Publish')):
                control.setText('' if compact else text)
        w.resizeEvent=compact_header
        return w
    def viewer(self):
        w,l=box(False,(10,7,10,8),6,'panel')
        top,b=box(True,(3,0,0,0),8)

        self.format=label('','format')
        self.format.resizeEvent=lambda e:self.fit_format()
        self.format.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        b.addWidget(self.format,1)
        self.weather_button=button('Weather',self.weather,'flat','Wind',tip='Edit the active scene and weather')
        b.addWidget(self.weather_button)
        layer_button=button('Layers',self.layers,'flat','layers',tip='Select and edit props, images and titles   Ctrl+L')
        b.addWidget(layer_button)
        self.color_button=button('Color',self.color_studio,'flat','color',tip='Color studio   Ctrl+Shift+C')
        self.color_button.setAccessibleName('Color studio')
        b.addWidget(self.color_button)
        cover_button=button('Thumbnail',self.thumbnail,'flat','camera',tip='Create a cover   Ctrl+Shift+T')
        b.addWidget(cover_button)
        actions=[(item,item.text()) for item in (self.weather_button,layer_button,self.color_button,cover_button)]
        for item,title in actions:item.setAccessibleName(title if item!=self.color_button else 'Color studio')
        def fit_viewer_controls(event):
            for item,title in actions:item.setText(title if top.width()>=545 else '')
        top.resizeEvent=fit_viewer_controls
        b.addWidget(tool('expand','Toggle large viewer   F',self.focus_view))
        l.addWidget(top)
        self.monitor=SceneMonitor(self)
        self.monitor.objectClicked.connect(self.pick_object)
        self.monitor.windowClicked.connect(self.pick_window)
        self.monitor.hearthClicked.connect(self.pick_hearth)
        self.player=Transport(self.monitor,realtime=True)
        overlay=QVBoxLayout(self.monitor)
        overlay.setContentsMargins(10,10,10,10)
        self.loading,progress=box(False,6,4,'card')
        progress.addWidget(label('Updating preview…','hint'))
        pulse=QProgressBar()
        pulse.setAccessibleName('Updating preview')
        pulse.setRange(0,0)
        pulse.setTextVisible(False)
        pulse.setFixedSize(108,4)
        progress.addWidget(pulse)
        self.loading.hide()
        self.loading.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.loading.setAttribute(Qt.WA_StyledBackground)
        overlay.addWidget(self.loading,0,Qt.AlignTop|Qt.AlignRight)
        self.busy_delay=QTimer(self,interval=150,singleShot=True)
        self.busy_delay.timeout.connect(self.loading.show)
        self.player.busyChanged.connect(self.preview_busy)
        self.empty_view,empty=box(False,gap=10)
        empty.addWidget(label('Start with a background','title'),0,Qt.AlignCenter)
        empty.addWidget(button('Choose photo or video',self.choose_picture,'accent','import'))
        empty.addWidget(button('Add scene',self.add_scene,'','plus'))
        overlay.addStretch()
        overlay.addWidget(self.empty_view,0,Qt.AlignCenter)
        overlay.addStretch()
        self.tuning=False
        l.addWidget(self.monitor,1)
        bar,b=box(True,(4,3,4,0),5)
        self.tc=button('',self.jump,'flat',tip='Go to time, clip or marker   Ctrl+J')
        self.tc.setAccessibleName('Go to time, clip or marker')
        self.tc.setStyleSheet('QPushButton#flat {font-family:"Adwaita Mono","Consolas","DejaVu Sans Mono";font-size:12px;color:#e8c495;padding:3px;}')
        b.addWidget(self.tc)
        self.duration=label('','duration');b.addWidget(self.duration)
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
        bar,b=box(True,(14,7,11,7),5)
        b.addWidget(label('Timeline','title'))
        b.addSpacing(4)
        b.addWidget(divider())
        self.undoBtn=tool('undo','Undo   Ctrl+Z',self.undo);b.addWidget(self.undoBtn)
        self.redoBtn=tool('redo','Redo   Ctrl+Shift+Z',self.redo);b.addWidget(self.redoBtn)
        b.addWidget(divider())
        for sym,cmd,tip in [('cut','split','Split at playhead   Ctrl+K'),('copy','copy','Duplicate   Ctrl+D'),('bin','delete','Remove   Delete')]:
            b.addWidget(tool(sym,tip,lambda s=cmd:self.command(s)))
        b.addWidget(tool('marker','Toggle marker   M',lambda:self.command('marker')))
        self.snap=tool('snap','Snap to cuts, markers and playhead')
        self.snap.setCheckable(True);self.snap.setChecked(True)
        self.snap.toggled.connect(lambda v:setattr(self.timeline,'snap',v))
        b.addWidget(self.snap)
        b.addWidget(divider())
        b.addSpacing(4)
        b.addWidget(button('Add scene',self.add_scene,'ai','plus'))
        b.addWidget(button('Props',lambda:self.layers('browse'),'flat','Fire'))
        b.addWidget(button('Text',self.caption,'flat','type'))
        b.addWidget(button('Image',lambda:self.layers('image'),'flat','image'))
        b.addWidget(button('Music queue',self.arrange,'flat','Music'))
        b.addStretch()
        b.addWidget(tool('minus','Zoom out',lambda:self.zoom.setValue(self.zoom.value()-10)))
        self.zoom=QSlider(Qt.Horizontal);self.zoom.setRange(0,260);self.zoom.setMaximumWidth(100);self.zoom.setMinimumWidth(40)
        self.zoom.valueChanged.connect(self.timeline.set_zoom)
        self.timeline.zoomChanged.connect(self.zoom.setValue)
        self.zoom.setToolTip('Zoom around the playhead, or Ctrl+wheel around the pointer')
        b.addWidget(self.zoom)
        b.addWidget(tool('plus','Zoom in',lambda:self.zoom.setValue(self.zoom.value()+10)))
        b.addWidget(button('Fit',lambda:self.zoom.setValue(0),'flat',tip='Fit timeline   Backslash'))
        l.addWidget(bar)
        l.addWidget(self.timeline,1)
        return w
    def help(self):
        QMessageBox.information(self,'Keyboard shortcuts','Space    Play / pause\nLeft / Right    Step one frame\nHome / End    Jump\nF    Enlarge viewer\nM    Toggle marker\nShift+Left / Right    Previous / next marker\nCtrl+J    Go to time, clip or marker\nCtrl+wheel    Zoom at pointer\nBackslash    Fit timeline\nCtrl+Shift+C    Color studio\nDelete    Remove clip\nCtrl+K    Split clip\nCtrl+D    Duplicate clip\nCtrl+Z / Ctrl+Shift+Z    Undo / redo\nCtrl+I    Import files\nCtrl+T    Add title\nCtrl+Shift+I    Add image\nCtrl+L    Scene layers\nCtrl+G    Generate\nCtrl+Shift+M    Music queue\nCtrl+Shift+T    Thumbnail\nCtrl+E    Export video\nCtrl+N / O / S    New / open / save')
    def keyPressEvent(self,e):
        if self.workspace.currentWidget()==self.start_page:
            if e.key()==Qt.Key_Escape:self.show_editor()
            else:super().keyPressEvent(e)
            return
        if isinstance(self.focusWidget(),(QLineEdit,QPlainTextEdit,QDoubleSpinBox,QComboBox)):return super().keyPressEvent(e)
        if e.modifiers()==Qt.ShiftModifier and e.key() in (Qt.Key_Left,Qt.Key_Right):
            self.jump_marker(-1 if e.key()==Qt.Key_Left else 1)
            return
        if e.modifiers()!=Qt.NoModifier:return super().keyPressEvent(e)
        actions={Qt.Key_Backslash:lambda:self.zoom.setValue(0),Qt.Key_Space:self.toggle_play,Qt.Key_Left:lambda:self.step(-1),Qt.Key_Right:lambda:self.step(1),
            Qt.Key_Home:lambda:self.seek(0),Qt.Key_End:lambda:self.seek(self.last_frame()),
            Qt.Key_F:self.focus_view,Qt.Key_M:lambda:self.command('marker'),
            Qt.Key_Delete:lambda:self.command('delete'),Qt.Key_Backspace:lambda:self.command('delete')}
        if e.key() in actions:actions[e.key()]()
        else:super().keyPressEvent(e)
    def jump_marker(self,step):
        from navigate import marker_time
        t=marker_time(self.timeline.markers,self.t,engine.length(self.p),step)
        if t is None:
            self.note('No marker in that direction. Press M to add one.')
            return
        self.seek(t)
    def jump(self):
        if self.workspace.currentWidget()!=self.editor:return
        if not self.p['clips']:self.note('Add a clip before navigating the timeline.');return
        from navigate import JumpDialog
        self.stop()
        dlg=JumpDialog(self,self.p,self.t,engine.length(self.p))
        try:
            if dlg.exec():
                when,index=dlg.destination
                if index>=0 and index<len(self.p['clips']):self.timeline.select_clip(index)
                self.seek(when)
                self.timeline.setFocus()
        finally:dlg.deleteLater()
    def color_studio(self):
        if self.workspace.currentWidget()!=self.editor:return
        if not any(not c['track'].startswith('A') for c in self.p['clips']):
            self.note('Add a picture, video or title before grading.');return
        from grade_ui import ColorStudio
        import color_grade
        self.stop()
        dlg=ColorStudio(self,mixed(self.p),self.t)
        try:
            if not dlg.exec() or dlg.values==dlg.initial:return
            new=dict(self.p)
            if color_grade.active(dlg.values):new['color_grade']=dlg.values.copy()
            else:new.pop('color_grade',None)
            self.commit(new,inspect=False)
            self.note('Color grade applied to the entire timeline.' if 'color_grade' in new else 'Timeline grade removed.')
        finally:dlg.deleteLater()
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
        if self.t!=t and self.monitor.hover[0]>=0:self.monitor.clear_hover()
        self.t=t;self.tc.setText(stamp(t,self.p['fps']))
        self.timeline.playhead(t)
    def stop(self):
        self.monitor.update()
        # Opening a dialog should not abandon a still that is still loading.
        if self.player.stream or self.player.audition.playbackState()!=QMediaPlayer.StoppedState:
            self.player.stop()
        self.play.setIcon(icon('play','#15151a'))
    def seek(self,t):
        self.previewing=False
        self.play.setIcon(icon('play','#15151a'))
        self.go(max(0,min(t,engine.length(self.p))))
        self.player.seek(mixed(self.p),self.t)
    def step(self,n):
        fps=self.p['fps']
        self.seek(min(self.last_frame(),round(self.t*fps+n)/fps))
    def last_frame(self):
        import math
        fps=self.p['fps']
        return max(0,math.ceil(engine.length(self.p)*fps-1e-7)-1)/fps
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
    def fit_format(self):
        text=self.format.toolTip()
        if self.format.fontMetrics().horizontalAdvance(text)>self.format.width():
            text=f"{self.p['fps']} fps" if self.format.width()>=45 else ''
        self.format.setText(text)
    def fit_title(self):
        self.project.setText(self.project.fontMetrics().elidedText(self.p['title'],Qt.ElideRight,max(40,self.project.width()-47))+('  •' if self.dirty else ''))
    def refresh(self,inspect=True,*,keep_transport=False):
        self.idx=min(self.idx,len(self.p['clips'])-1)
        self.project.setToolTip(self.p['title']+'  ·  Rename and edit project settings')
        self.fit_title()
        self.duration.setText(' /   '+stamp(engine.length(self.p)))
        self.format.setToolTip(f"{self.p['width']} × {self.p['height']}   ·   {self.p['fps']} fps")
        self.fit_format()
        self.color_button.setIcon(icon('color',ACCENT if self.p.get('color_grade') else GLYPH))
        self.color_button.setToolTip(('Edit timeline grade' if self.p.get('color_grade') else 'Color studio')+'   Ctrl+Shift+C')
        self.undoBtn.setEnabled(bool(self.back));self.redoBtn.setEnabled(bool(self.next))
        self.timeline.load(self.p,self.idx)
        self.media_tasks.sync(self.p)
        if inspect:self.insp.load(self.p,self.idx)
        else:self.insp.p=self.p
        self.update_scene()
        self.empty_view.setVisible(not self.p['clips'])
        self.weather_button.setVisible(any(c.get('room') or c.get('scene') or c.get('window') for c in self.p['clips']))

        n=len(self.p['clips'])
        self.summary.setText(f"{n} clips     ·     {len(self.p['markers'])} markers     ·     48 kHz stereo")
        if not keep_transport:self.seek(self.t)
    def select(self,idx):
        self.idx=idx
        self.insp.tab.setChecked(True)
        self.insp.mixmode=False
        self.insp.load(self.p,idx)
        self.update_scene()
    def commit(self,new,idx=None,inspect=True,*,keep_transport=False):
        if new==self.p:
            if self.previewing or self.t!=self.timeline.t:self.seek(self.t)
            self.previewing=False
            return
        # Extending, slipping or speeding up a cued shot must never wrap
        # the last rendered action back to the opening of the camera take.
        for i,clip in enumerate(new['clips']):
            if not clip.get('room_span'):
                continue
            import room_timeline, room_render
            if room_render.source_duration(clip) > clip['room_span'] + 1e-6:
                self.stop()
                before=self.p
                result=room_timeline.render(self,clip,engine.dimensions(new,False))
                if not result or self.p is not before:
                    self.refresh()
                    return
                room_timeline.replace_shot(new,i,result)
        if not keep_transport and not self.player.stream and not self.previewing and self.t==self.timeline.t:
            keep_transport=(self.t<=engine.length(new) and picture_state(self.p)==picture_state(new))
        self.previewing=False
        self.back=(self.back+[(self.p,self.idx)])[-80:];self.next=[]
        self.p=deepcopy(new)
        if idx is not None:
            self.idx=idx
            if self.workspace.currentWidget()==self.start_page:self.show_editor()
        self.modified(inspect,keep_transport=keep_transport)
    def modified(self,inspect=True,*,keep_transport=False):
        self.dirty=self.p!=self.original
        self.last=''
        self.autosave.start()
        self.refresh(inspect,keep_transport=keep_transport)
        self.plugins.emit('project_changed')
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
        if key=='outside':
            c.update(nature.placement(c,nature.picture(p,self.t),value))
        if key=='w' and nature.placeable(c):
            c.update(nature.resize(c,value,p['width']/p['height']))
        if key=='fire_sound':
            if c['path'] in p['media'] and value['path'] not in p['media']:
                p['media'].append(value['path'])
            c.update(path=value['path'],name=value['name'],bed=True)
            self.commit_audio(p,inspect=True)
            return
        if key=='prop' and c.get('scene_id') and c.get('prop') in behavior.HEARTHS and value in behavior.HEARTHS:
            base=next((b for b in p['clips'] if b.get('scene_id')==c['scene_id'] and scenery.spec_for(b)),None)
            scenery.fit_mantel(base,c,value,p['clips'])
        c[key]=value
        if key in ('volume','muted'):
            self.commit_audio(p)
            return
        if key=='prop':
            from props import catalog,default_actions
            r=next(r for r in catalog() if r['id']==value)
            c.update(name=r['name'],path=r['path'])
            if r['group']=='Animal':
                c.update(program=default_actions(value))
            if prop_cues.enabled(c):
                # Match named animations across compatible designs. A cue for
                # an action absent on the replacement cannot run on that prop.
                options=behavior.states(c)
                if any(step.get('state') not in options for step in c.get('program',[])):
                    c['program']=default_actions(value)
                if 'cues' in c:c['cues']=prop_cues.cues(c)
            if flight.enabled(c):
                c.update(w=r['w'],flight=flight.new_settings(value),offset=0)
                c.pop('phase',None)
                c.pop('phase_length',None)
                self.t=flight.reveal_time(c,self.t)
        if key in ('duration','fade','motion','effect') and not flight.enabled(c):
            c.pop('phase_length',None)
            c.pop('phase',None)
        refresh_joins=c['track'] in ('V1','V2') and key in ('track','start','duration')
        self.commit(p,inspect=key in ('color','prop','outside') or refresh_joins)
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
    def trigger_cue(self,state,seconds):
        if not 0<=self.idx<len(self.p['clips']):return
        draft=deepcopy(self.p)
        clip=draft['clips'][self.idx]
        try:
            clip['cues']=prop_cues.trigger(clip,seconds,state)
        except ValueError as exc:
            self.note(str(exc))
            return
        playing=self.player.stream is not None
        self.stop()
        self.t=seconds
        self.commit(draft)
        if playing:self.toggle_play()
        self.note(behavior.states(clip)[state]+' at '+stamp(seconds,self.p['fps'])+
                  '. Double-click the amber bar on T1 to edit the cue.')
    def schedule_cues(self,selected_start=None):
        if not 0<=self.idx<len(self.p['clips']):return
        clip=self.p['clips'][self.idx]
        if not prop_cues.enabled(clip):return
        self.stop()
        result=prop_cues.edit(self,clip,self.t,self.p['fps'],selected_start=selected_start)
        if result is None or result==clip.get('cues',[]):return
        draft=deepcopy(self.p)
        if result:draft['clips'][self.idx]['cues']=result
        else:draft['clips'][self.idx].pop('cues',None)
        self.commit(draft)
        self.note('Schedule updated. Right-click the object on T1 to trigger a cue at the playhead.')
    def command(self,cmd):
        if cmd=='prop_cues':self.schedule_cues();return
        if cmd=='room3d':
            self.build_room(self.idx)
            return
        if cmd=='hearth':
            if 0<=self.idx<len(self.p['clips']):self.pick_hearth(self.idx)
            return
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
            near=next((m for m in p['markers'] if abs(m-self.t)<.5/self.p['fps']),None)
            if near is None:p['markers'].append(self.t)
            else:p['markers'].remove(near)
            self.commit(p,inspect=False,keep_transport=True);return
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
                if c.get('prop') in behavior.HEARTHS:
                    base=next((b for b in p['clips'] if scenery.spec_for(b)
                               and b.get('scene_id') and b.get('scene_id')==c.get('scene_id')),None)
                    if base:c.update(scenery.placement(base,c['prop']))
        elif cmd=='replace':
            path,_=QFileDialog.getOpenFileName(self,'Select replacement',str(Path.home()),'Media ('+ALLOW+')')
            if not path:return
            target=deepcopy(c)
            def replace_source(found,errors):
                if errors:self.note(errors[0]);return
                if not found[path]['video' if target['track'][0]=='V' else 'audio']:
                    self.note('Choose a source compatible with the selected track.')
                    return
                clips=self.p['clips']
                if i>=len(clips) or clips[i]!=target:
                    self.note('The clip changed. Select it and choose Replace source again.')
                    return
                updated=deepcopy(self.p)
                clip=updated['clips'][i]
                clip.update(path=path,name=Path(path).stem,offset=0)
                for k in ('playlist','room','room3d','room_samples','room_fires','room_span','room_segments','window','scene','scene_id','starter','animation','mirror'):
                    clip.pop(k,None)
                if path not in updated['media']:updated['media'].append(path)
                self.commit(updated)
            self.media_tasks.read([path],replace_source)
            return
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
        self.place_scene(winter_scene(cabin=cabin),replace)
    def scene_settings(self,idx):
        self.stop()
        p=deepcopy(self.p)
        clip=p['clips'][idx]
        if self.edit_scenery(p,idx) is not None:
            self.commit(p,p['clips'].index(clip))

    def edit_scenery(self,p,idx,starter=False):
        from scene_ui import SceneDialog
        clip=p['clips'][idx]
        dialog=SceneDialog(self,scenery.spec_for(clip),clip=clip,layers=p['clips'],
                           starter=p if starter else None)
        try:
            if not dialog.exec():
                return None
            clip.update(dialog.clip)
            dialog.decorate(clip,p['clips'])
            for layer in scenery.room_layers(clip,p['clips']):
                if layer.get('decoration') and layer['path'] not in p['media']:
                    p['media'].append(layer['path'])
            return dialog.preview.screen.frame
        finally:
            dialog.deleteLater()
    def weather(self):
        from weather import room_for
        self.stop()
        ids=[i for i,c in enumerate(self.p['clips']) if room_for(c) or scenery.spec_for(c)]
        tag=self.p['clips'][self.idx].get('scene_id') if 0<=self.idx<len(self.p['clips']) else None
        linked=[i for i in ids if tag and self.p['clips'][i].get('scene_id')==tag]
        if linked:ids=linked
        idx=self.idx if self.idx in ids else next((i for i in reversed(ids)
            if self.p['clips'][i]['start']<=self.t<self.p['clips'][i]['start']+self.p['clips'][i]['duration']),
            linked[0] if linked else None)
        if idx is None:
            self.note('Select a room in Scene or move the playhead over a photographic scene.')
            return
        if scenery.spec_for(self.p['clips'][idx]):
            self.scene_settings(idx)
            return
        self.weather_tasks.open(idx)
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
        try:
            if not (dlg.run_action(action) if action else dlg.exec()):return
            if 0<=dlg.idx<len(dlg.project['clips']):
                c=dlg.project['clips'][dlg.idx]
                if not c['start']<=when<c['start']+c['duration']:when=c['start']
                if flight.enabled(c):when=flight.reveal_time(c,when)
            self.t=when
            self.insp.tab.setChecked(True);self.insp.mixmode=False
            self.show_editor()
            self.commit(dlg.project,dlg.idx)
            self.note('Layers updated. Double-click a layer on T1 to edit it.')
        finally:dlg.deleteLater()
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():e.acceptProposedAction()
    def dropEvent(self,e):
        self.add_media([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()],
                       place=self.workspace.currentWidget()==self.start_page or not self.p['clips'])

    def import_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Import media',str(Path.home()),'Media ('+ALLOW+');;All files (*)')
        if paths:self.add_media(paths)

    def add_media(self,paths,place=False,picture=False):
        def finish(found,errors):
            project=deepcopy(self.p)
            start=self.picture_end()
            first=None
            count=0
            for path,info in found.items():
                if picture and not info['video']:
                    errors.append('Choose a photo or a video for the picture.')
                    continue
                if path not in project['media']:
                    project['media'].append(path)
                    count+=1
                if not place:continue
                length=info['duration'] or 10
                if start+length>engine.MAX_REPEAT:
                    errors.append(Path(path).name+' exceeds the 12-hour limit. It is available under Media.')
                    continue
                if first is None:first=len(project['clips'])
                project['clips'].append(dict(name=Path(path).stem,path=path,start=start,duration=length,
                                             track='V1' if info['video'] else 'A1'))
                start+=length
            if first is not None:
                self.t=project['clips'][first]['start']
                self.insp.mixmode=False
                self.insp.tab.setChecked(True)
                self.library.showtab('Scene')
                self.commit(project,first)
                if self.p['clips'][first]['track']=='V1':
                    self.note('Select the picture to adjust timing and motion. Use Props, Text or Image to add layers.')
                else:self.note('Sound added. Use Add scene to choose a picture.')
            elif count or (found and not picture):
                self.commit(project,keep_transport=True)
                self.show_editor()
                self.library.showtab('Media')
                self.note(f'{count} imported. Choose + to add a file to the timeline.')
            if errors:QMessageBox.warning(self,'Import','\n'.join(errors[:8]))
        self.media_tasks.read(paths,finish)

    def add_asset(self,r):
        self.drop_asset(r['path'],'',self.t)
    def drop_assets(self,paths,track,start):
        if len(paths)==1:
            self.drop_asset(paths[0],track,start)
            return
        def place(found,errors):
            for path,meta in found.items():
                self.place_asset(path,track,start,meta)
            if errors:self.note(errors[0])
        self.media_tasks.read(paths,place)

    def drop_asset(self,path,track,start):
        data=self.library.index.get(path,{})
        if data and Path(path).is_file():
            info=dict(video=False,audio=True,duration=data['duration'])
        else:
            info=self.media_tasks.index.get(path)
        if info:
            self.place_asset(path,track,start,info)
        else:
            def ready(found,errors):
                if errors:self.note(errors[0])
                elif path in found:self.place_asset(path,track,start,found[path])
            self.media_tasks.read([path],ready)

    def place_asset(self,path,track,start,meta):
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
        if track.startswith('V'):self.t=start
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
        try:
            if not dlg.exec():return
            c=dlg.clip
        finally:
            dlg.deleteLater()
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
        self.fit_title()
        self.remember(path)
        self.note('Saved  ·  '+str(path))
        self.plugins.emit('project_saved')
        return True
    def confirm(self):
        if not self.weather_tasks.allow_leave():return False
        if not self.dirty:return True
        ans=QMessageBox.question(self,'Embercut','Save changes to this project?',QMessageBox.Cancel|QMessageBox.Save|QMessageBox.Discard,QMessageBox.Save)
        return ans==QMessageBox.Discard or (ans==QMessageBox.Save and self.save())
    def switch(self,p,path=None):
        self.weather_tasks.cancel()
        self.media_tasks.reset()
        self.previewing=False
        self.pending_card=None
        self.monitor.draw(QImage())
        self.show_editor()
        self.library.showtab('Scene')
        self.insp.tab.setChecked(True)
        self.insp.mixmode=False
        self.stop()
        self.autosave.stop()
        self.t=0;self.path=path
        self.original=deepcopy(p)
        self.p=p;self.idx=0 if p['clips'] else -1
        self.dirty=False;self.last=''
        self.back=[];self.next=[]
        self.zoom.setValue(0);self.refresh()
        self.plugins.emit('project_opened')
    def new(self):
        if self.confirm():
            self.switch(baseproject())
            self.start_page.prepare(False)
            self.workspace.setCurrentWidget(self.start_page)
            self.note('Choose a starting point for your new project.')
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
    def recents(self):
        paths=QSettings().value('recentProjects',[],type=list)
        return [p for p in paths if isinstance(p,str) and p][:10]
    def remember(self,path):
        name=str(Path(path).absolute())
        QSettings().setValue('recentProjects',[name]+[p for p in self.recents() if p!=name][:9])
    def fill_recent(self):
        menu=self.recent_menu
        menu.clear()
        paths=self.recents()
        if not paths:
            menu.addAction('No recent projects').setEnabled(False)
            return
        for item in paths:
            path=Path(item)
            short=menu.fontMetrics().elidedText(str(path.parent),Qt.ElideMiddle,245)
            action=menu.addAction(f'{path.name}     ·     {short}'.replace('&','&&'))
            action.setToolTip(item)
            action.triggered.connect(lambda checked=False,p=path:self.open_recent(p))
        menu.addSeparator()
        menu.addAction('Clear recent list',lambda:QSettings().remove('recentProjects'))
    def show_recent(self):
        control=self.start_page.recent
        self.recent_menu.exec(control.mapToGlobal(control.rect().bottomLeft()))
    def open_recent(self,path):
        if self.confirm():self.read(path)
    def read(self,path,restore=False):
        try:
            data=loadproject(path)
            for clip in data['clips']:
                if 'name' not in clip:
                    clip['name']=Path(clip.get('path','')).stem or 'Title'
            self.switch(data,None if restore else Path(path))
            if restore:self.dirty=True;self.fit_title()
            else:self.remember(path)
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
        self.plugins.close()
        self.player.stop()
        self.media_tasks.reset()
        self.weather_tasks.cancel()
        self.timeline.cancel_previews()
        self.start_page.chosen=None
        self.pending_card=None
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
        self.analysisbutton.setToolTip('Connected to '+self.channel.info['title'] if self.channel else 'YouTube account, trends and channel reports')
        self.analysisbutton.setIcon(icon('chart',ACCENT if self.channel else GLYPH))
        topic=dlg.idea
        dlg.deleteLater()
        if result and topic:self.generate(topic)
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
            self.place_scene(dlg.result_room,dlg.replace)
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
        else:
            self.show_editor()
            self.commit(p)
    def thumbnail(self):
        from thumbnail import ThumbnailDialog
        self.stop()
        dlg=ThumbnailDialog(self,mixed(self.p),self.t)
        dlg.exec()
        if dlg.output:self.note('Thumbnail exported  ·  '+str(dlg.output))
    def export(self):
        if self.weather_tasks.pending():return
        if not self.p['clips']:self.note('Add a clip before exporting.');return
        self.stop()
        dlg=FormatDialog(self,mixed(self.p),True)
        if dlg.exec():
            self.last=dlg.output
            self.note('Video exported  ·  '+dlg.output)
            self.plugins.emit('export_finished',Path(dlg.output))
            box=QMessageBox(self)
            box.setWindowTitle('Export complete')
            box.setText('Your video is ready.');box.setInformativeText(dlg.output)
            folder=box.addButton('Open folder',QMessageBox.ActionRole)
            upload=box.addButton('Publish…',QMessageBox.ActionRole)
            box.addButton(QMessageBox.Close);box.exec()
            if box.clickedButton()==folder:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(dlg.output).parent)))
            if box.clickedButton()==upload:self.publish()
    def music_credits(self):
        from credits_ui import MusicCreditsDialog
        MusicCreditsDialog(self,self.p,self.library.stock).exec()
    def publish(self):
        from publish import PublishDialog
        self.stop()
        dlg=PublishDialog(self,self.last,self.p['title'],self.p.get('description',''),self.p.get('tags',''),channel=self.channel,project=self.p)
        dlg.exec()
        dlg.deleteLater()

def app_init():
    app=QApplication.instance() or QApplication(sys.argv)
    app.setOrganizationName('Embercut')
    app.setApplicationName('Embercut')
    app.setStyle('Fusion')
    pal=app.palette()
    for role,color in [(QPalette.Window,CANVAS),(QPalette.WindowText,INK),(QPalette.Text,INK),
        (QPalette.ButtonText,INK),(QPalette.Button,'#26292e'),(QPalette.Base,'#111316'),
        (QPalette.Highlight,ACCENT),(QPalette.HighlightedText,'#201910'),(QPalette.PlaceholderText,'#898c93')]:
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
