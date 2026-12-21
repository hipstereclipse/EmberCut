"""SubRip interchange and cue editor for Embercut's native T1 captions."""
from copy import deepcopy
from pathlib import Path
import re

from PySide6.QtCore import QIODevice, QSaveFile, Qt, QTime
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QColorDialog, QDialog, QFileDialog, QLineEdit,
                               QListWidget, QMessageBox, QPlainTextEdit, QTimeEdit,
                               QVBoxLayout)
import style


LIMIT = 43200
CLOCK = r'(\d{1,2}):([0-5]\d):([0-5]\d)[,.](\d{1,3})'
TIMES = re.compile(rf'{CLOCK}\s*-->\s*{CLOCK}')


def _seconds(h, m, s, ms):
    return int(h)*3600 + int(m)*60 + int(s) + int(ms.ljust(3, '0'))/1000


def timecode(seconds):
    t = round(seconds*1000)
    return f'{t//3600000:02}:{t//60000%60:02}:{t//1000%60:02},{t%1000:03}'


def _name(text):
    return ' '.join(text.split())[:64] or 'Subtitle'


def caption(start, stop, text):
    return dict(track='T1', subtitle=True, name=_name(text), text=text, start=start,
                duration=stop-start, position='Bottom', color='#ffffff', size=4.5)


def _check(c, n):
    start = round(c['start']*1000)
    stop = round((c['start']+c['duration'])*1000)
    if not 0 <= start < stop <= LIMIT*1000:
        raise ValueError(f'Cue {n} needs an end after its start within 12 hours.')
    text = c['text']
    if not text.strip() or '\0' in text or re.search(r'\n[ \t]*\n', text):
        raise ValueError(f'Cue {n} needs text without blank lines.')


def parse_srt(data):
    """Parse UTF-8 text atomically. A bad cue never replaces a good draft."""
    text = data.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n').strip()
    if not text:
        raise ValueError('This file contains no subtitles.')
    cues = []
    for n, block in enumerate(re.split(r'\n(?:[ \t]*\n)+', text), 1):
        lines = block.split('\n')
        if lines[0].strip().isdigit():
            lines.pop(0)
        match = TIMES.fullmatch(lines[0].strip()) if lines else None
        if not match or any(TIMES.fullmatch(line.strip()) for line in lines[1:]):
            raise ValueError(f'Check the timecodes and blank line between subtitles near cue {n}.')
        fields = match.groups()
        c = caption(_seconds(*fields[:4]), _seconds(*fields[4:]), '\n'.join(lines[1:]).strip())
        _check(c, n)
        cues.append(c)
    return sorted(cues, key=lambda c: c['start'])


def format_srt(cues):
    blocks = []
    for n, c in enumerate(sorted(cues, key=lambda c: c['start']), 1):
        _check(c, n)
        t = c['start']
        blocks.append(f"{n}\n{timecode(t)} --> {timecode(t+c['duration'])}\n{c['text'].strip()}\n")
    return '\n'.join(blocks)


def write_srt(path, cues):
    data = format_srt(cues).encode('utf-8')
    target = QSaveFile(str(path))
    if (not target.open(QIODevice.WriteOnly) or target.write(data) != len(data)
            or not target.commit()):
        raise OSError(target.errorString())


def _clock(title):
    box = QTimeEdit()
    box.setDisplayFormat('HH:mm:ss.zzz')
    box.setMaximumTime(QTime(12, 0))
    box.setButtonSymbols(QTimeEdit.NoButtons)
    box.setMinimumWidth(135)
    box.setAccessibleName(title)
    return box


