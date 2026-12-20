"""Embercut's Qt theme, small vector icon set and shared controls."""
from pathlib import Path
from functools import lru_cache
import traceback
from PySide6.QtCore import Qt, QSize, QByteArray, QObject, Signal, QRunnable, QThreadPool
from PySide6.QtWidgets import (QWidget, QPushButton, QHBoxLayout, QVBoxLayout, QLabel,
                               QComboBox, QDoubleSpinBox, QMessageBox, QToolButton)
from PySide6.QtGui import QPainter, QPixmap, QIcon, QColor
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent
EXAMPLE = ROOT/'WinterHearth'
ACCENT = '#e8c495'
CANVAS = '#0e1013'
INK = '#f2eee7'
MUTED = '#a3a5aa'
GLYPH = '#c0c1c4'
TRACK_COLORS = {'V':'#9ebed9', 'T':'#c4b7d6', 'A':'#8fc5b3'}

STYLE = """
* {font-family:"Adwaita Sans","Segoe UI","Noto Sans","DejaVu Sans";font-size:13px;color:#edeae5;}
QMainWindow,QDialog,QMessageBox {background:#0e1013;}
QMainWindow::separator,QSplitter::handle {background:#0e1013;}
QSplitter::handle:hover {background:#564738;}
QWidget#panel,QFrame#panel {background:#17191d;border-radius:7px;}
QWidget#bar {background:#15171a;border-bottom:1px solid #2c2e32;}
QWidget#rail {background:#101215;border-radius:6px;}
QWidget#card {background:#202328;border-radius:6px;}
QWidget#screen {background:#090a0c;border-radius:4px;}
QLabel:disabled,QLabel#measure:disabled,QLabel#muted:disabled {color:#83868d;}
QLabel#muted,QLabel#hint {color:#a9abb0;}
QLabel#hint {font-size:12px;}
QLabel#format {color:#babcc0;font-size:12px;font-weight:500;}
QWidget#status {background:#101215;border-top:1px solid #26282c;}
QWidget#status QLabel#hint {font-size:11px;color:#a0a2a7;}
QLabel#title {font-weight:620;font-size:14px;color:#f2eee7;}
QLabel#section {font-weight:600;font-size:11px;letter-spacing:1.1px;color:#cdb89e;}
QLabel#word {font-size:14px;font-weight:650;letter-spacing:2.4px;color:#f3e9db;}
QLabel#head,QLabel#display {
 font-family:"Liberation Serif","Georgia","Times New Roman","Noto Serif";font-size:26px;font-weight:400;color:#f6eee2;}
QLabel#time,QLabel#duration,QLabel#measure {
 font-family:"Adwaita Mono","Consolas","DejaVu Sans Mono";font-size:12px;color:#e8c495;}
QLabel#duration {color:#96999e;}
QLabel#measure {color:#e1e0dd;}
QLabel#badge {font-size:11px;font-weight:550;background:#25282c;color:#c9cacf;padding:4px 7px;border-radius:4px;}
QLabel#sep {background:#303237;}

QPushButton,QToolButton {background:#26292e;border:1px solid #33363a;border-top-color:#3d4045;
 border-radius:6px;font-weight:520;padding:6px 10px;}
QPushButton:hover,QToolButton:hover {background:#313439;border-color:#484b50;color:#ffffff;}
QPushButton:pressed,QToolButton:pressed {background:#1d2024;border-color:#393c40;}
QPushButton#flat,QPushButton#tab,QToolButton {
 background:transparent;border:1px solid transparent;color:#c0c1c4;padding:4px;}
QPushButton#flat:hover,QToolButton:hover,QPushButton#tab:hover {background:#292c31;color:#fffaf0;}
QPushButton#flat:pressed,QToolButton:pressed {background:#202227;}
QPushButton#project {background:transparent;border:1px solid transparent;color:#f2e6d6;font-weight:580;padding:5px 3px;}
QPushButton#project:hover {background:#26282c;}
QPushButton#project:focus {border-color:#b59670;}
QPushButton#tab {padding:5px 8px;border-radius:5px;}
QPushButton#tab:checked {background:#303339;border-color:#3a3c41;color:#fffaf0;font-weight:580;}
QPushButton:checked,QPushButton#flat:checked,QToolButton:checked {background:#3b3127;color:#f2d1a8;border-color:#594735;}
QPushButton#accent,QPushButton#play {
 background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #f1d3aa,stop:1 #e2ba89);
 color:#221a11;border:1px solid #dfba8d;border-top-color:#f9e2c4;font-weight:650;padding:7px 15px;}
QPushButton#accent:hover,QPushButton#play:hover {background:#f7dbb8;border-color:#ffebd3;}
QPushButton#accent:pressed,QPushButton#play:pressed {background:#d5ac7b;border-color:#d5ac7b;}
QPushButton#play {border-radius:16px;padding:0;}
QPushButton#ai {background:#302922;color:#edcfa7;border:1px solid #514334;}
QPushButton#ai:hover,QPushButton#flat:checked:hover {background:#423529;border-color:#806447;}
QPushButton#ai:pressed {background:#251f1a;}
QPushButton:focus,QToolButton:focus,QPushButton#flat:focus,QPushButton#tab:focus,
QPushButton#ai:focus {border-color:#bf9d73;}
QPushButton#accent:focus,QPushButton#play:focus {border-color:#fff3d9;}
QPushButton:disabled,QToolButton:disabled,QPushButton#flat:disabled,QPushButton#tab:disabled,
QLineEdit:disabled,QComboBox:disabled,QAbstractSpinBox:disabled,QCheckBox:disabled {color:#777b83;}
QPushButton#accent:disabled,QPushButton#ai:disabled,QPushButton#play:disabled {
 background:#3a332b;color:#a29381;border-color:#494035;}

QListWidget,QTreeWidget,QScrollArea,QScrollArea>QWidget>QWidget,QAbstractScrollArea {
 background:transparent;border:none;outline:0;}
QLineEdit,QTextEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,QComboBox,QTimeEdit {
 background:#111316;border:1px solid #32353a;border-radius:5px;padding:5px 7px;
 selection-background-color:#63513e;selection-color:white;}
QLineEdit:hover,QAbstractSpinBox:hover,QComboBox:hover {border-color:#515459;}
QLineEdit:focus,QTextEdit:focus,QPlainTextEdit:focus,QAbstractSpinBox:focus,QComboBox:focus {border-color:#b59670;}
QComboBox {padding-right:16px;}
QComboBox::drop-down {width:21px;border:none;}
QAbstractItemView {background:#202327;border:1px solid #393c42;selection-background-color:#493b2e;selection-color:#fff4e4;}
QListWidget {background:transparent;border:0;}
QListWidget::item {padding:4px;border-radius:5px;}
QListWidget::item:hover {background:#26292e;}
QListWidget::item:selected {background:#3b3127;color:#ffebd0;}
QComboBox QAbstractItemView {outline:0;padding:3px;}
QMenu,QToolTip {background:#202225;color:#f2eee7;border:1px solid #3b3d40;padding:5px;border-radius:6px;}
QMenu::item {padding:7px 27px 7px 14px;}
QMenu::item:selected {background:#43382e;color:#ffebd0;border-radius:4px;}
QMenu::separator {height:1px;background:#383b40;margin:4px;}
QScrollBar:vertical {width:8px;background:transparent;}
QScrollBar:horizontal {height:8px;background:transparent;}
QScrollBar::handle {background:#404348;border-radius:4px;min-width:26px;min-height:28px;}
QScrollBar::handle:hover {background:#686b70;}
QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0;}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent;}
QSlider::groove:horizontal {background:#414349;border-radius:2px;height:4px;}
QSlider::sub-page:horizontal {background:#d5b184;border-radius:2px;}
QSlider::handle:horizontal {background:#f4eee4;width:10px;border:1px solid #191a1d;border-radius:6px;margin:-4px 0;}
QSlider::handle:horizontal:hover,QSlider::handle:horizontal:focus {background:#f6d4a3;border-color:#bf9e73;}
QSlider::sub-page:horizontal:disabled {background:#484a4f;}
QSlider::handle:horizontal:disabled {background:#81848a;}
QProgressBar {background:#303337;height:8px;border:0;border-radius:4px;text-align:center;}
QProgressBar::chunk {background:#e8c495;border-radius:4px;}
QCheckBox {spacing:7px;}
QCheckBox::indicator {width:14px;height:14px;border:1px solid #676b71;border-radius:4px;background:#111316;}
QCheckBox::indicator:hover,QCheckBox::indicator:focus {border-color:#dfbe96;}
QCheckBox::indicator:checked {background:#e8c495;border-color:#e8c495;}
QCheckBox::indicator:disabled {border-color:#46484d;}
QCheckBox::indicator:checked:disabled {background:#88765f;}
QGroupBox {border:1px solid #33363a;border-radius:6px;margin-top:13px;padding-top:12px;}
QGroupBox::title {left:10px;subcontrol-origin:margin;}
"""
D = {
'color':'M12 2a10 10 0 1 1-10 10A10 10 0 0 1 12 2Zm0 0v6m-8.7 9 5.2-3m12.2 3-5.2-3M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
'grid':'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
'landscape':'M2 19 10 6l5 8 3-5 5 10H2ZM10 19l5-5M19 5a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0',
'star':'m12 2 3.1 6.5 7.1 1-5.1 5 1.2 7-6.3-3.3-6.3 3.3 1.2-7-5.1-5 7.1-1Z',
'open':'M5 19 19 5M6 5h13v13',
'controls':'M3 7h4m5 0h9M3 17h9m5 0h4M12 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M17 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',

'layers':'M2 7 12 2l10 5-10 5L2 7ZM2 12l10 5 10-5M2 17l10 5 10-5',
'image':'M3 3h18v18H3ZM3 16l6-6 6 6 2-2 4 4M17 7a1 1 0 1 1-2 0 1 1 0 1 1 2 0',
'close':'M6 6l12 12M6 18 18 6',
'chart':'M3 3v18h18M7 16v-4m6 4V6m6 10V9',
'Effects':'M3 10v4M7 5v14M12 2v20M17 7v10M21 10v4','plus':'M5 12h14M12 5v14','minus':'M5 12h14','down':'m6 9 6 6 6-6','back':'M20 12H4m7-7-7 7 7 7',
'play':'M6 4 20 12 6 20Z','pause':'M6 4h4v16H6z M14 4h4v16h-4z','next':'M5 5l10 7L5 19Z M19 5v14','prev':'M19 5 9 12l10 7Z M5 5v14',
'loop':'M20 10V8a3 3 0 0 0-3-3H4m4-3L4 5l4 3M4 14v2a3 3 0 0 0 3 3h13m-4 3 4-3-4-3',
'expand':'M9 4H4v5M15 4h5v5M4 15v5h5m6 0h5v-5','search':'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15.5 15.5l5 5',
'folder':'M3 20V5h7l2 3h9v12H3Zm0-9h18','save':'M4 3h13l4 4v14H3V3h1ZM8 3v6h8V3M7 21v-8h10v8',
'export':'M12 16V3M7 8l5-5 5 5M4 14v6h16v-6','import':'M12 3v13m-5-5 5 5 5-5M4 14v6h16v-6',
'camera':'M2 7h5l2-3h6l2 3h5v13H2ZM16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
'spark':'m9 4 2.4 6.6L18 13l-6.6 2.4L9 22l-2.4-6.6L0 13l6.6-2.4ZM18 1v7m-3.5-3.5h7M20 17v5m-2.5-2.5h5',
'cut':'M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0M8 8l13 12M8 16 21 4',
'bin':'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
'copy':'M8 8h13v13H8ZM4 16H3V3h13v1','undo':'M4 11h11a6 6 0 0 1 6 6v2M10 5l-6 6 6 6',
'redo':'M20 11H9a6 6 0 0 0-6 6v2m11-14 6 6-6 6','type':'M4 7V4h16v3M12 4v16M8 20h8',
'video':'M2 5h14v14H2ZM16 10l6-4v12l-6-4','sound':'M3 10v4M7 5v14M12 2v20M17 7v10M21 10v4',
'eye':'M2 12Q12-3 22 12 12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
'audio':'M3 9h4l5-5v16l-5-5H3ZM16 9a5 5 0 0 1 0 6m3-9a9.5 9.5 0 0 1 0 12',
'mute':'M3 9h4l5-5v16l-5-5H3Zm13 1 6 6m0-6-6 6','hide':'M3 3l18 18M7 7Q5 8 2 12q5 8 13 6M10 5q7-1 12 7l-2 3',
'Fire':'M12 2c1 7-8 7-8 13a8 8 0 0 0 16 0c0-4-1-6-4-9 .3 3-.5 4-1 4 0-4-1-6-3-8ZM9 20c-1-3 2-5 3-7 3 3 4 6 2 8',
'Wind':'M2 8h9a3 3 0 1 0-3-3M2 12h17a3 3 0 1 0-3-3M4 16h9a3 3 0 1 1-3 3',
'Music':'M8 17V6l12-3v12M8 17a3 3 0 1 1-6 0 3 3 0 1 1 6 0M20 15a3 3 0 1 1-6 0 3 3 0 1 1 6 0M8 10l12-3',
'Ambience':'M3 16Q1 6 11 5q6 0 10-3 0 19-15 16M2 22l13-13',
'list':'M3 5h16M3 10h11M3 15h8m6-3v10m-5-5h10','snap':'M3 4h5v10a4 4 0 0 0 8 0V4h5v10a9 9 0 0 1-18 0ZM3 9h5m8 0h5',
'lines':'M4 6h16M4 12h16M4 18h16','tune':'M3 7h4m4 0h10M7 4v6h4V4zM3 17h10m4 0h4m-8-3v6h4v-6z',
'marker':'M6 3h12v18l-6-5-6 5Z','key':'M14 13a6 6 0 1 1 3 2.2L14 18h-3v3H3v-4l11-10','publish':'M3 5Q12 3 21 5q2 7 0 14-9 2-18 0Q1 12 3 5Zm7 4 5 3-5 3Z',
}
@lru_cache(None)
def icon(name, color=GLYPH, size=18, solid=False):
    fill=color if solid or name in ('play','pause') else 'none'
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{D[name]}" fill="{fill}" stroke="{color}" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    image=QPixmap(size*2,size*2)
    image.fill(Qt.transparent)
    p=QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    image.setDevicePixelRatio(2)
    return QIcon(image)

