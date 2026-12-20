"""Time-scaled clip strips with direct manipulation, thumbnails and waveform envelopes."""
from __future__ import annotations
import atexit, math, subprocess, copy
import numpy as np
from PySide6.QtGui import QImage, QPixmap, QPainter, QFont, QPen, QPolygonF
from PySide6.QtCore import Qt, Signal, QRect, QRectF, QPointF, QTimer
from PySide6.QtWidgets import QWidget, QMenu, QScrollBar
from style import *
from util import TRACKS
import engine
import media_runtime
import behavior
import flight
import transitions
from transition_fx import STYLES
from burn_ui import PHASES, phase_ends

def fire_sections(clip):
    """Return only the portions of a burn visible after edits and cuts."""
    origin,offset=clip['start'],clip.get('offset',0)
    pace=clip.get('speed',1)
    start=origin-offset/pace
    for (label,color,_), elapsed in zip(PHASES.values(), phase_ends(clip['burn'])):
        end=origin+(elapsed-offset)/pace
        a,b=max(start,origin),min(end,origin+clip['duration'])
        if b>a:yield a,b,label,color
        start=end

def flight_bars(clip, scale):
    """Merge adjacent pixels once per zoom, even with thousands of visits."""
    bars=[]
    for a,b in flight.visits(clip):
        x=int(a*scale)
        end=max(x+1,int(b*scale))
        if bars and x<=bars[-1][1]:
            bars[-1]=(bars[-1][0],end)
        else:
            bars.append((x,end))
    return bars

# Long music files should never use all the preview and UI worker slots.
_envelopes=QThreadPool()
_envelopes.setMaxThreadCount(2)
atexit.register(_envelopes.waitForDone)