class SubtitleDialog(QDialog):
    def __init__(self, parent, project, index, seconds):
        super().__init__(parent)
        self.setWindowTitle('Embercut  /  Subtitles')
        self.resize(860, 500)
        self.seconds, self.project, self.index = seconds, project, index
        self.current = -1
        self.loading = False
        self.cues = []
        highlight = None
        for i, clip in enumerate(project['clips']):
            if clip.get('subtitle') and clip.get('track') == 'T1':
                self.cues.append(deepcopy(clip))
                if index == i:
                    highlight = self.cues[-1]
        self.cues.sort(key=lambda c: c['start'])
        self.initial = deepcopy(self.cues)
        if highlight is None:
            highlight = next((c for c in self.cues if c['start'] <= seconds < c['start']+c['duration']), None)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        bar, row = style.box(True)
        root.addWidget(bar)
        row.addWidget(style.label('Subtitles', 'head'))
        self.count = style.label('', 'badge')
        row.addWidget(self.count)
        row.addStretch()
        row.addWidget(style.button('Import SRT…', self.import_file, symbol='import'))
        self.export_btn = style.button('Export SRT…', self.export_file, symbol='export')
        row.addWidget(self.export_btn)

        columns, row = style.box(True, gap=12)
        root.addWidget(columns, 1)
        left, rail = style.box(False, 10, 8, 'panel')
        row.addWidget(left, 4)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Find a subtitle')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        rail.addWidget(self.search)
        self.list = QListWidget()
        self.list.setAccessibleName('Subtitle cues')
        self.list.setUniformItemSizes(True)
        self.list.currentRowChanged.connect(self.select)
        rail.addWidget(self.list, 1)
        add, buttons = style.box(True)
        rail.addWidget(add)
        buttons.addWidget(style.button('At playhead', lambda: self.insert(self.seconds), symbol='plus',
                                       tip='Start at '+timecode(self.seconds)))
        self.next_btn = style.button('After cue', self.after, symbol='plus')
        buttons.addWidget(self.next_btn)
        buttons.addStretch()
        self.remove_btn = style.tool('bin', 'Remove subtitle', self.remove)
        buttons.addWidget(self.remove_btn)

        self.panel, right = style.box(False, 15, 10, 'panel')
        row.addWidget(self.panel, 5)
        line, times = style.box(True, gap=12)
        right.addWidget(line)
        self.start, self.stop = _clock('Subtitle start'), _clock('Subtitle end')
        for title, box in [('Start', self.start), ('End', self.stop)]:
            col, layout = style.box(False)
            times.addWidget(col)
            layout.addWidget(style.label(title, 'muted'))
            layout.addWidget(box)
            box.timeChanged.connect(self.change_time)
        right.addWidget(style.label('Subtitle text', 'muted'))
        self.text = QPlainTextEdit()
        self.text.setAccessibleName('Subtitle text')
        self.text.setPlaceholderText('Import an SRT or add a subtitle at the playhead.')
        self.text.textChanged.connect(self.change_text)
        right.addWidget(self.text, 1)
        self.reading = style.label('', 'hint')
        right.addWidget(self.reading)
        right.addWidget(style.line())
        right.addWidget(style.label('On-screen style', 'title'))
        line, tools = style.box(True)
        right.addWidget(line)
        self.position = style.combo(['Bottom', 'Center', 'Top'])
        self.position.setAccessibleName('Subtitle position')
        self.position.currentTextChanged.connect(self.change_style)
        tools.addWidget(self.position, 1)
        self.font_size = style.spin(2, 20, 4.5, .5, 1, ' %')
        self.font_size.setAccessibleName('Text size as percentage of frame height')
        self.font_size.valueChanged.connect(self.change_style)
        tools.addWidget(self.font_size, 1)
        self.color_btn = style.button('Color', self.choose_color)
        tools.addWidget(self.color_btn)
        tools.addWidget(style.button('Style all', self.style_all, tip='Copy only this style to every subtitle'))

        self.hint = style.label('', 'hint')
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(32)
        root.addWidget(self.hint)
        bar, row = style.box(True)
        root.addWidget(bar)
        hidden = project.get('mix', {}).get('T1', {}).get('off')
        row.addWidget(style.label('T1 is hidden. Show it to render subtitles.' if hidden
                                  else 'T1   ·   Burned into video when visible', 'muted'))
        row.addStretch()
        row.addWidget(style.button('Cancel', self.reject))
        row.addWidget(style.button('Apply subtitles', self.accept, 'accent'))
        self.refresh(highlight)

    def row_title(self, c):
        t = timecode(c['start']).replace(',', '.')
        return f"{t}    {_name(c['text'])}"

    def refresh(self, highlight=None):
        self.search.clear()
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems([self.row_title(c) for c in self.cues])
        index = next((i for i, c in enumerate(self.cues) if c is highlight), 0 if self.cues else -1)
        self.list.setCurrentRow(index)
        self.list.blockSignals(False)
        self.select(index)
        self.export_btn.setEnabled(bool(self.cues))
        self.count.setText(f'{len(self.cues)} cues' if len(self.cues) != 1 else '1 cue')
        self.hint.setText('SRT stores timing and text. Position, size and color stay in this project.')

    def filter(self, query):
        visible = []
        for i, c in enumerate(self.cues):
            matches = query.casefold() in c['text'].casefold()
            self.list.item(i).setHidden(not matches)
            if matches:
                visible.append(i)
        if self.current not in visible:
            self.list.setCurrentRow(visible[0] if visible else -1)

    def select(self, index):
        self.current = index
        self.loading = True
        for w in (self.panel, self.next_btn, self.remove_btn):
            w.setEnabled(index >= 0)
        if index >= 0:
            c = self.cues[index]
            for box, t in ((self.start, c['start']), (self.stop, c['start']+c['duration'])):
                box.setTime(QTime.fromMSecsSinceStartOfDay(round(t*1000)))
            self.text.setPlainText(c['text'])
            self.position.setCurrentText(c.get('position', 'Bottom'))
            self.font_size.setValue(c.get('size', 4.5))
            self.show_color(c.get('color', '#ffffff'))
        else:
            self.text.clear()
        self.loading = False
        self.metrics()

    def metrics(self):
        if self.current < 0:
            self.reading.clear()
            return
        cue = self.cues[self.current]
        duration = cue['duration']
        if duration <= 0:
            self.reading.setText('The end must follow the start.')
        else:
            count = len(cue['text'].strip())
            overlap = any(c is not cue and c['start'] < cue['start']+duration-.0005
                          and cue['start'] < c['start']+c['duration']-.0005
                          and c.get('position', 'Bottom') == cue.get('position', 'Bottom')
                          for c in self.cues)
            status = 'Overlaps another subtitle' if overlap else f'{count} characters'
            self.reading.setText(f'{duration:.3f} s    ·    {status}    ·    {count/duration:.1f} per second')

    def update_row(self):
        self.list.item(self.current).setText(self.row_title(self.cues[self.current]))
        self.metrics()

    def change_time(self):
        if self.loading or self.current < 0:
            return
        a = self.start.time().msecsSinceStartOfDay()/1000
        b = self.stop.time().msecsSinceStartOfDay()/1000
        self.cues[self.current].update(start=a, duration=b-a)
        self.update_row()

    def change_text(self):
        if self.loading or self.current < 0:
            return
        text = self.text.toPlainText()
        self.cues[self.current].update(text=text, name=_name(text))
        self.update_row()

    def show_color(self, value):
        self.color = QColor(value)
        if not self.color.isValid():
            self.color = QColor('#ffffff')
        ink = '#101115' if self.color.lightness() > 128 else '#ffffff'
        self.color_btn.setStyleSheet(f'background:{self.color.name()}; color:{ink};')

    def choose_color(self):
        selected = QColorDialog.getColor(self.color, self, 'Subtitle color')
        if selected.isValid():
            self.show_color(selected.name())
            self.change_style()

    def change_style(self):
        if self.loading or self.current < 0:
            return
        self.cues[self.current].update(size=self.font_size.value(), color=self.color.name(),
                                       position=self.position.currentText())
        self.metrics()

    def style_all(self):
        for c in self.cues:
            c.update(size=self.font_size.value(), color=self.color.name(), position=self.position.currentText())
        self.metrics()
        self.hint.setText('Style copied to every subtitle. Apply to keep these changes.')

    def insert(self, start):
        if not 0 <= start < LIMIT-.0005:
            self.hint.setText('Move earlier in the timeline to add a subtitle.')
            return
        stop = min([start+3, LIMIT]+[c['start'] for c in self.cues if c['start'] > start+.001])
        cue = caption(start, stop, 'New subtitle')
        if self.current >= 0:
            cue.update(size=self.font_size.value(), color=self.color.name(), position=self.position.currentText())
        self.cues.append(cue)
        self.cues.sort(key=lambda c: c['start'])
        self.refresh(cue)
        self.text.setFocus()
        self.text.selectAll()

    def after(self):
        current = self.cues[self.current]
        self.insert(current['start']+current['duration'])

    def remove(self):
        index = self.current
        self.cues.pop(index)
        self.refresh(self.cues[min(index, len(self.cues)-1)] if self.cues else None)

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Import subtitles', '', 'SubRip (*.srt *.SRT)')
        if not path:
            return
        try:
            imported = parse_srt(Path(path).read_text(encoding='utf-8-sig'))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Cannot import subtitles', str(exc))
            return
        if self.cues:
            question = QMessageBox(self)
            question.setWindowTitle('Import subtitles')
            question.setText(f'Import {len(imported)} cues with their original timing?')
            add = question.addButton('Add to existing', QMessageBox.AcceptRole)
            replace = question.addButton('Replace subtitles', QMessageBox.DestructiveRole)
            question.addButton(QMessageBox.Cancel)
            question.exec()
            if question.clickedButton() == replace:
                self.cues.clear()
            elif question.clickedButton() != add:
                return
        self.cues.extend(imported)
        self.cues.sort(key=lambda c: c['start'])
        self.refresh(imported[0])

    def valid(self):
        for i, c in enumerate(self.cues):
            try:
                _check(c, i+1)
            except ValueError as exc:
                self.search.clear()
                self.list.setCurrentRow(i)
                self.hint.setText(str(exc))
                return False
        return True

    def export_file(self):
        if not self.valid():
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Export subtitles', 'Subtitles.srt', 'SubRip (*.srt)')
        if not path:
            return
        if not path.lower().endswith('.srt'):
            path += '.srt'
            if Path(path).exists() and QMessageBox.question(self, 'Export subtitles',
                    f'Replace {Path(path).name}?') != QMessageBox.Yes:
                return
        try:
            write_srt(path, self.cues)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Cannot export subtitles', str(exc))
            return
        self.hint.setText(f'Exported {len(self.cues)} subtitles to {Path(path).name}.')

    def accept(self):
        if not self.valid():
            return
        if self.cues != self.initial:
            base = [c for c in self.project['clips'] if not (c.get('subtitle') and c['track']=='T1')]
            chosen = self.cues[max(0, self.current)] if self.cues else None
            self.cues.sort(key=lambda c: c['start'])
            self.index = next((len(base)+i for i, c in enumerate(self.cues) if c is chosen), len(base)-1)
            self.project = dict(self.project, clips=base+self.cues)
        super().accept()


def edit(studio):
    studio.stop()
    original = studio.p
    dialog = SubtitleDialog(studio, original, studio.idx, studio.t)
    if dialog.exec() and dialog.project != original:
        if studio.p is original:
            if dialog.cues:
                studio.t = dialog.project['clips'][dialog.index]['start']
            studio.commit(dialog.project, dialog.index)
        else:
            studio.note('The timeline changed while editing subtitles. Reopen the editor to continue.')
    dialog.deleteLater()
