"""Edit an isolated outdoor T1 stack in the clock and coordinates of one shot."""
from copy import deepcopy
from math import ceil
from uuid import uuid4
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QCheckBox, QLabel,
                               QPushButton, QMenu, QSizePolicy)
import nature
import flight
import scenery
import style
from layers import LayerEditor, row
from window_pick import top_picture


def picture_index(p,idx,t):
    clips=p['clips']
    selected=clips[idx] if 0<=idx<len(clips) else {}
    if selected.get('track','').startswith('V'):return idx
    owner=selected.get('outside_scene') if nature.outside(selected) else None
    if owner:
        owners=[i for i,c in enumerate(clips) if c.get('scene_id')==owner and c['track'].startswith('V')]
        for pos in (t,selected['start']):
            for i in owners:
                c=clips[i]
                if c['start']<=pos<c['start']+c['duration']:return i
        if owners:return owners[0]
    return top_picture(p,t)


class Panes(QWidget):
    def __init__(self,frame,rects):
        super().__init__()
        self.frame=frame
        self.rects=deepcopy(rects)
        self.begin=self.end=None
        self.setMinimumSize(460,260)
        self.setCursor(Qt.CrossCursor)

    def area(self):
        r=QRectF(self.rect())
        r.setSize(self.frame.size().scaled(self.size(),Qt.KeepAspectRatio).toSizeF())
        r.moveCenter(self.rect().center())
        return r

    def point(self,event):
        r=self.area()
        return [min(1.,max(0.,v)) for v in ((event.position().x()-r.x())/r.width(),
                                            (event.position().y()-r.y())/r.height())]

    def draft(self):
        if self.begin is None:return []
        x,y=self.begin
        u,v=self.end
        return [[min(x,u),min(y,v),abs(x-u),abs(y-v)]]

    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton and self.area().contains(e.position()):
            self.begin=self.end=self.point(e)
    def mouseMoveEvent(self,e):
        if self.begin is not None:
            self.end=self.point(e)
            self.update()
    def mouseReleaseEvent(self,e):
        if self.begin is None:return
        self.end=self.point(e)
        pane=self.draft()[0]
        if min(pane[2:])>.004 and len(self.rects)<64:self.rects.append(pane)
        self.begin=None
        self.update()
    def paintEvent(self,e):
        area=self.area()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(area,self.frame)
            p.translate(area.topLeft())
            p.setPen(QPen(QColor(style.ACCENT),1.5))
            p.setBrush(QColor(255,183,121,68))
            for x,y,w,h in self.rects+self.draft():
                p.drawRect(QRectF(x*area.width(),y*area.height(),w*area.width(),h*area.height()))


