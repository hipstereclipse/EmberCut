"""Search and run the editor's existing actions, with discoverable shortcuts."""
from dataclasses import dataclass, replace
from PySide6.QtCore import QSettings
from typing import Callable

from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QLineEdit, QListWidget, QListWidgetItem,
                               QStyle, QStyledItemDelegate, QVBoxLayout)

from style import ACCENT, GLYPH, INK, MUTED, box, icon, label, line, tool


@dataclass(frozen=True)
class Action:
    title: str
    group: str
    symbol: str
    run: Callable[[], object]
    keys: str = ''
    keywords: str = ''

    def rank(self, query):
        title = self.title.casefold()
        key = self.keys.casefold()
        if not query or title.startswith(query) or (key and key == query):
            return 0
        terms = query.split()
        if all(t in title for t in terms):
            return 1
        if all(t in f'{title} {key} {self.group.casefold()} {self.keywords}' for t in terms):
            return 2
        return None


def defaults(w):
    """The same callbacks power keyboard shortcuts and search results."""
    return [
        Action('Open project', 'Project', 'folder', w.open, 'Ctrl+O'),
        Action('New project', 'Project', 'plus', w.new, 'Ctrl+N'),
        Action('Import media', 'Project', 'import', w.import_files, 'Ctrl+I', 'files audio footage video'),
        Action('Generate artwork', 'Create', 'spark', w.generate, 'Ctrl+G', 'ai prompts gemini openai'),
        Action('Save project', 'Project', 'save', w.save, 'Ctrl+S'),
        Action('Save project as…', 'Project', 'save', lambda:w.save(True), 'Ctrl+Shift+S'),
        Action('Go to time, clip or marker', 'Timeline', 'search', w.jump, 'Ctrl+J', 'jump find timecode'),
        Action('Scene layers', 'Create', 'layers', w.layers, 'Ctrl+L', 'objects overlays'),
        Action('Color studio', 'Picture', 'color', w.color_studio, 'Ctrl+Shift+C', 'grade lut grading waveform'),
        Action('Arrange music queue', 'Audio', 'Music', w.arrange, 'Ctrl+Shift+M', 'playlist score soundtrack'),
        Action('Add text', 'Create', 'type', w.caption, 'Ctrl+T', 'title caption'),
        Action('Add image', 'Create', 'image', lambda:w.layers('image'), 'Ctrl+Shift+I', 'overlay logo photo'),
        Action('Thumbnail studio', 'Picture', 'camera', w.thumbnail, 'Ctrl+Shift+T', 'cover snapshot'),
        Action('Export video', 'Output', 'export', w.export, 'Ctrl+E', 'render encode'),
        Action('Undo', 'Edit', 'undo', w.undo, 'Ctrl+Z'),
        Action('Redo', 'Edit', 'redo', w.redo, 'Ctrl+Shift+Z', 'ctrl+y'),
        Action('Split selected clip', 'Edit', 'cut', lambda:w.command('split'), 'Ctrl+K', 'cut blade'),
        Action('Duplicate selected clip', 'Edit', 'copy', lambda:w.command('copy'), 'Ctrl+D', 'copy'),
        Action('Toggle library', 'View', 'leftPanel', w.library_toggle.click, 'Ctrl+1'),
        Action('Toggle inspector', 'View', 'rightPanel', w.inspector_toggle.click, 'Ctrl+2'),
        Action('Foreground and depth','Picture','layers',lambda:w.command('depth'),keywords='occlusion background mask ridge mountain trees'),
        Action('Animal path','Picture','controls',lambda:w.command('animal_path'),'Ctrl+Alt+P','walk enter leave wander horizon route'),
        Action('Motion path','Picture','controls',lambda:w.command('motion_path'),'Ctrl+Alt+M','draw flight path fly across swoop circle waypoints foreground background depth behind'),
        Action('Outside scene', 'Picture', 'spark',lambda:w.command('outside_scene'),'Ctrl+Shift+W','window ufo sky outdoor glass subscene'),
        Action('Atmosphere automation','Picture','Wind',lambda:w.command('atmosphere'),'Ctrl+Alt+A','weather lighting snow sunset storm'),
        Action('Clip keyframes','Edit','controls',lambda:w.command('keys'),'Ctrl+Alt+K','bezier animation curves'),
        Action('Clip color grade','Picture','color',lambda:w.command('grade'),keywords='correction exposure contrast'),
        Action('Adjustment layers','Picture','layers',lambda:w.command('adjustments')),
        Action('Spatial audio','Audio','audio',lambda:w.command('spatial'),keywords='pan distance acoustics'),
        Action('Scene variations','Create','spark',lambda:w.command('variations'),keywords='seed compare randomize lighting'),
        Action('Loop Studio','Output','loop',lambda:w.command('loop_studio'),'Ctrl+Shift+L','seamless blend join analyze'),
        Action('Render queue','Output','export',lambda:w.command('render_queue'),'Ctrl+Shift+E','export presets loudness normalization range batch'),
        Action('Visual history','Edit','undo',lambda:w.command('history'),'Ctrl+Shift+H','compare before after restore revision'),
        Action('Subtitles and SRT','Timeline','type',lambda:w.command('subtitles'),'Ctrl+Alt+T','captions import export'),
        Action('Project recovery','Project','undo',w.restore,keywords='draft autosave'),
        Action('Collect project and media','Project','folder',lambda:w.command('collect')),
        Action('Relink missing media','Project','folder',lambda:w.command('relink')),
        Action('Magnetic timeline','Timeline','snap',lambda:w.command('toggle_magnetic')),
        Action('Linked scene editing','Timeline','layers',lambda:w.command('toggle_linked')),
        Action('Select linked scene','Timeline','layers',lambda:w.command('select_scene')),
        Action('Group clips','Timeline','layers',lambda:w.command('group'),'Ctrl+Alt+G'),
        Action('Ungroup clips','Timeline','layers',lambda:w.command('ungroup'),'Ctrl+Alt+U'),
        Action('Ripple delete','Timeline','bin',lambda:w.command('ripple_delete'),'Shift+Delete'),
        Action('Ripple trim start','Timeline','cut',lambda:w.command('ripple_start')),
        Action('Ripple trim end','Timeline','cut',lambda:w.command('ripple_end')),
        Action('Save workspace','View','grid',lambda:w.layouts.save()),
        Action('Check for updates','Tools','import',lambda:w.command('update'),keywords='upgrade version git install latest'),
        Action('Customize keyboard shortcuts','Tools','keys',lambda:customize(w)),
    ]