def preview_data(c,job=None):
    if job and job.cancel:return
    path=c['path']
    if c['track'].startswith('V'):
        r=subprocess.run([media_runtime.tool('ffmpeg'),'-hide_banner','-nostdin','-loglevel','error','-protocol_whitelist','file,pipe','-i',path,
            '-frames:v','1','-vf','scale=160:90:force_original_aspect_ratio=increase,crop=160:90','-f','image2pipe','-vcodec','png','-'],capture_output=True,timeout=12,**media_runtime.CHILD)
        return QImage.fromData(r.stdout)
    # A full envelope even for hour-long queues. Bound both the working buffer
    # and the cache instead of repeating the first part of a long recording.
    rate=2000
    period=max(.01,engine.probe(path)['duration'])
    step=max(1,round(rate*period/4000))
    args=[media_runtime.tool('ffmpeg'),'-loglevel','error','-nostdin','-protocol_whitelist','file,pipe','-i',path,
          '-vn','-ac','1','-ar',str(rate),'-f','s16le','-']
    peaks=[]
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,**media_runtime.CHILD) as process:
        while buf:=process.stdout.read(2*step*max(1,65536//step)):
            if job and job.cancel:
                process.kill()
                return
            block=np.abs(np.frombuffer(buf,'<i2').astype(np.int32))
            peaks.extend(np.maximum.reduceat(block,np.arange(0,len(block),step)).tolist())
    maximum=max(peaks,default=1) or 1
    return ([(x/maximum)**.62 for x in peaks],period)
class Timeline(QWidget):
    seek=Signal(float)
    selected=Signal(int)
    changed=Signal(dict)
    drop=Signal(list,str,float)
    command=Signal(str)
    left=112
    top=27
    def __init__(self):
        super().__init__()
        self.t=0
        self.sel=0
        self.snap=True
        self.drag=None
        self.zoom=1.
        self.cache={}
        self.jobs={}
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumHeight(173)
        self.scroll=QScrollBar(Qt.Horizontal,self)
        self.scroll.valueChanged.connect(self.update)
        self.setFocusPolicy(Qt.StrongFocus)
        self.p={'clips':[],'mix':{},'markers':[]}
        self.joins={}
        self.incoming={}
    def update_joins(self):
        self.joins=transitions.joins(self.p)
        self.incoming={j.right:j for j in self.joins.values()}
    def load(self,p,index):
        self.p=p
        self.sel=index
        self.update_joins()
        sources={(c['path'],c['track'][0]):c for c in p['clips'] if c['track']!='T1'}
        for key in self.jobs.keys()-sources.keys():
            self.jobs.pop(key).cancel=True
        for key,c in sources.items():
            if key in self.cache or key in self.jobs:continue
            job=Job(lambda j,c=c:preview_data(c,j))
            self.jobs[key]=job
            job.events.done.connect(lambda data,k=key,j=job:self.cached(k,j,data),Qt.QueuedConnection)
            job.events.failed.connect(lambda _,k=key,j=job:self.cached(k,j,None),Qt.QueuedConnection)
            _envelopes.start(job,1 if key[1]=='V' else 0)
        self.layout_tracks()
        self.update()
    def cancel_previews(self):
        for job in self.jobs.values():job.cancel=True
        self.jobs.clear()
    def cached(self,key,job,data):
        if job.cancel or self.jobs.get(key) is not job:return
        self.cache[key]=data
        if len(self.cache)>256:self.cache.pop(next(iter(self.cache)))
        self.jobs.pop(key,None)
        self.update()
    def layout_tracks(self):
        self.span=max(10,engine.length(self.p))
        self.scale=max(.0001,(self.width()-self.left-25)*self.zoom/self.span)
        self.scroll.setVisible(self.zoom>1)
        self.scroll.setGeometry(self.left,self.height()-9,self.width()-self.left,9)
        self.scroll.setPageStep(max(1,self.width()-self.left))
        self.scroll.setRange(0,max(0,int((self.width()-self.left-25)*(self.zoom-1))))
        tracks={c['track'] for c in self.p['clips']}
        rows=[k for k in TRACKS if k in tracks or k!='T1']
        # Pack non-overlapping overlays onto the same strip. Keep concurrent
        # layers independently selectable without consuming the whole editor.
        self.strips={}
        self.flights={}
        ends=[]
        for i,c in sorted(enumerate(self.p['clips']),key=lambda pair:pair[1]['start']):
            if c['track']!='T1':continue
            strip=next((j for j,end in enumerate(ends) if end<=c['start']),len(ends))
            if strip==len(ends):ends.append(0)
            ends[strip]=c['start']+c['duration']
            self.strips[i]=min(3,strip)
            if flight.enabled(c):
                self.flights[i]=flight_bars(c,self.scale)
        self.depth=max(1,min(4,len(ends)))
        weights=[1.70 if k=='V1' else 1.26 if k in tracks else .76 for k in rows]
        if 'T1' in rows:weights[rows.index('T1')]=1.26*self.depth
        self.rows={}
        self.setMinimumHeight(40+24*len(rows))
        y=self.top
        for track,weight in zip(rows,weights):
            n=y+(self.height()-self.top-(10 if self.zoom>1 else 1))*weight/sum(weights)
            self.rows[track]=(round(y),round(n-y))
            y=n
    def resizeEvent(self,e):self.layout_tracks()
    def set_zoom(self,z):
        self.zoom=2**(z/20)
        self.layout_tracks()
        self.scroll.setValue(int(self.scale*self.t-(self.width()-self.left)/2))
        self.update()
    def playhead(self,t):
        previous=self.xpos(self.t)
        self.t=t
        if self.xpos(t)>self.width()-3 or self.xpos(t)<self.left:
            self.scroll.setValue(int(t*self.scale-40))
        current=self.xpos(t)
        if current!=previous:
            self.update(min(previous,current)-9,0,abs(previous-current)+19,self.height())
    def xpos(self,t):return self.left+int(t*self.scale)-self.scroll.value()
    def time_at(self,x):return max(0,(x-self.left+self.scroll.value())/self.scale)
    def track_at(self,y):
        return next((tr for tr,(top,h) in self.rows.items() if top<=y<top+h),None)
    def rect_for(self,c,index=None):
        y,h=self.rows[c['track']]
        if c['track']=='T1':
            if index is None:index=self.p['clips'].index(c)
            strip=self.strips.get(index,0)
            y+=round((self.depth-strip-1)*h/self.depth)
            h=round(h/self.depth)
        return QRect(self.xpos(c['start']),y+2,max(5,round(c['duration']*self.scale)),max(10,h-4))
    def clips_at(self,pos):
        for i in reversed(range(len(self.p['clips']))):
            r=self.rect_for(self.p['clips'][i],i)
            if r.contains(pos):yield i,r
    def hit(self,pos):
        for i,r in self.clips_at(pos):
            return i,'left' if pos.x()<=r.left()+5 else 'right' if pos.x()>=r.right()-5 else 'move'
        return -1,'seek'
    def join_at(self,pt):
        track=self.track_at(pt.y())
        if track not in ('V1','V2') or pt.x()<self.left:return
        return min((j for i,j in self.joins.items() if self.p['clips'][i]['track']==track
                    and abs(self.xpos(j.cut)-pt.x())<=(self.join_width(j) if j.settings else 5)),
                   key=lambda j:abs(self.xpos(j.cut)-pt.x()),default=None)
    def join_width(self,j):
        return max(min(10,round(j.maximum*self.scale/2)),round(j.half*self.scale),2)
    def paint_joins(self,p):
        for i,j in self.joins.items():
            if not j.settings:continue
            x=self.xpos(j.cut)
            width=self.join_width(j)
            if x+width<self.left or x-width>self.width():continue
            lane=self.p['clips'][i]['track']
            y,h=self.rows[lane]
            p.save()
            if self.p['mix'].get(lane,{}).get('off'):p.setOpacity(.4)
            r=QRect(x-width,y+3,width*2,max(6,h-6))
            p.setBrush(QColor(17,24,35,185))
            p.setPen(QPen(QColor('#ffc292'),1))
            p.drawRoundedRect(r,3,3)
            p.drawLine(r.topLeft(),r.bottomRight())
            p.drawLine(r.bottomLeft(),r.topRight())
            title=STYLES[j.settings['kind']]
            if r.width()>p.fontMetrics().horizontalAdvance(title)+18 and r.height()>18:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(27,24,25,226))
                p.drawRoundedRect(r.adjusted(5,(h-22)//2,-5,-((h-22)//2)),3,3)
                p.setPen(QColor('#ffcca9'));p.drawText(r,Qt.AlignCenter,title)
            p.restore()
    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),'#17191f')
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setFont(QFont('Adwaita Sans',9))
        for track,(y,h) in self.rows.items():
            p.fillRect(0,y,self.width(),h-1,'#1e2026' if track!='V1' else '#23252d')
            p.fillRect(0,y,self.left-1,h-1,'#262931')
            k=track[0]
            color={'T':'#b5a3fd','V':'#82b5fc','A':'#72cdbf'}[k]
            off=self.p['mix'].get(track,{}).get('off')
            if off:color='#737982'
            icon(dict(T='type',V='video',A='sound')[k],color).paint(p,13,y+(h-16)//2,16,16)
            p.setPen(QColor(color))
            p.drawText(QRect(37,y,35,h),Qt.AlignVCenter,track)
            name=('mute' if off else 'audio') if k=='A' else ('hide' if off else 'eye')
            icon(name,'#777f8e' if off else '#abb1be').paint(p,self.left-31,y+(h-16)//2,16,16)
        p.save()
        p.setClipRect(self.left-6,0,self.width()-self.left,self.height())
        interval=next((x for x in [.05,.1,.2,.5,1,2,5,10,15,20,30,60,120,300,600,1200,1800,3600,7200,21600,43200] if x*self.scale>84),43200)
        minor=interval/5
        for i in range(int(self.time_at(self.left)/minor),int(self.time_at(self.width())/minor)+1):
            x=self.xpos(i*minor)
            if i%5==0:
                p.setPen(QColor('#2b2d34'));p.drawLine(x,22,x,self.height())
                p.setPen(QColor('#9da4b3'))
                s=stamp(i*minor)[3:] if self.span<3600 else stamp(i*minor)
                if interval<1:s=f'{i*minor:.2f}'
                p.drawText(x+5,17,s)
            p.setPen(QColor('#545866'))
            p.drawLine(x,13 if i%5==0 else 21,x,25)
        for i,c in enumerate(self.p['clips']):
            k=c['track']
            r=self.rect_for(c,i)
            if r.right()<=self.left or r.left()>=self.width():continue
            fg,bg={'V':('#86bbff','#2e5583'),'A':('#69d6c1','#1e514f'),'T':('#c3b6ff','#5b488b')}[k[0]]
            if c.get('playlist') or k=='A3':fg,bg='#c3b6ff','#52477b'
            p.save()
            if c.get('hidden') or c.get('muted') and k[0]=='A' or self.p['mix'].get(k,{}).get('off'):p.setOpacity(.35)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(bg))
            p.drawRoundedRect(r,4,4)
            p.setClipRect(r.adjusted(1,1,-1,-1),Qt.IntersectClip)
            content=self.cache.get((c.get('path',''),k[0]))
            x0=max(self.left,r.left())
            if k.startswith('V') and isinstance(content,QImage) and not content.isNull():
                thumbw=max(44,int((r.height()-2)*1.778))
                for x in range(r.left()+max(0,x0-r.left())//thumbw*thumbw,min(r.right(),self.width()),thumbw):
                    p.drawImage(QRect(x,r.y(),thumbw-1,r.height()),content)
                p.fillRect(r,QColor(18,36,64,50))
            elif k.startswith('A') and content and content[0]:
                wave,period=content
                p.setPen(QPen(QColor(fg),1.4))
                start=x0+2
                start+=max(0,(event.rect().left()-start-2)//2)*2
                for x in range(start,min(r.right(),event.rect().right()+3),2):
                    t=(x-r.left())/self.scale*c.get('speed',1)+c.get('offset',0)
                    v=wave[int(t/period*len(wave))%len(wave)]
                    h=max(1,round(v*(r.height()*.47)*c.get('volume',1)))
                    p.drawLine(x,r.center().y()-h,x,r.center().y()+h)
            name=c.get('text',c['name']).split('\n')[0]
            if i in self.flights:
                # Mark visible passes on the strip, with the gaps left dark.
                p.fillRect(r,QColor('#313244'))
                offset=self.left-self.scroll.value()
                for a,b in self.flights[i]:
                    x=a+offset
                    if x>=self.width():break
                    stop=b+offset
                    if stop<x0:continue
                    p.fillRect(x,r.top(),stop-x,r.height(),QColor('#52477b'))
                    p.fillRect(x,r.bottom()-3,stop-x,3,QColor('#b4ceff'))
            if c.get('burn'):
                name+='   ·   '+behavior.WOOD[c['burn']['wood']]
                for a,b,stage,color in fire_sections(c):
                    x=max(x0,self.xpos(a))
                    stop=min(self.width(),self.xpos(b))
                    if stop<=x:continue
                    paint=QColor(color)
                    p.fillRect(x,r.top()+1,stop-x,r.height()-2,paint.darker(190))
                    p.fillRect(x,r.bottom()-4,stop-x,4,paint)
                    text_width=p.fontMetrics().horizontalAdvance(stage)
                    if stop-x>text_width+16 and x>x0+180 and r.height()>=18:
                        p.setPen(QColor('#f8f5f0'))
                        p.drawText(QRect(x,r.top(),stop-x,r.height()-4),Qt.AlignCenter,stage)
            edge=r.right()
            if k.startswith('V'):
                before,after=self.incoming.get(i),self.joins.get(i)
                if before and before.settings:
                    x0=max(x0,r.left()+self.join_width(before))
                if after and after.settings:
                    edge-=self.join_width(after)
            width=min(270,max(0,edge-x0-14))
            level=''
            if k.startswith('A') and width>100:
                level='   ·   '+('Muted' if c.get('muted') else f"{c.get('volume',1):.0%}")
            name=p.fontMetrics().elidedText(name,Qt.ElideRight,width-p.fontMetrics().horizontalAdvance(level))+level
            nr=QRect(x0+3,r.y()+2,p.fontMetrics().horizontalAdvance(name)+13,min(r.height()-3,18))
            if width>0:
                p.setPen(Qt.NoPen);p.setBrush(QColor(16,21,31,195));p.drawRoundedRect(nr,3,3)
                p.setPen(QColor('#f3f6fa'));p.drawText(nr,Qt.AlignCenter,name)
            if c.get('playlist'):
                for t in c.get('cuts',[]):
                    x=self.xpos((t-c.get('offset',0))/c.get('speed',1)+c['start'])
                    if x<r.left() or x>r.right():continue
                    p.drawLine(x,r.top(),x,r.bottom())
            p.restore()
            p.setPen(QPen(QColor(ACCENT if self.sel==i else fg),2 if self.sel==i else .8))
            p.setBrush(Qt.NoBrush);p.drawRoundedRect(r.adjusted(1,1,-1,-1),4,4)
        self.paint_joins(p)
        for m in self.p['markers']:icon('marker','#ffce7b',13).paint(p,self.xpos(m)-6,12,13,13)
        x=self.xpos(self.t)
        p.fillRect(x,15,2,self.height(),ACCENT)
        p.setBrush(QColor(ACCENT));p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(x-6,2),QPointF(x+7,2),QPointF(x+7,12),QPointF(x+.5,19),QPointF(x-6,12)]))
        p.restore()
        p.end()
    def select_clip(self,index):
        self.sel=index
        self.selected.emit(index)
        self.update()
    def video_menu(self,menu,index):
        menu.addAction('Extend to X hours…',lambda:self.command.emit('extend_scene'))
        before=self.incoming.get(index)
        after=self.joins.get(index)
        for edit,side,cmd in ((after,'to next','transition'),(before,'from previous','previous_transition')):
            if edit:
                name='Transition '+side
                if edit.settings:
                    name+='   ·   '+STYLES[edit.settings['kind']]
                menu.addAction(name+'…',lambda checked=False,k=cmd:self.command.emit(k))
        if not before and not after:
            menu.addAction('Transition requires adjacent videos').setEnabled(False)
        if self.p['clips'][index].get('transition'):
            menu.addAction('Remove outgoing transition',lambda:self.command.emit('remove_transition'))
        menu.addSeparator()
    def mousePressEvent(self,event):
        pt=event.position().toPoint()
        track=self.track_at(pt.y())
        if pt.x()<self.left:
            if track:
                new=copy.deepcopy(self.p)
                m=new['mix'].setdefault(track,{})
                m['off']=not m.get('off')
                self.changed.emit(new)
            return
        index,mode=self.hit(pt)
        if index>=0:self.select_clip(index)
        if event.button()==Qt.RightButton and index>=0:
            menu=QMenu(self)
            hits=[i for i,_ in self.clips_at(pt)]
            if len(hits)>1 and track and track.startswith(('A','V')):
                menu.addSection('Select clip')
                for i in hits:
                    c=self.p['clips'][i]
                    level='Muted' if c.get('muted') else f"{c.get('volume',1):.0%}"
                    title=c['name'].replace('&','&&')
                    menu.addAction(f"Clip {i+1}   ·   {title}   ·   {level}",lambda checked=False,n=i:self.select_clip(n))
                menu.addSeparator()
            if track in ('V1','V2'):
                self.video_menu(menu,index)
            if track=='T1':
                menu.addAction('Edit layers…',lambda:self.command.emit('layers'))
                c=self.p['clips'][index]
                if flight.enabled(c):
                    menu.addAction('Flight && timing…',lambda:self.command.emit('flight'))
                    visits=flight.visits(c)
                    if visits:
                        t=next(((a+b)/2 for a,b in visits if a>self.t),sum(visits[0])/2)
                        menu.addAction('Jump to next visit',lambda:self.seek.emit(t))
                if c.get('burn'):
                    menu.addAction('Edit burn schedule…',lambda:self.command.emit('burn'))
                    jump=menu.addMenu('Jump to fire stage')
                    for a,b,title,_ in fire_sections(c):
                        jump.addAction(f'{title}    {stamp(a)}',lambda checked=False,t=a:self.seek.emit(t))
                menu.addSeparator()
            for title,cmd in [('Split at playhead','split'),('Duplicate','copy'),('Fill to end','fill'),('Remove','delete')]:
                menu.addAction(title,lambda checked=False,k=cmd:self.command.emit(k))
            menu.exec(event.globalPosition().toPoint())
            menu.deleteLater()
            return
        self.drag=(pt,mode,self.p)
        if mode=='seek':self.seek.emit(min(engine.length(self.p),self.time_at(pt.x())))
    def mouseDoubleClickEvent(self,event):
        pt=event.position().toPoint()
        join=self.join_at(pt)
        if join and event.button()==Qt.LeftButton:
            self.drag=None
            self.select_clip(join.left)
            self.command.emit('transition')
            return
        index,_=self.hit(pt)
        if index>=0 and self.p['clips'][index]['track']=='T1':
            self.drag=None
            self.selected.emit(index)
            self.command.emit('layers')
        else:super().mouseDoubleClickEvent(event)
    def mouseMoveEvent(self,e):
        pt=e.position().toPoint()
        if not self.drag:
            _,mode=self.hit(pt)
            join=self.join_at(pt)
            tip=''
            if join:
                if join.settings:
                    tip=STYLES[join.settings['kind']]+f"   ·   {join.settings['duration']:.2f} s\n"
                tip+='Double-click to edit the video transition'
            self.setToolTip(tip)
            self.setCursor(Qt.SizeHorCursor if mode in ('left','right') else Qt.OpenHandCursor if mode=='move' else Qt.ArrowCursor)
            return
        origin,mode,before=self.drag
        if mode=='seek':
            self.seek.emit(min(engine.length(self.p),self.time_at(pt.x())))
            return
        if (pt-origin).manhattanLength()<3:return
        self.p=copy.deepcopy(before)
        c=self.p['clips'][self.sel]
        start=c['start'];end=start+c['duration']
        delta=(pt.x()-origin.x())/self.scale
        fps=before['fps']
        points=[self.t,0]+self.p['markers']+[v for i,k in enumerate(before['clips']) if i!=self.sel for v in (k['start'],k['start']+k['duration'])]
        def snap(t):
            near=min(points,key=lambda x:abs(x-t))
            return near if self.snap and abs(t-near)*self.scale<7 else round(t*fps)/fps
        if mode=='left':
            new=max(0,min(end-1/fps,snap(start+delta)))
            c['start']=new;c['duration']=end-new
            c['offset']=max(0,c.get('offset',0)+(new-start)*c.get('speed',1))
        elif mode=='right':
            c['duration']=min(43200,max(1/fps,snap(end+delta)-start))
        else:
            c['start']=min(43200-c['duration'],max(0,snap(start+delta)))
            tr=self.track_at(pt.y())
            if tr and tr[0]==c['track'][0]:c['track']=tr
        if mode in ('left','right'):
            if flight.enabled(c):
                # Trimming a pass must not replay visits cut off the left edge.
                phase=c.get('phase',0)
                c['phase_length']=max(c.get('phase_length',0),phase+end-start)
                c['phase']=max(0.,phase+c['start']-start)
            else:
                c.pop('phase',None);c.pop('phase_length',None)
        if flight.enabled(c):
            self.flights[self.sel]=flight_bars(c,self.scale)
        if c['track'] in ('V1','V2'):
            self.update_joins()
        self.update()
    def mouseReleaseEvent(self,e):
        if self.drag and self.drag[2]!=self.p:self.changed.emit(self.p)
        self.drag=None
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():e.acceptProposedAction()
    def dragMoveEvent(self,e):e.acceptProposedAction()
    def dropEvent(self,e):
        pos=e.position()
        paths=[url.toLocalFile() for url in e.mimeData().urls() if url.isLocalFile()]
        if paths:self.drop.emit(paths,self.track_at(pos.y()) or '',round(self.time_at(pos.x()),3))
        e.acceptProposedAction()
