"""Local scene builder plus explicit, opt-in OpenAI calls."""
import base64, random, json, re, os
import requests
from PySide6.QtWidgets import *
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtCore import Qt, QTimer
from style import *
from controls import row
from util import fresh,LIB
import backgrounds
import landscape
import scenery
from scene_ui import SceneDialog, ScenePreview
import gemini

THEMES={
 'Castle Christmas':('a medieval great hall with garlands of holly, a crackling fire and a star-topped fir','a moonlit village framed by a carved stone arch','firelight against blue snow'),
 'Rainy bookshop':('an old bookshop with a rolling ladder and a sleeping cat on velvet','rain streaming over the front window, lanterns outside','golden lamps and wet slate'),
 'Desert observatory':('a brass telescope on an isolated adobe rooftop','a meteor shower behind rose-colored mesas','orchid twilight with copper accents'),
 'Orbital greenhouse':('a botanist’s greenhouse aboard an orbiting research vessel','a crescent planet beyond the glass','green leaves against deep violet'),
 'Nordic retreat':('a pine cabin beside a still mountain lake','a band of aurora behind the mountains','jade and sapphire with amber cabin windows'),
 'Night train':('a wood-paneled sleeper carriage with a small reading lamp','snowy mountain passes through a panoramic window','warm walnut and midnight blues'),
 'Morning coast':('a white lighthouse over a grassy bluff','clouds breaking above the surf','pearl mist, teal and apricot'),
 'Japanese courtyard':('a small tea room with woven floor mats','maples reflecting in a koi pond','subtle vermilion and soft moss green'),
 'Tropical ruins':('an ancient sandstone pavilion overtaken by giant leaves','a spring spilling into a pool below','sun shafts and lush greens'),
 'Forest studio':('an artist’s easel in a loft between tall trees','low fog collecting in the forest below','bronze foliage and silver mist'),
 'Quiet city':('a rooftop café resting above a still-awake city','a distant train crossing a bridge','neon violet, jade and streetlamp gold'),
 'Floating islands':('a garden on a floating island amid waterfalls','a distant airship and a sea of clouds','pale rose and blue hour haze'),
}
STYLES=['Photorealistic','Cinematic realism','Gouache illustration','Painted fantasy','Miniature diorama','Vintage film','Art nouveau','Soft watercolor','Pixel art']
ROOMS={'Winter chamber':'room','Alpine cabin':'cabin'}
VIEWS={'Arctic lights':'aurora','Forest at dawn':'dawn','Moonlit Alps':'peaks','Coastal sunset':'rose'}
MOODS=['Comforting','Dreamlike','Reflective','Hopeful','Mysterious','Adventurous','Melancholic','Festive']
def compose(theme,style,mood,detail,ratio):
    subject,depth,palette=THEMES[theme]
    if style=='Photorealistic':
        style=('Photorealistic location photography, captured from a tripod at eye level with a rectilinear 35 mm lens. '
               'Use believable proportions, naturally worn materials and coherent reflections. Keep light sources consistent '
               'with shadows and contact points. Preserve highlight detail, optical depth and subtle film grain')
    return (f'{style}. A {mood.lower()} view of {subject}. Frame {depth} in the distance. '
            f'Build the lighting around {palette}. Give the foreground one carefully observed detail, '
            f'with a clear middle distance and a spacious background. {detail.strip()} '
            f'Compose for {ratio} video. Keep the frame free of lettering, logos and borders.').replace('  ',' ')