GLOBAL_KEYS = {'Ctrl+N', 'Ctrl+O', 'Ctrl+I', 'Ctrl+G'}


def shortcuts(w):
    bindings=getattr(w,'bindings',{})
    return [replace(a,keys=bindings.get(a.title,a.keys)) for a in defaults(w)]


def customize(w):
    from PySide6.QtWidgets import QDialogButtonBox,QKeySequenceEdit,QFormLayout,QWidget,QScrollArea,QMessageBox
    dlg=QDialog(w)
    dlg.setWindowTitle('Keyboard shortcuts')
    dlg.resize(570,590)
    layout=QVBoxLayout(dlg)
    layout.addWidget(label('Choose a command, then press a shortcut with Ctrl, Alt or a function key.','hint'))
    scroll=QScrollArea()
    scroll.setWidgetResizable(True)
    body=QWidget()
    form=QFormLayout(body)
    fields={}
    for action in shortcuts(w):
        key=QKeySequenceEdit(QKeySequence(action.keys))
        key.setMaximumSequenceLength(1)
        key.setClearButtonEnabled(True)
        fields[action.title]=key
        form.addRow(action.title,key)
    scroll.setWidget(body)
    layout.addWidget(scroll)
    buttons=QDialogButtonBox(QDialogButtonBox.RestoreDefaults|QDialogButtonBox.Cancel|QDialogButtonBox.Save)
    def reset():
        for a in defaults(w):fields[a.title].setKeySequence(QKeySequence(a.keys))
    def apply():
        seen={'Ctrl+P','Ctrl+F','Ctrl+Y','F1','Ctrl+A','Ctrl+C','Ctrl+X','Ctrl+V'}
        changes={}
        for a in defaults(w):
            field=fields[a.title]
            value=field.keySequence().toString()
            if value and (value in seen or (value!=a.keys and not ('Ctrl+' in value or 'Alt+' in value or
                         value.startswith('F') and value[1:].isdigit()))):
                QMessageBox.warning(dlg,'Shortcut unavailable',f'{value} is reserved, already in use or missing a modifier.')
                field.setFocus()
                return
            seen.add(value)
            if value!=a.keys:changes[a.title]=value
        QSettings().setValue('commandBindings',changes)
        install_shortcuts(w)
        dlg.accept()
    buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(reset)
    buttons.accepted.connect(apply)
    buttons.rejected.connect(dlg.reject)
    layout.addWidget(buttons)
    dlg.exec()
    dlg.deleteLater()