class OutsideEditor(LayerEditor):
    def __init__(self,parent,p,seconds,index,idx=-1):
        self.source=deepcopy(p)
        self.index=index
        base=deepcopy(p['clips'][index])
        self.owner=base.get('scene_id') or uuid4().hex
        base['scene_id']=self.owner
        self.begin=base['start']
        self.end=self.begin+base['duration']
        self.first=ceil(self.begin*p['fps']-1e-7)
        self.last_frame=max(self.first,ceil(self.end*p['fps']-1e-7)-1)
        self.free=QCheckBox('Show full paths')
        self.free.setToolTip('Ignore the window mask while arranging objects. Playback always uses the mask.')
        self.owned=[]
        clips=[base]
        selected=-1
        for i,c in enumerate(p['clips']):
            if not nature.outside(c) or not nature.belongs(c,base):continue
            if c['start']>=self.end or c['start']+c['duration']<=self.begin:continue
            # Leave legacy outdoor layers spanning multiple pictures global.
            if not c.get('outside_scene') and (c['start']<self.begin-.0001 or c['start']+c['duration']>self.end+.0001):continue
            self.owned.append(i)
            if i==idx:selected=len(clips)
            clips.append(dict(c,outside_scene=self.owner))
        if not self.begin<=seconds<self.end:seconds=self.first/p['fps']
        # Editing takes place on the plate before its camera movement.
        self.camera={k:base.pop(k) for k in ('motion','zoom','framing','keyframes') if k in base}
        cut=dict(p,clips=clips)
        super().__init__(parent,cut,seconds,'edit',selected)
        self.setWindowTitle('Outside  ·  '+base.get('name','Scene'))
        self.refresh_timing()
        self.seek(self.seconds,now=True)
        self.placement.setEnabled(False)
        self.free.toggled.connect(lambda _:self.canvas.update())
        self.hint.setText('Drag a prop into the view. Select a sky object to edit Flight & timing. Changes appear on T1.')

    def build(self):
        super().build()
        for widget in self.findChildren(QLabel):
            if widget.text()=='Scene layers':widget.setText('Outside')
        for b in self.findChildren(QPushButton):
            if b.text()=='Apply layers':b.setText('Apply outside scene')
        self.outside.setText('Weather')
        self.rugs.hide()
        self.mask_status=style.label('','hint')
        self.mask_status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.mask_status.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        self.sky_button=style.button('Add UFO',lambda:self.add_sky('ufo'),'ai','spark')
        more=style.button('More sky',None,'flat','down')
        menu=QMenu(more)
        for key,title,*_ in flight.STYLES:
            menu.addAction(title,lambda checked=False,k=key:self.add_sky(k))
        more.setMenu(menu)
        animals=style.button('Animals',None,'flat','down')
        animal_menu=QMenu(animals)
        for i,item in enumerate(self.catalog):
            key=item['id']
            if key=='cat' or key.startswith('wildlife-'):
                animal_menu.addAction(item['name'].replace('Sleeping ',''),lambda checked=False,n=i:self.new_animal(n))
        animals.setMenu(animal_menu)
        self.route_keys=style.button('Keyframes…',self.animate,'flat','controls')
        self.depth_button=style.button('Foreground && depth',self.depth,'ai','layers',
              tip='Mask a ridge or trees, then choose which objects pass behind them.')
        self.layout().insertWidget(1,row(self.sky_button,more,animals,self.route_keys,style.divider(),
             self.depth_button,
             style.button('Window mask…',self.edit_panes,'flat','layers'),
             self.free,self.mask_status))
        self.update_mask()

    def new_animal(self,index):
        self.add_prop(index)
        self.hint.setText('Choose Animal path to walk across the view or recede into the distance.')

    def animate(self):
        if not self.current():return
        self.stop_preview()
        from motion_ui import Editor
        view=deepcopy(dict(self.project,clips=self.base+self.layers))
        for c in view['clips']:
            if c.get('layer')=='text' and not c.get('path'):c['hidden']=True
        index=len(self.base)+self.selected
        dlg=Editor(self,view,'keys',index,self.seconds)
        try:
            if dlg.exec():
                self.checkpoint()
                self.current().pop('keyframes',None)
                keys=dlg.project['clips'][index].get('keyframes')
                if keys:self.current()['keyframes']=deepcopy(keys)
                self.seek(dlg.seconds(),now=True)
                self.update_buttons()
        finally:dlg.deleteLater()

    def update_buttons(self):
        super().update_buttons()
        if hasattr(self,'route_keys'):self.route_keys.setEnabled(self.current() is not None)

    def depth(self):
        self.stop_preview()
        if self.canvas.frame.isNull() or self.frame_timer.isActive() or self.job:
            self.hint.setText('The background is loading. Open Foreground & depth when the frame appears.')
            return
        from depth_editor import DepthDialog
        dlg=DepthDialog(self)
        try:
            if dlg.exec():
                self.checkpoint()
                self.base[0].pop('foreground_masks',None)
                if dlg.regions:self.base[0]['foreground_masks']=dlg.regions
                self.layers=dlg.layers
                self.free.setChecked(False)
                self.update_mask()
                self.update_buttons()
                self.seek(dlg.seconds(),now=True)
                self.hint.setText('Foreground updated. Play scene to review the full composite before applying.')
        finally:dlg.deleteLater()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'mask_status'):self.update_mask()

    def update_mask(self):
        base=self.base[0]
        panes=base.get('window_panes')
        tag=(f'{len(panes)} panes' if panes else 'Room glass' if nature.glass(base) else 'Full frame')
        summary=tag+'    ·    '+style.stamp(self.begin,self.fps)+' – '+style.stamp(self.end,self.fps)
        self.mask_status.setToolTip(summary)
        self.mask_status.setText(summary if self.width()>=1200 else tag if self.width()>1040 else '')
        self.free.setEnabled(bool(nature.masked(base) or base.get('foreground_masks')))

    def edit_panes(self):
        self.stop_preview()
        if self.canvas.frame.isNull():
            self.hint.setText('Wait for the background to load, then draw a mask.')
            return
        dlg=QDialog(self)
        dlg.setWindowTitle('Window mask')
        dlg.resize(900,620)
        layout=QVBoxLayout(dlg)
        layout.addWidget(style.label('Drag a rectangle over each open pane. Leave the frame and bars out.','head'))
        view=Panes(self.canvas.frame,self.base[0].get('window_panes',[]))
        layout.addWidget(view,1)
        def undo():
            if view.rects:view.rects.pop()
            view.update()
        def reset():
            view.rects.clear()
            view.update()
        layout.addWidget(row(style.button('Undo pane',undo,'flat','undo'),
                             style.button('Use room default' if nature.glass(self.base[0]) else 'Full frame',reset,'flat'),
                             None,style.button('Cancel',dlg.reject),style.button('Apply mask',dlg.accept,'accent')))
        if dlg.exec():
            self.checkpoint()
            self.base[0].pop('window_panes',None)
            if view.rects:self.base[0]['window_panes']=deepcopy(view.rects)
            self.free.setChecked(False)
            self.update_mask()
            self.update_buttons()
            self.canvas.update()
        dlg.deleteLater()

    def current_picture(self):
        if self.free.isChecked():return dict(scene_id=self.owner)
        return self.base[0]

    def refresh_timing(self):
        self.slider.blockSignals(True)
        self.slider.setRange(self.first,self.last_frame)
        self.slider.blockSignals(False)

    def seek(self,seconds,now=False):
        super().seek(max(self.first/self.fps,min(seconds,self.last_frame/self.fps)),now)
        self.rugs.hide()
        self.update_mask()

    def extent(self):return self.end

    def add_sky(self,key):
        i=next((i for i,p in enumerate(self.catalog) if p['id']==key),None)
        if i is None:
            self.hint.setText('Sky artwork unavailable.')
            return
        self.add_prop(i)
        self.hint.setText('Use Flight & timing to animate this object or schedule repeat visits.')

    def add_prop(self,*args,**kwargs):
        self.drop_position=kwargs.get('position')
        try:super().add_prop(*args,**kwargs)
        finally:self.drop_position=None

    def new(self,kind,**fields):
        position=getattr(self,'drop_position',None)
        if not position or not nature.contains(self.current_picture(),*position):
            fields.update(nature.place(fields,self.base[0],self.aspect))
        fields.update(outside=True,outside_scene=self.owner)
        super().new(kind,**fields)

    def change(self,group=None,**fields):
        if self.current() and not self.loading:
            if 'outside' in fields:fields['outside']=True
            if 'start' in fields or 'duration' in fields:
                start=min(max(self.begin,fields.get('start',self.current()['start'])),max(self.begin,self.end-1/self.fps))
                fields.update(start=start,duration=min(self.end-start,
                    max(1/self.fps,fields.get('duration',self.current()['duration']))))
        super().change(group,**fields)

    def change_weather(self,clip=None):
        # This subscene owns the exterior, not the indoor mantel/decor stack.
        clip=self.base[0]
        spec=scenery.spec_for(clip)
        if not spec:return super().change_weather(clip)
        self.stop_preview()
        from scene_ui import SceneDialog
        dialog=SceneDialog(self,spec,clip={k:v for k,v in clip.items() if k!='scene_id'})
        if dialog.exec():
            self.checkpoint()
            clip['animation']=deepcopy(dialog.clip['animation'])
            self.seek(self.seconds,now=True)
            self.update_buttons()
        dialog.deleteLater()

    def accept(self):
        for layer in self.layers:
            layer.update(outside=True,outside_scene=self.owner)
        super().accept()
        if self.result()!=QDialog.Accepted:return
        cut=self.project
        base,*stack=cut['clips']
        base.update(self.camera)
        p=deepcopy(self.source)
        p['clips'][self.index]=base
        # Preserve every unrelated clip's relative order and identity.
        owned=set(self.owned)
        untouched=[c for i,c in enumerate(p['clips']) if i not in owned]
        self.idx=len(untouched)+self.selected if self.current() else untouched.index(base)
        p['clips']=untouched+stack
        p['media']=cut['media']
        if 'wind' in cut:p['wind']=cut['wind']
        self.project=p


