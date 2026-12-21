"""Embercut room builder. Edits stay private until a complete shot is ready."""
from copy import deepcopy
from functools import lru_cache
import json
import math
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt, QSize, QSignalBlocker, QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap, QImage, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QFileDialog,
    QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
    QMessageBox, QProgressBar, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from style import ACCENT, Job, box, button, combo, icon, label, line, spin, tool
from util import savejson
import room_data as data
import room_arrange
import room_balconies
from room_models import MODELS, LIGHTS, parts
import room_stairs
import room_rugs
import room_rug_styles
import room_models
import room_mantels
import room_life
import room_sky
import room_view
from room_canvas import Canvas
import room_render
import room_surfaces as surfaces
import room_curves
import room_look
import room_looks
import room_throws
import room_pillows as pillows
from scene_start import plain

MODES = {'plan':'Floor plan', 'orbit':'3D layout', 'camera':'Camera'}
QUALITY = {'Draft · placement':0, 'Cycles · quick':4, 'Cycles · fast':12,
           'Cycles · fine':48, 'Cycles · studio':128}
LIGHTING = {
    'Morning':(1.,1.1,1.3,112,32,.42,0.),
    'Afternoon':(.95,1.45,1.,185,26,.62,0.),
    'Golden hour':(.8,1.6,.85,200,17,.84,0.),
    'Overcast':(1.,0.,1.35,135,27,.38,0.),
    'Firelight':(.15,.02,.09,180,18,.8,-.5),
}


def small_text(text):
    note = label(text,'hint')
    note.setWordWrap(True)
    note.setTextFormat(Qt.PlainText)
    return note


def camera_label(index,cam):
    return f"{index+1:02d}   {cam['name']}  ·  {cam['lens']:g} mm"


def read_room(parent):
    path,_=QFileDialog.getOpenFileName(parent,'Open editable room','','Embercut rooms (*.emberroom)')
    if path:
        try:
            if Path(path).stat().st_size>8*1024**2:
                raise ValueError('Room file exceeds 8 MB.')
            return data.editable(json.loads(Path(path).read_text(encoding='utf8')))
        except (OSError,ValueError,RecursionError) as ex:
            QMessageBox.warning(parent,'Open room',str(ex))


STARTING_STYLES = {
    'fireplace': ('Mantel', room_models.HEARTH_STYLES),
    'window': ('Window style', room_models.WINDOW_STYLES),
    'rug': ('Rug style', ('Area rug', *room_rug_styles.DESIGNS)),
}

DRAPE_HINTS = {
    'Over back': 'Run the throw down the back cushions, across the seat and over the front.',
    'Left arm': 'Hang the throw over the outside of the left arm.',
    'Right arm': 'Hang the throw over the outside of the right arm.',
    'Across seat': 'Spread the throw across the seat with the hem over the front.',
    'Left cascade': 'Sweep the throw diagonally across the left side of the back and seat.',
    'Right cascade': 'Sweep the throw diagonally across the right side of the back and seat.',
    'Back runner': 'Fold the throw lengthwise over the backrest, leaving the seat clear.',
    'Folded on seat': 'Stack the folded throw on the cushions with the front edge clear.',
    'Loose on seat': 'Let one corner of the rumpled throw hang over the front.',
}


def styled_model(kind,style):
    if kind=='rug' and style in room_rug_styles.DESIGNS:
        return room_rug_styles.make(style)
    if kind=='window':
        return data.model(kind,0,0,name=style,window_style=style)
    if kind=='fireplace':
        return data.model(kind,0,0,name=style,hearth_style=style,color=room_models.HEARTH_COLORS[style])
    return data.model(kind,0,0)


@lru_cache(maxsize=240)
def thumbnail(kind,layout=None):
    """Reuse actual model geometry, independent of viewport resolution."""
    if kind in room_life.MODELS:
        preview=Path(__file__).resolve().parent/'room_previews'/(kind+'.png')
        if preview.is_file():
            return QIcon(str(preview))
    obj = styled_model(kind,layout) if layout and kind in STARTING_STYLES else data.model(kind,0,0)
    if kind=='fireplace':
        room = data.default_room(False)
        room.update(objects=[obj], ambient=1.34, exposure=.29)
        view = room_view.Projection(room,'orbit',416,256,-77,12,zoom=1.26,focus=0)
        image = room_view.draw(room,view,'orbit',focus=0)[0]
        return QIcon(QPixmap.fromImage(image.scaled(208,128,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)))
    obj['z'] = 0
    size = max(obj['w'],obj['d'],obj['h'])
    room = data.default_room(False)
    room['outline'] = [[-size,-size],[size,-size],[size,size],[-size,size]]
    room['height'] = obj['h']*1.25
    view = room_view.Projection(room,'orbit',208,128,-64,24)
    view.scale = min(178/(obj['w']+.5*obj['d']),108/(obj['h']+.42*obj['d']+.17*obj['w']))
    image = QImage(208,128,QImage.Format_RGB32)
    image.fill(QColor('#22252a'))
    room['objects'].append(obj)
    if kind=='rug':
        if layout in room_rugs.DESIGNS:
            room_rugs.dress(obj,layout)
        view=room_view.Projection(room,'plan',208,128)
        view.scale=min(186/obj['w'],116/obj['d'])
    elif layout and pillows.seating(obj):
        pillows.arrange(room,0,layout)
    meshes=[room_view.furniture(item,i) for i,item in enumerate(room['objects'])]
    if kind in room_stairs.MODELS or kind in room_balconies.MODELS or kind=='chandelier' or kind in room_life.MODELS:
        # Use the projected silhouette. A bounding box leaves too much air
        # above and below a rake, particularly on the curved flights.
        yaw={'imperial':-80,'horseshoe':-86,'palace':-76,'quarter':-122,
             'sweep':-116}.get(kind,-42 if kind in room_stairs.MODELS else -64)
        view=room_view.Projection(room,'orbit',208,128,yaw,19 if kind in room_stairs.MODELS else 24)
        points=meshes[0][:,:9].reshape(-1,3)
        room.update(ambient=2.,exposure=.85,daylight=1.6)
        view.scale=float('inf')
        for axis,pixels in ((view.right,196),(view.up,116)):
            extent=points@axis
            view.eye+=axis*((extent.max()+extent.min())/2-view.eye@axis)
            view.scale=min(view.scale,pixels/(extent.max()-extent.min()))
    room_view.raster(image,meshes,view,room,-1)
    return QIcon(QPixmap.fromImage(image))


class PillowLayouts(QComboBox):
    """Show the actual pillow sets. Generate icons only when the menu opens."""
    def configure(self,kind,edit=False):
        self.kind=kind
        self.clear()
        self.setAccessibleName('Pillow layout' if edit else 'Starting pillow layout')
        if edit:
            self.addItem('Replace pillow layout…')
        self.addItems(pillows.PRESETS)
        self.setIconSize(QSize(72,44))
        if edit:
            self.setFixedHeight(32)
        self.setMaxVisibleItems(8)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(5)
        self.setToolTip('Bare removes the throw and loose pillows. Other layouts replace only the pillows.')
        if not edit:
            self.setCurrentText(pillows.DEFAULT.get(kind,'Bare'))

    def showPopup(self):
        for i in range(self.count()):
            if self.itemText(i) in pillows.PRESETS and self.itemIcon(i).isNull():
                self.setItemIcon(i,thumbnail('sofa' if self.kind=='glb' else self.kind,self.itemText(i)))
        super().showPopup()