def floating_shortcuts(w,window):
    for shortcut in getattr(window,'accelerators',[]):
        shortcut.setEnabled(False)
        shortcut.deleteLater()
    window.accelerators=[QShortcut(QKeySequence(a.keys),window,activated=a.run)
                         for a in shortcuts(w) if a.keys]
    for seq,callback in [('Ctrl+Y',w.redo),('Ctrl+P',w.find_command),('Ctrl+F',w.find),('F1',w.help)]:
        window.accelerators.append(QShortcut(QKeySequence(seq),window,activated=callback))


def install_shortcuts(w):
    # Limit editing actions to the editor. Typing in the gallery must never cut
    # or overwrite the underlying project.
    for shortcut in getattr(w,'accelerators',[]):
        shortcut.setEnabled(False)
        shortcut.deleteLater()
    w.accelerators=[]
    w.bindings=QSettings().value('commandBindings',{}) or {}
    if not isinstance(w.bindings,dict):w.bindings={}
    for window in w.layouts.windows.values():floating_shortcuts(w,window)
    from PySide6.QtWidgets import QPushButton
    from PySide6.QtGui import QAction
    bindings={a.keys:b.keys for a,b in zip(defaults(w),shortcuts(w)) if a.keys}
    # Match from the original caption so a second remap or reset stays correct.
    for widget in w.findChildren(QPushButton)+w.findChildren(QAction):
        action=isinstance(widget,QAction)
        raw=widget.property('bindingTip') or (widget.text() if action else widget.toolTip())
        if not raw:continue
        for key in sorted(bindings,key=len,reverse=True):
            if raw.endswith(key):
                widget.setProperty('bindingTip',raw)
                value=(raw[:-len(key)]+bindings[key]).rstrip()
                if action:widget.setText(value)
                else:widget.setToolTip(value)
                break
    for default,action in zip(defaults(w),shortcuts(w)):
        if not action.keys:continue
        global_action = default.keys in GLOBAL_KEYS
        parent = w if global_action else w.editor
        w.accelerators.append(QShortcut(QKeySequence(action.keys), parent, activated=action.run,
                  context=Qt.WindowShortcut if global_action else Qt.WidgetWithChildrenShortcut))
    w.accelerators.append(QShortcut(QKeySequence('Ctrl+Y'), w.editor, activated=w.redo, context=Qt.WidgetWithChildrenShortcut))
    for seq, callback in [('Ctrl+P', w.find_command), ('Ctrl+F', w.find), ('F1', w.help)]:
        w.accelerators.append(QShortcut(QKeySequence(seq), w, activated=callback))


