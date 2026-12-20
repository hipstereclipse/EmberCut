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
ACCENT = '#ff965e'
STYLE = """
* {font-family:"Adwaita Sans","Noto Sans","Segoe UI","DejaVu Sans";font-size:13px; color:#edeef2; outline:0;}
QMainWindow,QDialog,QMessageBox {background:#141519;}
QMainWindow::separator,QSplitter::handle {background:#101115;}
QSplitter::handle:hover {background:#55473f;}
QWidget#panel,QFrame#panel,QWidget#bar {background:#1c1e23;}
QWidget#panel {border-radius:8px;}
QWidget#bar {border-bottom:1px solid #2a2c31;}
QWidget#rail {background:#17191e;border-radius:6px;}
QWidget#card {background:#23252c;border-radius:6px;}
QWidget#screen {background:#101115;border-radius:4px;}
QLabel#muted,QLabel#hint {color:#989eab;}
QLabel#hint {font-size:12px;}
QLabel#title {font-weight:650;font-size:14px;color:#f1f2f6;}
QLabel#section {font-weight:650;font-size:11px;letter-spacing:1px;color:#989eab;}
QLabel#word {font-size:18px;font-weight:750;letter-spacing:-.5px;}
QLabel#head {font-size:22px;font-weight:690;}
QLabel#time {font:12px "DejaVu Sans Mono";color:#ffac7e;}
QLabel#badge {font-size:11px;font-weight:600;background:#31343b;color:#c9cdd5;padding:4px 7px;border-radius:4px;}
QLabel#sep {background:#33353d;}
QPushButton,QToolButton{background:#2b2e35;border:1px solid transparent;border-radius:6px;font-weight:550;padding:6px 10px;}
QPushButton:hover,QToolButton:hover{background:#393c45;color:white;}
QPushButton:pressed,QToolButton:pressed{background:#4b4d54;}
QPushButton:disabled,QToolButton:disabled,QLineEdit:disabled{color:#737682;}
QPushButton#flat,QPushButton#tab,QToolButton {background:transparent;border:none;color:#b6bcc9;padding:5px;}
QPushButton#flat:hover,QToolButton:hover,QPushButton#tab:hover{background:#30333a;color:#fff;}
QPushButton#flat:checked,QToolButton:checked{background:#4c342b;color:#ff995e;}
QPushButton#tab {padding:6px 9px;border-radius:5px;}
QPushButton#tab:checked{background:#363942;color:#fff;}
QPushButton#accent{background:#ff9459;color:#21130b;font-weight:680;padding:7px 15px;}
QPushButton#accent:hover{background:#ffac78;}
QPushButton#accent:disabled{background:#7e5c4a;color:#bfa08f;}
QPushButton#play {background:#f6f6f8;border-radius:16px;padding:0;}
QPushButton#play:hover {background:#ff9459;}
QPushButton#ai {background:#392c26;color:#ffab7f;border:1px solid #5d4031;}
QPushButton#ai:hover {background:#503426;}
QListWidget,QTreeWidget,QScrollArea,QScrollArea>QWidget>QWidget,QAbstractScrollArea {background:transparent;border:none;}
QLineEdit,QTextEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,QComboBox,QTimeEdit{
 background:#14161b;border:1px solid #34363d;border-radius:5px;padding:5px 7px;selection-background-color:#a55c38;}
QLineEdit:focus,QTextEdit:focus,QPlainTextEdit:focus,QDoubleSpinBox:focus,QComboBox:focus{border-color:#cb7b50;}
QComboBox {padding-right:16px;}
QComboBox::drop-down{width:21px;border:none;}
QAbstractItemView {background:#24272e;border:1px solid #3b3d46;selection-background-color:#4e403a;}
QListWidget::item{padding:4px;border-radius:5px;}
QListWidget::item:selected{background:#57453e;color:#fff;}
QListWidget::item:hover{background:#2b2e37;}
QMenu,QToolTip{background:#292b31;color:#eeeeee;border:1px solid #40424a;padding:5px;border-radius:5px;}
QMenu::item{padding:7px 27px 7px 14px;}
QMenu::item:selected{background:#484047;border-radius:4px;}
QMenu::separator{height:1px;background:#393b40;margin:4px;}
QScrollBar:vertical{width:8px;background:transparent;}
QScrollBar:horizontal{height:9px;background:transparent;}
QScrollBar::handle{background:#44474f;border-radius:4px;min-width:26px;min-height:28px;}
QScrollBar::add-line,QScrollBar::sub-line{width:0;height:0;}
QScrollBar::add-page,QScrollBar::sub-page{background:transparent;}
QSlider::groove:horizontal{background:#43454d;border-radius:2px;height:4px;}
QSlider::sub-page:horizontal{background:#ef8b56;border-radius:2px;}
QSlider::handle:horizontal{background:#f5f5f6;width:11px;border-radius:5px;margin:-4px 0;}
QProgressBar{background:#303139;height:8px;border:0;border-radius:4px;text-align:center;}
QProgressBar::chunk{background:#ff9459;border-radius:4px;}
QCheckBox{spacing:6px;}
QCheckBox::indicator {width:14px;height:14px;}
QGroupBox{border:1px solid #383a43; border-radius:6px;margin-top:13px;padding-top:12px;}
QGroupBox::title{left:10px;subcontrol-origin:margin;}
"""
D = {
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
def icon(name, color='#c1c6d1', size=18):
    fill=color if name in ('play','pause') else 'none'
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{D[name]}" fill="{fill}" stroke="{color}" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"/></svg>'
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
        color=color or ('#20140d' if style in ('accent','play') else '#ffab78' if style=='ai' else '#c2c6cf')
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
