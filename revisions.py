"""Independent recovery journals and a non-destructive timeline comparison viewer."""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import time
from uuid import uuid4

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QListWidget, QListWidgetItem, QVBoxLayout,
    QHBoxLayout, QLabel, QSplitter, QWidget, QLineEdit, QSlider)
from PySide6.QtGui import QPainter, QImage, QColor
import engine
from player import _StillCache, _snapshot
from style import Job, label, button, stamp
import util


class Journal:
    def __init__(self, root=None):
        self.root = Path(root or util.DATA/'recovery')
        self.session = uuid4().hex
        self.pending = self.root / (self.session+'.json')
        self.untitled = uuid4().hex

    def finish(self):
        self.pending.unlink(missing_ok=True)
        self.untitled = uuid4().hex

    def write(self, project, path, dirty):
        source = str(Path(path).resolve()) if path else ''
        key = sha256((source or self.untitled).encode()).hexdigest()[:24]
        folder = self.root/key
        name = f'{time.time_ns()}-{self.session[:8]}'
        dest = folder/(name+'.ember')
        util.savejson(dest,project)
        meta = dict(source=source,title=project['title'],file=dest.name,pid=os.getpid(),
                    time=time.time(),session=self.session,dirty=dirty)
        util.savejson(dest.with_suffix('.json'),meta)
        if dirty:
            util.savejson(self.pending,dict(meta,folder=key))
        else:
            self.pending.unlink(missing_ok=True)
        # Do not expire another open instance's last recoverable state.
        keep = {data.get('file') for _,data in self.markers()}
        for old in sorted(folder.glob('*.ember'),reverse=True)[24:]:
            if old.name not in keep:
                old.unlink(missing_ok=True)
                old.with_suffix('.json').unlink(missing_ok=True)
        return dest

    def markers(self):
        for marker in self.root.glob('*.json'):
            try:
                data=json.loads(marker.read_text())
                if isinstance(data,dict):yield marker,data
            except (ValueError,OSError):
                continue

    def interrupted(self):
        for marker,data in self.markers():
            try:
                if marker==self.pending or Path('/proc',str(int(data['pid']))).exists():continue
                file = self.root/Path(data['folder']).name/Path(data['file']).name
                if file.is_file():yield file,marker
            except (TypeError,KeyError,ValueError):
                continue

    def entries(self):
        unexpected = dict(self.interrupted())
        rows=[]
        for file in self.root.glob('*/*.ember'):
            try:
                info = json.loads(file.with_suffix('.json').read_text())
                when = float(info['time'])
                title = str(info['title'])
                source = str(info['source'])
                description = datetime.fromtimestamp(when).strftime('%b %d, %Y    %H:%M:%S')
                tag = 'Interrupted' if file in unexpected else 'Draft' if info['dirty'] else 'Saved'
                rows.append((when,file,title,description+'   ·   '+tag,source,unexpected.get(file)))
            except (OSError,ValueError,OverflowError,TypeError,KeyError):
                continue
        return sorted(rows,reverse=True)


def change(a,b):
    if not a:return 'Initial state'
    delta=len(b['clips'])-len(a['clips'])
    if delta:return ('Added' if delta>0 else 'Removed')+f' {abs(delta)} clip'+('s' if abs(delta)>1 else '')
    for x,y in zip(a['clips'],b['clips']):
        if x!=y:
            keys=[k for k in sorted(set(x)|set(y)) if x.get(k)!=y.get(k)]
            return (', '.join(keys[:2]).replace('_',' ').capitalize()+'   ·   '+str(y.get('name') or y['track']))
    return ', '.join(k.replace('_',' ') for k in b if a.get(k)!=b[k]).capitalize() or 'Project'