def available(w):
    page = w.start_page
    editing = w.workspace.currentWidget() == w.editor
    actions = shortcuts(w)
    if editing:
        yield Action('Add scene', 'Create', 'grid', w.add_scene, keywords='gallery browse presets')
        yield Action('Search sounds', 'Audio', 'sound', lambda:w.browse('Sounds'), keywords='library music effects')
        yield Action('Search media', 'Project', 'folder', lambda:w.browse('Media'), keywords='library bin')
    else:
        yield Action('Search scenes', 'Library', 'search', w.find, 'Ctrl+F', 'browse gallery')
        yield Action('Back to editor' if page.adding else 'Start blank', 'Project',
                     'back' if page.adding else 'plus', w.show_editor, 'Esc', 'empty timeline')
        if not page.restore.isHidden():
            yield Action('Restore draft', 'Project', 'undo', w.restore, keywords='autosave recovery')
        actions = [action for default,action in zip(defaults(w),actions) if default.keys in GLOBAL_KEYS]
    yield Action('Build a 3D room', 'Create', 'cube', w.build_room, keywords='builder design furniture')
    yield Action('Choose photo or video', 'Create', 'image', w.choose_picture, keywords='background footage')
    selected = 0 <= w.idx < len(w.p['clips'])
    for action in actions:
        if action.title in ('Split selected clip','Duplicate selected clip','Clip keyframes','Clip color grade','Spatial audio') and not selected:
            continue
        if (action.title=='Undo' and not w.back) or (action.title=='Redo' and not w.next):
            continue
        yield action
    if not editing:
        for tab in page.filters.buttons():
            yield Action(tab.accessibleName(), 'Library', 'grid', tab.click, keywords='filter scenes')
        return
    yield Action('Project settings', 'Project', 'controls', w.settings, keywords='rename format resolution fps size')
    yield Action('Add props', 'Create', 'Fire', lambda:w.layers('browse'), keywords='objects furniture animals trees')
    yield Action('Audio mixer', 'Audio', 'tune', w.show_mixer, keywords='volume sound levels')
    yield Action('Enlarge viewer' if not w.viewer_focus else 'Return to editing', 'View', 'expand',
                 w.focus_view, 'F', 'toggle focus preview')
    yield Action('Reset workspace layout', 'View', 'grid', w.reset_layout, keywords='panels default')
    yield Action('Fit timeline', 'Timeline', 'expand', lambda:w.zoom.setValue(0), 'Backslash', 'zoom')
    if selected:
        yield Action('Zoom to selected clip', 'Timeline', 'clipZoom', w.timeline.zoom_to_selection, 'Z', 'fit')
        clip = w.p['clips'][w.idx]
        if clip['track'].startswith('V'):
            if clip.get('room3d'):
                yield Action('Edit 3D room', 'Picture', 'cube', lambda:w.command('room3d'))
            yield Action('Extend scene', 'Timeline', 'clock', w.extend_scene, keywords='loop hours duration')
            yield Action('Transition to next clip', 'Timeline', 'video', w.transition, keywords='crossfade dissolve')
            yield Action('Transition from previous clip', 'Timeline', 'video', lambda:w.transition(True))
        yield Action('Remove selected clip', 'Edit', 'bin', lambda:w.command('delete'), 'Delete')
    if not w.weather_button.isHidden():
        yield Action('Weather and window view', 'Picture', 'Wind', w.weather, keywords='sky outside snow rain aurora')
    if not w.rug_button.isHidden():
        yield Action('Rugs and carpets', 'Picture', 'rug', w.rug_button.click)
    yield Action('Play or pause', 'Playback', 'play', w.toggle_play, 'Space')
    yield Action('Mute or unmute preview', 'Playback', 'audio', w.mute, keywords='volume speaker')
    yield Action('Toggle looping', 'Playback', 'loop', w.loop.toggle)
    yield Action('First frame', 'Playback', 'prev', lambda:w.seek(0), 'Home', 'start beginning')
    yield Action('Last frame', 'Playback', 'next', lambda:w.seek(w.last_frame()), 'End')
    yield Action('Previous frame', 'Playback', 'prev', lambda:w.step(-1), 'Left')
    yield Action('Next frame', 'Playback', 'next', lambda:w.step(1), 'Right')
    yield Action('Toggle snapping', 'Timeline', 'snap', w.snap.toggle)
    yield Action('Toggle marker', 'Timeline', 'marker', lambda:w.command('marker'), 'M', 'add remove')
    yield Action('Previous marker', 'Timeline', 'prev', lambda:w.jump_marker(-1), 'Shift+Left')
    yield Action('Next marker', 'Timeline', 'next', lambda:w.jump_marker(1), 'Shift+Right')
    yield Action('Music credits', 'Output', 'Music', w.music_credits, keywords='youtube')
    yield Action('Channel insights', 'Output', 'chart', w.insights, keywords='youtube trends')
    yield Action('Publish to YouTube', 'Output', 'publish', w.publish)
    yield Action('Manage plugins', 'Tools', 'controls', w.manage_plugins, keywords='extensions install')
    yield Action('OpenAI connection', 'Tools', 'key', w.connect_api, keywords='api credentials')
    yield Action('Gemini connection', 'Tools', 'key', w.connect_google, keywords='api credentials google')


