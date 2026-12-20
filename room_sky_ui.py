"""Preview the outdoor view through the active lens, independently of room geometry."""
from copy import deepcopy
from math import asin, atan2, degrees
from time import monotonic

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QDialog, QLabel, QScrollArea,
                               QSizePolicy, QSlider, QVBoxLayout)

import room_data as data
import room_look
import room_outside
import room_sky as sky
import room_view
from style import Job, box, button, combo, label, spin


class _Landscape(QLabel):
    placed = Signal(float,float)
    scaled = Signal(float)

    def wheelEvent(self,event):
        self.scaled.emit(event.angleDelta().y()/120)

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton and self.pixmap() and not self.pixmap().isNull():
            size=self.pixmap().size()
            x=(event.position().x()-self.width()/2)/size.width()
            y=(event.position().y()-self.height()/2)/size.height()
            if max(abs(x),abs(y))<=.5:
                self.placed.emit(x,y)


def preview(room,w,h,time,interior=None):
    view=room_view.Projection(room,'camera',w,h)
    image=QImage(w,h,QImage.Format_RGB32)
    phase=(time/6)%1 if room.get('weather_loop') else 0
    if interior is None:
        ids=np.full((h,w),-1,np.int32)
    else:
        if 'plate' not in interior:
            plate,ids=room_view.draw(room,view,'camera',transparent=True)
            interior.update(plate=plate,ids=ids)
        ids=interior['ids']
    room_outside.fill(image,room,view,ids,room_view._renderer(),
                      phase=phase,elapsed=time)
    if interior is not None:
        with QPainter(image) as painter:
            painter.drawImage(0,0,interior['plate'])
    return room_look.grade(image,room)