def api_call(api,task,prompt,ratio='16:9'):
    """Send only user-visible text. No project files, saved credentials, or silent retries."""
    key=api['key'].strip()
    if not key:raise ValueError('Connect an OpenAI API key first.')
    if task=='art':
        endpoint='images/generations'
        size={'16:9':'1536x864','9:16':'864x1536','1:1':'1024x1024'}[ratio]
        body=dict(model=api['image'],prompt=prompt,size=size,quality='high',output_format='png',n=1)
    else:
        endpoint='responses'
        instruction=('Develop this idea into a vivid, original visual prompt for a single atmospheric video background. '
                     'Include a precise composition, texture, lighting and palette. Preserve the requested subject and aspect. '
                     'No titles or captions. Give only the finished prompt in under 160 words.')
        if task=='copy':
            instruction=('Write accurate YouTube metadata for an original ambience video based on this idea. '
                         'Return only a JSON object with title (under 90 characters), description (two sentences), '
                         'and tags (a comma-separated string). Never claim a duration, health benefit, income or actual recording.')
        body=dict(model=api['text'],instructions=instruction,input=prompt,store=False,max_output_tokens=2500)
        if task=='copy':body['text']={'format':{'type':'json_object'}}
    try:
        reply=requests.post('https://api.openai.com/v1/'+endpoint,json=body,
            headers={'Authorization':'Bearer '+key},timeout=(12,240),allow_redirects=False)
    except requests.RequestException:
        raise RuntimeError('Could not reach OpenAI. Check your connection and try again.') from None
    if reply.status_code!=200:
        reason={401:'Check your API key.',403:'Check model and project access.',404:'Check the selected model.',
                429:'Check the API project’s quota, billing and request limits.',400:'Review the prompt and model settings.'}
        raise RuntimeError(f'OpenAI returned HTTP {reply.status_code}. '+reason.get(reply.status_code,'Please try later.'))
    try:
        data=reply.json()
        if task=='art':
            raw=base64.b64decode(data['data'][0]['b64_json'],validate=True)
            img=QImage.fromData(raw,'PNG')
            if img.isNull():raise ValueError()
            path=fresh('Scene','png')
            with open(path,'xb') as f:f.write(raw)
            return path
        text='\n'.join(part['text'] for output in data['output'] for part in output.get('content',[]) if part['type']=='output_text').strip()
        if not text:raise ValueError()
        if task=='copy':
            doc=json.loads(text)
            return {k:str(doc[k]) for k in ('title','description','tags')}
        return text
    except (KeyError,TypeError,ValueError,IndexError):
        raise ValueError('The model did not return the requested format. Adjust the prompt or model.') from None

class Connection(QDialog):
    def __init__(self,parent,api):
        super().__init__(parent)
        self.api=api
        self.setWindowTitle('OpenAI connection')
        self.setFixedWidth(475)
        l=QVBoxLayout(self);l.setSpacing(12);l.setContentsMargins(24,22,24,22)
        l.addWidget(label('OpenAI connection','head'))
        hint=label('Your key stays in memory for this session. Only the AI buttons send the prompt to OpenAI. API usage may incur charges.','muted')
        hint.setWordWrap(True);l.addWidget(hint)
        self.key=QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText('Using your session key' if api['key'] else 'OpenAI API key')
        l.addWidget(self.key)
        self.text=QLineEdit(api['text']);self.image=QLineEdit(api['image'])
        for w in (self.text,self.image):w.setFixedWidth(227)
        row(l,'Text model',self.text)
        row(l,'Image model',self.image)
        actions,b=box(True)
        b.addWidget(button('Disconnect',self.clear,'flat'))
        b.addStretch()
        b.addWidget(button('Cancel',self.reject))
        b.addWidget(button('Use for session',self.submit,'accent'))
        l.addWidget(actions)
    def clear(self):
        self.api['key']=''
        self.key.clear();self.accept()
    def submit(self):
        key=self.key.text().strip() or self.api['key']
        if not key or not self.text.text().strip() or not self.image.text().strip():
            QMessageBox.information(self,'Connection','Enter a key and both model names.');return
        self.api.update(key=key,text=self.text.text().strip(),image=self.image.text().strip())
        self.key.clear()
        self.accept()