def label(text,style=''):
    w=QLabel(text)
    w.setObjectName(style)
    return w
def button(text,callback=None,style='',symbol=None,color=None,tip=''):
    w=QPushButton(text)
    w.setAutoDefault(False)
    w.setObjectName(style)
    if symbol:
        color=color or ('#20140d' if style in ('accent','play') else ACCENT if style=='ai' else GLYPH)
        w.setIcon(icon(symbol,color))
        w.setIconSize(QSize(17,17))
    if callback:
        w.clicked.connect(lambda:callback())
    if tip:w.setToolTip(tip)
    w.setCursor(Qt.PointingHandCursor)
    return w
def tool(name,tip,callback=None,style='flat',color=None):
    w=button('',callback,style,name,color,tip)
    w.setFixedSize(30 if style!='play' else 32,30 if style!='play' else 32)
    w.setAccessibleName(tip)
    return w
def box(horizontal=False,margin=0,gap=6,style=''):
    w=QWidget()
    if style:w.setObjectName(style)
    b=(QHBoxLayout if horizontal else QVBoxLayout)(w)
    if isinstance(margin,int):margin=(margin,)*4
    b.setContentsMargins(*margin)
    b.setSpacing(gap)
    return w,b
def divider():
    rule = label('', 'sep')
    rule.setFixedSize(1, 18)
    return rule

