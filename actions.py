"""Per-layer choreography with a bounded list of motion cues."""
from copy import deepcopy
from PySide6.QtCore import QEvent,QSize,QTimer,Qt
from PySide6.QtWidgets import (QDialog,QListWidget,QListWidgetItem,
    QVBoxLayout,QSlider,QSizePolicy)
import style
from controls import row
from prop_preview import ClipPreview
import behavior
import atelier
import nature

class Actions(QDialog):
    def __init__(self,parent,clip):
        super().__init__(parent)
        self.clip=clip
        self.program=behavior.program(clip)
        self.options=behavior.states(clip)
        self.speed=clip.get('speed',1)
        self.setWindowTitle('Animation sequence')
        self.wind=getattr(parent,'project',{}).get('wind')
        self.resize(1050,555)
        root=QVBoxLayout(self)
        root.setContentsMargins(20,20,20,20)
        root.setSpacing(11)
        root.addWidget(style.label('Animation sequence','head'))
        root.addWidget(style.label('Hover over a state or motion to preview it. The sequence repeats until the clip ends.','muted'))
        area,columns=style.box(True,gap=12)
        root.addWidget(area,1)
        left,v=style.box(False,12,6,'panel')
        columns.addWidget(left,3)
        head,line=style.box(True)
        line.addWidget(style.label('Actions','title'))
        line.addStretch()
        line.addWidget(style.tool('plus','Add a step',self.add))
        line.addWidget(style.button('↑',lambda:self.move(-1),'flat',tip='Earlier'))
        line.addWidget(style.button('↓',lambda:self.move(1),'flat',tip='Later'))
        line.addWidget(style.tool('bin','Remove action',self.remove))
        v.addWidget(head)
        self.list=QListWidget()
        self.list.currentRowChanged.connect(self.sync)
        v.addWidget(self.list,1)
        self.summary=style.label('','hint')
        v.addWidget(self.summary)
        center,v=style.box(False,12,8,'panel')
        columns.addWidget(center,5)
        head,line=style.box(True)
        line.addWidget(style.label('Preview','title'))
        line.addStretch()
        self.whole=style.button('Full sequence',style='flat',symbol='list',
            tip='Loop every step in order. Turn off to preview one cycle of the current step.')
        self.whole.setCheckable(True)
        self.whole.toggled.connect(self.preview_step)
        line.addWidget(self.whole)
        v.addWidget(head)
        self.preview=ClipPreview()
        self.finished.connect(self.preview.stop)
        v.addWidget(self.preview,1)
        self.now=style.label('','hint')
        self.now.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        v.addWidget(self.now)
        right,v=style.box(False,12,8,'panel')
        columns.addWidget(right,3)
        v.addWidget(style.label('Selected action','title'))
        self.state=style.combo(list(self.options.values()))
        self.state.setAccessibleName('Behavior')
        self.state.setMinimumWidth(176)
        row(v,'State',self.state)
        self.motion=style.combo(list(behavior.MOTION.values()))
        self.motion.setAccessibleName('Motion')
        self.motion.setMinimumWidth(176)
        row(v,'Motion',self.motion)
        self.amount=QSlider(Qt.Horizontal)
        self.amount.setRange(0,100)
        self.amount.setAccessibleName('Motion strength')
        row(v,'Strength',self.amount)
        self.cycles=style.spin(1,60,1,1,0,' ×')
        row(v,'Cycles',self.cycles)
        self.rate=style.spin(.5,2,self.speed,.1,2,' ×')
        row(v,'Layer speed',self.rate)
        self.help=style.label('','hint');self.help.setWordWrap(True)
        v.addWidget(self.help)
        v.addStretch()
        if len(self.options)>1:v.addWidget(style.button('Use natural sequence',self.natural,'ai','spark'))
        v.addWidget(style.button('Reset animation',self.reset,'flat'))
        bar,h=style.box(True)
        h.addWidget(style.label('Cycles use a six-second base. Speed applies to the whole layer.','hint'))
        h.addStretch()
        h.addWidget(style.button('Cancel',self.reject))
        h.addWidget(style.button('Set animation',self.accept,'accent'))
        root.addWidget(bar)
        self.state.currentIndexChanged.connect(self.update_step)
        self.motion.currentIndexChanged.connect(self.update_step)
        for combo in (self.state,self.motion):
            combo.view().installEventFilter(self)
            combo.view().setMouseTracking(True)
        self.state.highlighted.connect(lambda i:self.preview_step(state=i))
        self.motion.highlighted.connect(lambda i:self.preview_step(motion=i))
        for w in (self.amount,self.cycles,self.rate):w.valueChanged.connect(self.update_step)
        self.loading=False
        self.relist(0)
    def eventFilter(self,obj,event):
        # Escape closes a menu without changing currentIndex. Defer until
        # the combo has applied any accepted selection, then restore playback.
        if event.type()==QEvent.Hide:
            QTimer.singleShot(0,self,self.preview_step)
        return super().eventFilter(obj,event)
    def preview_step(self,*,state=None,motion=None):
        i=self.list.currentRow()
        if self.loading or i<0:return
        if self.whole.isChecked() and state is None and motion is None:
            steps=self.program
            offset=0
            duration=sum(r['cycles'] for r in steps)*6/self.speed
            self.now.setText('Playing the full sequence')
        else:
            cue=dict(self.program[i],cycles=1)
            if state is not None and state>=0:cue['state']=list(self.options)[state]
            if motion is not None and motion>=0:cue['effect']=list(behavior.MOTION)[motion]
            steps=[cue]
            offset=sum(r['cycles'] for r in self.program[:i])*6
            duration=6/self.speed
            self.now.setText(self.options[cue['state']]+'  ·  '+behavior.MOTION[cue['effect']])
        self.preview.play(dict(self.clip,program=steps,speed=self.speed,cues=[]),self.wind,
                          offset=offset,duration=duration)
    def describe(self,i):
        step=self.program[i]
        title=self.options[step['state']]
        duration=6*step['cycles']/self.speed
        action=behavior.MOTION[step['effect']]
        return f'{i+1:02}    {title}    ·    {duration:g} s\n         {action}'
    def relist(self,i):
        self.list.blockSignals(True)
        self.list.clear()
        for n in range(len(self.program)):
            item=QListWidgetItem(self.describe(n))
            item.setSizeHint(QSize(240,50))
            self.list.addItem(item)
        self.list.setCurrentRow(i)
        self.list.blockSignals(False)
        self.sync(i)
    def sync(self,i):
        if i<0:return
        self.loading=True
        r=self.program[i]
        self.state.setCurrentIndex(list(self.options).index(r['state']))
        self.motion.setCurrentIndex(list(behavior.MOTION).index(r['effect']))
        self.cycles.setValue(r['cycles'])
        self.amount.setValue(r['amount'])
        self.rate.setValue(self.speed)
        self.loading=False
        self.update_step()
    def update_step(self):
        if self.loading:return
        self.speed=self.rate.value()
        r=self.program[self.list.currentRow()]
        r.update(state=list(self.options)[self.state.currentIndex()],cycles=int(self.cycles.value()),
                 effect=list(behavior.MOTION)[self.motion.currentIndex()],amount=self.amount.value())
        self.amount.setEnabled(r['effect']!='rest')
        self.help.setText('Keep the original motion in this state.' if r['effect']=='rest' else
                          'Strength controls the added movement or light change.')
        for i in range(len(self.program)):self.list.item(i).setText(self.describe(i))
        seconds=sum(r['cycles'] for r in self.program)*6/self.speed
        self.summary.setText(f'{len(self.program)} / 12 actions   ·   {seconds:g} seconds per sequence')
        self.preview_step()
    def add(self):
        if len(self.program)>=12:return
        i=self.list.currentRow()
        new=deepcopy(self.program[i])
        keys=list(self.options)
        new['state']=keys[(keys.index(new['state'])+1)%len(keys)]
        self.program.insert(i+1,new)
        self.relist(i+1)
    def remove(self):
        if len(self.program)<2:return
        i=self.list.currentRow()
        self.program.pop(i)
        self.relist(min(i,len(self.program)-1))
    def move(self,n):
        i=self.list.currentRow()
        if 0<=i+n<len(self.program):
            self.program.insert(i+n,self.program.pop(i))
            self.relist(i+n)
    def natural(self):
        if nature.enabled(self.clip):
            self.program=nature.natural(self.clip['prop'])
            self.relist(0)
            return
        if atelier.enabled(self.clip):
            self.program=atelier.natural(self.clip['prop'])
            self.relist(0)
            return
        sequence={
            'breathing':[('breathing',5),('ear-flick',1),('breathing',3),('tail-flick',1),('breathing',7),('nestle',1)],
            'calm':[('calm',4),('gust',1),('calm',7),('gust',2)],
            'default':([('pine',10),('oak',24),('embers',15)] if 'pine' in self.options else [('default',6),('still',1)])
        }[next(iter(self.options))]
        self.program=[dict(state=key,cycles=n,effect='rest',amount=40) for key,n in sequence]
        self.relist(0)
    def reset(self):
        self.program=behavior.program(dict(self.clip,program=[]))
        self.speed=1.
        self.relist(0)
