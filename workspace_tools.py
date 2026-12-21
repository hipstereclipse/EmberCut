"""Detachable work panels, named workspace layouts and stereo monitor levels."""
import json
import math
from PySide6.QtCore import Qt, QTimer, QSettings, QByteArray
from PySide6.QtGui import QPainter,QColor
from PySide6.QtWidgets import QWidget, QVBoxLayout, QInputDialog, QApplication
import style


class Levels(QWidget):
    def __init__(self,player):
        super().__init__()
        self.setFixedSize(134,19)
        self.setAccessibleName('Playback peaks in dBFS')
        self.setToolTip('Stereo master peaks before monitor volume    ·    −60 to 0 dBFS')
        self.values=[-60.,-60.]
        self.held=list(self.values)
        self.timer=QTimer(self,interval=45)
        self.timer.timeout.connect(self.decay)
        player.peaks.connect(self.sample)

    def sample(self,left,right):
        for i,value in enumerate((left,right)):
            db=20*math.log10(max(.001,value))
            self.values[i]=max(db,self.values[i])
            self.held[i]=max(self.held[i],db)
        if not self.timer.isActive():self.timer.start()
        self.update()

    def decay(self):
        self.values=[max(-60.,v-1.4) for v in self.values]
        self.held=[max(-60.,v-.55) for v in self.held]
        if max(self.held)<=-60:self.timer.stop()
        self.update()

    def paintEvent(self,e):
        with QPainter(self) as painter:
            for i,val in enumerate(self.values):
                y=2+i*9
                painter.fillRect(0,y,91,6,QColor('#33363c'))
                for n in range(min(30,round((60+val)/2))):
                    painter.fillRect(3*n,y,2,6,QColor('#f8605c' if n>=29 else '#ffb779' if n>=24 else '#72c9a6'))
                if self.held[i]>-60:
                    painter.fillRect(round(1.5*(self.held[i]+60)),y,1,6,QColor('#fff0cd'))
            painter.setPen(QColor('#c3c6cc'))
            peak=max(self.held)
            painter.drawText(self.rect(),Qt.AlignRight|Qt.AlignVCenter,'−∞' if peak<=-60 else f'{peak:.1f}')


class FloatPanel(QWidget):
    def __init__(self,workspace,name,panel):
        super().__init__(workspace.w,Qt.Tool)
        self.workspace=workspace
        self.name=name
        self.setWindowTitle('Embercut  ·  '+name)
        self.resize(max(330,panel.width()),max(415,panel.height()))
        layout=QVBoxLayout(self)
        layout.setContentsMargins(4,4,4,4)
        layout.addWidget(panel)
        panel.show()

    def closeEvent(self,event):
        self.workspace.dock(self.name)
        event.accept()

    def keyPressEvent(self,event):
        from PySide6.QtWidgets import QAbstractSpinBox,QLineEdit,QPlainTextEdit,QTextEdit,QComboBox
        if isinstance(self.focusWidget(),(QAbstractSpinBox,QLineEdit,QPlainTextEdit,QTextEdit,QComboBox)):
            return super().keyPressEvent(event)
        self.workspace.w.keyPressEvent(event)


class Workspaces:
    def __init__(self,w):
        self.w=w
        self.panels={'Library':w.library,'Inspector':w.insp,'Timeline':w.timeline_panel}
        self.windows={}
        self.saved=QSettings().value('studioLayouts','{}')
        try:self.saved=json.loads(self.saved)
        except (ValueError,TypeError):self.saved={}
        if not isinstance(self.saved,dict):self.saved={}
        w.workspace.currentChanged.connect(lambda *_:self.synchronize())

    def detach(self,name):
        if name in self.windows:return
        if self.w.viewer_focus:self.w.focus_view()
        panel=self.panels[name]
        window=self.windows[name]=FloatPanel(self,name,panel)
        import command_menu
        command_menu.floating_shortcuts(self.w,window)
        window.show()
        self.w.sync_panels()

    def dock(self,name):
        window=self.windows.pop(name,None)
        if not window:return
        panel=self.panels[name]
        hidden=panel.isHidden()
        if name=='Timeline':self.w.split.addWidget(panel)
        elif name=='Library':self.w.top.insertWidget(0,panel)
        else:self.w.top.addWidget(panel)
        panel.setVisible(not hidden)
        window.hide()
        window.deleteLater()
        self.w.sync_panels()

    def dock_all(self):
        for name in list(self.windows):self.dock(name)

    def synchronize(self):
        for name,window in self.windows.items():
            window.setVisible(self.w.workspace.currentWidget()==self.w.editor and not self.panels[name].isHidden())

    def save(self):
        if self.w.viewer_focus:self.w.focus_view()
        name,ok=QInputDialog.getText(self.w,'Save workspace','Workspace name')
        name=name.strip()[:60]
        if not ok or not name:return
        self.saved[name]=dict(top=self.w.top.sizes(),split=self.w.split.sizes(),
            hidden=[k for k,v in self.panels.items() if v.isHidden()],
            floating={k:bytes(v.saveGeometry().toBase64()).decode() for k,v in self.windows.items()})
        QSettings().setValue('studioLayouts',json.dumps(self.saved))
        self.w.note('Saved workspace   ·   '+name)

    def load(self,name):
        state=self.saved[name]
        self.w.reset_layout()
        for key,geometry in state['floating'].items():
            if key not in self.panels:continue
            self.detach(key)
            self.windows[key].restoreGeometry(QByteArray.fromBase64(geometry.encode()))
        for k,panel in self.panels.items():panel.setVisible(k not in state['hidden'])
        self.w.top.setSizes(state['top'])
        self.w.split.setSizes(state['split'])
        self.w.sync_panels()

    def menu(self,menu):
        menu.clear()
        menu.addAction('Save current workspace…',self.save)
        for name in self.saved:
            menu.addAction(name.replace('&','&&'),lambda checked=False,n=name:self.load(n))
        menu.addSeparator()
        for name in self.panels:
            verb='Dock' if name in self.windows else 'Detach'
            fn=self.dock if name in self.windows else self.detach
            menu.addAction(f'{verb} {name.lower()}',lambda checked=False,n=name,func=fn:func(n))
        menu.addSeparator()
        menu.addAction('Reset workspace layout',self.w.reset_layout)
        for key,title in (('automaticProxies','Automatic video proxies'),('hoverPlayback','Animated gallery previews')):
            opt=menu.addAction(title)
            opt.setCheckable(True)
            opt.setChecked(QSettings().value(key,True,type=bool))
            if key=='automaticProxies':opt.toggled.connect(self.w.proxies.toggle)
            else:opt.toggled.connect(lambda on:QSettings().setValue('hoverPlayback',on))
