"""Frame the outside view through the active camera and preview sky and weather."""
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
from window_framing import Framing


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
    phase=(time/6)%1 if data.weather_animated(room) else 0
    if interior is None:
        ids=np.full((h,w),-1,np.int32)
    else:
        if 'plate' not in interior:
            plate,ids=room_view.draw(room,view,'camera',transparent=True)
            interior.update(plate=plate,ids=ids,visible=bool(np.any(ids==-1)))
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
        self.setWindowTitle('Sky & weather · Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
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
        self.mode.activated.connect(lambda _:self.rebuild(top=True))
        row.addWidget(self.mode)
        self.through=QCheckBox('Show room')
        self.through.setChecked(any(o['kind'] in ('opening','window','glassdoor') for o in room['objects']))
        self.through.setToolTip('Show the view through the windows or hide the room to see the full landscape.')
        self.through.toggled.connect(self.refresh)
        row.addWidget(self.through)
        self.camera=self.room['cameras'][self.room['active']]
        shot=label(self.camera['name'],'muted')
        shot.setTextFormat(Qt.PlainText)
        shot.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        shot.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(shot,1)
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
        self.framing=Framing(sky=True)
        self.framing.load(self.camera)
        self.framing.attach(self.photo,lambda:self.photo.pixmap().size().toTuple())
        self.framing.clicked.connect(self.place)
        self.framing.changed.connect(self.reframe)
        col.addWidget(self.framing)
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

    def reframe(self):
        for key in sky.FRAMING:
            self.camera.pop(key,None)
        self.camera.update(self.framing.settings())
        self.refresh()

    def sky_tip(self):
        if self.mode.currentIndex():
            return
        if self.through.isChecked() and self.interior.get('visible') is False:
            text='This camera sees no outside view. Turn off Show room to see the sky, or choose a different camera in the builder.'
        else:
            text='Drag to move the view. Scroll to zoom. '
            text+=('Click to place the first sun, moon or planet.' if sky.preset(self.room)
                   else 'Choose a sky above to add suns, stars or planets.')
        self.tip.setText(text)

    def select(self,index):
        sky.select(self.room,list(sky.SKIES)[index],self.dims)
        self.seek.setValue(0)
        self.rebuild(top=True)

    def set(self,key,value,reset=False):
        self.room[key]=value
        if key=='weather' and value in data.WEATHER_FIELDS:
            # A newly chosen particle weather starts in motion.
            self.room['weather_loop']=True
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
        if self.through.isChecked() and 'ids' in self.interior:
            ids=self.interior['ids']
            i,j=(min(n-1,int((v+.5)*n)) for n,v in zip(ids.shape,(y,x)))
            if ids[i,j]!=-1:
                return
        self.pause()
        self.seek.setValue(0)
        view=room_view.Projection(self.room,'camera',*self.dims)
        ray=room_outside.sky_ray(self.room,view,x,y)
        self.room.update(sky_azimuth=round(degrees(atan2(ray[0],ray[1]))%360,2),
                         sky_elevation=round(degrees(asin(ray[2]/np.linalg.norm(ray))),2),
                         sky_offset=0.)
        self.rebuild()

    def stars(self,name):
        if name not in sky.STAR_VIEWS:
            return
        sky.find_stars(self.room,name,self.dims)
        self.seek.setValue(0)
        self.rebuild()

    def rebuild(self,top=False):
        self.pause()
        bar=self.scroll.verticalScrollBar()
        pos=0 if top else bar.value()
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
        self.framing.setVisible(not self.mode.currentIndex())
        if self.mode.currentIndex():
            self.photo.setToolTip('')
            if not self.garden:
                from room_garden_ui import Garden
                self.garden=Garden(self)
            self.garden.controls(col,section,add,hint)
            self.finish_panel(panel,col,bar,pos)
            return
        def number(title,key,step,suffix='',digits=2,limits=None,default=None):
            bounds=limits or sky.RANGES[key]
            current=self.room.get(key,default if default is not None else sky.DEFAULTS.get(key))
            w=spin(*bounds,current,step,digits,suffix)
            w.valueChanged.connect(lambda value:self.set(key,value))
            add(title,w)
            return w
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
        self.photo.setCursor(Qt.OpenHandCursor)
        self.sky_tip()
        section('Weather & effects')
        weather=combo(list(data.WEATHER),self.room.get('weather','Clear'))
        weather.activated.connect(lambda i:self.set('weather',data.WEATHER[i],True))
        add('Weather',weather,174)
        level,row=box(True)
        row.addWidget(label('Intensity'))
        slider=QSlider(Qt.Horizontal)
        slider.setAccessibleName('Weather intensity')
        slider.setRange(0,100)
        strength=spin(0,1,self.room.get('intensity',.6),.05)
        strength.setAccessibleName('Intensity')
        strength.setFixedWidth(58)
        slider.setValue(round(100*strength.value()))
        slider.valueChanged.connect(lambda n:strength.setValue(n/100))
        strength.valueChanged.connect(lambda value:slider.setValue(round(value*100)))
        strength.valueChanged.connect(lambda value:self.set('intensity',value))
        row.addWidget(slider,1)
        row.addWidget(strength)
        level.setEnabled(weather.currentText()!='Clear')
        col.addWidget(level)
        if weather.currentText() in data.WEATHER_FIELDS:
            motion=QCheckBox('Animate weather')
            motion.setChecked(data.weather_animated(self.room))
            motion.toggled.connect(lambda enabled:self.set('weather_loop',enabled))
            col.addWidget(motion)
        if spec:
            section('Sky motion')
            speed=number('Sky speed','sky_speed',10,'×',1)
            shortcuts,row=box(True,gap=4,style='rail')
            for name,rate in [('Still',0),('Real time',1),('120×',120),('3600×',3600)]:
                choice=button(name,lambda v=rate:speed.setValue(v),'tab')
                choice.setCheckable(True)
                choice.setChecked(speed.value()==rate)
                choice.clicked.connect(lambda _,b=choice:b.setChecked(True))
                speed.valueChanged.connect(lambda n,v=rate,b=choice:b.setChecked(n==v))
                row.addWidget(choice)
            col.addWidget(shortcuts)
            hint('At 120×, two sky minutes pass each second. At 3600×, an hour passes.')
            section('Atmosphere')
            tint('Zenith','sky_zenith',spec.zenith)
            tint('Horizon','sky_horizon',spec.horizon)
            if self.room['outside'] in ('larches','highlands','dunes','garden','redwoods','snowwood','bellagio'):
                hint('This view shows little sky. Try Hebrides lighthouse or Starlit Rockies.')
            section('Orientation')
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
        else:
            section('Original sky')
            hint('For open skies, try Hebrides lighthouse, Starlit Rockies or Milky Way arch. Tree cover limits how much sky you can see.')
        section('Window framing')
        hint('Zoom and position affect only this camera. The landscape, sky and stars move together. Weather and sky presets apply to the whole room.')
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
        # The next drag can arrive while the previous frame is still drawing.
        snapshot['cameras']=[c.copy() for c in self.room['cameras']]
        if self.room.get('garden'):
            snapshot['garden']=[item.copy() for item in self.room['garden']]
        self.pending=(snapshot,*self.dims,t)
        self.pump()

    def pump(self):
        if not self.job and self.pending:
            args,self.pending=self.pending,None
            room=args[0]
            lighting=(room['outside'],room.get('weather'),data.weather_light(room),sky.palette(room))
            if self.interior.get('lighting')!=lighting:
                self.interior=dict(lighting=lighting)
            interior=self.interior if self.through.isChecked() else None
            self.job=Job(lambda job:preview(*args,interior=interior)).start(self.arrived,self.failed)

    @Slot(object)
    def arrived(self,image):
        self.job=None
        self.image=image
        self.sky_tip()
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
