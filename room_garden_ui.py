"""Edit exterior layers on the private copy in the Sky & motion dialog."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QCheckBox

import nature
import room_garden
import room_view
from style import box, button, combo, spin


class Garden:
    def __init__(self, dialog):
        self.dialog = dialog
        self.index = max(0,len(dialog.room.get('garden',()))-1)
        self.new_key = 'wildlife-fox'
        self.through = any(o['kind'] in ('opening','window','glassdoor') for o in dialog.room['objects'])
        self.view = room_view.Projection(dialog.room,'camera',*dialog.dims)

    @property
    def objects(self):
        return self.dialog.room.get('garden', [])

    def select(self, index):
        self.index = max(0,min(index,len(self.objects)-1))
        self.dialog.rebuild()

    def add(self):
        if len(self.objects) >= room_garden.LIMIT:
            return
        ids = self.dialog.interior.get('ids') if self.through else None
        obj = room_garden.create(self.new_key,self.view,ids,self.objects)
        self.dialog.room.setdefault('garden',[]).append(obj)
        self.select(len(self.objects)-1)

    def move(self, step):
        obj = self.objects.pop(self.index)
        if step:
            self.objects.insert(self.index+step,obj)
        elif not self.objects:
            del self.dialog.room['garden']
        self.select(self.index+step)

    def place(self, x, y):
        if self.objects:
            room_garden.place(self.objects[self.index], self.view, x, y)
            self.dialog.rebuild()

    def resize(self, ticks):
        if self.objects:
            self.size.setValue(self.size.value() * 1.08**min(50,max(-50,ticks)))

    def set(self, field, value):
        self.objects[self.index][field] = value
        self.dialog.refresh()

    def show_room(self, checked):
        self.through = checked
        self.dialog.refresh()

    def controls(self, col, section, add, hint):
        d = self.dialog
        d.photo.setCursor(Qt.CrossCursor if self.objects else Qt.ArrowCursor)
        d.tip.setText('Click to place feet or roots. Scroll over the preview to resize the selected layer.'
                      if self.objects else 'Add a plant or animal, then click in the preview to place it.')
        section('Add to the garden')
        library = combo([])
        library.setAccessibleName('Outside library')
        library.setIconSize(QSize(42,32))
        for key,item in nature.ITEMS.items():
            library.addItem(QIcon(str(nature.asset(key))),item['name'],key)
        library.setCurrentIndex(library.findData(self.new_key))
        library.activated.connect(lambda i:setattr(self,'new_key',library.itemData(i)))
        col.addWidget(library)
        line,row = box(True)
        through = QCheckBox('Show room')
        through.setChecked(self.through)
        through.toggled.connect(self.show_room)
        row.addWidget(through,1)
        insert = button('Add',self.add,'ai')
        insert.setEnabled(len(self.objects)<room_garden.LIMIT)
        row.addWidget(insert,1)
        col.addWidget(line)
        if not self.objects:
            hint('Show the room to frame a view through a window. Hide it to see the whole landscape. Every camera faces the same garden.')
            return
        section('Layers · back to front')
        layers = combo([f"{i+1}   {nature.ITEMS[g['key']]['name']}" for i,g in enumerate(self.objects)])
        layers.setAccessibleName('Outside layer')
        layers.setCurrentIndex(self.index)
        layers.activated.connect(self.select)
        col.addWidget(layers)
        line,row = box(True)
        for text,step,ok in (('Back',-1,self.index>0),('Forward',1,self.index<len(self.objects)-1),('Remove',0,True)):
            control = button(text,lambda s=step:self.move(s))
            control.setEnabled(ok)
            row.addWidget(control,1)
        col.addWidget(line)
        obj = self.objects[self.index]
        def number(title,key,step,default=None,suffix='°'):
            spinbox = spin(*room_garden.RANGES[key],obj.get(key,default),step,2,suffix)
            spinbox.valueChanged.connect(lambda v:self.set(key,v))
            add(title,spinbox)
            return spinbox
        def choose(title,key,items,default=None):
            dropdown = combo(list(items.values()),items[obj.get(key,default)])
            dropdown.activated.connect(lambda i:self.set(key,list(items)[i]))
            add(title,dropdown,166)
        section('Appearance')
        self.size = number('Size','angle',.5)
        number('Brightness','light',.05,.84,'×')
        if nature.seasonal(obj['key']):
            choose('Season','season',nature.SEASONS,'summer')
        choose('Animation','state',nature.states(obj['key']))
        number('Time offset','delay',.25,0,' s')
        mirror = QCheckBox('Flip horizontally')
        mirror.setChecked(obj.get('mirror',False))
        mirror.toggled.connect(lambda enabled:self.set('mirror',enabled))
        col.addWidget(mirror)
        section('Position')
        number('Bearing','bearing',.25)
        number('Elevation','elevation',.25)
        hint('For distant scenery, try a smaller size and lower brightness. A time offset keeps neighboring trees from moving in unison.')
