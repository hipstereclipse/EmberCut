"""Time-scaled clip strips with direct manipulation, thumbnails and waveform envelopes."""
from __future__ import annotations
import atexit, math, subprocess, copy
from bisect import bisect_left, bisect_right
import numpy as np
from PySide6.QtGui import QImage, QPainter, QFont, QPen, QPolygonF, QLinearGradient
from PySide6.QtCore import Qt, Signal, QRect, QRectF, QPointF, QTimer
from PySide6.QtWidgets import QWidget, QMenu, QScrollBar
from style import *
from util import TRACKS
import engine
import scenery
import media_runtime
import prop_cues
import behavior
import flight
import transitions
from transition_fx import STYLES
from burn_ui import PHASES, phase_ends

# Track ink, clip fill and edge. Music queues keep their own hue.
LANES = {
    'T': (TRACK_COLORS['T'], '#40394d', '#6a5e78'),
    'V': (TRACK_COLORS['V'], '#283c50', '#506a80'),
    'A': (TRACK_COLORS['A'], '#1d3935', '#456c62'),
    'music': ('#b5b0d5', '#33334b', '#5f5e7c'),
}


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

def preview_key(c):
    source, lane = c.get('path', ''), c['track'][0]
    if c.get('room_fires') or c.get('room_span'):
        # Different trims and fire settings can share one camera plate.
        room=c['room3d']
        fires=tuple(repr(room['objects'][pose['object']].get('fire')) for pose in c.get('room_fires',()))
        offset=c.get('offset',0)
        if offset and c.get('room_segments'):
            source=next(part['path'] for part in reversed(c['room_segments']) if part['start']<=offset)
        source=(source, offset, room.get('fire_offset',0), fires)
    return source, lane


