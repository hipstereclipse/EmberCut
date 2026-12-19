"""Hear per-placement EQ changes in the playing scene, or audition a queue entry."""
import json
from PySide6.QtCore import Qt, QTimer, QSignalBlocker, QSettings
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import QCheckBox, QDialog, QSlider, QVBoxLayout, QInputDialog, QMessageBox, QButtonGroup, QSizePolicy

import engine
import equalizer
from util import mixed
from player import Monitor, Transport
from style import box, button, combo, icon, label, spin, stamp, tool


class Band(QSlider):
    """Use native slider input with a gain scale centered at zero."""
    def __init__(self):
        super().__init__(Qt.Vertical)
        self.setRange(-120,120)
        self.setSingleStep(5)
        self.setPageStep(20)
        self.setMinimumHeight(126)
        self.setFixedWidth(50)
        self.setStyleSheet("""
            QSlider::groove:vertical {width:4px; background:#3a3e47; border-radius:2px}
            QSlider::handle:vertical {height:12px; margin:0 -11px; border-radius:4px; background:#edeef2}
            QSlider::handle:vertical:hover,QSlider::handle:vertical:focus {background:#ffae80}
        """)

    def paintEvent(self,event):
        painter=QPainter(self)
        center=self.height()//2
        for step in range(-4,5):
            y=center+round(step*(self.height()-12)/8)
            painter.setPen(QColor('#727784' if not step else '#3d404a'))
            width=12 if not step else 6
            painter.drawLine(0,y,width,y)
            painter.drawLine(self.width()-width,y,self.width(),y)
        painter.end()
        super().paintEvent(event)

    def mouseDoubleClickEvent(self,event):
        self.setValue(0)


def saved_presets():
    try:
        raw=json.loads(QSettings().value('audio/eqPresets','{}'))
    except (ValueError,TypeError):
        return {}
    if not isinstance(raw,dict):return {}
    return {name:equalizer.settings(eq) for name,eq in raw.items()
            if name not in equalizer.PRESETS and name!='Custom' and isinstance(eq,dict)}