def brand(compact=False):
    size = 27 if compact else 32
    mark, row = box(True, gap=7 if compact else 10)
    logo = label('')
    # Use the vector mark at twice the nominal size on high-density displays.
    image = QIcon(str(ROOT/'emblem.svg')).pixmap(size*2, size*2)
    image.setDevicePixelRatio(2)
    logo.setPixmap(image)
    row.addWidget(logo)
    row.addWidget(label('EMBERCUT', 'word'))
    return mark

def line():
    l=label('','sep')
    l.setFixedHeight(1)
    return l
def combo(items,selected=None):
    w=QComboBox()
    w.addItems(items)
    if selected in items:w.setCurrentText(selected)
    w.setMaximumWidth(10000)
    w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.setMinimumContentsLength(3)
    return w
def spin(a,b,v,step=1,digits=2,suffix=''):
    w=QDoubleSpinBox()
    w.setDecimals(digits)
    w.setRange(a,b)
    w.setSingleStep(step)
    w.setValue(v)
    w.setSuffix(suffix)
    w.setKeyboardTracking(False)
    w.setButtonSymbols(QDoubleSpinBox.NoButtons)
    w.setAlignment(Qt.AlignRight)
    return w
def stamp(seconds,fps=0):
    f=round(seconds*fps) if fps else int(seconds)
    s=f//fps if fps else f
    return f'{s//3600:02}:{s//60%60:02}:{s%60:02}'+(f':{f%fps:02}' if fps else '')

class Events(QObject):
    done=Signal(object)
    failed=Signal(str)
    progress=Signal(float)
class Job(QRunnable):
    def __init__(self,fn):
        super().__init__()
        self.fn=fn
        self.events=Events()
        self.cancel=False
    def run(self):
        try:
            result=self.fn(self)
        except Exception as e:
            self.events.failed.emit(str(e) or 'Operation stopped')
        else:
            self.events.done.emit(result)
    def start(self,done,fail=None,progress=None):
        self.events.done.connect(done,Qt.QueuedConnection)
        self.events.failed.connect(fail or (lambda msg:QMessageBox.warning(None,'Embercut',msg)),Qt.QueuedConnection)
        if progress:self.events.progress.connect(progress,Qt.QueuedConnection)
        QThreadPool.globalInstance().start(self)
        return self
STYLE+='QComboBox::down-arrow {image:url("'+(ROOT/'chevron.svg').as_posix()+'");width:14px;height:14px;}'
STYLE+='QCheckBox::indicator:checked {image:url("'+(ROOT/'tick.svg').as_posix()+'");}'
