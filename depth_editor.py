"""Per-shot foreground mattes. All authoring coordinates are relative to the camera plate."""
from copy import deepcopy
from uuid import uuid4
import time
from PySide6.QtCore import Qt,QRectF,QPointF,QTimer
from PySide6.QtGui import (QPainter,QPen,QColor,QPolygonF,QImage,QPainterPath,
                           QPainterPathStroker)
from PySide6.QtWidgets import (QDialog,QWidget,QHBoxLayout,QVBoxLayout,QListWidget,
    QListWidgetItem,QLineEdit,QSlider,QCheckBox,QMessageBox,QSizePolicy)
import style
import nature
import occlusion
from layers import row
from scene_overlay import paint_layers


def region(n):
    return dict(id=uuid4().hex,name=f'Foreground {n}',polygons=[],holes=[],feather=1.8,
                ground=None,enabled=True)


class Surface(QWidget):
    def __init__(self,ed):
        super().__init__()
        self.ed=ed
        self.path=[]
        self.drag=None
        self.setMinimumSize(420,260)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.hover=None
        self.setFocusPolicy(Qt.StrongFocus)

    def frame(self):
        r=QRectF(self.rect())
        r.setSize(self.ed.frame.size().scaled(self.size(),Qt.KeepAspectRatio).toSizeF())
        r.moveCenter(self.rect().center())
        return r

    def point(self,p):
        r=self.frame()
        return [min(1.,max(0.,u)) for u in ((p.x()-r.x())/r.width(),(p.y()-r.y())/r.height())]

    def xy(self,p):
        r=self.frame()
        return QPointF(r.left()+p[0]*r.width(),r.top()+p[1]*r.height())

    def nearest(self,pos):
        best=(12.,None)
        for shape in self.ed.current['polygons']+self.ed.current['holes']:
            for i,v in enumerate(shape):
                dist=(self.xy(v)-pos).manhattanLength()
                if dist<best[0]:best=(dist,(shape,i))
        return best[1]

    def reset(self):
        self.path=[]
        self.drag=None
        self.update()

    def finish(self):
        if not self.path:return
        mode=self.ed.mode.currentText()
        points=self.path
        if mode in ('Brush','Eraser'):
            # Stroke in viewer pixels before returning to normalized coordinates.
            pen=QPainterPathStroker()
            pen.setWidth(self.ed.brush_size.value())
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            stroke=QPainterPath(self.xy(points[0]))
            for p in points[1:]:stroke.lineTo(self.xy(p))
            if len(points)==1:stroke.lineTo(self.xy(points[0])+QPointF(.1,0))
            poly=pen.createStroke(stroke).simplified().toFillPolygon()
            points=[self.point(p) for p in poly]
            if len(points)>480:points=points[::1+len(points)//480]
        elif mode=='Rectangle' and len(points)>1:
            (x,y),(u,v)=points[0],points[-1]
            points=[[x,y],[u,y],[u,v],[x,v]]
        if len(points)>=3:
            self.ed.add_polygon(points,mode in ('Eraser','Cut out'))
        self.reset()

    def mousePressEvent(self,e):
        self.ed.pause()
        self.setFocus()
        pos=e.position()
        if not self.frame().contains(pos):return
        mode=self.ed.mode.currentText()
        self.ed.overlay.setChecked(True)
        if e.button()==Qt.RightButton:
            if self.path:self.path.pop()
            elif mode=='Edit points' and (target:=self.nearest(pos)):
                shape,i=target
                if len(shape)>3:
                    self.ed.checkpoint()
                    shape.pop(i)
            self.update()
            return
        if mode=='Edit points':
            self.drag=self.nearest(pos)
            if self.drag:self.ed.checkpoint()
        elif mode in ('Brush','Eraser','Rectangle'):
            self.path=[self.point(pos)]
        elif len(self.path)>2 and (self.xy(self.path[0])-pos).manhattanLength()<13:
            self.finish()
        else:
            self.path.append(self.point(pos))
        self.update()

    def mouseMoveEvent(self,e):
        pos=e.position()
        mode=self.ed.mode.currentText()
        self.hover=pos
        if self.drag:
            shape,i=self.drag
            shape[i]=self.point(pos)
        elif self.path and e.buttons()&Qt.LeftButton and mode in ('Brush','Eraser','Rectangle'):
            if (self.xy(self.path[-1])-pos).manhattanLength()>2:
                self.path.append(self.point(pos))
        if self.drag or self.path or mode in ('Brush','Eraser'):self.update()

    def mouseReleaseEvent(self,e):
        self.drag=None
        if self.ed.mode.currentText() in ('Brush','Eraser','Rectangle') and self.path:
            self.path.append(self.point(e.position()))
            self.finish()

    def mouseDoubleClickEvent(self,e):
        if self.ed.mode.currentText()=='Edit points':
            # Insert on the closest edge, keeping winding and holes intact.
            nearest=18.
            best=None
            for shape in self.ed.current['polygons']+self.ed.current['holes']:
                for i,b in enumerate(shape):
                    a=self.xy(shape[i-1])
                    v=self.xy(b)-a
                    u=e.position()-a
                    t=max(0.,min(1.,QPointF.dotProduct(v,u)/max(.001,QPointF.dotProduct(v,v))))
                    distance=(u-v*t).manhattanLength()
                    if distance<nearest:best=(shape,i);nearest=distance
            if best and len(best[0])<occlusion.MAX_POINTS:
                self.ed.checkpoint()
                best[0].insert(best[1],self.point(e.position()))
                self.update()
        else:self.finish()

    def paintEvent(self,event):
        ed=self.ed
        r=self.frame()
        t=ed.seconds()
        size=r.size().toSize()
        frame=ed.frame.scaled(size,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        # Paint object pixels before the editing tint. The window and all other
        # masks remain active, including when the guides are hidden.
        base=dict(ed.base,foreground_masks=ed.regions)
        try:
            frame=paint_layers(frame,ed.layers,t,ed.wind,base,prepared=True)
        except (OSError,RuntimeError,ValueError,KeyError):
            pass
        with QPainter(self) as brush:
            brush.fillRect(self.rect(),QColor('#0e0f12'))
            brush.drawImage(r,frame)
            if not ed.overlay.isChecked():return
            brush.setRenderHint(QPainter.Antialiasing)
            brush.setClipRect(r)
            reg=ed.current
            if reg['polygons']:
                tint=occlusion.mask(reg,size.width(),size.height()).copy()
                with QPainter(tint) as p:
                    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
                    p.fillRect(tint.rect(),QColor(89,211,202,86))
                brush.drawImage(r,tint)
            for key,color in [('polygons','#7eeee2'),('holes','#ffb880')]:
                brush.setPen(QPen(QColor(color),1.2))
                for shape in reg[key]:
                    path=QPolygonF([self.xy(pt) for pt in shape])
                    brush.drawPolygon(path)
                    if ed.mode.currentText()=='Edit points':
                        for pos in path:brush.drawEllipse(pos,3,3)
            if reg['ground'] is not None:
                brush.setPen(QPen(QColor('#ffb880'),1.6,Qt.DashLine))
                brush.drawLine(self.xy([0,reg['ground']]),self.xy([1,reg['ground']]))
            mode=ed.mode.currentText()
            brush.setPen(QPen(QColor('#ffe0b0'),2))
            if mode in ('Brush','Eraser') and self.hover is not None:
                brush.drawEllipse(self.hover,ed.brush_size.value()/2,ed.brush_size.value()/2)
            if self.path:
                a=self.xy(self.path[0])
                if mode=='Rectangle':brush.drawRect(QRectF(a,self.xy(self.path[-1])).normalized())
                else:
                    if mode in ('Brush','Eraser'):
                        brush.setPen(QPen(QColor(255,195,150,128),ed.brush_size.value(),Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
                    points=[self.xy(p) for p in self.path]
                    if self.hover is not None:points.append(self.hover)
                    brush.drawPolyline(QPolygonF(points))
                    brush.drawEllipse(a,4,4)


class DepthDialog(QDialog):
    def __init__(self,parent,source=None):
        super().__init__(parent)
        self.setWindowTitle('Foreground & depth  ·  Embercut')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.resize(1200,740)
        if source is None:
            source=(parent.canvas.frame,parent.base[0],parent.layers,parent.project,
                    parent.first,parent.last_frame,parent.seconds)
        frame,self.base,layers,project,first,last,t=source
        self.frame=frame.copy()
        self.wind=project.get('wind')
        self.layers=deepcopy(layers)
        self.regions=[{**region(i+1),**deepcopy(r)} for i,r in enumerate(self.base.get('foreground_masks',()))] or [region(1)]
        self.idx=0
        self.history=[]
        self.loading=False
        self.fps=project['fps']
        self.timer=QTimer(self,interval=33)
        self.timer.timeout.connect(self.tick)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(14,12,14,12)
        self.mode=style.combo(['Outline','Rectangle','Brush','Cut out','Eraser','Edit points'])
        self.mode.setMinimumWidth(145)
        self.brush_size=style.spin(2,180,24,2,0,' px')
        self.brush_size.setAccessibleName('Brush size')
        self.undo=style.tool('undo','Undo mask edit',self.undo_edit)
        self.undo.setEnabled(False)
        self.undo.setShortcut('Ctrl+Z')
        self.view=Surface(self)
        layout.addWidget(row(style.label('Foreground & depth','head'),None,
                        style.button('Trace skyline',self.skyline,'ai','spark'),
                        self.mode,self.brush_size,style.button('Finish outline',self.view.finish,'flat'),
                        self.undo))
        columns=QHBoxLayout()
        layout.addLayout(columns,1)
        body,stage=style.box(gap=7)
        columns.addWidget(body,1)
        stage.addWidget(self.view,1)
        self.play=style.button('Play',self.toggle,'ai','play')
        self.play.setShortcut('Space')
        self.slider=QSlider(Qt.Horizontal)
        self.slider.setRange(first,last)
        self.slider.setValue(round(t*self.fps))
        self.clock=style.label(style.stamp(self.seconds(),self.fps),'time')
        self.slider.valueChanged.connect(self.update_frame)
        self.slider.sliderPressed.connect(self.pause)
        self.overlay=QCheckBox('Show mask')
        self.overlay.setChecked(True)
        self.overlay.toggled.connect(self.view.update)
        stage.addWidget(row(self.play,self.clock,self.slider,self.overlay))
        side,right=style.box(margin=12,gap=7,style='panel')
        side.setFixedWidth(273)
        columns.addWidget(side)
        self.remove=style.tool('bin','Remove mask',self.delete)
        right.addWidget(row(style.label('FOREGROUND MASKS','section'),None,
                         style.tool('plus','Add mask',self.create),self.remove))
        self.list=QListWidget()
        right.addWidget(self.list,1)
        self.list.currentRowChanged.connect(self.pick)
        self.name=QLineEdit()
        self.name.setMaxLength(110)
        self.name.textEdited.connect(self.rename)
        right.addWidget(self.name)
        self.enabled=QCheckBox('Enabled')
        self.enabled.toggled.connect(self.inputs)
        self.soft=style.spin(0,60,1.8,.5,1,' px')
        self.soft.valueChanged.connect(self.inputs)
        right.addWidget(row(self.enabled,None,style.label('Feather','hint'),self.soft))
        self.auto=QCheckBox('Use ground line')
        self.auto.toggled.connect(self.inputs)
        self.ground=style.spin(0,100,75,.5,1,'%')
        self.ground.valueChanged.connect(self.inputs)
        right.addWidget(row(self.auto,None,self.ground))
        tip=style.label('Animals pass behind this shape when their feet are above the line, and in front when below it.','hint')
        tip.setWordWrap(True)
        right.addWidget(tip)
        right.addWidget(style.line())
        right.addWidget(style.label('PASS BEHIND THIS MASK','section'))
        self.actors=QListWidget()
        self.actors.itemChanged.connect(self.assign)
        right.addWidget(self.actors,1)
        self.hint=style.label('','hint')
        self.hint.setWordWrap(True)
        self.hint.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        layout.addWidget(row(self.hint,style.button('Cancel',self.reject,'flat'),
                             style.button('Apply masks',self.accept,'accent')))
        self.mode.currentTextChanged.connect(self.tool)
        self.tool()
        self.populate()

    @property
    def current(self):return self.regions[self.idx]
    def seconds(self):return self.slider.value()/self.fps

    def tool(self):
        self.view.reset()
        name=self.mode.currentText()
        self.brush_size.setVisible(name in ('Brush','Eraser'))
        self.hint.setText({'Outline':'Click around a foreground object. Double-click or click the first point to close.',
             'Cut out':'Outline a transparent gap, then double-click to close it.',
             'Brush':'Paint foreground over a tree trunk, branch or other detail.',
             'Eraser':'Brush away part of the selected mask.',
             'Rectangle':'Drag across a foreground object to cover it.',
             'Edit points':'Drag a point to refine the edge. Double-click an edge to add a point. Right-click a point to remove it.'}[name])

    def checkpoint(self):
        self.history.append((deepcopy(self.regions),self.idx,deepcopy(self.layers)))
        del self.history[:-30]
        self.undo.setEnabled(True)

    def undo_edit(self):
        if not self.history:return
        self.regions,self.idx,self.layers=self.history.pop()
        self.undo.setEnabled(bool(self.history))
        self.populate()

    def add_polygon(self,points,hole=False):
        self.checkpoint()
        if hole and not self.current['polygons']:
            self.hint.setText('Outline the foreground first, then cut holes in it.')
            return
        self.current['holes' if hole else 'polygons'].append(points)
        try:occlusion.validate(dict(self.base,foreground_masks=[self.current]))
        except ValueError as exc:
            self.undo_edit()
            self.hint.setText(str(exc))

    def skyline(self):
        from ridge import trace
        self.pause()
        rect=None
        if nature.masked(self.base):
            import numpy as np
            mask=nature.mask(self.base,self.frame.width(),self.frame.height())
            a=np.frombuffer(mask.constBits(),dtype=np.uint8).reshape(mask.height(),mask.width(),4)[:,:,3]
            y,x=np.nonzero(a>100)
            if len(x):rect=(float(x.min()/mask.width()),float(y.min()/mask.height()),
                float((x.max()-x.min()+1)/mask.width()),float((y.max()-y.min()+1)/mask.height()))
        try:points=trace(self.frame,rect)
        except (ValueError,RuntimeError) as exc:
            self.hint.setText(str(exc))
            return
        if len(points)<3:
            self.hint.setText('No clear skyline found. Use Outline to draw the ridge.')
            return
        self.add_polygon(points)
        self.mode.setCurrentText('Edit points')
        self.overlay.setChecked(True)
        self.view.update()

    def populate(self):
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems([r['name'] for r in self.regions])
        self.list.setCurrentRow(self.idx)
        self.list.blockSignals(False)
        self.pick(self.idx)

    def pick(self,index):
        if index<0:return
        self.loading=True
        self.idx=index
        r=self.current
        self.name.setText(r['name'])
        self.enabled.setChecked(r['enabled'])
        self.soft.setValue(r['feather'])
        self.auto.setChecked(r['ground'] is not None)
        self.ground.setEnabled(self.auto.isChecked())
        self.ground.setValue(75 if r['ground'] is None else r['ground']*100)
        self.actors.clear()
        for c in self.layers:
            item=QListWidgetItem(c.get('name','Layer'),self.actors)
            item.setCheckState(Qt.Unchecked if r['id'] in c.get('foreground_ignore',()) else Qt.Checked)
        self.view.reset()
        self.loading=False

    def inputs(self):
        if self.loading:return
        self.checkpoint()
        self.ground.setEnabled(self.auto.isChecked())
        self.current.update(enabled=self.enabled.isChecked(),feather=self.soft.value(),
                            ground=self.ground.value()/100 if self.auto.isChecked() else None)
        self.view.update()

    def assign(self,item):
        if self.loading:return
        self.checkpoint()
        c=self.layers[self.actors.row(item)]
        ignore=set(c.get('foreground_ignore',()))
        if item.checkState()==Qt.Checked:ignore.discard(self.current['id'])
        else:ignore.add(self.current['id'])
        c['foreground_ignore']=sorted(ignore)
        self.view.update()

    def rename(self,value):
        self.current['name']=value.strip() or 'Foreground'
        self.list.item(self.idx).setText(self.current['name'])

    def create(self):
        if len(self.regions)>=occlusion.MAX_MASKS:return
        self.checkpoint()
        self.idx=len(self.regions)
        self.regions.append(region(self.idx+1))
        self.mode.setCurrentIndex(0)
        self.populate()

    def delete(self):
        self.checkpoint()
        self.regions.pop(self.idx)
        if not self.regions:self.regions.append(region(1))
        self.idx=min(self.idx,len(self.regions)-1)
        self.populate()

    def update_frame(self):
        self.clock.setText(style.stamp(self.seconds(),self.fps))
        self.view.update()

    def pause(self):
        self.timer.stop()
        self.play.setText('Play')
        self.play.setIcon(style.icon('play',style.ACCENT))

    def toggle(self):
        if self.timer.isActive():return self.pause()
        if self.slider.value()>=self.slider.maximum():self.slider.setValue(self.slider.minimum())
        self.first=self.slider.value()
        self.start=time.monotonic()
        self.timer.start()
        self.overlay.setChecked(False)
        self.play.setText('Pause')
        self.play.setIcon(style.icon('pause',style.ACCENT))

    def tick(self):
        self.slider.setValue(self.first+round((time.monotonic()-self.start)*self.fps))
        if self.slider.value()==self.slider.maximum():self.pause()

    def accept(self):
        self.view.finish()
        regions=[r for r in self.regions if r['polygons']]
        try:occlusion.validate(dict(self.base,foreground_masks=regions))
        except ValueError as exc:
            QMessageBox.warning(self,'Foreground mask',str(exc))
            self.populate()
            return
        self.regions=regions
        ids={r['id'] for r in self.regions}
        for c in self.layers:
            ignored=ids.intersection(c.get('foreground_ignore',()))
            if ignored:c['foreground_ignore']=sorted(ignored)
            else:c.pop('foreground_ignore',None)
        super().accept()

    def done(self,result):
        self.pause()
        super().done(result)


def edit(w):
    """Open mask controls directly from a V or T1 clip, without a second Apply."""
    from outside_editor import picture_index
    from player import _StillCache,_snapshot
    import media_tools
    import util
    from math import ceil
    index=picture_index(w.p,w.idx,w.t)
    if index<0:
        w.note('Select a room or picture first.')
        return
    w.stop()
    before=w.p
    p=deepcopy(before)
    base=p['clips'][index]
    first=ceil(base['start']*p['fps']-1e-7)
    last=max(first,ceil((base['start']+base['duration'])*p['fps']-1e-7)-1)
    t=max(first,min(last,round(w.t*p['fps'])))/p['fps']
    plate={k:v for k,v in base.items() if k not in ('framing','motion','zoom','keyframes','transition')}
    view=_snapshot(dict(p,clips=[plate]))
    image=media_tools.do_job(w,'Preparing scene for masking…',lambda job:_StillCache().read(job,view,t))
    if image is None or image.isNull() or before is not w.p:return
    slots=[i for i,c in enumerate(p['clips']) if nature.outside(c) and nature.belongs(c,base)
           and c['start']<base['start']+base['duration'] and c['start']+c['duration']>base['start']]
    dlg=DepthDialog(w,source=(image,base,[p['clips'][i] for i in slots],p,first,last,t))
    try:
        if dlg.exec():
            base.pop('foreground_masks',None)
            if dlg.regions:base['foreground_masks']=dlg.regions
            for i,c in zip(slots,dlg.layers):p['clips'][i]=c
            w.t=dlg.seconds()
            w.commit(p,w.idx)
            w.note('Foreground masks applied. Add or reposition objects in Outside.')
    finally:dlg.deleteLater()