def preview_data(c,job=None):
    if job and job.cancel:return
    path=c['path']
    if c.get('room_fires') or c.get('room_span'):
        import room_timeline
        return room_timeline.thumbnail(c,job)
    if c['track'].startswith('V'):
        scene=scenery.spec_for(c)
        if scene and path==str(scene.path):
            # Reuse the gallery preview instead of spawning an FFmpeg
            # process and decoding the full-size still for every room.
            photo=QImage(str(scenery.ART/'posters'/(scene.key+'.jpg')))
            if not photo.isNull():
                return photo.scaled(160,90,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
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


class _Spans:
    """Index time ranges by lane. Prefix maxima retain overlapping long clips."""
    def __init__(self, spans):
        self.lanes = {}
        for track, start, end, index in sorted(spans):
            starts, latest, items = self.lanes.setdefault(track, ([], [], []))
            starts.append(start)
            latest.append(max(latest[-1], end) if latest else end)
            items.append((end, index))

    def between(self, left, right):
        hits = []
        for starts, latest, items in self.lanes.values():
            lo, hi = bisect_left(latest, left), bisect_right(starts, right)
            hits.extend(i for end, i in items[lo:hi] if end >= left)
        # Project order is stacking order, independent of time or lane.
        return sorted(hits)


class Timeline(QWidget):
    seek=Signal(float)
    selected=Signal(int)
    pictureReady=Signal(object)
    changed=Signal(dict)
    drop=Signal(list,str,float)
    command=Signal(str)
    zoomChanged=Signal(int)
    triggerCue=Signal(str,float)
    editCue=Signal(float)
    roomCue=Signal(int,object)
    roomTrigger=Signal(int,str,float)
    roomFire=Signal(int,bool)
    left=112
    top=27
    def __init__(self):
        super().__init__()
        self.t=0
        self.sel=0
        self.snap=True
        self.drag=None
        self.zoom=1.
        self.zoom_level=0
        self.cache={}
        self.jobs={}
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumHeight(173)
        self.scroll=QScrollBar(Qt.Horizontal,self)
        self.scroll.valueChanged.connect(self.update)
        self.setFocusPolicy(Qt.StrongFocus)
        self.p={'clips':[],'mix':{},'markers':[]}
        self.index_clips()
        self.update_joins()
    def index_clips(self):
        self.duration=engine.length(self.p)
        self.markers=sorted(self.p['markers'])
        self.fps=int(self.p.get('fps',24))
        self.has_transitions=any(c.get('transition') for c in self.p['clips'])
        self.clips=_Spans((c['track'], c['start'], c['start']+c['duration'], i)
                          for i,c in enumerate(self.p['clips']))
    def clip_window(self,left,right):
        # A strip can be wider than its real duration at overview scale.
        indices=self.clips.between(self.time_at(left-5),self.time_at(right+1))
        if self.drag and self.drag[1]!='seek' and self.sel not in indices:
            # Only the moving clip can have left its original indexed range.
            indices.append(self.sel)
            indices.sort()
        return indices
    def update_joins(self):
        self.joins=transitions.joins(self.p)
        self.incoming={j.right:j for j in self.joins.values()}
        self.cuts=_Spans((self.p['clips'][i]['track'], j.cut-j.half, j.cut+j.half, i)
                         for i,j in self.joins.items())
    def join_window(self,left,right):
        for i in self.cuts.between(self.time_at(left-11),self.time_at(right+11)):
            yield self.joins[i]
    def load(self,p,index):
        self.drag=None
        self.p=p
        self.sel=index
        self.index_clips()
        self.update_joins()
        sources={preview_key(c):c for c in p['clips'] if c['track']!='T1'}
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
        if key[1]=='V':self.pictureReady.emit(key)
        self.update()
    def layout_tracks(self):
        self.span=max(10,self.duration)
        self.scale=max(.0001,(self.width()-self.left-25)*self.zoom/self.span)
        self.frame_grid=self.scale>=max(84,4*self.fps)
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
        overlays=((i,c) for i,c in enumerate(self.p['clips']) if c['track']=='T1')
        for i,c in sorted(overlays,key=lambda pair:pair[1]['start']):
            # The fourth strip holds all overflow, so even thousands of
            # simultaneous layers require at most four comparisons each.
            strip=next((j for j,end in enumerate(ends) if end<=c['start']),min(3,len(ends)))
            if strip==len(ends):ends.append(0)
            ends[strip]=c['start']+c['duration']
            self.strips[i]=strip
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
    def resizeEvent(self,e):
        # Preserve the left edge when resizing a zoomed timeline.
        left=self.time_at(self.left) if hasattr(self,'scale') else 0.
        self.layout_tracks()
        self.scroll.setValue(round(self.scale*left))
    def set_zoom(self,z,anchor=None):
        z=max(0,min(260,z))
        if self.zoom_level==z:return
        self.zoom_level=z
        if anchor is None:
            at,offset=self.t,(self.width()-self.left)/2
        else:
            at,offset=self.time_at(anchor),anchor-self.left
        self.zoom=2**(z/20)
        self.layout_tracks()
        self.scroll.setValue(round(self.scale*at-offset))
        self.zoomChanged.emit(z)
        self.update()
    def wheelEvent(self,event):
        if self.drag:
            event.ignore()
            return
        pixels=event.pixelDelta()
        angle=event.angleDelta()
        if event.modifiers() & Qt.ControlModifier:
            delta=angle.y() or angle.x() or pixels.y() or pixels.x()
            if delta:
                step=max(1,round(abs(delta)/12))
                x=max(self.left,min(self.width()-25,event.position().x()))
                self.set_zoom(self.zoom_level+(step if delta>0 else -step),x)
        elif self.scroll.maximum():
            delta=pixels.x() or pixels.y() or round((angle.x() or angle.y())*.8)
            self.scroll.setValue(self.scroll.value()-delta)
        else:
            event.ignore()
            return
        event.accept()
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
        if pos.x()<self.left or pos.y()<self.top:return
        for i in reversed(self.clip_window(pos.x(),pos.x())):
            r=self.rect_for(self.p['clips'][i],i)
            if r.contains(pos):yield i,r
    def hit(self,pos):
        for i,r in self.clips_at(pos):
            # Keep a move target between both trim handles even at fit scale.
            grip=min(6,max(1,(r.width()-3)//2))
            return i,'left' if pos.x()<r.left()+grip else 'right' if pos.x()>r.right()-grip else 'move'
        return -1,'seek'
    def join_at(self,pt):
        track=self.track_at(pt.y())
        if track not in ('V1','V2') or pt.x()<self.left:return
        return min((j for j in self.join_window(pt.x(),pt.x()) if self.p['clips'][j.left]['track']==track
                    and abs(self.xpos(j.cut)-pt.x())<=(self.join_width(j) if j.settings else 5)),
                   key=lambda j:abs(self.xpos(j.cut)-pt.x()),default=None)
    def join_width(self,j):
        return max(min(10,round(j.maximum*self.scale/2)),round(j.half*self.scale),2)
    def cue_bars(self,c):
        if c.get('room3d'):
            import room_cues
            sections = room_cues.sections(c)
        else:
            sections = prop_cues.sections(c)
        for a,b,row in sections:
            x=self.xpos(a)
            if x>=self.width():break
            stop=max(x+3,self.xpos(b))
            if stop>=self.left:yield x,stop,row
    def cue_at(self,index,pt):
        if index<0:return
        clip=self.p['clips'][index]
        if not clip.get('room3d') and not (clip.get('cues') and prop_cues.enabled(clip)):return
        rect=self.rect_for(clip,index)
        if not rect.contains(pt) or pt.y()<rect.bottom()-min(12,rect.height()//2):return
        # The latest cue is drawn on top of any overlapping earlier cues.
        return next((row for x,stop,row in reversed(list(self.cue_bars(clip)))
                     if x-2<=pt.x()<=max(x+6,stop)),None)
    def paint_cues(self,p,c,r):
        y=r.bottom()-min(7,r.height()//3)
        p.setPen(Qt.NoPen)
        for x,stop,row in self.cue_bars(c):
            p.fillRect(x,y-2,stop-x,6,QColor('#392e20'))
            p.fillRect(x,y-1,stop-x,3,QColor(ACCENT))
            p.setBrush(QColor(INK))
            p.drawPolygon(QPolygonF([QPointF(x,y),QPointF(x+3,y-4),
                                     QPointF(x+6,y),QPointF(x+3,y+4)]))
    def paint_joins(self,p,area):
        if not self.has_transitions:return
        for j in self.join_window(area.left(),area.right()):
            if not j.settings:continue
            x=self.xpos(j.cut)
            width=self.join_width(j)
            if x+width<self.left or x-width>self.width():continue
            lane=self.p['clips'][j.left]['track']
            y,h=self.rows[lane]
            p.save()
            if self.p['mix'].get(lane,{}).get('off'):p.setOpacity(.4)
            r=QRect(x-width,y+3,width*2,max(6,h-6))
            p.setBrush(QColor(15,17,20,195))
            p.setPen(QPen(QColor(ACCENT),1))
            p.drawRoundedRect(r,3,3)
            p.drawLine(r.topLeft(),r.bottomRight())
            p.drawLine(r.bottomLeft(),r.topRight())
            title=STYLES[j.settings['kind']]
            if r.width()>p.fontMetrics().horizontalAdvance(title)+18 and r.height()>18:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(22,21,21,236))
                p.drawRoundedRect(r.adjusted(5,(h-22)//2,-5,-((h-22)//2)),3,3)
                p.setPen(QColor('#f3dab9'));p.drawText(r,Qt.AlignCenter,title)
            p.restore()
    def paint_tracks(self,p,area):
        for track,(y,h) in self.rows.items():
            p.fillRect(self.left,y,self.width()-self.left,h-1,'#17191d' if track!='V1' else '#1b1e22')
        if area.left()>=self.left:return
        clips=self.p['clips']
        active=clips[self.sel]['track'] if 0<=self.sel<len(clips) else None
        font=QFont(self.font())
        font.setPixelSize(10)
        font.setWeight(QFont.DemiBold)
        font.setLetterSpacing(QFont.AbsoluteSpacing,1.3)
        p.setFont(font)
        p.setPen(QColor(MUTED))
        p.drawText(QRect(14,0,self.left-14,self.top),Qt.AlignVCenter,'TRACKS')
        font.setLetterSpacing(QFont.AbsoluteSpacing,.3)
        for track,(y,h) in self.rows.items():
            p.fillRect(0,y,self.left-1,h-1,'#302a24' if track==active else '#202227')
            if track==active:
                p.fillRect(0,y,2,h-1,ACCENT)
            k=track[0]
            off=self.p['mix'].get(track,{}).get('off')
            color='#898b92' if off else LANES[k][0]
            size=min(15,h)
            symbol={'T':'layers','V':'video','A':'sound'}[k]
            icon(symbol,color).paint(p,21-size//2,y+(h-size)//2,size,size)
            font.setPixelSize(min(12,h-1))
            p.setFont(font)
            p.setPen(QColor(ACCENT if track==active else color))
            p.drawText(QRect(37,y,35,h),Qt.AlignVCenter,track)
            name=('mute' if off else 'audio') if k=='A' else ('hide' if off else 'eye')
            icon(name,'#888a90' if off else '#b7b8bc').paint(p,self.left-22-size//2,y+(h-size)//2,size,size)
    def marker_at(self,pt):
        if not self.markers or not (13<=pt.y()<self.top and pt.x()>=self.left):return
        t=self.time_at(pt.x())
        pos=bisect_left(self.markers,t)
        near=min(self.markers[max(0,pos-1):pos+1],key=lambda m:abs(m-t))
        if abs(self.xpos(near)-pt.x())<=6:return near
    def seek_time(self,pt):
        marker=self.marker_at(pt)
        t=self.time_at(pt.x())
        if marker is not None:t=marker
        elif self.frame_grid:t=round(t*self.fps)/self.fps
        return min(self.duration,t)
    def paint_ruler(self,p,area):
        font=QFont(['Adwaita Mono','Consolas','DejaVu Sans Mono','monospace'])
        font.setPixelSize(11)
        p.setFont(font)
        if self.frame_grid:
            # At editing scale the ticks and seek targets share a frame grid.
            minor=1/self.fps
            divisions=next(n for n in range(1,self.fps+1)
                           if self.fps%n==0 and n*self.scale>=84*self.fps)
        else:
            steps=(.5,1,2,5,10,15,20,30,60,120,300,600,1200,1800,3600,7200,21600,43200)
            interval=next((x for x in steps if x*self.scale>84),43200)
            divisions=5
            minor=interval/divisions
        # Include adjacent labels that can extend into a playhead repaint.
        left=max(self.left,area.left()-128)
        right=min(self.width(),area.right()+128)
        label_end=self.left
        for i in range(int(self.time_at(left)/minor),int(self.time_at(right)/minor)+1):
            x=self.xpos(i*minor)
            if i%divisions==0:
                if not self.frame_grid or i%self.fps==0:
                    p.fillRect(x,self.top,1,self.height(),'#25272c')
                if self.frame_grid:
                    s=stamp(i/self.fps,self.fps)
                else:
                    s=stamp(i*minor)
                    if interval<1:s+=('.5' if (i//divisions)%2 else '.0')
                if self.span<3600:s=s[3:]
                width=p.fontMetrics().horizontalAdvance(s)
                pos=min(x+5,self.width()-width-6)
                if pos>=label_end:
                    p.setPen(QColor('#b0b2b7'))
                    p.drawText(pos,13,s)
                    label_end=pos+width+8
                p.fillRect(x,15,1,11,'#707277')
            else:
                p.fillRect(x,21,1,5,'#44464c')
    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),CANVAS)
        p.fillRect(0,1,self.width(),self.top-2,'#14161a')
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        area=event.rect()
        self.paint_tracks(p,area)
        p.save()
        p.setClipRect(self.left,0,self.width()-self.left,self.height())
        self.paint_ruler(p,area)
        font=QFont(self.font())
        font.setWeight(QFont.Medium)
        for i in self.clip_window(area.left(),area.right()):
            c=self.p['clips'][i]
            k=c['track']
            r=self.rect_for(c,i)
            if r.right()<=self.left or not area.intersects(r):continue
            fg,bg,border=LANES['music' if c.get('playlist') or k=='A3' else k[0]]
            p.save()
            stripe=0
            timed=c.get('cues') and prop_cues.enabled(c)
            if c.get('room3d'):
                import room_life
                timed=c['room3d'].get('model_motion',True) and room_life.has_cues(c['room3d'])
            if timed:stripe=min(10,r.height()//3)
            if i in self.flights or c.get('burn'):
                stripe=3 if r.height()>=18 else 2
            font.setPixelSize(max(9,min(12,r.height()-4-stripe//2)))
            p.setFont(font)
            muted=c.get('hidden') or c.get('muted') and k[0]=='A' or self.p['mix'].get(k,{}).get('off')
            if muted:p.setOpacity(.48)
            p.setPen(Qt.NoPen)
            surface=QLinearGradient(0,r.y(),0,r.bottom())
            surface.setColorAt(0,QColor(bg).lighter(112))
            surface.setColorAt(1,QColor(bg))
            p.setBrush(surface)
            p.drawRoundedRect(r,3,3)
            p.setClipRect(r.adjusted(1,1,-1,-1),Qt.IntersectClip)
            content=self.cache.get(preview_key(c))
            x0=max(self.left,r.left())
            if k.startswith('V') and isinstance(content,QImage) and not content.isNull():
                thumbw=max(44,int((r.height()-2)*1.778))
                first=r.left()+(max(x0,area.left())-r.left())//thumbw*thumbw
                for x in range(first,min(r.right(),area.right()+1),thumbw):
                    p.drawImage(QRect(x,r.y(),thumbw-1,r.height()),content)
                p.fillRect(r,QColor(14,21,28,73))
            elif k.startswith('A') and content and content[0]:
                wave,period=content
                p.setRenderHint(QPainter.Antialiasing,False)
                p.setPen(QColor(fg).darker(115))
                start=x0+2
                start+=max(0,(area.left()-start-2)//2)*2
                center=r.center().y()
                magnitude=r.height()*.44*c.get('volume',1)
                speed=c.get('speed',1)/self.scale
                origin=c.get('offset',0)
                for x in range(start,min(r.right(),area.right()+3),2):
                    t=(x-r.left())*speed+origin
                    v=wave[int(t/period*len(wave))%len(wave)]
                    h=max(1,round(v*magnitude))
                    p.drawLine(x,center-h,x,center+h)
            name=c.get('text',c['name']).split('\n')[0]
            if i in self.flights:
                # Mark visible passes on the strip, with the gaps left dark.
                p.fillRect(r,QColor('#262430'))
                offset=self.left-self.scroll.value()
                bars=self.flights[i]
                first=max(0,bisect_left(bars,(max(x0,area.left())-offset,))-1)
                for j in range(first,len(bars)):
                    a,b=bars[j]
                    x=a+offset
                    if x>area.right():break
                    stop=b+offset
                    if stop<x0:continue
                    p.fillRect(x,r.top(),stop-x,r.height(),QColor(bg))
                    p.fillRect(x,r.bottom()-stripe,stop-x,stripe,QColor(fg))
            if c.get('room_fires'):
                import room_fire
                # Leave the camera thumbnails and amber action bars visible.
                for fire in room_fire.layers(c):
                    if fire.get('burn'):
                        for a,b,stage,color in fire_sections(fire):
                            x=max(x0,self.xpos(a))
                            stop=min(self.width(),self.xpos(b))
                            if stop>x:p.fillRect(x,r.bottom()-3,stop-x,3,QColor(color))
                        stripe=max(stripe,3)
                        break
            if c.get('burn'):
                name+='   ·   '+behavior.WOOD[c['burn']['wood']]
                for a,b,stage,color in fire_sections(c):
                    x=max(x0,self.xpos(a))
                    stop=min(self.width(),self.xpos(b))
                    if stop<=x:continue
                    paint=QColor(color)
                    p.fillRect(x,r.top()+1,stop-x,r.height()-2,paint.darker(235))
                    p.fillRect(x,r.bottom()-stripe,stop-x,stripe,paint)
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
            width=min(270,max(0,edge-x0-18))
            level=''
            if k.startswith('A') and width>100:
                level='   ·   '+('Muted' if c.get('muted') else f"{c.get('volume',1):.0%}")
            name=p.fontMetrics().elidedText(name,Qt.ElideRight,width-p.fontMetrics().horizontalAdvance(level))+level
            if c.get('playlist'):
                p.setPen(QColor('#e1dbed'))
                for t in c.get('cuts',[]):
                    x=self.xpos((t-c.get('offset',0))/c.get('speed',1)+c['start'])
                    if x<r.left() or x>r.right():continue
                    p.drawLine(x,r.top(),x,r.bottom())
            if timed:self.paint_cues(p,c,r)
            if width and name:
                end=x0+p.fontMetrics().horizontalAdvance(name)+15
                height=r.height()-stripe
                if k[0] in ('V','A') or stripe:
                    # Keep the label legible on detailed film strips and waveforms.
                    shade=QLinearGradient(end,0,end+28,0)
                    shade.setColorAt(0,QColor(11,14,18,235 if k[0]=='A' else 205))
                    shade.setColorAt(1,QColor(11,14,18,0))
                    # Don't cover the timing stripe under the title.
                    p.fillRect(QRect(x0,r.y(),end+28-x0,height),shade)
                if muted:p.setOpacity(.72)
                p.setPen(QColor(INK))
                p.drawText(QRect(x0+9,r.y(),width,height),Qt.AlignVCenter | Qt.TextSingleLine,name)
            p.restore()
            selected=self.sel==i
            inset=1 if selected else .5
            p.setPen(QPen(QColor(ACCENT if selected else '#45464b' if muted else border),2*inset))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(r).adjusted(inset,inset,-inset,-inset),3,3)
            if selected and r.width()>20:
                grip=min(12,r.height()-7)
                for x in (r.left()+3,r.right()-4):
                    p.fillRect(x,r.y()+(r.height()-grip)//2,2,grip,ACCENT)
        font.setPixelSize(12)
        p.setFont(font)
        self.paint_joins(p,area)
        p.restore()
        x=self.xpos(self.t)
        if x>=self.left:
            p.fillRect(x-1,23,3,self.height(),QColor(0,0,0,95))
            p.fillRect(x,23,1,self.height(),ACCENT)
            p.setBrush(QColor(ACCENT));p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(x-5,15),QPointF(x+6,15),QPointF(x+6,21),
                                     QPointF(x+.5,27),QPointF(x-5,21)]))
        lo=bisect_left(self.markers,self.time_at(area.left()-7))
        hi=bisect_right(self.markers,self.time_at(area.right()+7))
        for m in self.markers[lo:hi]:
            at=self.xpos(m)
            if self.left<=at<self.width():
                if abs(x-at)<=2:
                    icon('marker','#392e20',10).paint(p,x-5,14,10,10)
                else:
                    icon('marker',ACCENT,12).paint(p,at-6,14,12,12)
        p.end()
    def select_clip(self,index):
        self.sel=index
        self.selected.emit(index)
        self.update()
    def video_menu(self,menu,index):
        clip=self.p['clips'][index]
        if clip.get('room3d'):
            import room_cues, room_fire, room_timeline
            menu.addAction('Edit 3D room…',lambda:self.command.emit('room3d'))
            hearths=list(room_timeline.hearths(clip))
            fires={f['object']:f for f in room_fire.layers(clip)}
            for i,obj in hearths:
                group=menu if len(hearths)==1 else menu.addMenu(f"{i+1} · {obj['name']}".replace('&','&&'))
                group.addAction('Wood && flame color…',lambda checked=False,n=i:self.roomFire.emit(n,False))
                group.addAction('Burn schedule…',lambda checked=False,n=i:self.roomFire.emit(n,True))
                if fires.get(i,{}).get('burn'):
                    self.fire_menu(group,fires[i])
            room_cues.menu(menu,clip,self.t,self.roomTrigger.emit,
                           lambda i:self.roomCue.emit(i,None),self.seek.emit)
            menu.addSeparator()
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
    def fire_menu(self,menu,c):
        jump=menu.addMenu('Jump to fire stage')
        for a,b,title,_ in fire_sections(c):
            jump.addAction(f'{title}    {stamp(a,self.fps)}',lambda checked=False,t=a:self.seek.emit(t))
        jump.setEnabled(bool(jump.actions()))
    def cue_menu(self,menu,c):
        when=self.t
        trigger=menu.addMenu('Trigger at playhead')
        trigger.setEnabled(c['start']<=when<c['start']+c['duration'])
        for state,title in behavior.states(c).items():
            trigger.addAction(title.replace('&','&&'),lambda checked=False,s=state:self.triggerCue.emit(s,when))
        menu.addAction('Schedule cues…',lambda:self.command.emit('prop_cues'))
        starts=[a for a,_,_ in prop_cues.sections(c)]
        if starts:
            when_next=next((t for t in starts if t>when+1e-7),starts[0])
            menu.addAction('Jump to next cue',lambda:self.seek.emit(when_next))
    def mousePressEvent(self,event):
        pt=event.position().toPoint()
        track=self.track_at(pt.y())
        if event.button() not in (Qt.LeftButton,Qt.RightButton):return
        if pt.x()<self.left:
            if track and event.button()==Qt.LeftButton:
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
                if len(hits)>1:
                    layers=menu.addMenu('Select layer')
                    for i in hits:
                        title=self.p['clips'][i]['name'].replace('&','&&')
                        layers.addAction(f'{i+1}   ·   {title}',lambda checked=False,n=i:self.select_clip(n))
                menu.addAction('Edit layers…',lambda:self.command.emit('layers'))
                c=self.p['clips'][index]
                if prop_cues.enabled(c):
                    self.cue_menu(menu,c)
                if flight.enabled(c):
                    menu.addAction('Flight && timing…',lambda:self.command.emit('flight'))
                    visits=flight.visits(c)
                    if visits:
                        t=next(((a+b)/2 for a,b in visits if a>self.t),sum(visits[0])/2)
                        menu.addAction('Jump to next visit',lambda:self.seek.emit(t))
                if c.get('burn'):
                    menu.addAction('Edit burn schedule…',lambda:self.command.emit('burn'))
                    self.fire_menu(menu,c)
                menu.addSeparator()
            for title,cmd in [('Split at playhead','split'),('Duplicate','copy'),('Fill to end','fill'),('Remove','delete')]:
                menu.addAction(title,lambda checked=False,k=cmd:self.command.emit(k))
            menu.exec(event.globalPosition().toPoint())
            menu.deleteLater()
            return
        if event.button()!=Qt.LeftButton:return
        self.drag=(pt,mode,self.p)
        self.snap_points=None
        if mode=='seek':self.seek.emit(self.seek_time(pt))
    def mouseDoubleClickEvent(self,event):
        pt=event.position().toPoint()
        join=self.join_at(pt)
        if join and event.button()==Qt.LeftButton:
            self.drag=None
            self.select_clip(join.left)
            self.command.emit('transition')
            return
        index,_=self.hit(pt)
        if index>=0 and event.button()==Qt.LeftButton and self.p['clips'][index].get('room3d'):
            self.drag=None
            self.select_clip(index)
            cue=self.cue_at(index,pt)
            if cue:self.roomCue.emit(cue['object'],cue['start'])
            else:self.command.emit('room3d')
            return
        if index>=0 and self.p['clips'][index]['track']=='T1':
            self.drag=None
            self.selected.emit(index)
            cue=self.cue_at(index,pt)
            if cue:self.editCue.emit(cue['start'])
            else:self.command.emit('layers')
        else:super().mouseDoubleClickEvent(event)
    def mouseMoveEvent(self,e):
        pt=e.position().toPoint()
        if not self.drag:
            index,mode=self.hit(pt)
            join=self.join_at(pt)
            tip=''
            if pt.y()<self.top and pt.x()>=self.left:
                marker=self.marker_at(pt)
                tip=('Marker   ' if marker is not None else '')+stamp(self.seek_time(pt),self.fps)
                tip+='\nCtrl+wheel   Zoom here   ·   Wheel   Pan\nShift+← / →   Markers   ·   Ctrl+J   Go to timecode'
            elif join:
                if join.settings:
                    tip=STYLES[join.settings['kind']]+f"   ·   {join.settings['duration']:.2f} s\n"
                tip+='Double-click to edit the video transition'
            elif index>=0 and self.p['clips'][index].get('room3d'):
                clip=self.p['clips'][index]
                cue=self.cue_at(index,pt)
                if cue:
                    length=cue['duration']/clip.get('speed',1)
                    tip=f"{cue['title']}   ·   {length:g} s\nDouble-click to edit this cue"
                else:
                    tip='Double-click to edit the room. Right-click for shot controls.'
            elif index>=0 and prop_cues.enabled(self.p['clips'][index]):
                clip=self.p['clips'][index]
                cue=self.cue_at(index,pt)
                if cue:
                    title=behavior.states(clip)[cue['state']]
                    length=cue['duration']/clip.get('speed',1)
                    tip=f'{title}   ·   {length:g} s\nDouble-click to edit this cue'
                else:tip='Right-click to trigger an animation or schedule cues'
            self.setToolTip(tip)
            self.setCursor(Qt.SizeHorCursor if mode in ('left','right') else Qt.OpenHandCursor if mode=='move'
                           else Qt.PointingHandCursor if self.marker_at(pt) is not None else Qt.ArrowCursor)
            return
        origin,mode,before=self.drag
        if mode=='seek':
            self.seek.emit(self.seek_time(pt))
            return
        if (pt-origin).manhattanLength()<3:
            if self.p is not before:self.restore_drag()
            return
        # A drag changes only scalar fields on one clip. Keep every nested
        # structure read-only until the editor commits a new undo snapshot.
        self.p=dict(before,clips=before['clips'].copy())
        c=self.p['clips'][self.sel]=before['clips'][self.sel].copy()
        start=c['start'];end=start+c['duration']
        delta=(pt.x()-origin.x())/self.scale
        fps=before['fps']
        def snap(t):
            if self.snap:
                if self.snap_points is None:
                    self.snap_points=sorted([0]+self.markers+[
                        v for i,k in enumerate(before['clips']) if i!=self.sel
                        for v in (k['start'],k['start']+k['duration'])])
                pos=bisect_left(self.snap_points,t)
                adjacent=self.snap_points[max(0,pos-1):pos+1]
                near=min([self.t]+adjacent,key=lambda x:abs(x-t))
                if abs(t-near)*self.scale<7:return near
            return round(t*fps)/fps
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
        # Plain cuts have no visual until the next hover. Rebuild those once
        # on release, while keeping actual transitions live during a trim.
        if c['track'] in ('V1','V2') and self.has_transitions:
            self.update_joins()
        self.update()
    def restore_drag(self):
        self.p=self.drag[2]
        self.update_joins()
        self.layout_tracks()
        self.update()
    def keyPressEvent(self,e):
        if self.drag and self.drag[1]!='seek' and e.key()==Qt.Key_Escape:
            self.restore_drag()
            self.drag=None
            return
        super().keyPressEvent(e)
    def mouseReleaseEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        drag,self.drag=self.drag,None
        if drag and drag[2]!=self.p:
            self.index_clips()
            if not self.has_transitions and self.p['clips'][self.sel]['track'].startswith('V'):
                self.update_joins()
            self.changed.emit(self.p)
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():e.acceptProposedAction()
    def dragMoveEvent(self,e):e.acceptProposedAction()
    def dropEvent(self,e):
        pos=e.position()
        paths=[url.toLocalFile() for url in e.mimeData().urls() if url.isLocalFile()]
        if paths:self.drop.emit(paths,self.track_at(pos.y()) or '',round(self.time_at(pos.x()),3))
        e.acceptProposedAction()