class ActionRow(QStyledItemDelegate):
    def paint(self, painter, option, index):
        action = index.data(Qt.UserRole)
        bounds = option.rect.adjusted(2, 1, -2, -1)
        selected = bool(option.state & QStyle.State_Selected)
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        if selected or option.state & QStyle.State_MouseOver:
            painter.setBrush(QColor('#402d21' if selected else '#262a32'))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(bounds, 6, 6)
        icon(action.symbol, ACCENT if selected else GLYPH).paint(
            painter, QRect(bounds.x()+12, bounds.center().y()-9, 18, 18))
        rect = bounds.adjusted(43,0,-13,0)
        font = QFont(option.font)
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(ACCENT if selected else MUTED))
        painter.drawText(rect, Qt.AlignVCenter | Qt.AlignRight, action.keys)
        rect.adjust(0,0,-126,0)
        painter.setPen(QColor(MUTED))
        painter.drawText(rect, Qt.AlignVCenter | Qt.AlignRight, action.group)
        font.setPixelSize(14)
        font.setWeight(QFont.Medium)
        painter.setFont(font)
        painter.setPen(QColor(INK))
        name = painter.fontMetrics().elidedText(action.title, Qt.ElideRight, rect.width()-95)
        painter.drawText(rect, Qt.AlignVCenter | Qt.AlignLeft, name)
        painter.restore()


class CommandMenu(QDialog):
    def __init__(self, studio, keys_only=False):
        super().__init__(studio)
        self.actions_list = list(available(studio))
        self.choice = None
        self.setWindowTitle('Keyboard shortcuts' if keys_only else 'Commands')
        self.resize(590, 472)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14,14,14,12)
        layout.setSpacing(9)
        header, row = box(True, gap=8)
        self.query = QLineEdit()
        self.query.setPlaceholderText('Find a command or shortcut')
        self.query.setAccessibleName('Find a command or shortcut')
        self.query.setClearButtonEnabled(True)
        self.query.addAction(icon('search', ACCENT), QLineEdit.LeadingPosition)
        self.query.setStyleSheet('QLineEdit {font-size:15px;padding:10px;}')
        self.query.installEventFilter(self)
        row.addWidget(self.query,1)
        self.keys = tool('keys','Show only commands with keyboard shortcuts')
        self.keys.setCheckable(True)
        self.keys.setChecked(keys_only)
        row.addWidget(self.keys)
        layout.addWidget(header)
        self.results = QListWidget()
        self.results.setItemDelegate(ActionRow(self.results))
        self.results.setAccessibleName('Matching commands')
        self.results.setUniformItemSizes(True)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.setMouseTracking(True)
        self.results.setCursor(Qt.PointingHandCursor)
        self.results.setStyleSheet('QListWidget::item {padding:0;}')
        layout.addWidget(self.results,1)
        layout.addWidget(line())
        bottom, row = box(True,(6,1,6,1))
        self.total = label('', 'hint')
        row.addWidget(self.total)
        row.addStretch()
        row.addWidget(label('↑ ↓   Select       Enter   Run       Esc   Close', 'hint'))
        layout.addWidget(bottom)
        self.query.textChanged.connect(self.refresh)
        self.query.returnPressed.connect(self.accept)
        self.keys.toggled.connect(self.refresh)
        self.results.itemClicked.connect(self.accept)
        self.results.itemActivated.connect(self.accept)
        self.refresh()

    def refresh(self):
        self.results.clear()
        text = self.query.text().strip().casefold()
        ranked = []
        for action in self.actions_list:
            if self.keys.isChecked() and not action.keys:
                continue
            rank = action.rank(text)
            if rank is not None:
                ranked.append((rank, action))
        for _, action in sorted(ranked, key=lambda row:row[0]):
            item = QListWidgetItem(action.title)
            item.setData(Qt.UserRole, action)
            item.setData(Qt.AccessibleTextRole, f'{action.title}  {action.keys}')
            item.setSizeHint(QSize(0,39))
            self.results.addItem(item)
        if ranked:
            self.results.setCurrentRow(0)
        n = len(ranked)
        self.total.setText(('1 command' if n==1 else f'{n} commands') if n else 'No matching commands')

    def eventFilter(self, watched, event):
        if watched is self.query and event.type()==QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            count = self.results.count()
            if count:
                delta = -1 if event.key()==Qt.Key_Up else 1
                self.results.setCurrentRow((self.results.currentRow()+delta) % count)
            return True
        return super().eventFilter(watched, event)

    def accept(self):
        item = self.results.currentItem()
        if item:
            self.choice = item.data(Qt.UserRole)
            super().accept()
