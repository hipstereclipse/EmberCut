"""Collect portable projects, repair paths and prepare private preview media."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
from copy import deepcopy
from PySide6.QtCore import Qt, QSettings, QStandardPaths, QEventLoop
from PySide6.QtWidgets import QFileDialog, QMessageBox, QProgressDialog
import engine
import util
import style


def references(p):
    """Collect only media fields. Text, prompts and notes can also look like paths."""
    paths=set(p.get('media',[]))
    def walk(obj):
        if isinstance(obj,list):
            for value in obj:walk(value)
        if isinstance(obj,dict):
            for key,value in obj.items():
                if key in ('path','view','texture','source') and isinstance(value,str) and Path(value).is_absolute():
                    paths.add(value)
                elif isinstance(value,(list,dict)):walk(value)
    walk(p['clips'])
    return sorted(name for name in paths if name)


def rewrite(p,changes):
    def replace(obj):
        if isinstance(obj,list):
            for value in obj:replace(value)
        elif isinstance(obj,dict):
            for key,value in obj.items():
                if key in ('path','view','texture','source') and isinstance(value,str):
                    obj[key]=changes.get(value,value)
                elif isinstance(value,(dict,list)):replace(value)
    replace(p['clips'])
    p['media']=list(dict.fromkeys(changes.get(s,s) for s in p['media']))


def resolve(p,folder,recursive=False,cancelled=lambda:False):
    root=Path(folder).absolute()
    names=references(p)
    changes={}
    # A relocated package must use its own media even if the originals still exist.
    records=p.get('collected',{})
    if isinstance(records,dict):
        for source in names:
            entry=records.get(Path(source).name)
            if type(entry) is not int or Path(source).parent.name!='Media':continue
            nearby=root/'Media'/Path(source).name
            if nearby.is_file() and nearby.stat().st_size==entry and source!=str(nearby):
                changes[source]=str(nearby)
    missing=[name for name in names if name not in changes and not Path(name).is_file()]
    if missing:
        matches={Path(name).name:[] for name in missing}
        for parent,dirs,files in os.walk(root):
            if cancelled():return {},missing
            if not recursive:
                dirs[:]=[name for name in dirs if Path(parent)==root and name.lower() in ('media','assets','audio','video')]
            else:dirs[:]=[name for name in dirs if not name.startswith('.')]
            for name in matches.keys() & set(files):
                f=Path(parent)/name
                if f.is_file():matches[name].append(str(f))
        for source in missing:
            candidates=matches[Path(source).name]
            if len(candidates)==1 and sum(Path(item).name==Path(source).name for item in missing)==1:
                changes[source]=candidates[0]
    rewrite(p,changes)
    return changes,[name for name in missing if name not in changes]


def collect(project,target,job):
    target=Path(target).absolute()
    if target.exists():raise FileExistsError('Choose a new folder name.')
    p=deepcopy(project)
    sources=references(p)
    total=sum(Path(s).stat().st_size for s in sources)
    if shutil.disk_usage(target.parent).free<total+1024**2:raise OSError('Not enough disk space to collect this project.')
    done=0
    with tempfile.TemporaryDirectory(prefix='.collect-',dir=target.parent) as directory:
        root=Path(directory)/'package'
        (root/'Media').mkdir(parents=True)
        changes={}
        sizes={}
        for source in sources:
            if job.cancel:return
            src=Path(source)
            if not src.is_file():raise ValueError(f'Missing source file — {src}')
            filename=src.name
            i=2
            while filename.casefold() in sizes:
                filename=f'{src.stem} ({i}){src.suffix}'
                i+=1
            before=src.stat()
            with src.open('rb') as inp,(root/'Media'/filename).open('xb') as out:
                while chunk:=inp.read(1024**2):
                    if job.cancel:return
                    out.write(chunk)
                    done+=len(chunk)
                    job.events.progress.emit(100*done/max(1,total))
            after=src.stat()
            if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
                raise ValueError(f'{src.name} changed during copying. Try again.')
            sizes[filename.casefold()]=(filename,before.st_size)
            changes[source]=str(target/'Media'/filename)
        rewrite(p,changes)
        p['collected']=dict(sizes.values())
        dest=(target.name or 'Film')+'.ember'
        util.savejson(root/dest,p)
        if job.cancel:return
        if target.exists():raise FileExistsError('That folder now exists. Choose a new name.')
        root.rename(target)
        return target/dest


def do_job(w,title,work):
    dlg=QProgressDialog(title,'Cancel',0,100,w)
    dlg.setWindowTitle('Media')
    dlg.setWindowModality(Qt.WindowModal)
    dlg.setAutoClose(False)
    dlg.setAutoReset(False)
    loop=QEventLoop()
    results=[]
    def end(value=None):
        results.append(value)
        loop.quit()
    job=style.Job(work)
    dlg.canceled.connect(lambda:setattr(job,'cancel',True))
    job.start(end,lambda msg:end(RuntimeError(msg)),lambda n:dlg.setValue(min(99,int(n))))
    dlg.show()
    loop.exec()
    dlg.close()
    dlg.deleteLater()
    if isinstance(results[0],Exception):QMessageBox.warning(w,title,str(results[0]))
    else:return results[0]


def package(w):
    target=QFileDialog.getSaveFileName(w,'Collect project into a new folder',
               str(Path.home()/(w.p['title'].replace('/','-')+' — Collected')))[0]
    if not target:return
    w.stop()
    p=deepcopy(w.p)
    path=do_job(w,'Collecting source media…',lambda job:collect(p,target,job))
    if path:
        w.remember(path)
        w.note('Collected a separate project and media in '+str(path.parent))


def relink(w):
    folder=QFileDialog.getExistingDirectory(w,'Search for missing media')
    if not folder:return
    before=w.p
    p=deepcopy(before)
    result=do_job(w,'Searching for matching filenames…',lambda job:resolve(p,folder,True,lambda:job.cancel))
    if not result or w.p is not before:return
    found,missing=result
    manual={}
    if missing:
        prompt=QMessageBox.question(w,'Relink media',f'{len(missing)} files have no unique match. Locate them individually?')
        if prompt==QMessageBox.Yes:
            for name in missing:
                file=QFileDialog.getOpenFileName(w,'Locate '+Path(name).name,folder)[0]
                if not file:break
                manual[name]=file
            rewrite(p,manual)
    if found or manual:
        w.media_tasks.reset()
        w.commit(p)
    w.note(f'Relinked {len(found)+len(manual)} files    ·    {len(missing)-len(manual)} still missing')


def proxy_path(source):
    src=Path(source)
    info=src.stat()
    key=f'v1:{src.absolute()}:{info.st_size}:{info.st_mtime_ns}:{info.st_ino}'
    directory=Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation))/'Embercut'/'preview'
    return directory/(hashlib.sha256(key.encode()).hexdigest()+'.mp4')


def preview_for(source):
    try:
        path=proxy_path(source)
        if path.is_file() and path.stat().st_size:return str(path)
    except OSError:pass


def make_proxy(source,job):
    path=proxy_path(source)
    if path.is_file():return
    info,video,_=engine._info(source)
    if not info['video'] or info['image'] or 'a' in video.get('pix_fmt','').replace('gray',''):return
    if max(info['width'],info['height'])<=1280 or not info['duration']:return
    path.parent.mkdir(exist_ok=True,parents=True)
    limit=4*1024**3
    if shutil.disk_usage(path.parent).free<1024**3 or info['duration']>4*3600:return
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        arg=[engine._tool('ffmpeg'),'-v','error','-nostdin','-threads','2','-i',str(source),
            '-map','0:V:0','-map','0:a:0?','-vf','scale=960:960:force_original_aspect_ratio=decrease:force_divisible_by=2',
            '-c:v','libx264','-crf','22','-preset','veryfast','-pix_fmt','yuv420p','-g','24','-threads','2',
            '-c:a','aac','-b:a','192k','-fps_mode:v','passthrough','-fs',str(limit),'clip.mp4']
        engine._run(arg,tmp,info['duration'],lambda _:None,lambda:job.cancel or shutil.disk_usage(tmp).free<256*1024**2)
        prepared=Path(tmp)/'clip.mp4'
        if job.cancel or path!=proxy_path(source):return
        meta=engine.probe(str(prepared))
        if abs(meta['duration']-info['duration'])>.15 or meta['audio']!=info['audio']:return
        os.replace(prepared,path)
    used=0
    for file in sorted(path.parent.glob('*.mp4'),key=lambda f:f.stat().st_mtime,reverse=True):
        used+=file.stat().st_size
        if used>limit and len(file.stem)==64:file.unlink(missing_ok=True)


class Proxies:
    def __init__(self,w):
        self.w=w
        self.todo=[]
        self.job=None
        self.enabled=QSettings().value('automaticProxies',True,type=bool)
    def cancel(self):
        self.todo.clear()
        if self.job:self.job.cancel=True
        self.job=None
    def toggle(self,on):
        QSettings().setValue('automaticProxies',on)
        self.enabled=on
        self.cancel()
        if on:self.add(self.w.media_tasks.index)
    def add(self,found):
        if not self.enabled:return
        for src,info in found.items():
            if (info and info.get('video') and not info.get('image') and max(info.get('width',0),info.get('height',0))>1280
                and src not in self.todo and not preview_for(src) and Path(src)!=style.EXAMPLE/'studio'/'Hall.mp4'
                and not Path(src).is_relative_to(util.LIB)):
                self.todo.append(src)
        self.next()
    def next(self):
        if self.job or not self.todo:return
        source=self.todo.pop(0)
        self.w.note('Preparing playback proxy   ·   '+Path(source).name)
        def finish(result=None):
            if job.cancel or job is not self.job:return
            self.job=None
            if not self.todo:self.w.note('Playback proxy ready' if preview_for(source) else 'Using original media for playback')
            self.next()
        job=self.job=style.Job(lambda task:make_proxy(source,task))
        job.start(finish,finish)
