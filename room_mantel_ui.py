"""Mix parts on a private copy of one fireplace until Apply design."""
from functools import partial

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QColorDialog, QDialog, QVBoxLayout

import room_data as data
import room_mantels as mantels
import room_models as models
import room_rugs
from room_swap_ui import ObjectPreview
from style import box, button, combo, label, line, tool


_OPTIONS = models.DECOR['fireplace']
_COLORS = {'color':'Surround','hearth_shelf_color':'Shelf','hearth_base_color':'Hearth'}


class MantelDialog(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.setWindowTitle('Design fireplace · Embercut')
        self.resize(1010, 620)
        self.room, self.index = editor.room, editor.selected
        self.original = self.room['objects'][self.index]
        self.item = self.original.copy()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16,14,16,14)
        layout.setSpacing(12)
        header, row = box(True, gap=14)
        row.addWidget(label('Design fireplace','head'))
        row.addStretch()
        self.in_room = QCheckBox('In room')
        self.in_room.toggled.connect(self.preview)
        row.addWidget(self.in_room)
        self.compare = button('Show original',None,'flat','eye')
        self.compare.setCheckable(True)
        self.compare.toggled.connect(self.preview)
        row.addWidget(self.compare)
        layout.addWidget(header)

        body, columns = box(True,gap=14)
        layout.addWidget(body,1)
        pane, left = box(False,gap=8)
        columns.addWidget(pane,1)
        self.view = ObjectPreview(self.index,self.item,zoom=1.22)
        self.view.setAccessibleName('Fireplace preview')
        self.view.cache = editor.canvas.cache.fork()
        self.view.hd = True
        left.addWidget(self.view,1)
        info, row = box(True,gap=8)
        self.size_label = label('','measure')
        row.addWidget(self.size_label)
        row.addStretch()
        row.addWidget(label('Drag to rotate   ·   Scroll to zoom','hint'))
        row.addWidget(tool('expand','Reset view',self.view.reset))
        left.addWidget(info)

        menu, controls = box(False,14,9,'panel')
        menu.setFixedWidth(336)
        columns.addWidget(menu)
        controls.addWidget(label('PARTS','section'))
        self.choices = {}
        for key,(title,values) in _OPTIONS.items():
            field, row = box(True)
            row.addWidget(label(title),1)
            pick = combo(list(values))
            pick.setAccessibleName(title)
            pick.setFixedWidth(202)
            pick.currentIndexChanged.connect(partial(self.choose,key))
            row.addWidget(pick)
            self.choices[key] = pick
            controls.addWidget(field)
        hint = label('Auto follows the surround. Your other choices stay in place when you switch styles.','hint')
        hint.setWordWrap(True)
        controls.addWidget(hint)
        controls.addWidget(line())
        controls.addWidget(label('COLORS','section'))
        self.swatches, self.match = {}, {}
        colors, row = box(True,gap=8)
        for key,title in _COLORS.items():
            column, stack = box(False,gap=4)
            stack.addWidget(label(title,'hint'))
            swatch = button('',partial(self.tint,key))
            swatch.setAccessibleName(title+' color')
            self.swatches[key] = swatch
            stack.addWidget(swatch)
            match = button('Match',partial(self.reset_color,key),'flat',
                           tip='Use the matching '+title.lower()+' color')
            match.setAccessibleName('Reset '+title.lower()+' color')
            self.match[key] = match
            stack.addWidget(match)
            row.addWidget(column,1)
        controls.addWidget(colors)
        controls.addStretch()
        controls.addWidget(button('Restore matching parts',self.restore,'','undo',
                                  tip='Use the original parts, colors and wood finish for this surround'))

        layout.addWidget(line())
        footer, row = box(True,gap=10)
        self.note = label('','muted')
        self.note.setWordWrap(True)
        row.addWidget(self.note,1)
        row.addWidget(button('Cancel',self.reject,'flat'))
        self.apply = button('Apply design',self.accept,'accent')
        row.addWidget(self.apply)
        layout.addWidget(footer)
        self.refresh()

    def value(self,key):
        return self.item.get(key,_OPTIONS[key][1][0])

    def choose(self,key,index):
        value = _OPTIONS[key][1][index]
        if key=='hearth_style':
            old = self.value(key)
            if self.item['name'] in (old,models.HEARTH_STYLES[0]):
                self.item['name'] = value
            if self.item['color'].lower()==models.HEARTH_COLORS[old]:
                self.item['color'] = models.HEARTH_COLORS[value]
        if index:
            self.item[key] = value
        else:
            self.item.pop(key,None)
        self.refresh()

    def restore(self):
        for key in (*_OPTIONS,*mantels.TINTS,'finish'):
            if key!='hearth_style':
                self.item.pop(key,None)
        self.item['color'] = models.HEARTH_COLORS[self.value('hearth_style')]
        self.refresh()

    def reset_color(self,key):
        if key=='color':
            self.item[key] = models.HEARTH_COLORS[self.value('hearth_style')]
        else:
            self.item.pop(key,None)
        self.refresh()

    def tint(self,key):
        color = QColorDialog.getColor(QColor(self.colors[key]),self,_COLORS[key]+' color')
        if color.isValid():
            self.item[key] = color.name()
            self.refresh()

    def refresh(self):
        style = self.value('hearth_style')
        automatic = {'hearth_shelf':'Matching shelf', 'hearth_base':mantels.treatment(style,'As designed'),
                     'hearth_grate':mantels.grate_type(style),'hearth_lining':mantels.linings.treatment(style)}
        for key,pick in self.choices.items():
            with QSignalBlocker(pick):
                if key in automatic:
                    pick.setItemText(0,'Auto · '+automatic[key])
                pick.setCurrentIndex(_OPTIONS[key][1].index(self.value(key)))
        base = mantels.treatment(style,self.value('hearth_base'))
        shelf = self.value('hearth_shelf')
        if shelf=='As designed':
            cap, material = mantels.STYLES[style][2](models._Model(False),self.item['color'])
            if material=='wood' and self.item.get('finish','original')!='original':
                cap = data.WOODS[self.item['finish']]
        else:
            cap = mantels.shelves.FINISHES[shelf][0]
        self.colors = dict(color=self.item['color'],hearth_shelf_color=self.item.get('hearth_shelf_color',cap),
                           hearth_base_color=self.item.get('hearth_base_color',mantels.base_finish(style,base)))
        for key,swatch in self.swatches.items():
            value = self.colors[key]
            ink = '#151515' if QColor(value).lightness()>145 else 'white'
            self.match[key].setEnabled(value.lower()!=models.HEARTH_COLORS[style] if key=='color'
                                       else key in self.item)
            swatch.setText(value.upper())
            swatch.setStyleSheet(f'background:{value}; color:{ink}; padding:6px 2px')
        with QSignalBlocker(self.compare):
            self.compare.setChecked(False)
        self.preview()

    def preview(self):
        original = self.compare.isChecked()
        obj = self.original if original else self.item
        isolated = not self.in_room.isChecked()
        # A running frame may still refer to the last set of parts.
        objects = self.room['objects'].copy()
        objects[self.index] = obj.copy()
        scene = dict(self.room,objects=objects)
        if isolated:
            scene.update(ambient=1.34,exposure=.29)
        self.view.show_scene(scene,scene,isolated)
        self.apply.setEnabled(not original and self.item!=self.original)
        base = mantels.treatment(obj.get('hearth_style'),obj.get('hearth_base','As designed'))
        projection = mantels.BASES[base]*obj['d']/.76
        depth = 'Flush hearth' if not projection else f'Hearth extends {projection*100:.1f} cm'
        self.size_label.setText(depth)
        self.compare.setText('Show design' if original else 'Show original')
        warning = room_rugs.hearth_warning(scene,obj)
        self.note.setStyleSheet('color:#ffb779' if warning else '')
        self.note.setText(warning or ('Showing the original fireplace' if original else
                                     'The shelf height and fire settings stay the same.'))

    def done(self,result):
        self.view.show_scene(None,None,False)
        super().done(result)
