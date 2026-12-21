"""Direct manipulation of the room, fixtures and cameras in a shared coordinate system."""
from copy import copy, deepcopy
from dataclasses import dataclass
from functools import partial
import math
from time import perf_counter

import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, Slot
from PySide6.QtGui import QPainter, QColor, QPen, QPolygonF
from PySide6.QtWidgets import QWidget
import room_data as data
import room_arrange
import room_rugs
import room_balconies
import room_pillows as pillows
import room_curves as curves
import room_surfaces as surfaces
import room_look
import room_life
from room_view import Projection, ViewCache, draw
from style import ACCENT, Job


@dataclass(frozen=True)
class _Draft:
    """An editor snapshot. Workers never touch a widget or a live room."""
    room: dict
    mode: str
    w: int
    h: int
    camera: tuple
    focus: int | None
    level: int | None
    selected: int
    ratio: float
    elapsed: float = 0.

    def render(self, cache, budget, job=None):
        if job and job.cancel:
            return
        start = perf_counter()
        view = Projection(self.room,self.mode,self.w,self.h,*self.camera,self.focus,self.level)
        # Scale the *finished* projection so pan (in widget pixels), framing
        # and the focus plane are identical in motion and at rest.
        motion = budget is not None
        if motion and self.focus is not None and self.room['objects'][self.focus]['kind'] in room_life.MODELS:
            # A single isolated mesh leaves room for finer coat and eye detail.
            budget=max(budget,640_000)
        scale = min(1 if motion else 2, math.sqrt((budget or 2_500_000)/(self.w*self.h)))
        sample = copy(view)
        sample.w, sample.h = max(1,round(self.w*scale)), max(1,round(self.h*scale))
        sample.scale *= sample.w / self.w
        timing={'elapsed':self.elapsed} if self.elapsed else {}
        def render(room):
            return draw(room,sample,self.mode,self.selected,self.focus,cache,motion=motion,**timing)
        if self.mode=='camera' and self.room.get('fire_loop'):
            import room_fire
            image,ids=room_fire.camera_draft(self.room,sample,render,self.elapsed)
        else:
            image,ids=render(self.room)
        if job and job.cancel:
            return
        if not motion and scale>self.ratio:
            image = image.scaled(round(self.w*self.ratio),round(self.h*self.ratio),
                                 Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        if not motion and self.mode=='camera':
            image = room_look.grade(image,self.room)
        return self, cache, view, image, ids, perf_counter()-start


class Canvas(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.mode = 'orbit'
        self.drag = self.corner = self.pending = None
        self._ids = self.view = self.photo = None
        self.cache=ViewCache()
        self._wanted=self._shown=self._image=None
        self._preview=self._refinement=None
        self._navigating=self._sharp=False
        self._idle=QTimer(self, singleShot=True, interval=180)
        self._idle.timeout.connect(self._pump)
        self.elapsed=0.
        self.clock=QTimer(self, interval=40)
        self.clock.timeout.connect(self._tick)
        self.focus=None
        self.focus_row=False
        self.level=0
        self.bend=False
        self.outline_mode = False
        self.outline_point = None
        self.outline_error = None
        self.ready=False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(300,230)
        self.setAccessibleName('Room placement')
        self.fit()

    def play(self, enabled):
        if enabled:
            self.editor.clear_photo()
            self.started=perf_counter()
            self.clock.start()
        else:
            self.clock.stop()
            self.elapsed=0.
            self.update()

    def _tick(self):
        # The worker keeps only one frame in flight. Sample wall time, so a
        # complex room drops preview frames without slowing the animation.
        if self.isVisible() and not self.photo and self._preview is None:
            self.elapsed=perf_counter()-self.started
            self._navigate()

    def inspecting(self):
        return (self.focus is not None and self.focus<len(self.editor.room['objects'])
                and self.editor.room['objects'][self.focus]['kind'] in room_life.MODELS)

    def fit(self):
        self._navigating=False
        self.zoom, self.yaw, self.pitch, self.pan = 1., -65, 35, (0.,0.)
        self.update()

    def is_navigating(self):
        return bool(self.drag or self._navigating or self._preview or self._idle.isActive())

    def _cancel_refinement(self):
        job = self._refinement
        if job and not job.cancel:
            job.cancel = True
            if job.scene is not None:
                job.scene.interrupt()

    def hideEvent(self,event):
        self._idle.stop()
        self._cancel_refinement()
        if self._preview:
            self._preview.cancel = True
        super().hideEvent(event)

    def focus_on(self,index):
        self.fit()
        self.focus=index
        self.focus_row=False
        self.level=0
        if index is not None:
            obj=self.editor.room['objects'][index]
            self.yaw=pillows.frame(obj)['angle']-90
            self.pitch=10 if obj['kind'] in data.SHELVES else 32
            if self.inspecting():
                self.pitch=14
                self.yaw+=22
            if pillows.seating(obj):
                self.pitch=24
                self.zoom=1.15
        self.update()

    def plane(self):
        if self.focus is None or self.inspecting():
            return 0.
        return surfaces.heights(self.editor.room['objects'][self.focus])[self.level]

    def point(self, x, y, z=0):
        return QPointF(*self.view.screen(x,y,z))

    @property
    def ids(self):
        """Return a widget-sized pick map only when the entire map is requested."""
        if self._ids is not None:
            for axis,n in enumerate((self.view.h,self.view.w)):
                size = self._ids.shape[axis]
                if size!=n:
                    i = (2*np.arange(n)+1)*size//(2*n)
                    self._ids = self._ids.take(i,axis=axis)
        return self._ids

    def _request(self, room, w, h, selected):
        moving, self._navigating = self._navigating, False
        # Reuse the immutable snapshot when only the orbit or zoom changed.
        snapshot = self._wanted.room if self._wanted and self._wanted.room==room else deepcopy(room)
        clip=getattr(self.editor,'clip',None)
        elapsed=self.elapsed
        if self.mode=='camera':
            if clip:
                elapsed=clip.get('offset',0)+elapsed*clip.get('speed',1.)
            elif hasattr(self.editor,'preview_offset'):
                elapsed+=self.editor.preview_offset()
        request = _Draft(snapshot,self.mode,w,h,(self.yaw,self.pitch,self.zoom,self.pan),
                         self.focus,self.level if self.focus_row else None,selected,
                         self.devicePixelRatioF(),elapsed)
        if request == self._wanted:
            self._pump()
            return
        if not self._wanted or self._wanted.mode!=self.mode:
            self._budget = 250_000 if self.mode=='camera' else 420_000
            self._frame_time = .028
        self._wanted = request
        self._cancel_refinement()
        if (moving and self._shown and (self._shown.mode,self._shown.focus,self._shown.w,self._shown.h)
                == (self.mode,self.focus,w,h) and len(self._shown.room['objects'])==len(room['objects'])):
            self._idle.start()
            self._pump()
        else:
            # First paint and structural edits need an up-to-date pick map
            # immediately. No in-flight frame can supersede this one.
            if self._preview:
                self._preview.cancel = True
            self._show(self._wanted.render(self.cache,self._budget))
            # Building a large mesh can outlast the idle timer. Give the
            # user a chance to navigate before starting supersampling.
            self._idle.start()

    def _show(self, result, sharp=False):
        self._shown, _, self.view, self._image, self._ids, _ = result
        self._sharp = sharp

    def _pump(self):
        """Keep one motion frame in flight. Pointer events replace the destination."""
        if self._navigating or self._preview or not self._wanted or self.photo or not self.isVisible():
            return
        if self._shown is not self._wanted:
            work = partial(self._wanted.render,self.cache.fork(),self._budget)
            self._preview = Job(work).start(self._arrived,self._failed)
        elif not self.clock.isActive() and not self._sharp and not self._idle.isActive() and not self._refinement:
            # A costly supersampled pass must never delay the next orbit.
            cache = self.cache.fork()
            cache.refining = True
            work = partial(self._wanted.render,cache,None)
            job = Job(work)
            job.scene = cache.scene
            self._refinement = job.start(self._refined,self._refinement_failed)

    @Slot(object)
    def _arrived(self, result):
        job, self._preview = self._preview, None
        if not job.cancel:
            shot, self.cache, _, _, _, elapsed = result
            # Follow each completed step while moving, even if the mouse
            # sends more events than we can render. Skip old poses at rest.
            if shot is self._wanted or self._idle.isActive() or self.clock.isActive():
                self._show(result)
            # Aim for a 28 ms render, leaving time for input and painting.
            # Damping and a dead band avoid constantly changing pixel size.
            self._frame_time = .6*self._frame_time+.4*elapsed
            if self._frame_time>.034 or self._frame_time<.024:
                scale = .8 if self._frame_time>.034 else 1.16
                self._budget = min(500_000,max(160_000,int(self._budget*scale)))
                self._frame_time = .028
        self.update()
        self._pump()

    @Slot(str)
    def _failed(self, message):
        job, self._preview = self._preview, None
        if not job.cancel:
            self._wanted = None
        self.update()

    @Slot(object)
    def _refined(self, result):
        job, self._refinement = self._refinement, None
        if not job.cancel and result[0] is self._wanted:
            self._show(result,True)
            self.update()
        else:
            self._pump()

    @Slot(str)
    def _refinement_failed(self, message):
        # Retain a usable preview if the higher-resolution pass failed.
        job, self._refinement = self._refinement, None
        if job.cancel:
            self._pump()
        else:
            self._sharp = True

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
                w,h = max(1,min(w,round(h*aspect))),max(1,min(h,round(w/aspect)))
                self.offset = QPointF((self.width()-w)//2,(self.height()-h)//2)
                p.translate(self.offset)
            try:
                selected = -1 if self.mode=='camera' else editor.selected
                if self.focus is not None and selected==self.focus and (self.inspecting() or pillows.seating(room['objects'][selected])):
                    selected=-1
                self._request(room,w,h,selected)
            except (RuntimeError,OSError,ValueError) as error:
                self._wanted = None
                self._ids = None
                p.setPen(QColor('#ffbfa0'))
                p.drawText(self.rect().adjusted(18,10,-18,-10),Qt.AlignCenter|Qt.TextWordWrap,str(error))
                return
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(0,0,w,h),self._image)
            room = self._shown.room
            p.setRenderHint(QPainter.Antialiasing)
            if self.mode=='plan':
                self.plan(p,room)
            if self.mode!='camera':
                if self.focus is None:
                    if not self.editing_rug(room):
                        self.cameras(p,room)
                elif not self.inspecting() and (self.pending or not pillows.seating(room['objects'][self.focus])):
                    base=room['objects'][self.focus]
                    w,d,center=base['w']/2,base['d']/2,0
                    if pillows.seating(base):
                        width,depth,center,_=pillows.seat(base)
                        base=pillows.frame(base)
                        w,d=width/2,depth/2
                    p.setPen(QPen(QColor(ACCENT),1.6,Qt.DashLine))
                    p.setBrush(QColor(229,191,137,36))
                    boundary=(room_balconies.outline(base['kind'],2*w,2*d)
                              if base['kind'] in room_balconies.MODELS else ((-w,-d),(w,-d),(w,d),(-w,d)))
                    p.drawPolygon(QPolygonF([self.point(*surfaces.world(base,x,y+center),self.plane()+.003)
                                            for x,y in boundary]))
                m = self.view.scale
                units = next(n for n in (.1,.25,.5,1,2,5,10,25,50,100) if n*m>=38 or n==100)
                p.setPen(QPen(QColor('#e1ddd7'),1.4))
                p.drawLine(QPointF(18,h-19),QPointF(18+m*units,h-19))
                p.drawText(QPointF(18,h-26),f'{units:g} m')
            # Follow the pointer even if the motion render is a frame behind.
            self.draw_rug_selection(p,editor.room if self.outline_mode else room)
            if self.pending and hasattr(self,'hover'):
                p.setPen(QPen(QColor(ACCENT),2))
                p.drawEllipse(self.hover,7,7)

    def editing_rug(self, room):
        i = self.editor.selected
        return (not self.pending and not self.bend and 0<=i<len(room['objects']) and
                room['objects'][i]['kind']=='rug' and self.editor.panel=='Object')

    def outline_handles(self, obj):
        """Project edge midpoints in world space, including perspective cameras."""
        z = obj['z']+obj['h']
        points = room_rugs.outline(obj)
        handles = {('point',i):self.point(*pt,z) for i,pt in enumerate(points)}
        if len(points)<room_rugs.MAX_POINTS:
            for i,((x,y),(u,v)) in enumerate(zip(points,points[1:]+points[:1])):
                at = self.point((x+u)/2,(y+v)/2,z)
                if all(math.hypot(*(at-pt).toTuple())>17 for pt in handles.values()):
                    handles['add',i] = at
        return handles

    def rug_handles(self, room):
        if not self.editing_rug(room):
            return {}
        obj = room['objects'][self.editor.selected]
        if self.outline_mode:
            return self.outline_handles(obj)
        w,d,z = obj['w']/2,obj['d']/2,obj['z']+obj['h']
        def point(u,v):
            return self.point(*surfaces.world(obj,u*w,v*d),z)
        handles = {h:point(*h) for h in ((-1,-1),(1,-1),(1,1),(-1,1))}
        center = point(0,0)
        for side in ((0,1),(0,-1),(1,0),(-1,0)):
            at = point(*side)
            if all((at-q).manhattanLength()>26 for q in handles.values()):
                handles[side] = at
            if 'rotate' not in handles and side in handles:
                delta = at-center
                length = math.hypot(delta.x(),delta.y())
                if length<1:
                    continue
                turn = at + delta*(30/length)
                if (10<turn.x()<self.view.w-10 and 10<turn.y()<self.view.h-10 and
                        self.view.floor(*turn.toTuple(),z) is not None):
                    handles['rotate'] = turn
                    self.rug_stem = at
        return handles

    def draw_rug_selection(self,p,room):
        handles = self.rug_handles(room)
        if not handles:
            return
        p.save()
        p.setClipRect(0,0,self.view.w,self.view.h)
        obj = room['objects'][self.editor.selected]
        if self.outline_mode or 'rug_outline' in obj:
            z = obj['z']+obj['h']
            shape = QPolygonF([self.point(*xy,z) for xy in room_rugs.outline(obj)])
            ink = QColor('#17191d')
            p.setBrush(QColor(232,196,149,24) if self.outline_mode else Qt.NoBrush)
            p.setPen(QPen(QColor(15,17,20,176),4))
            p.drawPolygon(shape)
            p.setPen(QPen(QColor(ACCENT),2))
            p.setBrush(Qt.NoBrush)
            p.drawPolygon(shape)
            if self.outline_mode:
                for (action,i),at in handles.items():
                    if action=='add':
                        p.setPen(QPen(QColor(ACCENT),1.5))
                        p.setBrush(ink)
                        p.drawEllipse(at,7.5,7.5)
                        p.drawLine(at-QPointF(4,0),at+QPointF(4,0))
                        p.drawLine(at-QPointF(0,4),at+QPointF(0,4))
                    else:
                        picked = self.outline_point==i
                        p.setPen(QPen(ink,2))
                        p.setBrush(QColor('#fff6e5' if picked else ACCENT))
                        p.drawEllipse(at,6.5,6.5)
                        if picked:
                            p.setBrush(ink)
                            p.drawEllipse(at,2.6,2.6)
                p.restore()
                return
        p.setPen(QPen(QColor(ACCENT),1.4,Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF(list(handles.values())[:4]))
        p.setPen(QPen(QColor(ACCENT),1.8))
        p.setBrush(QColor('#181b21'))
        for key,at in handles.items():
            if key=='rotate':
                p.drawLine(self.rug_stem,at)
                p.drawEllipse(at,8,8)
                p.drawArc(QRectF(at.x()-4,at.y()-4,8,8),12*16,267*16)
            else:
                size = 5 if all(key) else 4
                p.drawRoundedRect(QRectF(at.x()-size,at.y()-size,2*size,2*size),2,2)
        p.restore()

    def rug_handle_at(self,pos):
        choices = self.rug_handles(self.editor.room if self.outline_mode else self._shown.room)
        nearest,distance = None,10.
        for key,pt in choices.items():
            d = math.hypot(pt.x()-pos.x(),pt.y()-pos.y())
            if d<=distance:
                nearest,distance = key,d
        return nearest

    def outline_press(self, pos, event):
        """Edit the rug through furniture without moving it or the shot camera."""
        e = self.editor
        if not (0<=pos.x()<self.view.w and 0<=pos.y()<self.view.h):
            return True
        idx = e.selected
        obj = e.room['objects'][idx]
        self.rug_plane = obj['z']+obj['h']
        self.origin = self.view.floor(*pos.toTuple(),self.rug_plane)
        handle = self.rug_handle_at(pos)
        if event.button()==Qt.RightButton and handle and handle[0]=='point':
            e.remove_rug_point(handle[1])
            return True
        if event.button()!=Qt.LeftButton or event.modifiers() & Qt.ShiftModifier:
            return False
        self.outline_point = self.outline_error = None
        self.update()
        if self.origin is None:
            return True
        points = room_rugs.outline(obj)
        self.before = deepcopy(e.room)
        if handle:
            action,index = handle
            if action=='add':
                x,y = points[index]
                u,v = points[(index+1)%len(points)]
                index += 1
                points.insert(index,((x+u)/2,(y+v)/2))
            # Commit a straight midpoint on release, or pull out a new
            # corner with one gesture. A rejected drag adds no hidden vertex.
            self.insert_pending = action=='add'
            self.outline_point = None if self.insert_pending else index
            self.outline_start = points
            self.drag = ('rug_point',index)
            self.setCursor(Qt.ClosedHandCursor)
        elif data.contains(points,*self.origin):
            self.drag = ('rug',(idx,None))
            self.setCursor(Qt.ClosedHandCursor)
        elif self.mode=='orbit':
            self.drag = ('orbit',(self.yaw,self.pitch))
        elif self.mode=='plan':
            self.drag = ('pan',self.pan)
        return True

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
        if self._ids is None:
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
        return max(-1,self.pixel_id(x,y))

    def pixel_id(self,x,y):
        # Map the widget pixel centre into the displayed frame. Never blend
        # neighbouring IDs or resize an entire image just to read one pixel.
        h,w = self._ids.shape
        return int(self._ids[int((y+.5)*h/self.view.h),int((x+.5)*w/self.view.w)])

    def snap(self, xy):
        if self.editor.snap.isChecked() and self.focus is None:
            return tuple(round(v,1) for v in xy)
        return tuple(round(v,3) for v in xy)

    def mouseDoubleClickEvent(self,event):
        if self.outline_mode:
            return
        if (self.mode=='camera' and event.button()==Qt.LeftButton and not self.photo
                and self.view and self._ids is not None):
            pos=event.position()-self.offset
            x,y=int(pos.x()),int(pos.y())
            if 0<=pos.x()<self.view.w and 0<=pos.y()<self.view.h and self.pixel_id(x,y)==-1:
                self.drag=None
                self.editor.sky_dialog()
            return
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
        if self._ids is None:
            return
        e = self.editor
        pos = event.position()-self.offset
        self.start = pos
        self.drag = None
        if self.outline_mode and self.editing_rug(e.room) and self.outline_press(pos,event):
            return
        if event.button()!=Qt.LeftButton or event.modifiers() & Qt.ShiftModifier:
            if self.pending:
                e.cancel_place()
            elif self.mode!='camera':
                self.drag = ('pan',self.pan)
            return
        self.corner = None
        handle = self.rug_handle_at(pos)
        idx = e.selected if handle else self.hit(pos)
        if (not self.pending and not self.bend and idx>=0 and
                idx<len(e.room['objects']) and e.room['objects'][idx]['kind']=='rug' and (handle or self.mode=='camera')):
            obj = e.room['objects'][idx]
            self.rug_plane = obj['z']+obj['h']
            self.origin = self.view.floor(*pos.toTuple(),self.rug_plane)
            if self.origin is not None:
                self.before = deepcopy(e.room)
                if not handle:
                    e.select(idx)
                self.drag = ('rug',(idx,handle))
                return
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
            if self.focus is None and self.pending['kind'] in room_life.MODELS:
                i=self.hit(pos)
                if i>=0 and surfaces.usable(e.room['objects'][i]) and e.room['objects'][i]['kind'] not in data.SHELVES:
                    seat=i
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
        cameras = self.focus is None and not self.editing_rug(self._shown.room)
        for i,c in enumerate(e.room['cameras'] if cameras else []):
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
        if self._ids is None or self.photo:
            return
        pos = event.position()-self.offset
        if self.pending:
            self.hover=pos
            self.update()
            return
        if not self.drag:
            handle = self.rug_handle_at(pos)
            if self.outline_mode and self.editing_rug(self.editor.room):
                obj = self.editor.room['objects'][self.editor.selected]
                xy = self.view.floor(*pos.toTuple(),obj['z']+obj['h'])
                if handle:
                    self.setCursor(Qt.PointingHandCursor if handle[0]=='add' else Qt.OpenHandCursor)
                else:
                    inside = xy and data.contains(room_rugs.outline(obj),*xy)
                    self.setCursor(Qt.SizeAllCursor if inside else Qt.ArrowCursor)
            elif handle:
                self.setCursor(Qt.OpenHandCursor if handle=='rotate' else Qt.SizeAllCursor)
            else:
                self.setCursor(Qt.PointingHandCursor if self.hit(pos)>=0 else Qt.ArrowCursor)
            return
        op,value = self.drag
        delta = pos-self.start
        if op=='pan':
            self.pan = (value[0]+delta.x(),value[1]+delta.y())
        elif op=='orbit':
            self.yaw = value[0]-delta.x()*.45
            self.pitch = min(89,max(-89 if self.inspecting() else 12,value[1]+delta.y()*.35))
        elif op=='look':
            r=dict(self.before,cameras=deepcopy(self.before['cameras']))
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
            xy = self.view.floor(*pos.toTuple(),self.rug_plane if op in ('rug','rug_point') else self.plane())
            if xy is None:
                return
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
                elif op=='rug_point':
                    points = self.outline_start.copy()
                    x,y = points[value]
                    points[value] = self.snap((x+dx,y+dy))
                    self.editor.set_rug_outline(r,points)
                elif op=='rug':
                    idx,handle=value
                    obj=r['objects'][idx]
                    if handle:
                        room_rugs.transform(obj,handle,self.origin,xy,self.editor.snap.isChecked())
                    else:
                        obj['x'],obj['y']=self.snap((obj['x']+dx,obj['y']+dy))
                    note = room_rugs.constrain_drag(r,obj,self.before['objects'][idx])
                    if note:
                        self.editor.note(note)
                elif op=='camera':
                    r['active']=self.editor.room['active']
                    c = r['cameras'][r['active']]
                    x,y = value+'x',value+'y'
                    c[x],c[y] = self.snap((c[x]+dx,c[y]+dy))
                else:
                    obj = r['objects'][value]
                    data.place(r,obj,*self.snap((obj['x']+dx,obj['y']+dy)))
                    if obj['kind']=='rug':
                        note = room_rugs.constrain_drag(r,obj,self.before['objects'][value])
                        if note:
                            self.editor.note(note)
                room_arrange.fit_runs(r,self.before)
                surfaces.follow(r,self.before)
                room_rugs.settle(r,self.before)
                self.editor.room=data.validate(r)
                if op=='rug_point':
                    self.insert_pending = False
                    # set_outline reverses clockwise input. Keep the active
                    # point under the pointer even when flipping a triangle.
                    self.outline_point = value if data.area(points)>0 else len(points)-1-value
                    if self.outline_error:
                        self.outline_error = None
                        self.editor.hint()
            except ValueError as ex:
                if op=='rug_point':
                    self.outline_error = str(ex)
                self.editor.note(str(ex))
                return
        self._navigate()

    def _navigate(self):
        self._navigating = True
        # A running preview will trigger the next paint. Hundreds of mouse
        # events can arrive per second without requiring extra copies or blits.
        if not self._preview:
            self.update()

    def mouseReleaseEvent(self,event):
        if self.drag and self.drag[0]=='rug_point' and self.insert_pending:
            self.unsetCursor()
            if not self.outline_error:
                if self.editor.change(lambda r:self.editor.set_rug_outline(r,self.outline_start)):
                    self.outline_point = self.drag[1]
            self.drag=None
            return
        if self.drag and self.drag[0] in ('corner','object','camera','curve','look','rug','rug_point'):
            self.editor.record(self.before)
            self.editor.refresh()
            if self.outline_mode:
                self.unsetCursor()
                if self.outline_error:
                    self.editor.note(self.outline_error)
        self.drag=None

    def wheelEvent(self,event):
        if self.photo:
            return
        steps=event.angleDelta().y()/120
        if self.mode=='camera':
            if not self.editor.zoom_camera(steps):
                return
        else:
            self.zoom=max(.25,min(6,self.zoom*1.13**steps))
        self._navigate()