class RoomBuilder(QDialog):
    def __init__(self,parent=None,clip=None,dimensions=(1920,1080)):
        super().__init__(parent)
        self.setWindowTitle('Room builder · Embercut')
        self.setMinimumSize(986,610)
        self.resize(1390,858)
        self.dimensions=dimensions
        self.clip=clip
        self.room=data.editable(deepcopy(clip['room3d']) if clip else data.default_room())
        self.original=deepcopy(self.room)
        self.selected=-1
        self.panel='Room'
        self.back,self.forward=[],[]
        self.job=self.result_scene=None
        self.render_timer=QTimer(self,interval=1000)
        self.render_timer.timeout.connect(self.render_status)
        self.layout_root=QVBoxLayout(self)
        self.layout_root.setContentsMargins(0,0,0,0)
        self.layout_root.setSpacing(0)
        self.controls,stack=box(False,gap=0)
        self.layout_root.addWidget(self.controls,1)
        head,row=box(True,(14,10,14,10),7,'bar')
        row.addWidget(button('Close',self.reject,'flat','back'))
        row.addWidget(label('Room builder','word'))
        self.name=QLineEdit(self.room['name'])
        self.name.setAccessibleName('Room name')
        self.name.setMaxLength(90)
        self.name.setMaximumWidth(280)
        self.name.editingFinished.connect(self.rename)
        row.addWidget(self.name,1)
        row.addWidget(tool('folder','Open room',self.open_room))
        row.addWidget(button('Save room',self.save_room,'flat','save'))
        row.addStretch()
        self.undo_btn=tool('undo','Undo   Ctrl+Z',self.undo)
        self.redo_btn=tool('redo','Redo   Ctrl+Shift+Z',self.redo)
        row.addWidget(self.undo_btn)
        row.addWidget(self.redo_btn)
        row.addWidget(button('Sky && weather',self.sky_dialog,'ai','Wind',
                             tip='Frame the outside view for this camera and change weather and sky effects'))
        self.proof=button('Render preview',lambda:self.start_render(True),'ai','eye')
        row.addWidget(self.proof)
        row.addWidget(button('Update shot' if clip else 'Add to timeline',self.start_render,'accent','plus'))
        stack.addWidget(head)
        page,columns=box(True,9,9)
        stack.addWidget(page,1)
        self.library(columns)
        center,col=box(False,0,7)
        columns.addWidget(center,1)
        toolbar,row=box(True,(3,3,3,3),1,'rail')
        self.modes={}
        self.mode_group=QButtonGroup(self)
        for mode,title in MODES.items():
            b=button(title,lambda m=mode:self.mode(m),'tab')
            b.setCheckable(True)
            self.mode_group.addButton(b)
            self.modes[mode]=b
            row.addWidget(b)
        row.addStretch()
        self.snap=tool('snap','Snap to 10 cm')
        self.snap.setCheckable(True)
        self.snap.setChecked(True)
        row.addWidget(self.snap)
        self.canvas=Canvas(self)
        self.motion=tool('play','Play 3D motion')
        self.motion.setCheckable(True)
        self.motion.toggled.connect(self.play_motion)
        row.addWidget(self.motion)
        self.bend_button=button('Curve',self.curve_mode,'tab',tip='Drag a blue midpoint to curve a wall')
        self.bend_button.setCheckable(True)
        row.addWidget(self.bend_button)
        row.addWidget(tool('expand','Fit room',self.canvas.fit))
        col.addWidget(toolbar)
        self.workbar,row=box(True,6,5,'panel')
        self.base_name=label('','title')
        self.base_name.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        row.addWidget(self.base_name,1)
        self.levels=combo([])
        self.levels.setMinimumWidth(172)
        self.levels.setAccessibleName('Placement surface')
        self.levels.activated.connect(self.choose_level)
        row.addWidget(self.levels)
        self.seat_button=button('Seat',lambda:self.select(self.canvas.focus),'flat','layers')
        self.add_pillow=button('Add pillow',lambda:self.prepare(pillows.pillow()),'ai','plus')
        row.addWidget(self.seat_button)
        row.addWidget(self.add_pillow)
        row.addWidget(button('Full room',self.unfocus,'ai','expand'))
        self.workbar.hide()
        col.addWidget(self.workbar)
        col.addWidget(self.canvas,1)
        footer,row=box(True,7,6,'panel')
        row.addWidget(label('SHOT','section'))
        self.cameras=combo([])
        self.cameras.setAccessibleName('Active camera')
        self.cameras.currentIndexChanged.connect(self.choose_camera)
        row.addWidget(self.cameras,1)
        row.addWidget(tool('plus','Add camera',self.add_camera))
        row.addWidget(tool('camera','Camera controls',lambda:self.choose_panel('Camera')))
        self.floor_info=label('','hint')
        row.addWidget(self.floor_info)
        col.addWidget(footer)
        right,side=box(False,10,10,'panel')
        right.setFixedWidth(284)
        columns.addWidget(right)
        tabs,row=box(True,0,1)
        self.tabs={}
        self.tab_group=QButtonGroup(self)
        for title in ('Room','Object','Light','Camera'):
            b=button(title,lambda t=title:self.choose_panel(t),'tab')
            b.setCheckable(True)
            b.setStyleSheet('padding:5px 6px')
            self.tab_group.addButton(b)
            self.tabs[title]=b
            row.addWidget(b)
        side.addWidget(tabs)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side.addWidget(self.scroll,1)
        side.addWidget(line())
        side.addWidget(label('PREVIEW & TIMELINE','section'))
        samples=clip.get('room_samples') if clip else None
        have_cycles=bool(room_render.blender())
        self.auto_quality=clip is None and have_cycles
        default='Cycles · quick' if clip is None else 'Cycles · fine'
        selected=next((k for k,v in QUALITY.items() if v==samples),
                      default if have_cycles else 'Draft · placement')
        self.quality=combo(list(QUALITY),selected)
        self.quality.setAccessibleName('Render quality')
        self.quality.setToolTip('Draft skips Blender. Quick uses fewer samples and simpler geometry. '
                                'Choose Fine or Studio for close-ups and cleaner shadows.')
        side.addWidget(self.quality)
        self.scope=combo(['Active shot','All cameras'])
        self.scope.setAccessibleName('Shots to render')
        self.duration=spin(.1,43200,clip['duration'] if clip else 12,.5,2,' s')
        self.duration.setAccessibleName('Seconds per shot')
        if not clip:
            opts,row=box(True)
            row.addWidget(self.scope,1)
            row.addWidget(self.duration)
            side.addWidget(opts)
        self.fire=QCheckBox('Animate visible fire with sound')
        self.fire.setToolTip('Frame a lit hearth head-on. Select the hearth in Object to choose its wood, flame color and burn schedule.')
        self.fire.toggled.connect(lambda on:self.change(lambda r:r.update(fire_loop=on)))
        self.fire_row,fire_bar=box(True,gap=2)
        fire_bar.addWidget(self.fire,1)
        self.fire_options=tool('Fire','Wood, flame color, fire position, edges and burn schedule',self.choose_fire,'ai')
        fire_bar.addWidget(self.fire_options)
        side.addWidget(self.fire_row)
        self.animate_models=QCheckBox('Animate 3D models')
        self.animate_models.setToolTip('Render every pose with lighting and shadows. Turn off for a still pose at the chosen start time.')
        self.animate_models.toggled.connect(lambda on:self.change(lambda r:r.update(model_motion=on)))
        side.addWidget(self.animate_models)
        self.info=small_text('')
        self.quality.currentTextChanged.connect(self.choose_quality)
        self.duration.valueChanged.connect(self.quality_hint)
        self.scope.currentIndexChanged.connect(self.preview_timing)
        self.duration.valueChanged.connect(self.preview_timing)
        self.quality_hint()
        side.addWidget(self.info)
        status,row=box(True,(13,5,13,7),9,'status')
        self.message=label('','hint')
        self.message.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.message.setTextFormat(Qt.PlainText)
        row.addWidget(self.message,1)
        self.progress=QProgressBar()
        self.progress.setFixedWidth(140)
        self.progress.hide()
        row.addWidget(self.progress)
        self.cancel=button('Cancel render',self.cancel_render,'','close')
        self.cancel.hide()
        row.addWidget(self.cancel)
        self.layout_root.addWidget(status)
        for key,fn in [('Ctrl+Z',self.undo),('Ctrl+Shift+Z',self.redo),('Ctrl+Y',self.redo),
                       ('Ctrl+S',self.save_room),('Ctrl+O',self.open_room),('Ctrl+D',self.duplicate),
                       ('Ctrl+R',self.swap_object)]:
            QShortcut(QKeySequence(key),self.controls,activated=fn,context=Qt.WidgetWithChildrenShortcut)
        self.mode('orbit')
        self.refresh()
        self.canvas.ready=room_view._renderer.cache_info().currsize>0
        self.warmup=Job(lambda _:bool(room_view._renderer())).start(self.load_icons,self.warmup_failed)
        self.icons=QTimer(self,interval=10)
        self.icons.timeout.connect(self.next_icon)

    def exec(self):
        if self.clip is None and not self.browse_starters(initial=True):
            return QDialog.Rejected
        return super().exec()

    def browse_starters(self,initial=False):
        from room_gallery import RoomGallery
        dialog=RoomGallery(self.parentWidget() if initial else self)
        try:
            if not dialog.exec():
                return False
            self.record_open(dialog.room)
            if initial:
                self.original=deepcopy(self.room)
                self.back.clear()
                self.refresh()
            if self.room['objects']:
                self.mode('camera')
                self.choose_panel('Room')
            return True
        finally:
            dialog.deleteLater()

    def choose_style(self):
        from room_gallery import RoomGallery
        dialog=RoomGallery(self,self.room)
        try:
            if dialog.exec():
                name=room_looks.STYLES[dialog.key].name
                if self.room==dialog.room:
                    self.note('This room already matches '+name+' with these settings.')
                    return
                self.cancel_place()
                if self.change(lambda room:room.update(dialog.room),follow=False):
                    self.note('Applied '+name+'   ·   Ctrl+Z to undo')
        finally:
            dialog.deleteLater()

    def library(self,columns):
        left,col=box(False,10,9,'panel')
        left.setFixedWidth(258)
        columns.addWidget(left)
        col.addWidget(button('Style this room',self.choose_style,'ai','spark',
                             tip='Compare styles suggested by the colors, furniture and holidays in this room'))
        col.addWidget(label('Furnish','title'))
        self.search=QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText('Find objects or holidays')
        self.search.setAccessibleName('Find objects')
        self.search.addAction(icon('search'),QLineEdit.LeadingPosition)
        col.addWidget(self.search)
        self.group=combo(['All objects','For this room','Animals & plants',*room_life.FAMILIES,'All holidays',
                          *dict.fromkeys(v[1] for v in MODELS.values())])
        self.group.setAccessibleName('Object category')
        col.addWidget(self.group)
        occasions=sorted({tag for tags in room_looks.HOLIDAYS.values() for tag in tags})
        self.occasion=combo(['Any occasion',*occasions])
        self.occasion.setAccessibleName('Holiday or occasion')
        self.occasion.currentIndexChanged.connect(self.filter)
        self.occasion.hide()
        col.addWidget(self.occasion)
        self.items=QListWidget()
        self.items.setViewMode(QListView.IconMode)
        self.items.setMovement(QListView.Static)
        self.items.setResizeMode(QListView.Adjust)
        self.items.setGridSize(QSize(114,102))
        self.items.setIconSize(QSize(104,64))
        self.items.setUniformItemSizes(True)
        self.items.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items.setStyleSheet('QListWidget::item {font-size:11px;padding:2px;background:#22252a;border:1px solid transparent;border-radius:6px;}'
                  'QListWidget::item:selected {border-color:'+ACCENT+';} QListWidget::item:hover {background:#303337;}')
        self.items.setAccessibleName('Built-in objects')
        for kind,(name,group,w,d,h,_) in MODELS.items():
            living=kind in room_life.MODELS
            caption=room_life.SHORT.get(kind.split('-')[-1],name) if living else name
            item=QListWidgetItem(thumbnail(kind) if living and
                    (Path(__file__).resolve().parent/'room_previews'/(kind+'.png')).is_file()
                    else icon('layers'),caption)
            item.setSizeHint(QSize(108,94))
            item.setData(Qt.UserRole,kind)
            occasions=' · '.join(room_looks.HOLIDAYS.get(kind,()))
            hint = 'Choose pillows before placement or in Object' if kind in room_throws.SOFAS else (
                    'Customize in Object' if kind=='tree' else '')
            if kind in room_life.MODELS:
                hint='3D · Click inside or beyond the walls. Set motion and size in Object.'
            if kind=='rug':
                hint='Edit the outline, pattern and material in Object'
            if kind in room_stairs.MODELS:
                hint='Choose treads, carpet, railing and rise in Object'
            if kind in room_balconies.MODELS:
                hint='Add stairs or arrange furniture on the deck in Object'
            item.setToolTip(f'{name} · {w:g} × {d:g} × {h:g} m'+
                            (f'\n{occasions}' if occasions else '')+(f'\n{hint}' if hint else ''))
            self.items.addItem(item)
        self.search.textChanged.connect(self.filter)
        self.group.currentIndexChanged.connect(self.filter)
        self.items.itemClicked.connect(self.prepare_model)
        self.items.itemActivated.connect(self.prepare_model)
        col.addWidget(self.items,1)
        self.start_layout=PillowLayouts()
        self.start_label=label('STARTING PILLOWS','section')
        col.addWidget(self.start_label)
        self.start_label.hide()
        self.start_layout.hide()
        col.addWidget(self.start_layout)
        self.style_timer=QTimer(self,interval=16)
        self.style_timer.timeout.connect(self.next_style_icon)
        self.start_style=combo([])
        self.start_style.setIconSize(QSize(64,40))
        self.start_style.setMaxVisibleItems(8)
        self.start_style.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.start_style.setMinimumContentsLength(12)
        self.start_style.setFixedHeight(42)
        self.start_style.activated.connect(self.choose_start_style)
        col.addWidget(self.start_style)
        self.start_style.hide()
        self.relative_angle=0
        self.pillow_copies=None
        self.no_matches=small_text('No matches. Try a different category or search.')
        self.no_matches.hide()
        col.addWidget(self.no_matches,1)
        col.addWidget(button('Browse 3D library',self.catalog,'ai','search'))
        col.addWidget(button('Import GLB',self.import_glb,'','import'))

    def warmup_failed(self,error):
        self.note(error)
        self.canvas.ready=True
        self.canvas.update()

    def load_icons(self,_):
        self.canvas.ready=True
        self.canvas.update()
        self.icon_idx=0
        self.icons.start()

    def next_icon(self):
        # Give navigation priority over building the remaining catalogue icons.
        if self.canvas.is_navigating():
            return
        item=self.items.item(self.icon_idx)
        if item is None:
            self.icons.stop()
            return
        item.setIcon(thumbnail(item.data(Qt.UserRole)))
        self.icon_idx+=1

    def filter(self):
        category=self.group.currentText()
        self.occasion.setVisible(category=='All holidays')
        occasion=self.occasion.currentText() if self.occasion.currentIndex() else ''
        suggestions=room_looks.suggestions(self.room) if category=='For this room' else ()
        query=plain(self.search.text()).replace("'","").replace(".","").split()
        matches=0
        for i in range(self.items.count()):
            item=self.items.item(i)
            key=item.data(Qt.UserRole)
            name,group=MODELS[key][:2]
            tags=room_looks.HOLIDAYS.get(key,())
            aliases='couch sofa throw pillow blanket' if key in room_throws.SOFAS else (
                    'fir pine baubles ornaments lights xmas' if key=='tree' else '')
            aliases+=' '+room_life.tags(key)
            if key in STARTING_STYLES:
                title,options=STARTING_STYLES[key]
                aliases+=' '+title+' '+' '.join(options)
            if key in data.SHELVES:
                aliases+=' bookshelf bookshelves shelving bookcase'
            if key=='rug':
                aliases+=' carpet carpets rugs runner custom shape outline '+' '.join((*room_rugs.PATTERNS,*room_rugs.FIBRES))
            if key=='pillow':
                aliases+=' bolster round lumbar square'
            if key in room_stairs.MODELS:
                aliases+=' stairs steps staircase carpet runner wood marble railing'
                aliases+=' '+{'sweep':'curved circular','manor':'straight classic',
                              'imperial':'split bifurcated curved double sweeping mansion twin',
                              'horseshoe':'foyer grand mansion double curved sweeping arched estate twin',
                              'palace':'foyer grand mansion double estate split bifurcated twin marble',
                              'grand':'straight flared','floating':'straight contemporary',
                              'switchback':'U shaped half turn','quarter':'L shaped quarter turn',
                              'well_spiral':'curved helical','spiral':'curved helical'}.get(key,'')
            if key in room_balconies.MODELS:
                aliases+=' balcony deck gallery mezzanine railing'
                aliases+=' '+{'balcony_box':'rectangular small','balcony_loft':'rectangular large',
                              'balcony_twin':'grand foyer double imperial palace mansion',
                              'balcony_bow':'curved round semicircle','balcony_bay':'faceted angled'}[key]
            terms=plain(' '.join((name,key,group,aliases,*tags,'holiday holidays' if tags else ''))).replace("'","")
            match=(category in ('All objects',group) or key in suggestions or
                   (category=='Animals & plants' and key in room_life.MODELS) or
                   category==room_life.FAMILY.get(key) or
                   (category=='All holidays' and tags and (not occasion or occasion in tags)))
            match=bool(match) and all(q in terms for q in query)
            item.setHidden(not match)
            matches+=match
        self.items.setVisible(bool(matches))
        self.no_matches.setVisible(not matches)

    def note(self,text):
        self.message.setText(text)
        self.message.setToolTip(text)

    def play_motion(self,enabled):
        self.canvas.play(enabled)
        self.motion.setIcon(icon('pause' if enabled else 'play'))
        title='Stop 3D motion' if enabled else 'Play 3D motion'
        self.motion.setToolTip(title)
        self.motion.setAccessibleName(title)

    def choose_quality(self):
        self.auto_quality=False
        self.clear_photo()
        self.quality_hint()

    def quality_hint(self):
        moving=self.room.get('model_motion',True) and room_life.animated(self.room)
        # Never turn a new moving shot into hundreds of ray traces unless
        # the user chose Cycles. Reopened clips retain their saved quality.
        if self.auto_quality:
            with QSignalBlocker(self.quality):
                self.quality.setCurrentText('Draft · placement' if moving else 'Cycles · quick')
        samples=QUALITY[self.quality.currentText()]
        self.proof.setToolTip('Check lighting and materials with Cycles.' if samples else
                              'Preview without Blender. Select Cycles for ray tracing and imported models.')
        if samples and moving:
            duration=room_render.source_duration(self.clip) if self.clip else self.duration.value()
            if room_life.has_cues(self.room) and duration>room_life.period(self.room):
                self.info.setText('Cycles renders each distinct pose. Choose Draft for faster motion.')
                return
            _,poses=room_render.motion_frames(self.room,duration)
            self.info.setText(f'{poses} Cycles frames per shot. Choose Draft for faster motion.')
            return
        self.info.setText(f'{self.dimensions[0]} × {self.dimensions[1]}   ·   '+
                          (f'Up to {samples} samples per pixel' if samples else 'No ray tracing'))

    def hint(self):
        if self.canvas.outline_mode:
            self.note('Drag a point to shape the rug   ·   + adds a point   ·   Right-click removes it   ·   Esc to finish')
        elif self.canvas.pending and pillows.seating(self.canvas.pending) and self.pillow_copies is None:
            self.note('Choose a pillow layout under Furnish, then click to place the seat   ·   Esc to cancel')
        elif self.canvas.pending and self.start_style.isVisible():
            self.note('Choose a style under Furnish, then click to place it   ·   Esc to cancel')
        elif self.canvas.pending and self.canvas.pending['kind']=='pillow':
            self.note('Click to place the pillow on the seat   ·   Esc to cancel' if self.canvas.focus is not None else
                      'Click a sofa or chair to attach the pillow, or click the floor   ·   Esc to cancel')
        elif self.canvas.inspecting():
            self.note('Drag to orbit the model   ·   Scroll to zoom   ·   Play to preview motion   ·   Full room to return')
        elif self.canvas.pending and self.canvas.pending['kind'] in room_life.MODELS and self.canvas.focus is None:
            self.note('Click a surface, floor or beyond the walls   ·   Scroll out to reach the garden   ·   Esc to cancel')
        elif self.canvas.focus is not None and pillows.seating(self.room['objects'][self.canvas.focus]):
            self.note('Drag a pillow to move it   ·   Ctrl+D to duplicate   ·   Delete to remove   ·   Click Seat for layouts')
        elif self.canvas.focus is not None:
            self.note('Choose an object, then click the highlighted surface   ·   Drag to orbit   ·   Right-drag to pan   ·   Scroll to zoom')
        elif self.canvas.pending:
            target='a wall' if self.canvas.pending['kind'] in data.OPENINGS else 'the floor'
            self.note(f"Place {self.canvas.pending['name']} on {target}   ·   Esc to cancel")
        elif self.canvas.bend:
            self.note('Drag a blue handle to bend a solid wall. Pull it back to the midpoint to straighten it.')
        elif (self.panel=='Object' and 0<=self.selected<len(self.room['objects'])
              and self.room['objects'][self.selected]['kind']=='rug'):
            self.note('Drag the rug to move   ·   Squares resize   ·   Circle rotates   ·   Delete to remove')
        elif self.canvas.mode=='plan':
            self.note('Drag corners or camera handles   ·   Double-click a wall to split it   ·   Right-drag to pan')
        elif self.canvas.mode=='orbit':
            self.note('Drag empty space to orbit   ·   Drag objects to move   ·   Right-drag to pan   ·   Scroll to zoom')
        else:
            self.note('Drag to look around   ·   Scroll to change lens   ·   Double-click the view through a window to edit sky and weather')

    def record(self,before):
        if before!=self.room:
            self.back=(self.back+[before])[-80:]
            self.forward.clear()
            self.clear_photo()

    def change(self,fn,follow=True,*,refresh=None):
        updated=deepcopy(self.room)
        try:
            fn(updated)
            if follow:
                room_arrange.fit_runs(updated,self.room)
                surfaces.follow(updated,self.room)
            room_rugs.settle(updated,self.room)
            data.validate(updated)
        except ValueError as error:
            self.refresh()
            self.note(str(error))
            return False
        before,self.room=self.room,updated
        self.record(before)
        (refresh or self.refresh)()
        return True

    def zoom_camera(self,steps):
        """A lens adjustment leaves the geometry and the other controls intact."""
        i=self.room['active']
        current=self.room['cameras'][i]['lens']
        lens=round(min(180,max(10,current*1.085**steps)),1)
        if current==lens:
            return False

        def update_lens():
            self.undo_btn.setEnabled(True)
            self.redo_btn.setEnabled(False)
            self.cameras.setItemText(i,camera_label(i,self.room['cameras'][i]))
            if self.panel=='Camera':
                with QSignalBlocker(self.lens_field):
                    self.lens_field.setValue(lens)
        return self.change(lambda room:room['cameras'][i].update(lens=lens),
                           follow=False,refresh=update_lens)

    def history(self,source,dest):
        if source:
            dest.append(self.room)
            previous = self.room
            self.room=source.pop()
            # Keep the active cut visible across point edits. Structural
            # changes can replace the selection with a different object.
            if (self.canvas.outline_mode and self.canvas.editing_rug(self.room)
                    and len(previous['objects'])==len(self.room['objects'])):
                self.canvas.outline_point = self.canvas.outline_error = None
                self.canvas.drag = None
            else:
                self.end_outline()
                self.selected=-1
            self.unfocus()
            self.canvas.corner=None
            self.cancel_place()
            self.clear_photo()
            self.refresh()

    def undo(self):
        self.history(self.back,self.forward)

    def redo(self):
        self.history(self.forward,self.back)

    def rename(self):
        value=self.name.text().strip()
        if value!=self.room['name']:
            self.change(lambda r:r.update(name=value))

    def clear_photo(self):
        if self.canvas.photo:
            self.canvas.photo=None
            self.canvas.update()
            self.proof.setText('Render preview')
            self.hint()

    def mode(self,mode):
        self.clear_photo()
        self.unfocus()
        self.canvas.bend=False
        self.bend_button.setVisible(mode=='plan')
        self.bend_button.setChecked(False)
        self.canvas.mode=mode
        playable=room_life.animated(self.room) or (mode=='camera' and self.room.get('fire_loop',False))
        self.motion.setVisible(playable)
        if not playable:self.motion.setChecked(False)
        self.canvas.corner=None
        self.canvas.fit()
        self.modes[mode].setChecked(True)
        if mode=='camera':
            self.cancel_place()
            if not self.canvas.outline_mode:
                self.choose_panel('Camera')
        self.hint()

    def curve_mode(self):
        if self.canvas.outline_mode:
            self.end_outline()
            self.inspect()
        self.canvas.bend=self.bend_button.isChecked()
        self.canvas.update()
        self.hint()

    def unfocus(self):
        if self.canvas.focus is not None:
            self.canvas.focus_on(None)
            self.workbar.hide()
            if self.panel=='Object' and 0<=self.selected<len(self.room['objects']):
                self.inspect()
            self.cancel_place()

    def focus_surface(self):
        self.mode('orbit')
        self.canvas.focus_on(self.selected)
        self.workbar.show()
        self.refresh()

    def choose_level(self,index):
        self.canvas.level=index
        self.levels.setCurrentIndex(index)
        self.canvas.focus_row=True
        self.canvas.pan=(0.,0.)
        self.canvas.zoom=1.
        self.selected=self.canvas.focus
        self.choose_panel('Object')
        self.canvas.update()
        self.hint()

    def aim(self):
        if self.change(lambda r:surfaces.camera(r,r['objects'][self.selected],
                       self.dimensions[0]/self.dimensions[1],
                       self.canvas.level if self.selected==self.canvas.focus and not self.canvas.inspecting() else None)):
            self.mode('camera')

    def refresh(self):
        if self.canvas.outline_mode and not self.canvas.editing_rug(self.room):
            self.end_outline()
        if self.group.currentText()=='For this room':
            self.filter()
        if self.selected>=len(self.room['objects']):
            self.selected=-1
        if self.canvas.focus is not None:
            index=self.canvas.focus
            if self.canvas.inspecting():
                self.base_name.setText(self.room['objects'][index]['name'])
                self.levels.hide()
                self.add_pillow.hide()
                self.seat_button.hide()
            elif index>=len(self.room['objects']) or not surfaces.usable(self.room['objects'][index]):
                self.unfocus()
            else:
                base=self.room['objects'][index]
                self.base_name.setText(base['name'])
                seat=pillows.seating(base)
                self.seat_button.setVisible(seat)
                self.add_pillow.setVisible(seat)
                self.levels.setVisible(not seat)
                levels=surfaces.heights(base)
                self.canvas.level=min(len(levels)-1,self.canvas.level)
                with QSignalBlocker(self.levels):
                    self.levels.clear()
                    for i,z in enumerate(levels):
                        desc=f'Shelf {i+1}' if base['kind'] in data.SHELVES else 'Surface'
                        self.levels.addItem(f'{desc}   ·   {z:.2f} m')
                    self.levels.setCurrentIndex(self.canvas.level)
        self.undo_btn.setEnabled(bool(self.back))
        self.redo_btn.setEnabled(bool(self.forward))
        self.name.setText(self.room['name'])
        moving=room_life.animated(self.room)
        playable=moving or (self.room.get('fire_loop',False) and self.canvas.mode=='camera')
        self.motion.setVisible(playable)
        if not playable:
            self.motion.setChecked(False)
        self.animate_models.setVisible(moving)
        with QSignalBlocker(self.animate_models):
            self.animate_models.setChecked(self.room.get('model_motion',True))
        self.quality_hint()
        self.fire_row.setVisible(any(o['kind'] in ('fireplace','stove') for o in self.room['objects']))
        with QSignalBlocker(self.fire):
            self.fire.setChecked(self.room.get('fire_loop',False))
        with QSignalBlocker(self.cameras):
            self.cameras.clear()
            self.cameras.addItems([camera_label(i,c) for i,c in enumerate(self.room['cameras'])])
            self.cameras.setCurrentIndex(self.room['active'])
        count=len(self.room['objects'])
        self.floor_info.setText(f"{data.area(room_curves.boundary(self.room)):.1f} m²  ·  {count} "+
                                ('object' if count==1 else 'objects'))
        self.inspect()
        self.canvas.update()
        self.hint()

    def select(self,index,panel='Object'):
        if index!=self.selected:
            self.end_outline()
        if self.canvas.focus is not None and index!=self.canvas.focus and (index<0 or
                self.room['objects'][index].get('support',[-1])[0]!=self.canvas.focus):
            self.unfocus()
        self.selected=index
        self.choose_panel(panel)
        self.canvas.update()

    def choose_panel(self,panel):
        if panel!='Object':
            self.end_outline()
        self.panel=panel
        self.inspect(reset=True)
        self.hint()
        self.canvas.update()

    def prepare_model(self,item):
        kind=item.data(Qt.UserRole)
        obj=data.model(kind,0,0)
        if kind in room_life.MODELS and room_life.MODELS[kind][1]=='Trees':
            weather=self.room.get('weather')
            if weather in ('Snow','Blizzard') or self.room['outside']=='snowwood':
                obj['season']='winter'
            elif weather=='Falling leaves':
                obj['season']='autumn'
            elif weather=='Cherry blossoms' or kind=='botany-cherry':
                obj['season']='spring'
        if self.group.currentText()=='For this room':
            room_looks.apply({'objects':[obj]},room_looks.ranked(self.room)[0][0],
                             finishes=False,lighting=False)
        if kind in ('balcony','gallery'):
            obj['z']=0 if kind=='balcony' else min(3.25,self.room['height']-1.35)
        # Leave room for the rail even in a low-ceilinged starter room.
        if kind in room_stairs.MODELS:
            obj['h']=max(room_stairs.GUARD+.60,min(obj['h'],self.room['height']-.10))
        if kind in room_balconies.MODELS:
            obj['z']=max(0,min(obj['z'],self.room['height']-obj['h']-.10))
        if kind in (*room_stairs.TWIN,'horseshoe','balcony_twin'):
            # Leave space for the corresponding upper gallery in smaller rooms.
            x,y=zip(*room_curves.boundary(self.room))
            flight='imperial' if kind=='balcony_twin' else kind
            gallery='balcony_bow' if kind=='horseshoe' else 'balcony_twin'
            width=max(MODELS[gallery][2],MODELS[flight][2])
            depth=MODELS[flight][3]+MODELS[gallery][3]
            scale=min(1.,(max(x)-min(x))/width,(max(y)-min(y))/depth)
            obj.update(w=obj['w']*scale,d=obj['d']*scale)
        if kind in ('stove','pillar'):
            obj['h']=self.room['height']
        if kind=='chandelier':
            obj['h']=min(obj['h'],max(1.52,self.room['height']-2.25))
        if kind in ('pendant','chandelier'):
            obj['z']=self.room['height']-obj['h']
        if kind in data.OPENINGS:
            obj['h']=min(obj['h'],self.room['height']-obj['z']-.1)
        self.prepare(obj)
        if kind in STARTING_STYLES:
            title,options=STARTING_STYLES[kind]
            self.start_label.setText(title.upper())
            self.start_label.show()
            self.start_style.clear()
            self.start_style.setAccessibleName(title)
            self.start_style.addItems(options)
            self.start_style.show()
            self.style_timer.start()
            self.hint()

    def next_style_icon(self):
        # A cold catalogue can require dozens of unique meshes. Start the
        # placement immediately and fill the menu as the event loop permits.
        obj=self.canvas.pending
        if obj and self.start_style.isVisible() and obj['kind'] in STARTING_STYLES:
            if self.canvas.is_navigating():
                return
            menu=self.start_style
            for i in range(menu.count()):
                if menu.itemIcon(i).isNull():
                    menu.setItemIcon(i,thumbnail(obj['kind'],menu.itemText(i)))
                    return
        self.style_timer.stop()

    def choose_start_style(self,index):
        obj=self.canvas.pending
        if obj and obj['kind'] in STARTING_STYLES and index>=0:
            styled=styled_model(obj['kind'],self.start_style.itemText(index))
            for key in ('x','y','z','angle','wall','power'):
                styled[key]=obj[key]
            if obj['kind']=='window':
                styled['h']=obj['h']
            self.canvas.pending=styled
            self.canvas.update()
            self.canvas.setFocus()

    def prepare(self,obj):
        if self.canvas.outline_mode:
            self.end_outline()
            self.inspect()
        obj.pop('support',None)
        obj.pop('bay',None)
        if self.canvas.inspecting():
            self.unfocus()
        focused = self.canvas.focus
        on_deck = focused is not None and self.room['objects'][focused]['kind'] in surfaces.DECKS
        if (obj['kind'] in (*data.OPENINGS,*surfaces.DECKS,*room_stairs.MODELS)
                or ((pillows.seating(obj) or obj['kind']=='rug') and not on_deck)):
            self.unfocus()
        if self.canvas.mode=='camera':
            self.mode('orbit')
        self.canvas.pending=obj
        self.pillow_copies=None
        self.relative_angle=0
        self.start_style.hide()
        self.start_label.setText('STARTING PILLOWS')
        self.start_label.setVisible(pillows.seating(obj))
        self.start_layout.setVisible(pillows.seating(obj))
        if pillows.seating(obj):
            self.start_layout.configure(obj['kind'])
        self.canvas.setCursor(Qt.CrossCursor)
        self.canvas.setFocus()
        self.hint()

    def cancel_place(self):
        self.canvas.pending=None
        self.start_style.hide()
        self.start_layout.hide()
        self.start_label.hide()
        self.pillow_copies=None
        self.canvas.unsetCursor()
        self.items.clearSelection()
        self.canvas.update()
        self.hint()

    def place_object(self,obj,x,y,seat=None):
        index=len(self.room['objects'])
        owner=self.canvas.focus if seat is None else seat
        def add(r):
            item=deepcopy(obj)
            if owner is not None:
                base=r['objects'][owner]
                if item['kind']=='pillow' and pillows.seating(base):
                    item.setdefault('incline',67)
                item['angle']=(pillows.frame(base)['angle']+self.relative_angle+180)%360-180
                surfaces.attach(r,item,owner,self.canvas.level if seat is None else 0,x,y,True)
            else:
                data.place(r,item,x,y)
            if item['kind']=='rug' and owner is None:
                room_rugs.fit_new(r,item)
            r['objects'].append(item)
            if pillows.seating(item):
                if self.pillow_copies is not None:
                    for copy,u,v in self.pillow_copies:
                        child=deepcopy(copy)
                        surfaces.attach(r,child,index,0,*surfaces.world(item,u,v),True)
                        r['objects'].append(child)
                else:
                    layout=self.start_layout.currentText() if self.canvas.pending is obj else pillows.DEFAULT.get(item['kind'],'Bare')
                    pillows.arrange(r,index,layout)
        if self.change(add):
            self.cancel_place()
            self.select(index)

    def duplicate(self):
        if self.selected<0:
            return
        obj=self.room['objects'][self.selected]
        owner=obj.get('support',[-1])[0]
        if pillows.loose(obj) and owner>=0 and pillows.seating(self.room['objects'][owner]):
            if self.canvas.focus!=owner:
                self.work_on_seat(owner)
            self.prepare(deepcopy(obj))
            self.relative_angle=obj['angle']-pillows.frame(self.room['objects'][owner])['angle']
        else:
            self.prepare(deepcopy(obj))
            if pillows.seating(obj):
                self.start_layout.hide()
                self.start_label.hide()
                self.pillow_copies=[]
                for i in pillows.children(self.room,self.selected):
                    child=self.room['objects'][i]
                    self.pillow_copies.append((deepcopy(child),*surfaces.local(obj,child['x'],child['y'])))

    def work_on_seat(self,index):
        self.select(index)
        self.focus_surface()

    def transfer_pillow(self,index,target):
        self.cancel_place()
        self.unfocus()
        if self.change(lambda r:pillows.transfer(r,index,target),follow=False):
            moved=len(self.room['objects'])-1 if target>index else index
            self.work_on_seat(self.room['objects'][moved]['support'][0])
            self.select(moved)

    def apply_layout(self,index,preset):
        self.cancel_place()
        if self.change(lambda r:pillows.arrange(r,index,preset),follow=False):
            self.note('Applied '+preset+'   ·   Click a pillow to edit it   ·   Ctrl+Z to undo')

    def remove(self):
        if self.selected>=0:
            i=self.selected
            self.cancel_place()
            if self.canvas.focus is not None and i!=self.canvas.focus:
                self.selected=self.canvas.focus
            else:
                self.selected=-1
                self.unfocus()
            self.change(lambda r:surfaces.remove(r,i),False)
        elif self.canvas.corner is not None:
            poly=deepcopy(self.room['outline'])
            poly.pop(self.canvas.corner)
            if self.change(lambda r:data.edit_corner(r,poly,self.canvas.corner,False)):
                self.canvas.corner=None

    def choose_camera(self,index):
        if index>=0 and self.change(lambda r:r.update(active=index)):
            self.select(-1,'Camera')

    def add_camera(self):
        def add(r):
            i=len(r['cameras'])
            shot=dict(r['cameras'][r['active']],name=f'Camera {i+1}')
            shot['x']+=.5
            r['cameras'].append(shot)
            r['active']=i
        if self.change(add):
            self.mode('plan')
            self.select(-1,'Camera')
            self.note('Drag the numbered camera to position it. Drag the blue target to aim.')

    def remove_camera(self):
        def remove(r):
            r['cameras'].pop(r['active'])
            r['active']=max(0,r['active']-1)
        self.change(remove)

    def design_fireplace(self):
        if self.job or not 0<=self.selected<len(self.room['objects']):
            return
        index=self.selected
        if self.room['objects'][index]['kind']!='fireplace':
            return
        from room_mantel_ui import MantelDialog
        dialog=MantelDialog(self)
        if dialog.exec() and dialog.item!=self.room['objects'][index]:
            def apply(room):
                room['objects'][index]=dialog.item
            # All caps keep the same support surface, even with a deeper hearth.
            if self.change(apply,follow=False):
                self.note('Fireplace updated   ·   Ctrl+Z to undo')
        dialog.deleteLater()

    def swap_object(self):
        if self.job or not 0<=self.selected<len(self.room['objects']):
            return
        from room_swap_ui import SwapDialog
        dialog=SwapDialog(self)
        if dialog.exec() and dialog.candidate is not None:
            # A replacement can have fewer outline handles or a different cut.
            self.end_outline()
            # Use exactly the validated room shown in the last preview.
            self.cancel_place()
            before,self.room=self.room,dialog.candidate
            self.record(before)
            self.panel='Object'
            self.refresh()
            self.scroll.verticalScrollBar().setValue(0)
            self.note('Swapped to '+dialog.title.text()+'   ·   Ctrl+Z to undo')
        dialog.deleteLater()

    def catalog(self):
        from room_catalog import RoomCatalog
        dialog=RoomCatalog(self)
        if dialog.exec():
            self.imported(dialog.path,dialog.title,dialog.credit,dialog.dimensions,
                          is_sofa=dialog.current.kind=='SOFA',is_pillow=dialog.current.kind=='PILLOW')
        dialog.deleteLater()

    def import_glb(self):
        path,_=QFileDialog.getOpenFileName(self,'Import self-contained 3D model','','3D models (*.glb *.GLB)')
        if path:
            self.imported(path,Path(path).stem)

    def imported(self,path,title,credit='',size=None,is_sofa=False,is_pillow=False):
        from room_swap import imported_model
        try:
            obj=imported_model(path,title,credit,size,is_sofa,is_pillow)
            self.prepare(obj)
            if room_view.imported(obj) is None:
                self.note('Click to place a box proxy. Use Cycles to render this model.')
        except (ValueError,OSError,KeyError,TypeError,AttributeError) as ex:
            QMessageBox.warning(self,'Could not import model',str(ex))

    def end_outline(self):
        canvas = self.canvas
        if canvas.outline_mode:
            canvas.outline_mode = False
            canvas.outline_point = canvas.outline_error = None
            canvas.unsetCursor()
            canvas.update()

    def toggle_outline(self):
        self.clear_photo()
        if self.canvas.outline_mode:
            self.end_outline()
        else:
            self.cancel_place()
            self.canvas.bend = False
            self.bend_button.setChecked(False)
            self.canvas.corner = None
            self.canvas.outline_mode = True
            self.canvas.update()
        self.inspect(reset=True)
        self.canvas.setFocus()
        self.hint()

    def set_rug_outline(self,room,points):
        obj = room['objects'][self.selected]
        if points is None:
            obj.pop('rug_outline',None)
        else:
            room_rugs.set_outline(obj,points)
        room_rugs.check_position(room,obj)

    def remove_rug_point(self,index):
        points = room_rugs.outline(self.room['objects'][self.selected])
        if index is None or index>=len(points):
            self.note('Click a point on the rug outline before pressing Delete.')
            return
        if len(points)<=3:
            self.note('Keep at least three points on the rug outline.')
            return
        points.pop(index)
        if self.change(lambda r:self.set_rug_outline(r,points)):
            self.canvas.outline_point = None

    def reset_rug_outline(self):
        if self.change(lambda r:self.set_rug_outline(r,None)):
            self.canvas.outline_point = None

    def rug_outline_controls(self,col,obj):
        editing = self.canvas.outline_mode
        custom = 'rug_outline' in obj
        points = room_rugs.outline(obj)
        header,row = box(True,0,3)
        row.addWidget(label('RUG OUTLINE','section'),1)
        row.addWidget(label(f'{len(points)} points  ·  {data.area(points):.2f} m²','hint'))
        col.addWidget(header)
        actions,row = box(True,0,4)
        caption = 'Done' if editing else 'Edit outline' if custom else 'Add outline'
        row.addWidget(button(caption,self.toggle_outline,'accent' if editing else 'ai',
                             None if editing else 'cut' if custom else 'plus',
                             tip='Finish editing the rug' if editing else 'Shape the rug directly in the room'),1)
        if custom:
            row.addWidget(button('Reset outline',self.reset_rug_outline,'flat','undo',
                                 tip='Restore the rectangle at the current size and rotation'))
        col.addWidget(actions)
        if editing:
            col.addWidget(small_text('Drag a corner or pull a + to add a point. Right-click a point to remove it. Drag inside to move the rug.'))
        else:
            col.addWidget(small_text('Drag a square to resize or the circle to rotate. Snap turns in 5° steps.'))

    def inspect(self,reset=False):
        self.tabs[self.panel].setChecked(True)
        old=self.scroll.verticalScrollBar().value()
        body,col=box(False,(1,2,6,4),8)
        r=self.room
        selected=self.selected
        def section(text):
            col.addSpacing(3)
            col.addWidget(label(text.upper(),'section'))
        def row(title,control):
            w,l=box(True)
            l.addWidget(label(title),1)
            control.setAccessibleName(title)
            control.setFixedWidth(188 if title in ('View','Sky','Weather') else 144)
            l.addWidget(control)
            col.addWidget(w)
        def target(room):
            if panel=='Camera':
                return room['cameras'][room['active']]
            if panel=='Object':
                return room['objects'][selected]
            return room
        def set_value(key,value):
            def edit(room):
                v=target(room)
                if key=='sky':
                    room_sky.select(room,value,self.dimensions)
                    return
                if key=='is_sofa' and value:
                    v.pop('loose_pillow',None)
                if key=='steps' and value is None:
                    v.pop('steps',None)
                    return
                if key=='weather' and value in data.WEATHER_FIELDS:
                    # A newly chosen particle weather starts in motion.
                    room['weather_loop']=True
                if key=='h' and v.get('kind')=='chandelier' and abs(v['z']+v['h']-room['height'])<.001:
                    v['z']=max(0.,room['height']-value)
                v[key]=value
                if panel=='Object' and v['kind']=='rug' and key in ('x','y','w','d','angle'):
                    room_rugs.check_position(room,v)
                if key=='shelves':
                    room_arrange.set_levels(v,int(value))
                if panel=='Object' and v['kind'] in data.OPENINGS:
                    data.place(room,v,v['x'],v['y'],v['wall'] if key=='w' else None)
            if key in ('look','grade') and self.canvas.photo:
                before,self.room=self.room,deepcopy(self.room)
                self.room[key]=value
                self.back=(self.back+[before])[-80:]
                self.forward.clear()
                self.canvas.photo=room_look.grade(self.proof_source,self.room)
                self.undo_btn.setEnabled(True)
                self.redo_btn.setEnabled(False)
                self.canvas.update()
            else:
                self.change(edit)
        def number(title,key,lo,hi,step=.1,digits=2,suffix=' m'):
            defaults={'phase':0.,'incline':0,'tilt':0,'spin':0,'lean':0,'taper':0,'shelves':6,'intensity':.6,'grade':.75}
            v=target(r).get(key,defaults.get(key))
            w=spin(lo,hi,v,step,digits,suffix)
            row(title,w)
            w.valueChanged.connect(lambda v:set_value(key,v))
            return w
        def tint(title,key):
            value=target(r).get(key,room_rugs.TRIM if key=='rug_trim' else pillows.TRIM if key=='trim' else
                                room_throws.COLORS.get(key,room_stairs.COLORS.get(key)))
            def pick():
                chosen=QColorDialog.getColor(QColor(value),self,'Choose finish')
                if chosen.isValid():
                    set_value(key,chosen.name())
            b=button(value.upper(),pick)
            b.setStyleSheet('background:'+value+';color:'+('#141414' if QColor(value).lightness()>145 else 'white'))
            row(title,b)
        def choice(title,key,labels):
            value=target(r).get(key,next(iter(labels)))
            w=combo(list(labels.values()),labels[value])
            row(title,w)
            if key=='throw' and value=='None':
                w.setToolTip('Choose a pattern to adjust the drape, color and trim.')
            elif key=='drape':
                for i,name in enumerate(labels):
                    w.setItemData(i,DRAPE_HINTS.get(name),Qt.ToolTipRole)
                w.setToolTip(DRAPE_HINTS.get(value,''))
            w.activated.connect(lambda i:set_value(key,list(labels)[i]))
        def text_field(description):
            original=target(r)['name']
            edit=QLineEdit(original)
            edit.setAccessibleName(description)
            edit.setMaxLength(128)
            edit.editingFinished.connect(lambda: set_value('name',edit.text().strip()) if
                                         edit.isModified() and edit.text().strip()!=original else None)
            col.addWidget(edit)
        panel=self.panel
        if panel=='Room':
            col.addWidget(button('Browse starter rooms',self.browse_starters,'ai','grid',
                                 tip='Load an editable starter. Undo restores the current room.'))
            col.addWidget(button('Suggested décor',lambda:self.show_group('For this room'),'','spark'))
            section('Floor plan')
            shape=combo(['Change footprint…',*data.SHAPES])
            shape.setAccessibleName('Change room footprint')
            shape.activated.connect(self.shape)
            col.addWidget(shape)
            col.addWidget(button('Edit corners',lambda:self.mode('plan'),'','layers'))
            books=combo(['Build a wall of books…']+[f'Wall {i+1}   ·   {room_curves.length(r,i):.2f} m'
                             for i in range(len(r['outline']))])
            for obj in r['objects']:
                if 'bay' in obj or obj['kind'] in data.OPENINGS:
                    edge=obj['bay'][0] if 'bay' in obj else obj['wall']
                    item=books.model().item(edge+1)
                    item.setEnabled(False)
                    item.setToolTip('Choose a solid wall without a bookcase run.')
            books.setAccessibleName('Bookcase wall')
            books.activated.connect(self.line_wall)
            col.addWidget(books)
            col.addWidget(small_text('Drag a corner to reshape the room. Double-click a wall to add a corner. Use Curve to bend solid walls.'))
            number('Ceiling','height',1.8,36)
            section('Surfaces')
            choice('Floor','floor',{k:k.title() for k in data.FLOORS})
            tint('Wall paint','wall')
            section('Outside')
            choice('View','outside',data.VIEWS)
            scene=label('')
            scene.setFixedHeight(95)
            scene.setAlignment(Qt.AlignCenter)
            if data.outdoor_plate(r) and self.canvas.ready:
                from room_sky_ui import preview
                image=preview(r,492,190,0)
            else:
                image=room_view.exterior(r['outside'])
            scene.setPixmap(QPixmap.fromImage(image).scaled(
                246,95,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation))
            scene.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
            col.addWidget(scene)
            choice('Sky','sky',{k:k for k in room_sky.SKIES})
            col.addWidget(button('Sky && weather…',self.sky_dialog,'ai','spark',
                                 tip='Move and resize the outside view, place suns and moons and preview motion'))
            col.addWidget(button('3D animals && plants',lambda:self.show_group('Animals & plants'),'ai','plus',
                                 tip='Choose a model, then click inside or beyond the walls'))
            col.addWidget(button('Distant plants && wildlife…',lambda:self.sky_dialog(garden=True),'flat',
                                 tip='Place scenery on the distant panorama'))
            if any(o['kind'] in room_life.MODELS for o in r['objects']):
                choice('Ground','yard',room_life.GROUND)
            choice('Weather','weather',{k:k for k in data.WEATHER})
            number('Intensity','intensity',0,1,.05,2,'')
            if r.get('weather') in data.WEATHER_FIELDS:
                animate=QCheckBox('Animate weather')
                animate.setChecked(data.weather_animated(r))
                animate.setToolTip('Add six seconds of looping motion outside the windows on the timeline.')
                animate.toggled.connect(lambda on:set_value('weather_loop',on))
                col.addWidget(animate)
            if room_sky.moving(r):
                col.addWidget(small_text(f"Sky moves at {room_sky.value(r,'sky_speed'):g}× for the full shot."))
            section('Layout')
            col.addWidget(button('Meridian Library',self.load_library,'','layers'))
            col.addWidget(button('Grand archive',self.load_archive,'','layers'))
            col.addWidget(button('Clear furnishings',self.clear_objects,'','bin'))
            col.addWidget(button('Load furnished room',self.reset_room,'flat','undo'))
        elif panel=='Object':
            section(f"Scene contents   ·   {len(r['objects'])}")
            selector=combo(['Choose an object…']+[f"{i+1:02d}   {o['name']}" for i,o in enumerate(r['objects'])])
            selector.setCurrentIndex(selected+1)
            selector.setAccessibleName('Select an object')
            selector.activated.connect(lambda i:self.select(i-1))
            col.addWidget(selector)
            if selected<0:
                col.addWidget(small_text('Pick an item in the room or choose a model on the left, then click to place it.'))
            else:
                obj=r['objects'][selected]
                kind=obj['kind']
                col.addWidget(button('Swap object…',self.swap_object,'ai','loop',
                                     tip='Preview similar models in place   ·   Ctrl+R'))
                text_field('Object name')
                stair=kind in room_stairs.MODELS
                deck=kind in room_balconies.MODELS
                if kind=='fireplace':
                    section('Fireplace')
                    col.addWidget(button('Design fireplace…',self.design_fireplace,'ai','layers',
                                         tip='Mix surrounds, shelves, projecting hearths, linings and grates'))
                    col.addWidget(small_text(obj.get('hearth_style',room_models.HEARTH_STYLES[0])+
                                              '  ·  '+room_mantels.treatment(
                                                  obj.get('hearth_style'),obj.get('hearth_base','As designed'))))
                if kind in ('fireplace','stove'):
                    import behavior, room_fire_settings
                    settings=room_fire_settings.settings(obj)
                    section('Fire')
                    col.addWidget(small_text(behavior.WOOD[settings['wood']]+'  ·  '+
                                              behavior.FLAMES[settings['flame_color']][0]))
                    col.addWidget(button('Wood && flame color…',lambda:self.edit_fire(selected),'ai','Fire',
                                         tip='Choose wood and color, move the fire or edit its edges.'))
                    col.addWidget(button('Burn schedule…',lambda:self.edit_fire(selected,True),'','Fire'))
                    col.addWidget(small_text('Frame the full opening head-on. Use Render preview to see the first frame.'))
                if kind in room_life.MODELS:
                    animal=room_life.animal(kind)
                    section('Outdoor model' if room_life.outside(r,obj) else 'Indoor model')
                    if animal:
                        family=room_life.FAMILY[kind]
                        related=['wildlife-'+k for k in room_life.FAMILIES[family]]
                        names=[room_life.SHORT.get(k.split('-')[-1],MODELS[k][0]) for k in related]
                        options=combo(names,names[related.index(kind)])
                        options.setToolTip(MODELS[kind][0])
                        row('Breed' if family in ('Cats','Dogs') else 'Animal',options)
                        def switch(index):
                            def replace(room):
                                item=target(room)
                                room_life.switch(item,related[index])
                                if 'support' in item:
                                    surfaces.attach(room,item,*item['support'],item['x'],item['y'],True)
                            self.change(replace)
                        options.activated.connect(switch)
                    else:
                        choice('Season','season',room_life.SEASONS)
                    choice('Action' if animal else 'Wind','action',room_life.ACTIONS[kind])
                    cues=len(obj.get('cues',()))
                    col.addWidget(button('Schedule cues…'+(f'   ·   {cues}' if cues else ''),
                                         lambda:self.edit_cues(selected),'ai','marker',
                                         tip='Set timed actions for this model. All cameras share a timeline.'))
                    if room_life.moving(obj):
                        choice('Speed','pace',room_life.SPEEDS)
                        number('Start at','phase',0,6,.1,2,' s')
                    dims=MODELS[kind][2:5]
                    size=spin(max(.1,.1/min(dims)),4000/max(dims),100*obj['h']/dims[2],5,1,' %')
                    row('Scale',size)
                    size.valueChanged.connect(lambda v:self.change(lambda room:room_life.resize(target(room),v/100)))
                    col.addWidget(small_text(' × '.join(f'{obj[k]:.3g}' for k in 'wdh')+' m'))
                    tint('Color' if animal else 'Trunk' if MODELS[kind][1]=='Trees' else 'Pot','color')
                    if not self.canvas.inspecting():
                        col.addWidget(button('Inspect in 3D',self.focus_surface,'ai','expand',
                                             tip='Orbit this model up close without moving the camera'))
                if stair or deck:
                    section('Staircase' if stair else 'Interior balcony')
                    if stair:
                        rise=obj['h']-room_stairs.GUARD
                        control=spin(.60,40-room_stairs.GUARD,rise,.05,3,' m')
                        row('Rise',control)
                        control.valueChanged.connect(lambda v:set_value('h',v+room_stairs.GUARD))
                        automatic=room_stairs.automatic_steps(rise)
                        count=obj.get('steps',automatic)
                        choice('Steps','steps',{None:f'Automatic · {automatic}',
                                                **{i:str(i) for i in range(8,29)}})
                        level=obj['z']+rise
                        col.addWidget(small_text(f'Landing at {level:.2f} m   ·   {100*rise/count:.1f} cm per step'))
                    else:
                        level=surfaces.heights(obj)[0]
                        below=level-obj['z']
                        control=spin(below,40+below,level,.05,3,' m')
                        row('Deck level',control)
                        control.valueChanged.connect(lambda v:set_value('z',max(0.,v-below)))
                    if level+2>r['height']:
                        col.addWidget(small_text('For more headroom above the landing, raise the ceiling in Room.'))
                    choice('Wood grain','finish',{k:k.title() for k in data.WOODS})
                    if obj.get('finish','original')=='original':
                        tint('Wood color','color')
                    for key,(title,values) in data.DECOR[kind].items():
                        if key=='runner_width' and obj.get('runner',data.DECOR[kind]['runner'][1][0])=='None':
                            continue
                        choice(title,key,{v:v for v in values})
                    if stair:
                        runner=obj.get('runner',data.DECOR[kind]['runner'][1][0])
                        if runner!='None':
                            tint('Carpet color','runner_color')
                            if runner!='Plain velvet':
                                tint('Border color','runner_trim')
                    section('Landing')
                    twin=kind in (*room_stairs.TWIN,'balcony_twin')
                    candidates=room_balconies.MODELS if stair else room_stairs.MODELS
                    others={k:v for k,v in candidates.items() if (k in (*room_stairs.TWIN,'balcony_twin'))==twin}
                    add=combo(['Add matching balcony…' if stair else 'Add staircase…',
                               *(spec[0] for spec in others.values())])
                    add.setAccessibleName('Add matching balcony' if stair else 'Add staircase')
                    add.activated.connect(lambda i:i and self.join_landing(list(others)[i-1]))
                    col.addWidget(add)
                    decks=[i for i,o in enumerate(r['objects']) if o['kind'] in others]
                    if stair and decks:
                        align=combo(['Fit to balcony…',*(f"{i+1:02d}   {r['objects'][i]['name']}" for i in decks)])
                        align.setAccessibleName('Fit to balcony')
                        align.activated.connect(lambda i:i and self.join_landing(None,decks[i-1]))
                        col.addWidget(align)
                    col.addWidget(small_text('The pieces stay editable separately. Fit to balcony realigns the stairs after a move.'))
                if kind=='glb':
                    sofa=QCheckBox('Use as sofa')
                    sofa.setChecked(room_throws.sofa(obj))
                    sofa.toggled.connect(lambda on:set_value('is_sofa',on))
                    col.addWidget(sofa)
                if pillows.seating(obj):
                    section(f'Throw pillows   ·   {len(pillows.children(r,selected))}')
                    if kind=='glb':
                        level=spin(.001,obj['h'],obj.get('seat_height',.52)*obj['h'],.01,3,' m')
                        row('Seat height',level)
                        level.valueChanged.connect(lambda v:set_value('seat_height',v/obj['h']))
                    if self.canvas.focus!=selected:
                        col.addWidget(button('Arrange pillows',self.focus_surface,'ai','expand',
                                             tip='Focus on the seat to add or drag individual pillows'))
                    layouts=PillowLayouts()
                    layouts.configure(kind,edit=True)
                    layouts.activated.connect(lambda i:i and self.apply_layout(selected,pillows.PRESETS[i-1]))
                    col.addWidget(layouts)
                    if self.canvas.focus==selected:
                        col.addWidget(small_text('Choose Add pillow above the seat, then click to place it. Drag any pillow to move it.'))
                if kind=='rug':
                    from rug import swatch
                    self.rug_outline_controls(col,obj)
                    section('Rug design')
                    designs=combo(['Choose a design…',*room_rugs.DESIGNS])
                    designs.setAccessibleName('Rug design')
                    designs.setIconSize(QSize(72,44))
                    designs.setFixedHeight(32)
                    for i,(pattern,fibre,edge,*_) in enumerate(room_rugs.DESIGNS.values(),1):
                        designs.setItemData(i,f'{pattern}  ·  {fibre}  ·  {edge}',Qt.ToolTipRole)
                        designs.setItemIcon(i,thumbnail('rug',designs.itemText(i)))
                    pattern=obj.get('rug_pattern')
                    for design,title in room_rugs.PHOTOS.items():
                        designs.addItem(QIcon(QPixmap.fromImage(swatch(design))),title,design)
                    if pattern in room_rugs.PHOTOS:
                        designs.setCurrentIndex(designs.findData(pattern))
                    designs.setMaxVisibleItems(9)
                    designs.activated.connect(lambda i: i and self.change(
                        lambda room:room_rugs.dress(target(room),designs.itemData(i) or designs.itemText(i))))
                    col.addWidget(designs)
                    for key,(title,items) in room_rugs.OPTIONS.items():
                        if key=='rug_pattern':
                            patterns={v:v for v in room_rugs.PATTERNS}
                            if pattern in room_rugs.PHOTOS:
                                patterns[pattern]='Photographic'
                            choice(title,key,patterns)
                        else:
                            choice(title,key,{v:v for v in items})
                    tint('Tint' if pattern in room_rugs.PHOTOS else 'Color','color')
                    if obj.get('rug_edge')!='Bound' or (pattern!='Solid' and pattern not in room_rugs.PHOTOS):
                        tint('Trim','rug_trim')
                    col.addWidget(button('Reset rug placement',lambda:self.change(
                        lambda room:room_rugs.reset(room,target(room))),'flat','undo',
                        tip='Fit the rug on the floor near the hearth or room centre and keep the design'))
                if kind=='pillow':
                    section('Throw pillow')
                    cut=combo(list(pillows.CUTS),obj.get('pillow_style','Square'))
                    row('Shape',cut)
                    cut.activated.connect(lambda i:self.change(
                        lambda room:pillows.reshape(target(room),list(pillows.CUTS)[i])))
                    choice('Upholstery','textile',data.FABRICS)
                    tint('Color','color')
                    choice('Pattern','pattern',{p:p for p in pillows.PATTERNS})
                    if obj.get('pattern','Solid')!='Solid':
                        tint('Trim','trim')
                    number('Incline','incline',0,90,5,0,'°')
                    number('Side tilt','tilt',-45,45,5,0,'°')
                    col.addWidget(small_text('Incline is 0° for flat and 90° for upright. Dimensions measure the pillow lying flat.'))
                if pillows.loose(obj):
                    owner=obj.get('support',[-1])[0]
                    if owner>=0 and self.canvas.focus!=owner and pillows.seating(r['objects'][owner]):
                        col.addWidget(button('Arrange pillows',lambda:self.work_on_seat(owner),'ai','expand'))
                    destinations=[i for i,seat in enumerate(r['objects']) if pillows.seating(seat)
                                  and i!=owner and i!=selected]
                    if destinations:
                        move=combo(['Move to seat…']+[f"{i+1:02d}   {r['objects'][i]['name']}" for i in destinations])
                        move.setAccessibleName('Move to seat')
                        move.activated.connect(lambda i:i and self.transfer_pillow(selected,destinations[i-1]))
                        col.addWidget(move)
                if room_throws.sofa(obj) or kind=='tree':
                    section('Tree decorations' if kind=='tree' else 'Sofa textiles')
                    ranked=room_looks.ranked(r)
                    presets=combo(['Choose a set…']+[room_looks.STYLES[k].name for k,_ in ranked])
                    presets.setAccessibleName('Tree sets' if kind=='tree' else 'Throw sets')
                    presets.setItemText(1,room_looks.STYLES[ranked[0][0]].name+'  ·  Suggested')
                    for i,(key,reason) in enumerate(ranked,1):
                        style=room_looks.STYLES[key]
                        presets.setItemData(i,style.description+'\n'+reason,Qt.ToolTipRole)
                    presets.activated.connect(lambda i: i and self.change(
                        lambda room:room_looks.dress(target(room),ranked[i-1][0]),follow=False))
                    col.addWidget(presets)
                    for key,(title,choices) in data.DECOR[kind].items():
                        if key=='pillows' or (key=='drape' and obj.get('throw','None')=='None'):
                            continue
                        choice(title,key,{c:c for c in choices})
                    if room_throws.sofa(obj) and obj.get('throw','None')!='None':
                        tint('Throw color','throw_color')
                        tint('Trim','throw_trim')
                    if kind=='tree':
                        col.addWidget(button('More Christmas décor',lambda:self.show_group('Christmas'),'flat','plus'))
                if surfaces.usable(obj) and not pillows.seating(obj):
                    col.addWidget(button('Work on shelves' if kind in data.SHELVES else 'Work on surface',
                                         self.focus_surface,'ai','expand'))
                col.addWidget(button('Aim camera here',self.aim,'','camera'))
                if kind in data.UPHOLSTERED and kind!='pillow':
                    choice('Upholstery','textile',data.FABRICS)
                    tint('Color','color')
                if not (stair or deck) and kind!='glb' and any(p[4]=='wood' for p in
                        parts(kind,decor=room_models.decor_options(obj) if kind=='fireplace' else ())):
                    choice('Wood','finish',{k:k.title() for k in data.WOODS})
                if kind in data.SHELVES:
                    section('Bookcase')
                    designs=combo([MODELS[k][0] for k in data.SHELVES],MODELS[kind][0])
                    row('Frame',designs)
                    def design(i):
                        def apply(room):
                            k=data.SHELVES[i]
                            target(room).update(kind=k,color=MODELS[k][-1],name=MODELS[k][0])
                        self.change(apply)
                    designs.activated.connect(design)
                    number('Shelves','shelves',1,24,1,0,'')
                    collections=combo(['Choose a collection…',*room_arrange.COLLECTIONS],obj.get('collection'))
                    collections.setAccessibleName('Shelf collection')
                    collections.activated.connect(lambda i: i and self.change(
                        lambda room:room_arrange.set_collection(target(room),collections.itemText(i))))
                    col.addWidget(collections)
                    if self.canvas.focus==selected:
                        level=self.canvas.level
                        presets=obj.get('rows',[])
                        style=presets[level] if level<len(presets) else 'books'
                        if level in obj.get('empty',[]) or not obj.get('stocked',True):
                            style='empty'
                        contents=combo(list(data.ARRANGEMENTS.values()),data.ARRANGEMENTS[style])
                        contents.setAccessibleName(f'Shelf {level+1}')
                        col.addWidget(label(f'Shelf {level+1} contents','hint'))
                        col.addWidget(contents)
                        contents.activated.connect(lambda i:self.change(
                            lambda room:room_arrange.arrange_row(room,selected,level,list(data.ARRANGEMENTS)[i])))
                    else:
                        col.addWidget(small_text('Choose Work on shelves to change a single row or place your own objects.'))
                    col.addWidget(button('Vary arrangement',lambda:self.change(
                        lambda room:room_arrange.vary(target(room))),'flat','undo',
                        tip='Change the arrangement while keeping manually placed items'))
                    col.addWidget(button('Fit to ceiling',self.fit_shelf,'','expand'))
                    if 'bay' in obj:
                        edge=obj['bay'][0]+1
                        col.addWidget(button(f'Apply to wall {edge}',lambda:self.change(
                            lambda room:room_arrange.apply_run(room,selected)),'','layers'))
                        col.addWidget(button(f'Detach from wall {edge}',lambda:self.change(
                            lambda room:target(room).pop('bay')),'flat'))
                    else:
                        actions,l=box(True)
                        for side,caption in ((-1,'Bay left'),(1,'Bay right')):
                            l.addWidget(button(caption,lambda checked=False,side=side:self.add_bay(side),'','plus'))
                        col.addWidget(actions)
                    if obj.get('empty'):
                        col.addWidget(button('Refill unused rows',lambda:set_value('empty',[]),'flat','plus'))
                if kind=='globe':
                    number('Spin globe','spin',-360,360,10,1,'°')
                if kind=='glassdoor':
                    col.addWidget(button('Add exterior balcony',self.add_balcony,'','plus'))
                section('Placement')
                number('East  /  X','x',-100,100)
                number('North  /  Y','y',-100,100)
                if 'support' in obj:
                    owner,level=obj['support']
                    col.addWidget(small_text(f"On {r['objects'][owner]['name']}   ·   {obj['z']:.3f} m"))
                    col.addWidget(button('Detach from surface',self.detach,'flat'))
                elif not deck and (kind!='rug' or obj['z']):
                    number('Sill' if kind=='window' else 'Elevation','z',0,40,.05,3)
                if kind not in data.OPENINGS:
                    number('Rotation','angle',-360,360,5,1,'°')
                else:
                    col.addWidget(small_text(f"Snapped to wall {obj['wall']+1}. Drag to another wall to reattach."))
                if kind not in room_life.MODELS:
                    section('Dimensions')
                    number('Width','w',.001,40,.05,3)
                    if kind not in data.OPENINGS:
                        number('Depth','d',.001,40,.05,3)
                if kind=='chandelier':
                    number('Drop','h',.001,40,.05,3)
                elif kind=='rug':
                    number('Pile height','h',.001,max(.05,obj['h']),.001,3)
                elif not stair and kind not in room_life.MODELS:
                    number('Loft' if kind=='pillow' else 'Height','h',.001,40,.05,3)
                if not surfaces.usable(obj) and kind not in data.OPENINGS and kind not in ('pillow','rug') and not stair and kind not in room_life.MODELS:
                    number('Taper','taper',-.85,1.5,.05,2,'')
                    number('Top offset','lean',-3,3,.02,2)
                if kind in LIGHTS or kind in ('window','glassdoor'):
                    number('Window light' if kind in ('window','glassdoor') else 'Light output','power',0,3,.1,2,'×')
                if kind not in ('glb','rug') and kind not in data.UPHOLSTERED and not (stair or deck) and kind not in room_life.MODELS:
                    tint('Finish','color')
                if kind=='glb':
                    col.addWidget(small_text(Path(obj['path']).name+'  ·  Original materials in Cycles'))
                    if room_view.imported(obj) is None:
                        col.addWidget(small_text('Box proxy. Check the GLB file and select Cycles for a rendered preview.'))
                    if obj.get('credit'):
                        col.addWidget(button('Copy model credit',lambda:QApplication.clipboard().setText(obj['credit']),'flat','copy'))
                actions,l=box(True)
                l.addWidget(button('Duplicate',self.duplicate,'','copy'))
                l.addWidget(button('Remove',self.remove,'','bin'))
                col.addWidget(actions)
        elif panel=='Light':
            section('Lighting')
            presets=combo(['Light presets…',*LIGHTING])
            presets.setAccessibleName('Light presets')
            presets.activated.connect(self.light_preset)
            col.addWidget(presets)
            number('Room fill','ambient',0,3,.1,2,'×')
            number('Window sky','daylight',0,3,.1,2,'×')
            number('Exposure','exposure',-5,5,.1,1,' EV')
            section('Sun')
            number('Intensity','sun',0,3,.1,2,'×')
            number('Direction','azimuth',0,360,5,1,'°')
            number('Altitude','altitude',1,89,2,1,'°')
            number('Warmth','warmth',0,1,.05,2,'')
            col.addWidget(small_text('Sun direction runs counterclockwise from east. North is 90°. Choose a window or lamp in Object to adjust its light separately.'))
            col.addWidget(button('Render lighting preview',lambda:self.start_render(True),'ai','eye'))
        else:
            section('Color finishing')
            choice('Look','look',{k:k for k in data.LOOKS})
            number('Strength','grade',0,1,.05,2,'')
            section('Active camera')
            text_field('Camera name')
            self.lens_field=number('Focal length','lens',10,180,1,1,' mm')
            choice('Aperture','aperture',{0:'Deep focus',**{f:f'f/{f}' for f in (1.4,2,2.8,4,5.6,8,11,16)}})
            col.addWidget(small_text('Cycles focuses at the camera target. Lower f-numbers soften the foreground and background.'))
            section('Position')
            number('East  /  X','x',-100,100)
            number('North  /  Y','y',-100,100)
            number('Height','z',0,40)
            section('Target')
            number('East  /  X','tx',-100,100)
            number('North  /  Y','ty',-100,100)
            number('Height','tz',0,40)
            col.addWidget(button('Frame shot' if self.canvas.mode!='camera' else 'Move in floor plan',
                          self.toggle_camera,'ai','camera'))
            col.addWidget(button('Add camera',self.add_camera,'','plus'))
            delete=button('Remove camera',self.remove_camera,'flat','bin')
            delete.setEnabled(len(r['cameras'])>1)
            col.addWidget(delete)
        col.addStretch()
        previous=self.scroll.takeWidget()
        if previous:
            previous.deleteLater()
        self.scroll.setWidget(body)
        if old and not reset:
            QTimer.singleShot(0,self.scroll,lambda:self.scroll.verticalScrollBar().setValue(old))

    def show_group(self,group):
        self.search.clear()
        self.group.setCurrentText(group)
        self.items.scrollToTop()

    def line_wall(self,index):
        if index and self.change(lambda r:data.book_wall(r,index-1)):
            self.mode('orbit')
            self.select(len(self.room['objects'])-1)

    def detach(self):
        self.unfocus()
        self.change(lambda r:r['objects'][self.selected].pop('support'))

    def add_bay(self,side):
        if self.change(lambda room:room_arrange.extend(room,self.selected,side)):
            self.select(len(self.room['objects'])-1)

    def fit_shelf(self):
        def fit(r):
            item=r['objects'][self.selected]
            h=max(.1,r['height']-item['z']-.055)
            n=min(24,max(1,round(h/.36)))
            item['h']=h
            room_arrange.set_levels(item,n)
        self.change(fit)

    def add_balcony(self):
        obj=self.room['objects'][self.selected]
        x,y=surfaces.world(obj,0,.16+data.MODELS['balcony'][3]/2)
        item=data.model('balcony',x,y,(obj['angle']+360)%360-180,
                        w=max(3.6,obj['w']+.6),z=obj['z'])
        self.place_object(item,x,y)

    def join_landing(self,kind,index=None):
        """Match an existing deck or place a complementary piece in one undo step."""
        selected=self.selected
        def join(room):
            item=room['objects'][selected]
            if kind is not None:
                style=item.get('railing',data.DECOR[item['kind']]['railing'][1][0])
                other=data.model(kind,0,0,color=item['color'],finish=item.get('finish','original'),railing=style)
                room['objects'].append(other)
            else:
                other=room['objects'][index]
            stair,deck=(item,other) if item['kind'] in room_stairs.MODELS else (other,item)
            surfaces.join_landing(stair,deck,move_stair=kind not in room_balconies.MODELS)
        self.unfocus()
        self.cancel_place()
        if self.change(join):
            self.select(len(self.room['objects'])-1 if kind is not None else selected)

    def preview_timing(self):
        self.clear_photo()
        self.canvas.update()

    def preview_offset(self):
        if self.clip:
            return self.clip.get('offset',0.)
        return self.room['active']*self.duration.value() if self.scope.currentIndex() else 0.

    def shot_clock(self):
        from_parent=getattr(self.parent(),'p',{})
        if self.clip:
            clip=dict(self.clip,room3d=self.room)
            seconds=getattr(self.parent(),'t',clip['start'])
        else:
            start=self.parent().picture_end() if hasattr(self.parent(),'picture_end') else 0
            shots=len(self.room['cameras']) if self.scope.currentIndex() else 1
            clip=dict(room3d=self.room,start=start,duration=self.duration.value()*shots)
            seconds=start+self.preview_offset()+self.canvas.elapsed
        return clip,seconds,from_parent.get('fps',24)

    def choose_fire(self):
        from PySide6.QtWidgets import QMenu
        indices=[i for i,o in enumerate(self.room['objects']) if o['kind'] in ('fireplace','stove')]
        if len(indices)==1:
            self.edit_fire(indices[0])
        elif indices:
            menu=QMenu(self)
            for i in indices:
                title=f"{i+1} · {self.room['objects'][i]['name']}".replace('&','&&')
                menu.addAction(title,lambda checked=False,n=i:self.edit_fire(n))
            menu.exec(self.fire_options.mapToGlobal(self.fire_options.rect().bottomLeft()))
            menu.deleteLater()

    def edit_fire(self,index,schedule=False):
        import room_fire, room_fire_ui
        clip,seconds,fps=self.shot_clock()
        obj=self.room['objects'][index]
        # The current design may have moved since the last rendered shot.
        camera=(dict(clip,room_fires=[]),index,self.dimensions)
        fire=room_fire_ui.edit(self,obj,room_fire.clock(clip),seconds,fps,schedule=schedule,camera=camera)
        if fire is None:return
        def update(room):
            room['objects'][index]['fire']=fire
            room['fire_loop']=True
        if self.change(update,False):
            self.note('Fire updated. Use Render preview to check the opening frame.' if obj['power']
                      else 'Fire saved. Raise the hearth output above zero to light it.')

    def edit_cues(self,index):
        import room_cues
        clip,seconds,fps=self.shot_clock()
        obj=self.room['objects'][index]
        rows=room_cues.edit(self,obj,room_cues.clock(clip),seconds,fps)
        if rows is None or rows==obj.get('cues',[]):return
        def update(room):
            item=room['objects'][index]
            if rows:
                item['cues']=rows
                room['model_motion']=True
            else:
                item.pop('cues',None)
        if self.change(update,False):
            self.note('Cues updated. Play 3D motion to check the timing.')

    def sky_dialog(self,garden=False):
        from room_sky_ui import SkyDialog
        dialog=SkyDialog(self,self.room,self.dimensions,self.duration.value(),garden=garden)
        try:
            if dialog.exec() and dialog.room!=self.room:
                def apply(room):
                    room.clear()
                    room.update(dialog.room)
                self.change(apply,follow=False)
        finally:
            dialog.deleteLater()

    def load_library(self):
        self.record_open(data.library_room())
        self.canvas.yaw=-114
        self.canvas.update()

    def load_archive(self):
        self.record_open(data.archive_room())
        self.canvas.yaw=-114
        self.canvas.update()

    def shape(self,index):
        if index:
            poly=deepcopy(list(data.SHAPES.values())[index-1])
            if self.change(lambda r:data.change_outline(r,poly)):
                self.mode('plan')

    def light_preset(self,index):
        if index:
            keys=('ambient','sun','daylight','azimuth','altitude','warmth','exposure')
            self.change(lambda r:r.update(zip(keys,list(LIGHTING.values())[index-1])))

    def toggle_camera(self):
        self.mode('plan' if self.canvas.mode=='camera' else 'camera')
        self.choose_panel('Camera')

    def clear_objects(self):
        self.selected=-1
        self.unfocus()
        self.change(lambda r:r.update(objects=[]))
        self.note('Removed objects and openings. Undo restores them.')

    def reset_room(self):
        self.record_open(data.default_room())

    def save_room(self):
        field=self.focusWidget()
        if field is not None:
            field.clearFocus()
        self.canvas.setFocus()
        path,_=QFileDialog.getSaveFileName(self,'Save editable room',self.room['name']+'.emberroom',
                                           'Embercut rooms (*.emberroom)')
        if path:
            if not path.lower().endswith('.emberroom'):
                path+='.emberroom'
                if Path(path).exists():
                    self.note('That room already exists. Choose a new filename.')
                    return
            try:
                savejson(path,data.validate(self.room))
                self.original=deepcopy(self.room)
                self.note('Saved '+path)
            except (ValueError,OSError) as ex:
                QMessageBox.warning(self,'Save room',str(ex))

    def open_room(self):
        room=read_room(self)
        if room:
            self.record_open(room)

    def record_open(self,room):
        self.unfocus()
        before,self.room=self.room,data.editable(room)
        self.record(before)
        self.cancel_place()
        self.selected=-1
        self.panel='Room'
        self.mode('orbit')
        self.refresh()

    def start_render(self,preview=False):
        if self.job:
            return
        if preview and self.canvas.photo:
            self.clear_photo()
            return
        room=deepcopy(self.room)
        active=room['active']
        indices=list(range(len(room['cameras']))) if not preview and self.scope.currentIndex() else [active]
        offset=self.preview_offset()
        if preview and offset and room.get('model_motion',True) and room_life.has_cues(room):
            room['cue_offset']=room.get('cue_offset',0.)+offset
        quality=QUALITY[self.quality.currentText()]
        duration=room_render.source_duration(self.clip) if self.clip else self.duration.value()
        if not preview and not self.clip and len(indices)*duration>43200:
            self.note('Shorten the shots to fit within 12 hours.')
            return
        if preview:
            w,h,samples=room_render.preview_settings(self.dimensions,quality)
        else:
            w,h=self.dimensions
            samples=quality
        if samples and not room_render.blender():
            QMessageBox.information(self,'Blender required','Install Blender 4.2 or later for ray tracing. '
                     'You can save an editable room or add a Draft shot without Blender.')
            return
        if not preview and self.parent() and self.clip is None and hasattr(self.parent(),'picture_end'):
            if self.parent().picture_end()+duration*len(indices)>43200:
                self.note('These shots would exceed the 12-hour limit. Reduce the duration.')
                return
        self.cancel_place()
        self.motion.setChecked(False)
        self.controls.setEnabled(False)
        self.progress.setRange(0,0)
        self.progress.show()
        self.cancel.setEnabled(True)
        self.cancel.show()
        target='preview' if preview else f"{len(indices)} shot{'s' if len(indices)>1 else ''}"
        engine=f'Cycles · {samples} samples' if samples else 'Draft'
        self.render_label=f'Rendering {target}   ·   {w} × {h}   ·   {engine}'
        self.render_started=monotonic()
        self.note(self.render_label)
        def work(job):
            if preview:
                import room_fire
                plate,poses=room_fire.prepare(room,*self.dimensions)
                image=room_render.preview(plate,self.dimensions,quality,job)
                return room_fire.proof(room,poses,image,job,offset)
            return room_render.shots(room,indices,(w,h),samples,duration,job)
        self.job=Job(work).start(self.rendered,self.failed,self.progress_update)
        self.render_timer.start()

    def render_status(self):
        if self.job and not self.job.cancel:
            elapsed=int(monotonic()-self.render_started)
            self.note(f'{self.render_label}   ·   {elapsed//60}:{elapsed%60:02d} elapsed')

    def progress_update(self,f):
        self.progress.setRange(0,100)
        self.progress.setValue(round(100*f))

    def finish_job(self):
        self.render_timer.stop()
        canceled=self.job.cancel
        self.job=None
        self.controls.setEnabled(True)
        self.cancel.hide()
        self.progress.hide()
        if canceled:
            self.note('Render canceled. Timeline unchanged.')
        return canceled

    def rendered(self,result):
        if self.finish_job():
            return
        if isinstance(result,QImage):
            self.mode('camera')
            self.proof_source=result
            self.canvas.photo=room_look.grade(result,self.room)
            self.canvas.update()
            self.proof.setText('Back to layout')
            engine='Cycles' if QUALITY[self.quality.currentText()] else 'Draft'
            self.note(f'{engine} preview   ·   Click the image to resume editing.')
        else:
            self.result_scene=result
            self.accept()

    def failed(self,message):
        if not self.finish_job():
            self.note('Render failed. Timeline unchanged.')
            QMessageBox.warning(self,'Could not render room',message)

    def cancel_render(self):
        if self.job:
            self.job.cancel=True
            self.cancel.setEnabled(False)
            self.note('Stopping renderer…')

    def keyPressEvent(self,event):
        arrow={Qt.Key_Left:(-1,0),Qt.Key_Right:(1,0),Qt.Key_Up:(0,1),Qt.Key_Down:(0,-1)}
        if self.canvas.hasFocus() and not self.job and self.selected>=0 and event.key() in arrow:
            dx,dy=arrow[event.key()]
            step=.1 if event.modifiers() & Qt.ShiftModifier else .01
            def move(r):
                obj=r['objects'][self.selected]
                if self.canvas.outline_mode and self.canvas.outline_point is not None:
                    points = room_rugs.outline(obj)
                    i = self.canvas.outline_point
                    x,y = points[i]
                    points[i] = x+dx*step,y+dy*step
                    self.set_rug_outline(r,points)
                    return
                data.place(r,obj,obj['x']+dx*step,obj['y']+dy*step)
                if obj['kind']=='rug':
                    room_rugs.check_position(r,obj)
            self.change(move)
            return
        if not self.job and event.key()==Qt.Key_Delete:
            if self.canvas.outline_mode:
                self.remove_rug_point(self.canvas.outline_point)
            else:
                self.remove()
            return
        if event.key() in (Qt.Key_Return,Qt.Key_Enter):
            if self.canvas.outline_mode and self.canvas.hasFocus():
                self.toggle_outline()
            return
        super().keyPressEvent(event)

    def reject(self):
        if self.job:
            self.cancel_render()
        elif self.canvas.pending:
            self.cancel_place()
        elif self.canvas.photo:
            self.clear_photo()
        elif self.canvas.outline_mode:
            if self.canvas.drag and self.canvas.drag[0] in ('rug_point','rug'):
                self.room = self.canvas.before
                self.canvas.drag = None
                self.canvas.outline_point = self.canvas.outline_error = None
                self.canvas.unsetCursor()
                self.refresh()
            else:
                self.toggle_outline()
        elif self.room==self.original or QMessageBox.question(self,'Close room builder',
                'Discard unsaved room edits?',QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)==QMessageBox.Discard:
            super().reject()
