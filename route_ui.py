"""Waypoint editor for animal motion in the timeline and outside subscenes."""
from copy import deepcopy
from math import hypot
import time
from PySide6.QtCore import Qt,QPointF,QRectF,QTimer
from PySide6.QtGui import QPainter,QPen,QColor,QImage
from PySide6.QtWidgets import (QWidget,QDialog,QHBoxLayout,QVBoxLayout,QSlider,
        QCheckBox,QListWidget,QFormLayout,QSizePolicy)
import animal_routes as routes
import nature
import style
import util
from player import _StillCache,_snapshot
from object_pick import alpha,geometry


class RouteCanvas(QWidget):
    def __init__(self,editor):
        super().__init__()
        self.ed=editor
        self.background=QImage()
        self.drag=None
        self.setMinimumSize(430,275)
        self.setCursor(Qt.CrossCursor)
        self.setToolTip('Drag a point to reshape the path. Double-click to insert a waypoint on the nearest segment.')

    def frame(self):
        width=min(self.width()*.77,self.height()*.87*self.ed.aspect)
        rect=QRectF(0,0,width,width/self.ed.aspect)
        rect.moveCenter(self.rect().center())
        return rect

    def point(self,pos):
        r=self.frame()
        return [min(1.5,max(-.5,v)) for v in ((pos.x()-r.x())/r.width(),(pos.y()-r.y())/r.height())]

    def pixel(self,x,y):
        r=self.frame()
        return QPointF(r.x()+r.width()*x,r.y()+r.height()*y)

    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        for i in reversed(range(len(self.ed.points))):
            x,y,_=self.ed.points[i]
            if (self.pixel(x,y)-e.position()).manhattanLength()<=19:
                self.drag=i
                self.ed.pick(i)
                return

    def mouseMoveEvent(self,e):
        if self.drag is None:return
        self.ed.points[self.drag][:2]=self.point(e.position())
        self.ed.sync()

    def mouseReleaseEvent(self,e):
        self.drag=None

    def mouseDoubleClickEvent(self,e):
        self.drag=None
        if e.button()!=Qt.LeftButton:return
        x,y=self.point(e.position())
        best=(float('inf'),0,0.)
        for i,(a,b) in enumerate(zip(self.ed.points,self.ed.points[1:])):
            u,v=b[0]-a[0],b[1]-a[1]
            t=min(1.,max(0.,((x-a[0])*u+(y-a[1])*v)/max(1e-10,u*u+v*v)))
            best=min(best,(hypot(x-a[0]-t*u,y-a[1]-t*v),i,a[2]+(b[2]-a[2])*t))
        _,i,size=best
        self.ed.insert(i+1,[x,y,size])

    def paintEvent(self,event):
        editor=self.ed
        c=editor.c
        t=editor.seconds()
        rect=self.frame()
        size=rect.size().toSize()
        if self.background.isNull():
            image=QImage(size,QImage.Format_ARGB32_Premultiplied)
            image.fill(QColor('#252930'))
        else:
            image=self.background.scaled(size,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        art=nature.lit(c,t,256)
        tx,bounds=geometry(c,t,QRectF(image.rect()),art.size())
        nature.draw(image,c,editor.base,tx,bounds,art,alpha(c,t),t)
        with QPainter(self) as brush:
            brush.fillRect(self.rect(),QColor('#101115'))
            brush.setRenderHint(QPainter.Antialiasing)
            brush.drawImage(rect,image)
            brush.setPen(QPen(QColor('#888e98'),1,Qt.DashLine))
            brush.drawRect(rect)
            if not editor.guide.isChecked():return
            line=routes.knots(editor.track,editor.aspect)[0]
            for color,width in (('#252023',4),('#ffc58c',2)):
                brush.setPen(QPen(QColor(color),width))
                for a,b in zip(line,line[1:]):
                    brush.drawLine(self.pixel(a[1],a[2]),self.pixel(b[1],b[2]))
            for i,(x,y,scale) in enumerate(editor.points):
                pos=self.pixel(x,y)
                brush.setPen(QPen(QColor('#ffbc84'),2))
                brush.setBrush(QColor('#ffc089' if i==editor.idx else '#1b1d21'))
                brush.drawEllipse(pos,10,10)
                brush.setPen(QColor('#15171a' if i==editor.idx else '#fff0de'))
                brush.drawText(QRectF(pos.x()-11,pos.y()-11,22,22),Qt.AlignCenter,str(i+1))
            x,y=tx.map(QPointF(0,0)).toTuple()
            brush.setPen(QPen(QColor('#ffffff'),1.5))
            brush.setBrush(Qt.NoBrush)
            brush.drawEllipse(QPointF(x+rect.left(),y+rect.top()),4,4)


class RouteDialog(QDialog):
    def __init__(self,parent,project,index,seconds):
        super().__init__(parent)
        self.setWindowTitle('Animal path  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.resize(1120,690)
        self.c=c=deepcopy(project['clips'][index])
        self.aspect=project['width']/project['height']
        self.fps=project['fps']
        self.start=c['start']
        self.duration=c['duration']
        self.phase=c.get('phase',0)
        self.idx=0
        self.timer=QTimer(self,interval=33)
        self.timer.timeout.connect(self.tick)
        self.closing=False
        self.track=c.get('animal_path') or routes.preset(c,self.aspect,'Wander')
        self.track['aspect']=self.aspect
        c['animal_path']=self.track
        self.points=self.track['points']
        self.base=nature.picture(project,max(self.start,min(seconds,self.start+self.duration-1/self.fps)))
        root=QVBoxLayout(self)
        root.setContentsMargins(16,14,16,14)
        header=QHBoxLayout()
        root.addLayout(header)
        header.addWidget(style.label('Animal path','head'))
        header.addWidget(style.label(c['name'],'hint'))
        header.addStretch()
        header.addWidget(style.label('Start with','hint'))
        self.preset=style.combo(['Custom route',*routes.PRESETS])
        self.preset.setMinimumWidth(176)
        self.preset.activated.connect(self.choose)
        self.preset.setCurrentIndex(0 if project['clips'][index].get('animal_path') else 1)
        header.addWidget(self.preset)
        body=QHBoxLayout()
        root.addLayout(body,1)
        stage,left=style.box(gap=8)
        body.addWidget(stage,1)
        self.canvas=RouteCanvas(self)
        left.addWidget(self.canvas,1)
        controls=QHBoxLayout()
        left.addLayout(controls)
        self.play=style.button('Play',self.toggle,'ai','play')
        self.play.setShortcut('Space')
        controls.addWidget(self.play)
        self.slider=QSlider(Qt.Horizontal)
        self.slider.setRange(0,max(1,round(self.duration*self.fps)-1))
        self.slider.setValue(round((seconds-self.start)*self.fps))
        self.slider.valueChanged.connect(self.update_frame)
        self.slider.sliderPressed.connect(self.stop)
        controls.addWidget(self.slider,1)
        self.clock=style.label('','time')
        controls.addWidget(self.clock)
        self.guide=QCheckBox('Show path')
        self.guide.setChecked(True)
        self.guide.toggled.connect(self.canvas.update)
        controls.addWidget(self.guide)
        panel,right=style.box(margin=12,gap=7,style='panel')
        panel.setFixedWidth(258)
        body.addWidget(panel)
        right.addWidget(style.label('WAYPOINTS','section'))
        self.list=QListWidget()
        self.list.setMinimumHeight(74)
        self.list.currentRowChanged.connect(self.pick)
        right.addWidget(self.list,1)
        actions=QHBoxLayout()
        right.addLayout(actions)
        self.plus=style.button('Insert',self.midpoint,'flat','plus')
        self.minus=style.tool('bin','Remove selected point',self.remove)
        for widget in (self.plus,self.minus,style.button('Reverse',self.reverse,'flat')):actions.addWidget(widget)
        self.xyz=[]
        form=QFormLayout()
        right.addLayout(form)
        for n,title in enumerate(('Horizontal','Ground level','Size')):
            field=style.spin(1 if n==2 else -50,200 if n==2 else 150,100,1,1,'%')
            field.setAccessibleName(title)
            field.valueChanged.connect(lambda value,axis=n:self.set_axis(axis,value))
            form.addRow(title,field)
            self.xyz.append(field)
        right.addWidget(style.line())
        right.addWidget(style.label('MOVEMENT','section'))
        form=QFormLayout()
        right.addLayout(form)
        self.length=style.spin(.001,max(self.phase+self.duration,self.track['duration']),self.track['duration'],.25,3,' s')
        self.length.valueChanged.connect(lambda value:self.set_field('duration',value))
        self.pace=style.spin(20,400,self.track['pace']*100,5,0,'%')
        self.pace.valueChanged.connect(lambda value:self.set_field('pace',value/100))
        self.end=style.combo(routes.FINISH,self.track['finish'])
        self.end.currentTextChanged.connect(lambda value:self.set_field('finish',value))
        form.addRow('Travel time',self.length)
        form.addRow('Stride rate',self.pace)
        form.addRow('At the end',self.end)
        self.smooth=QCheckBox('Round corners')
        self.smooth.setChecked(self.track['smooth'])
        self.smooth.toggled.connect(lambda v:self.set_field('smooth',v))
        right.addWidget(self.smooth)
        footer=QHBoxLayout()
        root.addLayout(footer)
        self.hint=style.label('Drag points to set the ground path. Double-click to insert. Use the side margins to enter or exit.','hint')
        self.hint.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.hint.setWordWrap(True)
        footer.addWidget(self.hint,1)
        if project['clips'][index].get('animal_path'):
            footer.addWidget(style.button('Remove path',self.clear,'flat'))
        footer.addWidget(style.button('Cancel',self.reject))
        footer.addWidget(style.button('Apply path',self.accept,'accent'))
        self.relist()
        self.update_frame()
        self.cleared=False
        # One background frame keeps dragging independent of FFmpeg. Play scene previews the complete composite.
        view=_snapshot(util.mixed(project))
        if nature.outside(c):
            view['clips']=[dict(self.base,zoom=1.,motion='None',keyframes={},framing=None)] if self.base else []
            if self.base:view['clips'][0].pop('framing')
        else:
            view['clips'][index]=dict(view['clips'][index],hidden=True)
        view['clips']=[part for part in view['clips'] if not part.get('layer') or part.get('path')]
        t=self.seconds()
        def done(image):
            if self.closing or not image:return
            self.canvas.background=image
            self.canvas.update()
        self.job=style.Job(lambda task:_StillCache().read(task,view,t) if view['clips'] else None)
        self.job.start(done,lambda _:None)

    def seconds(self):return self.start+self.slider.value()/self.fps

    def set_field(self,name,value):
        self.track[name]=value
        self.canvas.update()

    def update_frame(self):
        self.clock.setText(style.stamp(self.seconds(),self.fps))
        self.canvas.update()

    def choose(self,index):
        if not index:return
        self.stop()
        self.track=routes.preset(self.c,self.aspect,routes.PRESETS[index-1])
        self.track['aspect']=self.aspect
        self.c['animal_path']=self.track
        self.points=self.track['points']
        self.idx=0
        self.length.setValue(self.track['duration'])
        self.end.setCurrentText(self.track['finish'])
        self.pace.setValue(100)
        self.smooth.setChecked(True)
        self.slider.setValue(0)
        self.relist()

    def pick(self,i):
        if not 0<=i<len(self.points):return
        self.idx=i
        self.sync()

    def sync(self):
        self.list.blockSignals(True)
        self.list.setCurrentRow(self.idx)
        for i,(x,y,scale) in enumerate(self.points):
            self.list.item(i).setText(f'{i+1:02}     {x*100:5.1f}   /   {y*100:5.1f}      ·   {scale*100:.0f}%')
        self.list.blockSignals(False)
        for widget,v in zip(self.xyz,self.points[self.idx]):
            widget.blockSignals(True)
            widget.setValue(v*100)
            widget.blockSignals(False)
        self.canvas.update()

    def relist(self):
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems(['']*len(self.points))
        self.list.blockSignals(False)
        self.minus.setEnabled(len(self.points)>2)
        self.plus.setEnabled(len(self.points)<14)
        self.sync()

    def set_axis(self,axis,value):
        self.points[self.idx][axis]=value/100
        self.sync()

    def insert(self,i,point):
        if len(self.points)>=14:return
        self.points.insert(i,point)
        self.idx=i
        self.relist()

    def midpoint(self):
        i=min(self.idx,len(self.points)-2)
        self.insert(i+1,[(a+b)*.5 for a,b in zip(self.points[i],self.points[i+1])])

    def reverse(self):
        self.points.reverse()
        self.idx=len(self.points)-1-self.idx
        self.sync()

    def remove(self):
        if len(self.points)>2:
            self.points.pop(self.idx)
            self.idx=min(self.idx,len(self.points)-1)
            self.relist()

    def tick(self):
        pos=self.origin+round((time.monotonic()-self.wall)*self.fps)
        if pos>self.slider.maximum():
            self.stop()
            pos=self.slider.maximum()
        self.slider.setValue(pos)

    def stop(self):
        self.timer.stop()
        self.play.setText('Play')
        self.play.setIcon(style.icon('play',style.ACCENT))

    def toggle(self):
        if self.timer.isActive():return self.stop()
        if self.slider.value()>=self.slider.maximum():self.slider.setValue(0)
        self.origin=self.slider.value()
        self.wall=time.monotonic()
        self.play.setText('Pause')
        self.play.setIcon(style.icon('pause',style.ACCENT))
        self.timer.start()

    def clear(self):
        self.cleared=True
        self.accept()

    def apply(self,c):
        if self.cleared:c.pop('animal_path',None)
        else:c['animal_path']=deepcopy(self.track)

    def done(self,result):
        self.closing=True
        self.timer.stop()
        self.job.cancel=True
        super().done(result)
