"""Direct manipulation of the room, fixtures and cameras in a shared coordinate system."""
from copy import deepcopy
import math

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QPolygonF
from PySide6.QtWidgets import QWidget
import room_data as data
import room_arrange
import room_pillows as pillows
import room_curves as curves
import room_surfaces as surfaces
from room_view import Projection, draw
from style import ACCENT


class Canvas(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.mode = 'orbit'
        self.drag = self.corner = self.pending = None
        self.ids = self.view = self.photo = None
        self.cache={}
        self.focus=None
        self.focus_row=False
        self.level=0
        self.bend=False
        self.ready=False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(300,230)
        self.setAccessibleName('Room placement')
        self.fit()

    def fit(self):
        self.zoom, self.yaw, self.pitch, self.pan = 1., -65, 35, (0.,0.)
        self.update()

    def focus_on(self,index):
        self.fit()
        self.focus=index
        self.focus_row=False
        self.level=0
        if index is not None:
            obj=self.editor.room['objects'][index]
            self.yaw=pillows.frame(obj)['angle']-90
            self.pitch=10 if obj['kind'] in data.SHELVES else 32
            if pillows.seating(obj):
                self.pitch=24
                self.zoom=1.15
        self.update()

    def plane(self):
        if self.focus is None:
            return 0.
        return surfaces.heights(self.editor.room['objects'][self.focus])[self.level]

    def point(self, x, y, z=0):
        return QPointF(*self.view.screen(x,y,z))

    def paintEvent(self, _):
        editor = self.editor
        room = editor.room
        with QPainter(self) as p:
            p.fillRect(self.rect(),QColor('#101215'))
            if not self.ready:
                p.setPen(QColor(ACCENT))
                p.drawText(self.rect(),Qt.AlignCenter,'Preparing 3D view…')
                return
            if self.photo:
                size = self.photo.size().scaled(self.size(),Qt.KeepAspectRatio)
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.drawImage(QRectF((self.width()-size.width())/2,(self.height()-size.height())/2,
                                   size.width(),size.height()),self.photo)
                return
            w,h = self.width(),self.height()
            self.offset = QPointF()
            if self.mode=='camera':
                aspect = editor.dimensions[0]/editor.dimensions[1]
                w,h = min(w,round(h*aspect)),min(h,round(w/aspect))
                self.offset = QPointF((self.width()-w)//2,(self.height()-h)//2)
                p.translate(self.offset)
            self.view = Projection(room,self.mode,w,h,self.yaw,self.pitch,self.zoom,self.pan,self.focus,
                                   self.level if self.focus_row else None)
            try:
                selected = -1 if self.mode=='camera' else editor.selected
                if self.focus is not None and selected==self.focus and pillows.seating(room['objects'][selected]):
                    selected=-1
                image,self.ids = draw(room,self.view,self.mode,selected,self.focus,self.cache)
            except (RuntimeError,OSError,ValueError) as error:
                self.ids = None
                p.setPen(QColor('#ffbfa0'))
                p.drawText(self.rect().adjusted(18,10,-18,-10),Qt.AlignCenter|Qt.TextWordWrap,str(error))
                return
            p.drawImage(0,0,image)
            p.setRenderHint(QPainter.Antialiasing)
            if self.mode=='plan':
                self.plan(p,room)
            if self.mode!='camera':
                if self.focus is None:
                    self.cameras(p,room)
                elif self.pending or not pillows.seating(room['objects'][self.focus]):
                    base=room['objects'][self.focus]
                    w,d,center=base['w']/2,base['d']/2,0
                    if pillows.seating(base):
                        width,depth,center,_=pillows.seat(base)
                        base=pillows.frame(base)
                        w,d=width/2,depth/2
                    p.setPen(QPen(QColor(ACCENT),1.6,Qt.DashLine))
                    p.setBrush(QColor(229,191,137,36))
                    p.drawPolygon(QPolygonF([self.point(*surfaces.world(base,x,y+center),self.plane()+.003)
                                            for x,y in ((-w,-d),(w,-d),(w,d),(-w,d))]))
                m = self.view.scale
                units = next(n for n in (.1,.25,.5,1,2,5,10,25,50,100) if n*m>=38 or n==100)
                p.setPen(QPen(QColor('#e1ddd7'),1.4))
                p.drawLine(QPointF(18,h-19),QPointF(18+m*units,h-19))
                p.drawText(QPointF(18,h-26),f'{units:g} m')
            if self.pending and hasattr(self,'hover'):
                p.setPen(QPen(QColor(ACCENT),2))
                p.drawEllipse(self.hover,7,7)

    def plan(self,p,room):
        poly = room['outline']
        points = [self.point(*v) for v in poly]
        scale = self.view.scale
        step = scale*(.25 if scale>=55 else 1 if scale>=12 else 5)
        origin = self.point(0,0)
        p.setPen(QPen(QColor(255,255,255,20),1))
        for axis,extent in ((0,self.width()),(1,self.height())):
            pos = (origin.x() if axis==0 else origin.y()) % step
            while pos<extent:
                if axis==0:
                    p.drawLine(QPointF(pos,0),QPointF(pos,self.height()))
                else:
                    p.drawLine(QPointF(0,pos),QPointF(self.width(),pos))
                pos += step
        p.setPen(QPen(QColor('#ded0ba'),max(3.,.07*scale),Qt.SolidLine,Qt.SquareCap,Qt.MiterJoin))
        p.drawPolygon(QPolygonF([self.point(*v) for v in curves.boundary(room)]))
        for i,b in enumerate(points):
            a = points[i-1]
            delta = b-a
            length = delta.manhattanLength()
            if length>97:
                edge=(i-1)%len(points)
                midpoint=self.point(*curves.curve_point(room,edge))
                distance=59 if abs(delta.y())>abs(delta.x()) else 23
                at=midpoint+QPointF(-delta.y(),delta.x())*(distance/math.hypot(delta.x(),delta.y()))
                p.setPen(QColor('#f3dfbd'))
                p.drawText(QRectF(at.x()-55,at.y()-11,110,22),Qt.AlignCenter,
                           f'{edge+1}  ·  {curves.length(room,edge):.2f} m')
            p.setPen(QPen(QColor(ACCENT),2))
            p.setBrush(QColor(ACCENT if i==self.corner else '#191b21'))
            p.drawEllipse(b,6,6)
        if self.bend:
            p.setPen(QPen(QColor('#ace5fa'),2))
            p.setBrush(QColor('#253a46'))
            for i in range(len(points)):
                m=self.point(*curves.curve_point(room,i))
                p.drawRoundedRect(QRectF(m.x()-7,m.y()-7,14,14),3,3)
        for obj in room['objects']:
            if obj['kind'] in data.OPENINGS:
                a = math.radians(obj['angle'])
                dx,dy = math.cos(a)*obj['w']/2,math.sin(a)*obj['w']/2
                p.setPen(QPen(QColor('#94d6ff' if obj['kind'] in ('window','glassdoor') else '#c48152'),max(5,.09*scale)))
                p.drawLine(self.point(obj['x']-dx,obj['y']-dy),self.point(obj['x']+dx,obj['y']+dy))

    def cameras(self,p,room):
        for i,c in enumerate(room['cameras']):
            start = self.point(c['x'],c['y'])
            end = self.point(c['tx'],c['ty'])
            active = i==room['active']
            color = QColor('#98d8f6' if active else '#b5b7bf')
            if active:
                p.setPen(QPen(color,1.3,Qt.DashLine))
                p.drawLine(start,end)
                if self.mode=='plan':
                    v = end-start
                    d = QPointF(-v.y(),v.x())*(18/c['lens'])
                    p.setPen(QPen(QColor(145,210,255,98),1))
                    p.setBrush(QColor(110,193,255,21))
                    p.drawPolygon(QPolygonF([start,end+d,end-d]))
                p.setBrush(QColor('#161e2b'))
                p.setPen(QPen(color,1.8))
                p.drawEllipse(end,7,7)
                p.setBrush(color)
                p.drawEllipse(end,1.6,1.6)
            p.setPen(QPen(color,1.8))
            p.setBrush(QColor('#152434'))
            p.drawRoundedRect(QRectF(start.x()-13,start.y()-11,26,22),5,5)
            p.drawText(QRectF(start.x()-13,start.y()-11,26,22),Qt.AlignCenter,str(i+1))

    def hit(self,pt):
        if self.ids is None:
            return -1
        x,y = round(pt.x()),round(pt.y())
        if not (0<=x<self.view.w and 0<=y<self.view.h):
            return -1
        if self.mode=='plan':
            for i,obj in enumerate(self.editor.room['objects']):
                if obj['kind'] in data.OPENINGS:
                    a = math.radians(obj['angle'])
                    q = (pt-self.point(obj['x'],obj['y']))/self.view.scale
                    if (abs(q.x()*math.cos(a)-q.y()*math.sin(a))<=obj['w']/2 and
                            abs(q.x()*math.sin(a)+q.y()*math.cos(a))*self.view.scale<=8):
                        return i
        return max(-1,int(self.ids[y,x]))

    def snap(self, xy):
        if self.editor.snap.isChecked() and self.focus is None:
            return tuple(round(v,1) for v in xy)
        return tuple(round(v,3) for v in xy)

    def mouseDoubleClickEvent(self,event):
        if self.mode!='plan' or self.pending or not self.view or self.bend:
            return
        xy = self.view.floor(*event.position().toTuple())
        distance,i,x,y,_ = data.project_wall(self.editor.room['outline'],*xy)
        if distance*self.view.scale<=11:
            poly = deepcopy(self.editor.room['outline'])
            poly.insert(i+1,[x,y])
            if self.editor.change(lambda r:data.edit_corner(r,poly,i+1,True)):
                self.corner=i+1
                self.editor.select(-1,'Room')
                self.editor.note('Drag the new corner to shape the wall. Delete removes a selected corner.')

    def mousePressEvent(self,event):
        self.setFocus()
        if self.photo:
            self.editor.clear_photo()
            return
        if self.ids is None:
            return
        e = self.editor
        pos = event.position()-self.offset
        self.start = pos
        self.drag = None
        if event.button()!=Qt.LeftButton or event.modifiers() & Qt.ShiftModifier:
            if self.pending:
                e.cancel_place()
            elif self.mode!='camera':
                self.drag = ('pan',self.pan)
            return
        self.corner = None
        if self.mode=='camera':
            self.before=deepcopy(e.room)
            self.drag=('look',None)
            idx = self.hit(pos)
            if idx>=0:
                e.select(idx)
            return
        self.before = deepcopy(e.room)
        self.origin = self.view.floor(*pos.toTuple(),self.plane())
        if self.pending:
            seat=None
            if self.focus is None and pillows.loose(self.pending):
                i=self.hit(pos)
                if i>=0:
                    hit=e.room['objects'][i]
                    if not pillows.seating(hit):
                        i=hit.get('support',[-1])[0]
                    if i>=0 and pillows.seating(e.room['objects'][i]):
                        seat=i
            if seat is None:
                e.place_object(self.pending,*self.snap(self.origin))
            else:
                height=surfaces.heights(e.room['objects'][seat])[0]
                e.place_object(self.pending,*self.view.floor(*pos.toTuple(),height),seat=seat)
            return
        if self.mode=='plan' and self.bend:
            for i in range(len(e.room['outline'])):
                if (self.point(*curves.curve_point(e.room,i))-pos).manhattanLength()<18:
                    if any(o['kind'] in data.OPENINGS and o['wall']==i for o in e.room['objects']):
                        e.note('Move doors and windows to a straight wall before bending this one.')
                        return
                    self.drag=('curve',i)
                    return
        if self.mode=='plan':
            for i,v in enumerate(e.room['outline']):
                if (self.point(*v)-pos).manhattanLength()<15:
                    self.corner = i
                    self.drag=('corner',i)
                    e.select(-1,'Room')
                    return
        for i,c in enumerate(e.room['cameras'] if self.focus is None else []):
            for prefix in ('','t'):
                if prefix and i!=e.room['active']:
                    continue
                if (self.point(c[prefix+'x'],c[prefix+'y'])-pos).manhattanLength()<16:
                    e.room['active']=i
                    self.drag=('camera',prefix)
                    e.select(-1,'Camera')
                    return
        idx = self.hit(pos)
        if idx>=0:
            e.select(idx)
            self.drag=('object',idx) if self.focus!=idx else ('orbit',(self.yaw,self.pitch))
        elif self.mode=='orbit':
            self.drag=('orbit',(self.yaw,self.pitch))
        else:
            e.select(-1,'Room')
            self.drag=('pan',self.pan)

    def mouseMoveEvent(self,event):
        if self.ids is None or self.photo:
            return
        pos = event.position()-self.offset
        if self.pending:
            self.hover=pos
            self.update()
            return
        if not self.drag:
            self.setCursor(Qt.PointingHandCursor if self.hit(pos)>=0 else Qt.ArrowCursor)
            return
        op,value = self.drag
        delta = pos-self.start
        if op=='pan':
            self.pan = (value[0]+delta.x(),value[1]+delta.y())
        elif op=='orbit':
            self.yaw = value[0]-delta.x()*.45
            self.pitch = min(85,max(12,value[1]+delta.y()*.35))
        elif op=='look':
            r=deepcopy(self.before)
            cam=r['cameras'][r['active']]
            dx,dy=cam['tx']-cam['x'],cam['ty']-cam['y']
            d=math.hypot(dx,dy)
            a=math.atan2(dy,dx)+delta.x()/self.view.scale
            cam['tx'],cam['ty']=cam['x']+d*math.cos(a),cam['y']+d*math.sin(a)
            cam['tz']=max(0,min(40,cam['tz']+d*delta.y()/self.view.scale))
            try:
                self.editor.room=data.validate(r)
            except ValueError:
                return
        else:
            r = deepcopy(self.before)
            xy = self.view.floor(*pos.toTuple(),self.plane())
            dx,dy = xy[0]-self.origin[0],xy[1]-self.origin[1]
            try:
                if op=='curve':
                    limit=curves.limit(r,value)
                    s=max(-limit,min(limit,round(curves.bulge(r,value,*xy),2)))
                    if abs(s)<.035:
                        r.get('curves',{}).pop(str(value),None)
                    else:
                        r.setdefault('curves',{})[str(value)]=s
                elif op=='corner':
                    poly = r['outline']
                    poly[value] = list(self.snap(xy))
                    data.change_outline(r,poly,True)
                elif op=='camera':
                    r['active']=self.editor.room['active']
                    c = r['cameras'][r['active']]
                    x,y = value+'x',value+'y'
                    c[x],c[y] = self.snap((c[x]+dx,c[y]+dy))
                else:
                    obj = r['objects'][value]
                    data.place(r,obj,*self.snap((obj['x']+dx,obj['y']+dy)))
                room_arrange.fit_runs(r,self.before)
                surfaces.follow(r,self.before)
                self.editor.room=data.validate(r)
            except ValueError as ex:
                self.editor.note(str(ex))
                return
        self.update()

    def mouseReleaseEvent(self,event):
        if self.drag and self.drag[0] in ('corner','object','camera','curve','look'):
            self.editor.record(self.before)
            self.editor.refresh()
        self.drag=None

    def wheelEvent(self,event):
        if self.mode=='camera' and not self.photo:
            def adjust(r):
                cam=r['cameras'][r['active']]
                cam['lens']=round(min(180,max(10,cam['lens']*1.085**(event.angleDelta().y()/120))),1)
            self.editor.change(adjust)
        elif not self.photo:
            self.zoom=max(.25,min(6,self.zoom*1.13**(event.angleDelta().y()/120)))
            self.update()