class EqualizerDialog(QDialog):
    def __init__(self,parent,clip,master,start=0,*,project=None,index=0,transport=None):
        super().__init__(parent)
        self.setWindowTitle('Embercut   /   Equalizer')
        self.resize(786,580 if project else 452)
        self.scene=project
        self.index=index
        self.clip=clip
        self.original={}
        self.playback_error=False
        self.duration=engine.length(project) if project else clip['duration']
        self.user_presets=saved_presets()
        self.cursor=start if 0<=start<self.duration else 0
        if project:
            self.player=transport
        else:
            screen=Monitor()
            screen.setParent(self)
            screen.hide()
            self.player=Transport(screen,realtime=True)
            self.player.volume(master)

        layout=QVBoxLayout(self)
        layout.setContentsMargins(20,16,20,16)
        layout.setSpacing(11)
        header,h=box(True,gap=12)
        h.addWidget(label('Equalizer','head'))
        if not project:
            name=label('','muted')
            name.setTextFormat(Qt.PlainText)
            name.setText(name.fontMetrics().elidedText(clip['name'],Qt.ElideMiddle,420))
            name.setToolTip(clip['name'])
            h.addWidget(name)
        h.addStretch()
        self.bypass=QCheckBox('Bypass EQ')
        self.bypass.setStyleSheet('QCheckBox::indicator:unchecked {background:#22252b; border:1px solid #818895; border-radius:3px}')
        self.bypass.setToolTip('Compare this clip without EQ or preamp. Your settings are kept.')
        h.addWidget(self.bypass)
        layout.addWidget(header)
        if project:self.scene_controls(layout)

        row,h=box(True,gap=8)
        h.addWidget(label('Preset','muted'))
        self.preset=combo([])
        self.preset.setAccessibleName('EQ preset')
        self.preset.setMinimumWidth(175)
        self.preset.setMaxVisibleItems(13)
        self.reload_presets()
        h.addWidget(self.preset,1)
        h.addWidget(button('Save preset…',self.save_preset,'flat'))
        self.remove=tool('bin','Delete selected custom preset',self.remove_preset)
        h.addWidget(self.remove)
        h.addSpacing(8)
        h.addWidget(label('Preamp','muted'))
        self.trim=spin(-12,12,0,.5,1,' dB')
        self.trim.setAccessibleName('EQ preamp in dB')
        self.trim.setToolTip('Raise or lower this clip before EQ. Bypass also disables the preamp.')
        h.addWidget(self.trim)
        h.addWidget(button('Reset all',lambda:self.set_preset('Flat'),'flat','undo'))
        layout.addWidget(row)

        self.bands=[]
        self.fields=[]
        panel,h=box(True,14,8,'panel')
        names=('Bass','Warmth','Body','Midrange','Presence','Detail','Air')
        for i,(hz,tag) in enumerate(zip(equalizer.FREQUENCIES,names)):
            col,v=box(gap=4)
            freq=f'{hz} Hz' if hz<1000 else f'{hz/1000:g} kHz'
            for text,style in ((freq,'title'),(tag,'hint')):
                title=label(text,style)
                title.setAlignment(Qt.AlignCenter)
                v.addWidget(title)
            band=Band()
            band.setAccessibleName(f'{tag} · {freq} · tenths of a decibel')
            band.setToolTip(f'{freq}  ·  −12 to +12 dB')
            v.addWidget(band,1,Qt.AlignHCenter)
            field=spin(-12,12,0,.5,1,' dB')
            field.setAccessibleName(f'{tag} · {freq} gain in dB')
            field.setAlignment(Qt.AlignCenter)
            v.addWidget(field)
            self.bands.append(band)
            self.fields.append(field)
            band.valueChanged.connect(lambda n,f=field:f.setValue(n/10))
            field.valueChanged.connect(lambda db,b=band:b.setValue(round(db*10)))
            field.valueChanged.connect(self.changed)
            h.addWidget(col,1)
        layout.addWidget(panel,1)

        # Use the existing timeline transport. Only a queue song needs a private player.
        self.restart=QTimer(self,interval=150,singleShot=True)
        self.restart.timeout.connect(self.play)
        row,h=box(True,10,10,'card')
        self.toggle=tool('play','Play or pause   Space',self.toggle_play,'play')
        h.addWidget(self.toggle)
        self.monitoring=label('Full mix' if project else 'Solo preview','title')
        h.addWidget(self.monitoring)
        self.seek=QSlider(Qt.Horizontal)
        self.seek.setAccessibleName('Scene position' if project else 'Solo preview position')
        self.seek.setRange(0,max(1,round(self.duration*1000)))
        self.seek.setPageStep(5000)
        self.seek.setSingleStep(1000)
        self.seek.setTracking(False)
        self.seek.sliderMoved.connect(lambda t:self.clock.setText(stamp(t/1000)))
        self.seek.valueChanged.connect(lambda t:self.move_to(t/1000))
        h.addWidget(self.seek,1)
        self.clock=label('','time')
        h.addWidget(self.clock)
        h.addWidget(label('/  '+stamp(self.duration),'muted'))
        layout.addWidget(row)
        foot,h=box(True,gap=9)
        self.note=label('','muted')
        h.addWidget(self.note,1)
        h.addWidget(button('Cancel',self.reject))
        h.addWidget(button('Apply EQ',self.accept,'accent'))
        layout.addWidget(foot)
        # Space should control playback when the window first opens.
        self.toggle.setFocus()
        self.set_play_icon()
        self.load_eq(clip.get('eq'))
        self.position(self.cursor)
        self.preset.currentTextChanged.connect(self.set_preset)
        self.bypass.toggled.connect(self.changed)
        self.trim.valueChanged.connect(self.changed)
        self.player.position.connect(self.position)
        self.player.stopped.connect(self.stopped)
        self.player.error.connect(self.failed)

    def scene_controls(self,layout):
        from controls import has_audio
        panel,h=box(True,10,14,'card')
        self.picture=Monitor()
        self.picture.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
        self.picture.setFixedSize(192,108)
        self.picture.draw(self.player.screen.frame)
        self.player.screen.frameChanged.connect(self.picture.draw)
        h.addWidget(self.picture)
        controls,v=box(gap=5)
        v.addWidget(label('EDITING CLIP','section'))
        self.target=combo([])
        self.target.setAccessibleName('Clip to equalize')
        for i,c in enumerate(self.scene['clips']):
            if has_audio(c):
                self.target.addItem(f"{c['track']}   ·   #{i+1}   {c['name']}   ·   {stamp(c['start'])}",i)
        self.target.setCurrentIndex(self.target.findData(self.index))
        self.target.currentIndexChanged.connect(self.select_clip)
        v.addWidget(self.target)
        row,r=box(True,gap=6)
        group=QButtonGroup(self)
        self.full=button('Full mix',None,'tab')
        self.isolate=button('Solo clip',None,'tab')
        for b in (self.full,self.isolate):
            b.setCheckable(True)
            group.addButton(b)
            r.addWidget(b)
        self.full.setChecked(True)
        self.isolate.toggled.connect(self.monitor)
        r.addStretch()
        self.repeat=button('Loop clip',None,'flat','loop',tip='Repeat the selected time range with the entire mix')
        self.repeat.setCheckable(True)
        self.repeat.toggled.connect(self.loop_changed)
        r.addWidget(self.repeat)
        r.addWidget(button('Jump to clip',lambda:self.move_to(self.clip['start']),'flat','prev'))
        v.addWidget(row)
        h.addWidget(controls,1)
        layout.addWidget(panel)

    def reload_presets(self):
        with QSignalBlocker(self.preset):
            self.preset.clear()
            self.preset.addItems([*equalizer.PRESETS,*self.user_presets,'Custom'])
            self.preset.model().item(self.preset.count()-1).setEnabled(False)

    def store_presets(self):
        QSettings().setValue('audio/eqPresets',json.dumps(self.user_presets))
        self.reload_presets()
        self.sync_preset()

    def save_preset(self):
        name,ok=QInputDialog.getText(self,'Save EQ preset','Name for the current bands and preamp')
        name=name.strip()
        if not ok or not name:return
        if name in equalizer.PRESETS or name=='Custom':
            QMessageBox.information(self,'Save EQ preset','Choose a name different from the built-in presets.')
            return
        if name in self.user_presets and QMessageBox.question(self,'Save EQ preset',
                'Replace the saved settings for this preset?')!=QMessageBox.Yes:return
        self.user_presets[name]=dict(self.settings(),enabled=True)
        self.store_presets()

    def remove_preset(self):
        name=self.preset.currentText()
        if name in self.user_presets and QMessageBox.question(self,'Delete preset',
                'Remove this saved preset? Your clip settings will stay the same.')==QMessageBox.Yes:
            del self.user_presets[name]
            self.store_presets()

    def sync_preset(self):
        data=dict(self.settings(),enabled=True)
        name=next((n for n,eq in self.user_presets.items() if eq==data),None)
        if not name and 'trim' not in data:
            name=next((n for n,g in equalizer.PRESETS.items() if g==tuple(data['gains'])),None)
        with QSignalBlocker(self.preset):self.preset.setCurrentText(name or 'Custom')
        self.remove.setEnabled(name in self.user_presets)

    def settings(self):
        return equalizer.settings(dict(enabled=not self.bypass.isChecked(),trim=self.trim.value(),
                                       gains=[f.value() for f in self.fields]))

    def set_preset(self,name):
        if name in equalizer.PRESETS:self.load_eq(dict(gains=equalizer.PRESETS[name]))
        elif name in self.user_presets:self.load_eq(self.user_presets[name])
        else:return
        self.changed()

    def load_eq(self,eq):
        data=equalizer.settings(eq)
        with QSignalBlocker(self.bypass), QSignalBlocker(self.trim):
            self.bypass.setChecked(not data['enabled'])
            self.trim.setValue(data.get('trim',0))
        for band,field,value in zip(self.bands,self.fields,data['gains']):
            with QSignalBlocker(field), QSignalBlocker(band):
                field.setValue(value)
                band.setValue(round(value*10))
        self.sync_preset()

    def select_clip(self):
        self.index=self.target.currentData()
        self.clip=self.scene['clips'][self.index]
        self.load_eq(self.clip.get('eq'))
        self.monitor()
        self.loop_changed()

    def changed(self):
        self.sync_preset()
        settings=self.settings()
        if self.scene:
            self.original.setdefault(self.index,self.clip.get('eq'))
            equalizer.apply(self.clip,settings)
        self.player.set_eq(self.index,settings)
        self.update_note()
        self.fallback()

    def solo_index(self):
        return self.index if self.scene and self.isolate.isChecked() else None

    def monitor(self):
        solo=self.solo_index()
        self.monitoring.setText('Solo clip' if solo is not None else 'Full mix')
        self.player.set_solo(solo)
        self.update_note()
        self.fallback()

    def fallback(self):
        # Only systems missing the native mixer need to rebuild their static graph.
        if self.player.stream and self.player.stream.static_reason:self.restart.start()

    def in_range(self):
        return self.clip['start']<=self.cursor<self.clip['start']+self.clip['duration']

    def update_note(self):
        text='Double-click a fader to zero that band.'
        if self.bypass.isChecked():text='EQ and preamp bypassed for this clip.'
        if self.scene:
            lane=self.scene['mix'].get(self.clip['track'],{})
            if self.clip.get('muted') or self.clip.get('hidden') or lane.get('off'):
                text='This clip or its lane is muted.'
            elif not self.clip.get('volume',1) or not lane.get('level',1):
                text='This clip or its lane is at zero volume.'
            elif not self.in_range():text='Outside the selected clip. Use Jump to clip to hear it.'
        if self.player.stream and self.player.stream.static_reason:
            text='Live mixer unavailable. Changes restart playback.'
            self.note.setToolTip(self.player.stream.static_reason)
        if self.note.text()!=text:self.note.setText(text)

    def position(self,t):
        if self.seek.isSliderDown():return
        self.cursor=t
        if self.scene and self.repeat.isChecked() and self.player.stream and not self.in_range():
            self.move_to(self.clip['start'])
            return
        self.clock.setText(stamp(t))
        with QSignalBlocker(self.seek):self.seek.setValue(round(t*1000))
        self.update_note()

    def loop_changed(self):
        if self.repeat.isChecked() and not self.in_range():self.move_to(self.clip['start'])

    def move_to(self,t):
        if self.scene and self.repeat.isChecked() and not self.clip['start']<=t<self.clip['start']+self.clip['duration']:
            self.repeat.setChecked(False)
        self.cursor=t
        if self.scene:self.parent().go(t)
        if self.player.stream:self.play()
        elif self.scene:self.player.seek(mixed(self.scene),t)
        self.position(self.cursor)

    def set_play_icon(self):
        self.toggle.setIcon(icon('pause' if self.player.stream else 'play','#15151a'))

    def play(self):
        self.restart.stop()
        self.playback_error=False
        if self.cursor>=self.duration:self.cursor=0
        if self.scene:
            if self.repeat.isChecked() and not self.in_range():self.cursor=self.clip['start']
            project=mixed(self.scene)
        else:
            audio=dict(self.clip,track='A1',start=0,eq=self.settings(),muted=False,hidden=False)
            project=dict(width=64,height=36,fps=24,clips=[audio])
        self.player.play(project,self.cursor,solo=self.solo_index())
        self.set_play_icon()

    def toggle_play(self):
        if self.player.stream:
            self.restart.stop()
            self.player.stop()
            self.set_play_icon()
        else:self.play()

    def stopped(self):
        self.restart.stop()
        self.set_play_icon()
        if self.playback_error:return
        if self.scene and (self.repeat.isChecked() or self.parent().loop.isChecked()) and self.cursor>=self.duration-.15:
            self.cursor=self.clip['start'] if self.repeat.isChecked() else 0
            self.play()
        elif not self.scene:self.position(0)

    def failed(self,message):
        self.playback_error=True
        self.note.setText('Unable to play. Hover here for details.')
        self.note.setToolTip(message)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Space:self.toggle_play()
        else:super().keyPressEvent(event)

    def done(self,code):
        self.restart.stop()
        if self.scene:
            self.player.position.disconnect(self.position)
            self.player.stopped.disconnect(self.stopped)
            self.player.error.disconnect(self.failed)
            self.player.screen.frameChanged.disconnect(self.picture.draw)
            self.player.set_solo(None)
            if not code:
                for i,eq in self.original.items():self.player.set_eq(i,eq)
            if self.player.stream and self.player.stream.static_reason:
                self.player.play(mixed(self.scene if code else self.parent().p),self.cursor)
        else:self.player.stop()
        super().done(code)


def edit_equalizer(parent,clip,transport,start=0,autoplay=False,*,project=None,index=0):
    if not project or transport.audition.isPlaying():transport.stop()
    dialog=EqualizerDialog(parent,clip,transport.master,start,project=project,index=index,transport=transport)
    if autoplay:dialog.play()
    try:
        if dialog.exec():
            return equalizer.settings(clip.get('eq')) if project else dialog.settings()
    finally:
        dialog.deleteLater()