class Wipe(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(340,215)
        self.a=self.b=QImage()
        self.at=.5
        self.setCursor(Qt.SplitHCursor)

    def mouseMoveEvent(self,e):
        self.at=max(0.,min(1.,e.position().x()/self.width()))
        self.update()
    mousePressEvent=mouseMoveEvent

    def paintEvent(self,e):
        with QPainter(self) as brush:
            brush.fillRect(self.rect(),QColor('#0c0d10'))
            x=round(self.width()*self.at)
            brush.setRenderHint(QPainter.SmoothPixmapTransform)
            for im,left,w in ((self.a,0,x),(self.b,x,self.width()-x)):
                if im.isNull():continue
                r=im.rect()
                r.setSize(im.size().scaled(self.size(),Qt.KeepAspectRatio))
                r.moveCenter(self.rect().center())
                brush.setClipRect(left,0,w,self.height())
                brush.drawImage(r,im)
            brush.setClipping(False)
            brush.setPen(QColor('#ffba81'))
            brush.drawLine(x,0,x,self.height())


class History(QDialog):
    def __init__(self,w,recover=False):
        super().__init__(w)
        self.w=w
        self.recover=recover
        self.chosen=None
        self.job=None
        self.delayed=QTimer(self,interval=140,singleShot=True)
        self.delayed.timeout.connect(self.preview)
        self.resize(1020,580)
        self.setWindowTitle('Project recovery' if recover else 'Visual history')
        root=QVBoxLayout(self)
        root.setContentsMargins(18,16,18,16)
        root.addWidget(label('Project recovery' if recover else 'Compare edits','head'))
        root.addWidget(label('Open a separate copy. The saved project stays intact.' if recover else
                'Drag across the preview to compare a revision with the current cut. Restoring adds an undo step.','hint'))
        columns=QSplitter()
        root.addWidget(columns,1)
        sidebar=QWidget()
        col=QVBoxLayout(sidebar)
        col.setContentsMargins(0,8,10,8)
        self.list=QListWidget()
        self.list.setMinimumWidth(245)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        search=QLineEdit()
        search.setPlaceholderText('Filter by project or file…' if recover else 'Filter edits…')
        col.addWidget(search)
        col.addWidget(self.list,1)
        columns.addWidget(sidebar)
        self.rows=[]
        initial=0
        if recover:
            for _,file,title,detail,source,marker in w.journal.entries():
                if marker and not any(row[1] for row in self.rows):initial=len(self.rows)
                self.add(title,detail,file,marker,source)
            old=util.DATA/'last-draft.ember'
            if old.exists():self.add('Last local draft','Most recent backup',old,None)
        else:
            self.add('Original','Last saved or opened',w.original,-1)
            states=w.back+[(w.p,w.idx)]+list(reversed(w.next))
            for i in reversed(range(len(states))):
                p,idx=states[i]
                name=change(states[i-1][0] if i else None,p)
                detail='Current' if i==len(w.back) else 'Redo' if i>len(w.back) else 'Undo'
                self.add(name,f'{detail}    ·    {len(p["clips"])} clips',p,idx)
            if len(w.back):initial=len(w.next)+2
        search.textChanged.connect(self.filter)
        area=QWidget()
        col=QVBoxLayout(area)
        self.wipe=Wipe()
        col.addWidget(self.wipe,1)
        row=QHBoxLayout()
        row.addWidget(label('Selected revision','section'))
        row.addStretch()
        row.addWidget(label('Current cut','section'))
        col.addLayout(row)
        self.scrub=QSlider(Qt.Horizontal)
        self.scrub.valueChanged.connect(self.schedule)
        col.addWidget(self.scrub)
        self.info=label('','hint')
        self.info.setWordWrap(True)
        col.addWidget(self.info)
        columns.addWidget(area)
        columns.setSizes([310,670])
        footer=QHBoxLayout()
        footer.addStretch()
        footer.addWidget(button('Cancel',self.reject))
        self.use=button('Open copy' if recover else 'Restore revision',self.accept,'accent')
        self.use.setEnabled(False)
        footer.addWidget(self.use)
        root.addLayout(footer)
        self.list.currentRowChanged.connect(self.select)
        if self.rows:self.list.setCurrentRow(initial)
        else:self.info.setText('There are no local drafts yet.')

    def add(self,title,detail,value,idx,tip=''):
        item=QListWidgetItem(str(title)+'\n'+detail,self.list)
        item.setToolTip(tip or str(title))
        from PySide6.QtCore import QSize
        size=QSize(200,52)
        item.setSizeHint(size)
        self.rows.append((value,idx))

    def filter(self,text):
        for i in range(self.list.count()):
            item=self.list.item(i)
            item.setHidden(text.casefold() not in (item.text()+item.toolTip()).casefold())
        self.list.setCurrentRow(next((i for i in range(len(self.rows)) if not self.list.item(i).isHidden()),-1))

    def select(self,n):
        if self.job:self.job.cancel=True
        self.delayed.stop()
        self.use.setEnabled(False)
        self.chosen=None
        self.wipe.a=self.wipe.b=QImage()
        self.wipe.update()
        if n<0:return
        p,idx=self.rows[n]
        try:
            if self.recover:p=util.loadproject(p)
            self.chosen=(p,idx)
            self.use.setEnabled(self.recover or p!=self.w.p)
            self.scrub.setRange(0,max(0,round(engine.length(p)*p['fps'])-1))
            self.scrub.setValue(round(self.w.t*p['fps']))
            self.wipe.at=1. if self.recover else .5
            self.schedule()
        except Exception as exc:self.info.setText(str(exc))

    def schedule(self):
        if self.job:self.job.cancel=True
        self.info.setText('Preparing preview…')
        self.delayed.start()

    def preview(self):
        if not self.chosen:return
        p=self.chosen[0]
        t=self.scrub.value()/p['fps']
        views=[_snapshot(util.mixed(cut)) for cut in (p,self.w.p)]
        def work(job):
            cache=_StillCache()
            return [cache.read(job,cut,min(t,max(0,engine.length(cut)-1/cut['fps'])))
                    if engine.length(cut) and not job.cancel else QImage() for cut in views]
        def done(images):
            if job.cancel:return
            self.wipe.a,self.wipe.b=images
            self.wipe.update()
            self.info.setText(stamp(t,p['fps'])+f'     ·     {len(p["clips"])} clips     ·     {p["width"]} × {p["height"]}')
        job=self.job=Job(work)
        job.start(done,lambda msg:None if job.cancel else self.info.setText(msg[:260]))

    def done(self,result):
        self.delayed.stop()
        if self.job:self.job.cancel=True
        super().done(result)


def show(w,recover=False):
    w.stop()
    dlg=History(w,recover)
    if dlg.exec() and dlg.chosen:
        p,idx=dlg.chosen
        if recover:
            if w.confirm():
                w.switch(deepcopy(p))
                w.recovered=True
                w.dirty=True
                w.fit_title()
                w.autosave.start()
                if idx:
                    try:idx.unlink(missing_ok=True)
                    except OSError:pass
                w.note('Recovered a separate copy. Save to choose its destination.')
        else:w.commit(p,idx)
    dlg.deleteLater()