class Creator(QDialog):
    def __init__(self,parent,api,project,google=None,provider='OpenAI'):
        super().__init__(parent)
        self.api=api
        self.google=google if google is not None else gemini.defaults()
        self.ratio='16:9' if project['width']>project['height'] else '9:16' if project['height']>project['width'] else '1:1'
        self.setWindowTitle('Embercut  /  Generate')
        self.resize(950,640)
        self.job=None
        self.preview_id=0
        self.finished.connect(self.stop_artwork)
        self.result_clip=None
        self.result_room=None
        self.scene_action=None
        self.updates={}
        self.replace=False
        l=QVBoxLayout(self);l.setSpacing(12);l.setContentsMargins(21,21,21,19)
        top,b=box(True)
        b.addWidget(label('Generate a scene','head'));b.addStretch()
        self.edit_elements=button('Edit scene layers',lambda:self.layers('edit'),'','layers',
                                  tip='Select, replace or add props, titles and images on the current scene')
        b.addWidget(self.edit_elements)
        self.provider=combo(['OpenAI','Gemini'],provider)
        self.provider.setAccessibleName('AI provider')
        b.addWidget(self.provider)
        self.connectbutton=button('OpenAI connection',self.connection,'','key')
        b.addWidget(self.connectbutton)
        l.addWidget(top)
        two,b=box(True,gap=14)
        l.addWidget(two,1)
        self.offline,v=box(False,16,10,'panel')
        b.addWidget(self.offline,4)
        heading,strip=box(True)
        strip.addWidget(label('Scene builder','title'))
        strip.addStretch()
        self.browse=button(f'Browse {len(scenery.SCENES)} scenes',self.gallery,'ai','image')
        strip.addWidget(self.browse)
        v.addWidget(heading)
        self.look=combo(['Photorealistic','Illustrated'])
        self.look.setFixedWidth(190)
        row(v,'Look',self.look)
        self.preset=combo([*scenery.BY_NAME,*ROOMS,*VIEWS])
        self.preset.setFixedWidth(214)
        self.preset.setMaxVisibleItems(15)
        row(v,'Scene',self.preset)
        self.look.currentTextChanged.connect(self.change_look)
        hint=self.local_hint=label('','muted')
        hint.setWordWrap(True);v.addWidget(hint)
        self.image=QLabel('Drawing landscape…');self.image.setAlignment(Qt.AlignCenter)
        self.image.setObjectName('screen')
        self.image.setMinimumHeight(155)
        self.image.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
        v.addWidget(self.image,1)
        self.movie=ScenePreview()
        v.addWidget(self.movie,1)
        self.seed=spin(0,99999,25,1,0)
        bar,k=box(True)
        self.seedbar=bar
        k.addWidget(label('Seed','muted'));k.addStretch()
        self.seed.setFixedWidth(90);k.addWidget(self.seed)
        k.addWidget(button('Shuffle',lambda:self.seed.setValue(random.randint(1,99999))))
        v.addWidget(bar)
        self.preset.currentIndexChanged.connect(self.preview)
        self.seed.valueChanged.connect(self.preview)
        self.local_action=button('Add room',self.local,'accent','video')
        v.addWidget(self.local_action)
        self.promptpanel,v=box(False,16,9,'panel')
        b.addWidget(self.promptpanel,5)
        head,k=box(True);k.addWidget(label('Prompt builder','title'));k.addStretch()
        k.addWidget(button('Surprise me',self.shuffle,'flat','spark'))
        v.addWidget(head)
        self.theme=combo(list(THEMES));self.style=combo(STYLES);self.mood=combo(MOODS)
        for field in (self.theme,self.style,self.mood):
            field.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
            field.currentIndexChanged.connect(self.build)
        v.addWidget(self.theme)
        opts,k=box(True);k.addWidget(self.style);k.addWidget(self.mood);v.addWidget(opts)
        self.detail=QLineEdit(placeholderText='Add details, objects or a story…');self.detail.textChanged.connect(self.build)
        v.addWidget(self.detail)
        self.prompt=QPlainTextEdit()
        self.prompt.setMinimumHeight(100)
        v.addWidget(self.prompt,1)
        self.build()
        if project.get('prompt'):self.prompt.setPlainText(project['prompt'])
        acts,k=box(True)
        k.addWidget(tool('copy','Copy prompt',lambda:QApplication.clipboard().setText(self.prompt.toPlainText())))
        k.addWidget(button('Save idea',self.save_idea,'flat'))
        k.addStretch()
        k.addWidget(button('Refine with AI',lambda:self.ai('refine'),'ai'))
        k.addWidget(button('AI listing',lambda:self.ai('copy'),'ai',tip='Draft YouTube title, description and tags'))
        v.addWidget(acts)
        v.addWidget(line())
        tip=self.tip=label('','hint')
        tip.setWordWrap(True)
        v.addWidget(tip)
        self.motion=combo(['Drift','Push in','Pull out','None']);self.effect=combo(['None','Snow','Dust','Rain','Grain','Vignette','Mono'])
        self.length=spin(1,600,16,1,0,' s')
        opts,k=box(True)
        for field in (self.motion,self.effect,self.length):k.addWidget(field,1)
        v.addWidget(opts)
        v.addWidget(button('Generate AI artwork && animate',lambda:self.ai('art'),'ai','spark'))
        self.status=label('Local animation runs offline. AI requests require a session key.','hint')
        self.status.setWordWrap(True)
        foot,b=box(True)
        self.new=QCheckBox('Replace timeline')
        self.new.setToolTip('Start with only the new clip. Undo restores your previous timeline.')
        b.addWidget(self.new);b.addSpacing(8);b.addWidget(self.status,1)
        b.addWidget(button('Cancel',self.reject))
        l.addWidget(foot)
        self.provider.currentTextChanged.connect(self.update_provider)
        self.update_provider()
        self.preview()
    def update_provider(self):
        name=self.provider.currentText()
        self.connectbutton.setText(name+' connection')
        model='Nano Banana' if name=='Gemini' else name
        self.tip.setText(model+' saves artwork to My backgrounds. Motion and effects run locally.')
        ready=self.config()['key']
        self.status.setText(name+' session key configured. Requests may incur charges.' if ready else
                            'Scene builder runs offline. Connect '+name+' for AI tools.')
    def config(self):
        return self.google if self.provider.currentText()=='Gemini' else self.api
    def build(self):
        self.prompt.setPlainText(compose(self.theme.currentText(),self.style.currentText(),self.mood.currentText(),self.detail.text(),self.ratio))
    def shuffle(self):
        for field in [self.theme,self.mood]:field.setCurrentIndex(random.randrange(field.count()))
        self.build()
    def change_look(self,look):
        self.preset.blockSignals(True)
        self.preset.clear()
        self.preset.addItems([*scenery.BY_NAME,*ROOMS,*VIEWS] if look=='Photorealistic' else landscape.THEMES)
        self.preset.blockSignals(False)
        self.preview()
    def stop_artwork(self):
        self.preview_id+=1
        if getattr(self,'artwork',None):self.artwork.cancel=True
    def preview(self):
        self.stop_artwork()
        n=self.preview_id
        theme=self.preset.currentText();seed=int(self.seed.value())
        spec=scenery.BY_NAME.get(theme)
        self.movie.setVisible(bool(spec))
        self.image.setVisible(not spec)
        if spec:
            self.seedbar.hide()
            self.local_action.setText('Customize scene')
            self.local_hint.setText('Choose a fire, holiday decorations, window view and weather. Includes a stereo fire recording.'
                                    if spec.fireplace else 'Tune the motion and weather, then add the loop to your timeline.')
            self.play_scene(spec)
            return
        self.movie.stop()
        room=theme in ROOMS
        photo=room or theme in VIEWS
        self.seedbar.setVisible(not photo)
        self.local_action.setText('Add room' if room else 'Add animation' if photo else 'Generate local video')
        self.local_hint.setText('Swap the fireplace or candles on the canvas. Includes a stereo fire recording and animated snow outside.' if room else
                   'A 16-second, 1080p landscape loop. Use Layers to add images, props and text.' if photo else
                   'Create a 16-second, 1080p mountain lake loop. Shuffle the seed to change the landscape.')
        self.image.setText('Loading scene…')
        def show(im):
            if n==self.preview_id:
                self.image.setPixmap(QPixmap.fromImage(im).scaled(max(260,self.image.width()-4),max(140,self.image.height()-4),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        def run():
            if n!=self.preview_id:return
            if photo:
                path=LIB/'props'/(ROOMS[theme]+'-preview.jpg') if room else LIB/'views'/(VIEWS[theme]+'-preview.jpg')
                if not path.exists():path=LIB/'props'/(ROOMS[theme]+'.png') if room else LIB/'views'/(VIEWS[theme]+'.png')
                from scene_start import scaled_art
                self.artwork=Job(lambda job:None if job.cancel else scaled_art(path)).start(
                    show,lambda _:self.image.setText('Preview unavailable') if n==self.preview_id else None)
                return
            self.artwork=Job(lambda _:landscape.still(theme,seed)).start(show,lambda _:self.image.setText('Preview unavailable') if n==self.preview_id else None)
        QTimer.singleShot(0 if photo else 150,self,run)
    def play_scene(self,spec):
        base=spec.clip()
        layers=[]
        if spec.fireplace:
            base,_,*layers=scenery.fireplace_project(base)['clips']
        self.movie.scene(base,layers,480)
    def gallery(self):
        spec=scenery.BY_NAME.get(self.preset.currentText())
        self.movie.stop()
        dlg=SceneDialog(self,spec or scenery.SCENES[0],replace=self.new.isChecked())
        if dlg.exec():
            self.result_room=dlg.room
            self.result_clip=dlg.clip if not dlg.room else None
            self.replace=dlg.replace.isChecked()
            self.preview_id+=1
            self.accept()
        elif spec:self.play_scene(spec)
        dlg.deleteLater()
    def connection(self):
        dialog=gemini.GeminiConnection if self.provider.currentText()=='Gemini' else Connection
        dlg=dialog(self,self.config())
        dlg.exec()
        dlg.deleteLater()
        self.update_provider()
    def busy(self,value):
        for w in (self.new,self.edit_elements,self.connectbutton,self.provider,self.offline,self.promptpanel):w.setEnabled(not value)
    def layers(self,action):
        self.scene_action=action
        self.replace=self.new.isChecked()
        self.preview_id+=1
        self.accept()
    def local(self):
        theme=self.preset.currentText();seed=int(self.seed.value())
        if theme in scenery.BY_NAME:
            self.gallery()
            return
        if theme in ROOMS:
            self.layers(ROOMS[theme])
            return
        if theme in VIEWS:
            path=LIB/'views'/(VIEWS[theme]+'.mp4')
            if not path.is_file():
                self.status.setText('The selected animation is missing from the local library.')
                return
            self.result_clip=dict(name=theme,track='V1',start=0,path=str(path),duration=16)
            self.replace=self.new.isChecked()
            self.accept()
            return
        self.busy(True)
        path=fresh(theme,'mp4')
        def run(job):
            landscape.generate(theme,seed,path,job.events.progress.emit,lambda:job.cancel)
            return path
        self.job=Job(run).start(lambda path:self.finish('local',path),self.failed,
            lambda n:self.status.setText(f'Generating {theme}   ·   {n:.0%}'))
    def save_idea(self):
        self.updates['prompt']=self.prompt.toPlainText()
        self.accept()
    def ai(self,task):
        if not self.config()['key']:self.connection()
        if not self.config()['key']:return
        name=self.provider.currentText()
        service=gemini.api_call if name=='Gemini' else api_call
        config=dict(self.config())
        prompt=self.prompt.toPlainText().strip()
        if not prompt:return
        model=config['image' if task=='art' else 'text']
        if QMessageBox.question(self,'Confirm '+name+' request',f'Send this prompt to {name} using {model}? API charges may apply.',QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)!=QMessageBox.Yes:return
        self.busy(True)
        self.status.setText('Waiting for '+name+'…')
        self.job=Job(lambda _:service(config,task,prompt,self.ratio)).start(lambda value:self.finish(task,value),self.failed)
    def failed(self,msg):
        self.job=None
        self.busy(False)
        self.status.setText(msg[:200])
    def finish(self,kind,value):
        cancel=self.job.cancel
        self.job=None
        self.busy(False)
        if cancel:self.reject();return
        if kind=='refine':
            self.prompt.setPlainText(value)
            self.status.setText('Updated prompt. Save the idea or generate artwork.');return
        if kind=='copy':
            dlg=QDialog(self);dlg.setWindowTitle('Review video listing')
            dlg.resize(530,400)
            v=QVBoxLayout(dlg)
            title=QLineEdit(value['title']);description=QPlainTextEdit(value['description']);tags=QLineEdit(value['tags'])
            for n,w in [('Title',title),('Description',description),('Tags',tags)]:
                v.addWidget(label(n,'muted'));v.addWidget(w)
            v.addWidget(button('Apply to project',dlg.accept,'accent'))
            self.status.setText('Review your listing before publishing.')
            if dlg.exec():
                self.updates.update(title=title.text(),description=description.toPlainText(),tags=tags.text())
                self.save_idea()
            return
        local=kind=='local'
        self.result_clip=dict(name=self.preset.currentText() if local else self.theme.currentText(),
            track='V1',start=0,path=value,duration=16 if local else self.length.value(),
            motion='None' if local else self.motion.currentText(),effect='None' if local else self.effect.currentText())
        self.replace=self.new.isChecked()
        if not local:
            theme=self.theme.currentText()
            backgrounds.register(self.result_clip,self.ratio,theme if theme in THEMES else '')
            self.updates['prompt']=self.prompt.toPlainText()
        self.accept()
    def reject(self):
        if self.job:
            self.job.cancel=True
            self.status.setText('Stopping… A submitted API request may still incur charges.')
            return
        self.preview_id+=1
        super().reject()