def edit(w):
    index=picture_index(w.p,w.idx,w.t)
    if index<0:
        w.note('Select a room or picture on V1 or V2 first.')
        return
    w.stop()
    dlg=OutsideEditor(w,w.p,w.t,index,w.idx)
    try:
        if dlg.exec():
            w.t=dlg.seconds
            w.insp.mixmode=False
            w.insp.tab.setChecked(True)
            w.commit(dlg.project,dlg.idx)
            w.note('Outside scene updated. Double-click its objects on T1 to edit them.')
    finally:dlg.deleteLater()


def transfer(w):
    if not 0<=w.idx<len(w.p['clips']):return
    p=deepcopy(w.p)
    c=p['clips'][w.idx]
    if c.get('layer') not in ('image','prop','text'):return
    if nature.outside(c):
        c.pop('outside_scene',None)
        c.pop('outside',None)
    else:
        at=w.t if c['start']<=w.t<c['start']+c['duration'] else c['start']
        i=top_picture(p,at)
        if i<0:
            w.note('Place the layer over a picture first.')
            return
        base=p['clips'][i]
        base['scene_id']=base.get('scene_id') or uuid4().hex
        c.update(outside=True,outside_scene=base['scene_id'])
        if not nature.contains(base,c.get('x',.5),c.get('y',.5)):
            c.update(nature.place(c,base,p['width']/p['height']))
    w.commit(p,w.idx)