class SkyDialog(QDialog):
    def __init__(self,parent,room,dimensions,duration,garden=False):
        super().__init__(parent)
        self.room=deepcopy(room)
        self.duration=duration
        scale=720/max(dimensions)
        self.dims=tuple(max(1,round(x*scale)) for x in dimensions)
        self.setWindowTitle('Sky & motion · Embercut')
        self.resize(1120,694)
        self.setMinimumSize(820,530)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(18,14,18,16)
        layout.setSpacing(12)
        header,row=box(True)
        layout.addWidget(header)
        self.interior={}
        self.garden=None
        self.mode=combo(['Sky & weather','Plants & wildlife'])
        self.mode.setAccessibleName('Outdoor controls')
        self.mode.setMinimumWidth(216)
        self.mode.setCurrentIndex(int(garden))
        self.mode.activated.connect(lambda _:self.rebuild())
        row.addWidget(self.mode)
        row.addStretch()
        row.addWidget(button('Cancel',self.reject,'flat'))
        row.addWidget(button('Apply to room',self.accept,'accent'))
        content,panels=box(True,gap=16)
        layout.addWidget(content,1)
        left,col=box(False,gap=10)
        panels.addWidget(left,1)
        controls,row=box(True,gap=10)
        col.addWidget(controls)
        self.landscape=combo(list(data.VIEWS.values()),data.VIEWS[room['outside']])
        self.landscape.setAccessibleName('Landscape')
        self.landscape.activated.connect(lambda i:self.set('outside',list(data.VIEWS)[i],True))
        self.preset=combo(list(sky.SKIES),room.get('sky',sky.ORIGINAL))
        self.preset.setAccessibleName('Sky preset')
        self.preset.activated.connect(self.select)
        row.addWidget(label('View','muted'))
        row.addWidget(self.landscape,1)
        row.addWidget(label('Sky','muted'))
        row.addWidget(self.preset,1)
        self.photo=_Landscape('Preparing view…')
        self.photo.setAccessibleName('Outdoor preview')
        self.photo.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.photo.setAlignment(Qt.AlignCenter)
        self.photo.setStyleSheet('background:#121418;border-radius:6px')
        self.photo.placed.connect(self.place)
        self.photo.scaled.connect(self.resize_layer)
        col.addWidget(self.photo,1)
        self.tip=label('','hint')
        self.tip.setWordWrap(True)
        col.addWidget(self.tip)
        strip,row=box(True,gap=10)
        col.addWidget(strip)
        self.play=button('Play',self.toggle,'ai')
        self.play.setMinimumWidth(72)
        row.addWidget(self.play)
        self.seek=QSlider(Qt.Horizontal)
        self.seek.setAccessibleName('Preview time')
        self.seek.setRange(0,max(1,round(duration*1000)))
        self.seek.valueChanged.connect(self.refresh)
        self.seek.sliderPressed.connect(self.pause)
        row.addWidget(self.seek,1)
        self.clock=label('','muted')
        row.addWidget(self.clock)
        self.timer=QTimer(self,interval=42)
        self.timer.timeout.connect(self.tick)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFixedWidth(314)
        panels.addWidget(self.scroll)
        self.job=self.pending=self.image=None
        self.rebuild()

    def resize_layer(self,ticks):
        if self.mode.currentIndex() and self.garden:
            self.garden.resize(ticks)

    def select(self,index):
        self.interior={}
        sky.select(self.room,list(sky.SKIES)[index])
        self.seek.setValue(0)
        self.rebuild()

    def set(self,key,value,reset=False):
        self.interior={}
        self.room[key]=value
        if reset:
            self.rebuild()
        else:
            self.refresh()

    def place(self,x,y):
        if self.mode.currentIndex():
            self.garden.place(x,y)
            return
        if not sky.preset(self.room):
            return
        self.pause()
        self.seek.setValue(0)
        view=room_view.Projection(self.room,'camera',*self.dims)
        ray=view.front+(x*view.w*view.right-y*view.h*view.up)/view.scale
        self.room.update(sky_azimuth=round(degrees(atan2(ray[0],ray[1]))%360,2),
                         sky_elevation=round(degrees(asin(ray[2]/np.linalg.norm(ray))),2),
                         sky_offset=0.)
        self.rebuild()

    def stars(self,name):
        if name not in sky.STAR_VIEWS:
            return
        sky.find_stars(self.room,name)
        self.seek.setValue(0)
        self.rebuild()

    def rebuild(self):
        self.pause()
        bar=self.scroll.verticalScrollBar()
        pos=bar.value()
        panel,col=box(False,(10,6,10,12),8,'panel')
        def section(title):
            col.addSpacing(3)
            col.addWidget(label(title.upper(),'section'))
        def add(title,widget,width=136):
            line,row=box(True)
            row.addWidget(label(title),1)
            widget.setAccessibleName(title)
            widget.setFixedWidth(width)
            row.addWidget(widget)
            col.addWidget(line)
        def hint(text):
            note=label(text,'hint')
            note.setWordWrap(True)
            col.addWidget(note)
        if self.mode.currentIndex():
            if not self.garden:
                from room_garden_ui import Garden
                self.garden=Garden(self)
            self.garden.controls(col,section,add,hint)
            self.finish_panel(panel,col,bar,pos)
            return
        # Lighting on the interior plate can change with sky and weather edits.
        self.interior={}
        def number(title,key,step,suffix='',digits=2,limits=None,default=None):
            bounds=limits or sky.RANGES[key]
            current=self.room.get(key,default if default is not None else sky.DEFAULTS.get(key))
            w=spin(*bounds,current,step,digits,suffix)
            w.valueChanged.connect(lambda value:self.set(key,value))
            add(title,w)
        def tint(title,key,default):
            color=self.room.get(key,default)
            def pick():
                chosen=QColorDialog.getColor(QColor(color),self,title)
                if chosen.isValid():
                    self.set(key,chosen.name(),True)
            w=button(color.upper(),pick)
            fg='#141414' if QColor(color).lightnessF()>.54 else 'white'
            w.setStyleSheet(f'background:{color};color:{fg}')
            add(title,w)
        spec=sky.preset(self.room)
        self.photo.setCursor(Qt.CrossCursor if spec else Qt.ArrowCursor)
        self.tip.setText('Click the sky to set the starting position. The preview uses the active camera without the room.' if spec
                         else 'Choose a sky to replace the one in the landscape. Select Original to restore it.')
        if spec and self.room['outside'] in ('larches','highlands','dunes','garden','redwoods','snowwood','bellagio'):
            self.tip.setText('This landscape shows little sky. Try Hebrides lighthouse or Starlit Rockies. Click the sky to place the first disc.')
        if spec:
            section('Sky motion')
            number('Sky speed','sky_speed',10,'×',1)
            hint('Use 1× for real time, 120× for two sky minutes per second or 0× for a still sky.')
            number('Latitude','sky_latitude',1,'°')
            number('North bearing','sky_north',5,'°')
            if not spec.day:
                section('Star field')
                stars=combo(['Find in sky…',*sky.STAR_VIEWS])
                stars.setAccessibleName('Find constellation')
                stars.textActivated.connect(self.stars)
                col.addWidget(stars)
                number('Sidereal time','sidereal_time',.25,' h')
                number('Star brightness','star_light',.1,'×')
                hint('Finding a group sets latitude, north and sidereal time to bring it into view. Aim high to clear the terrain.')
            section('Suns' if spec.day else 'Moons & planets')
            choices=combo(['1','2','3'],str(self.room.get('sky_count',len(spec.bodies))))
            choices.activated.connect(lambda i:self.set('sky_count',i+1,True))
            add('Count',choices)
            number('Azimuth','sky_azimuth',1,'°')
            number('Elevation','sky_elevation',1,'°')
            if not spec.day:
                number('Moon phase','moon_phase',.05)
                hint('0 is new, 0.5 is full and 1 completes the lunar cycle.')
            for i,(color,distance) in enumerate(sky.bodies(self.room)):
                name='Sun' if spec.day else 'Planet' if i==0 and spec.variant==2 else 'Moon'
                tint(f'{name} {i+1} color',f'sky_color{i}',color)
                number(f'{name} {i+1} distance',f'sky_distance{i}',.025,'×',3,(.025,10),distance)
            hint('1× gives the apparent size seen from Earth. Smaller distances make larger discs.')
            section('Atmosphere')
            tint('Zenith','sky_zenith',spec.zenith)
            tint('Horizon','sky_horizon',spec.horizon)
        else:
            section('Original sky')
            hint('For open skies, try Hebrides lighthouse, Starlit Rockies or Milky Way arch. Tree cover limits how much sky you can see.')
        section('Weather')
        weather=combo(list(data.WEATHER),self.room.get('weather','Clear'))
        weather.activated.connect(lambda i:self.set('weather',data.WEATHER[i],True))
        add('Weather',weather,164)
        number('Intensity','intensity',.05,limits=(0,1),default=.6)
        if self.room.get('weather') in data.WEATHER_FIELDS:
            motion=QCheckBox('Animate weather')
            motion.setChecked(self.room.get('weather_loop',False))
            motion.toggled.connect(lambda enabled:self.set('weather_loop',enabled))
            col.addWidget(motion)
        self.finish_panel(panel,col,bar,pos)

    def finish_panel(self,panel,col,bar,pos):
        col.addStretch()
        # A combo inside this panel may still be emitting its activated signal.
        previous=self.scroll.takeWidget()
        if previous:
            previous.deleteLater()
        self.scroll.setWidget(panel)
        bar.setValue(pos)
        self.refresh()

    def toggle(self):
        if self.timer.isActive():
            self.pause()
        else:
            self.start=monotonic()-(self.seek.value()/1000)%self.duration
            self.play.setText('Pause')
            self.timer.start()

    def pause(self):
        self.timer.stop()
        self.play.setText('Play')

    def tick(self):
        self.seek.setValue(round((monotonic()-self.start)%self.duration*1000))

    def refresh(self):
        t=self.seek.value()/1000
        self.clock.setText(f'{t:.1f} / {self.duration:g} s')
        animated=data.outdoor_motion(self.room)
        if not animated:
            self.pause()
        self.play.setEnabled(animated)
        self.seek.setEnabled(animated)
        snapshot=self.room.copy()
        if self.room.get('garden'):
            snapshot['garden']=[item.copy() for item in self.room['garden']]
        self.pending=(snapshot,*self.dims,t)
        self.pump()

    def pump(self):
        if not self.job and self.pending:
            args,self.pending=self.pending,None
            interior=self.interior if self.mode.currentIndex() and self.garden.through else None
            self.job=Job(lambda job:preview(*args,interior=interior)).start(self.arrived,self.failed)

    @Slot(object)
    def arrived(self,image):
        self.job=None
        self.image=image
        self.show_image()
        self.pump()

    @Slot(str)
    def failed(self,message):
        self.job=None
        self.pause()
        self.photo.setText(message)
        self.pump()

    def show_image(self):
        if self.image:
            self.photo.setPixmap(QPixmap.fromImage(self.image).scaled(
                self.photo.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'image'):
            self.show_image()

    def done(self,result):
        self.pause()
        self.pending=None
        super().done(result)
