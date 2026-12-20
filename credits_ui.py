"""Review, copy and save a YouTube music description without connecting an account."""
from pathlib import Path

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog,
                               QPlainTextEdit, QVBoxLayout)

from music_credits import format_credits, timeline
from style import box, button, label


class MusicCreditsDialog(QDialog):
    def __init__(self, parent, project, stock, *, queue=False, description=None):
        super().__init__(parent)
        self.project, self.stock, self.description = project, stock, description
        self.setWindowTitle('YouTube music credits')
        self.resize(730, 526)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        heading, line = box(True)
        line.addWidget(label('Music credits', 'head'))
        line.addStretch()
        line.addWidget(label('Queue preview' if queue else 'Current timeline', 'badge'))
        layout.addWidget(heading)
        intro = ('These times follow this queue, including its start time and crossfades.'
                 if queue else 'From the current audio lanes. Check that the video uses this edit.')
        self.note = label(intro + ' Edit the text before copying it into YouTube.', 'muted')
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        options, line = box(True, gap=16)
        self.links = QCheckBox('Source links')
        self.links.setChecked(True)
        self.repeats = QCheckBox('List loop repeats')
        self.repeats.setToolTip('Off lists the first pass of each placement. Intentional duplicates stay in order.')
        line.addWidget(self.links)
        line.addWidget(self.repeats)
        line.addStretch()
        self.reset = button('Reset edits', self.generate, 'flat')
        line.addWidget(self.reset)
        layout.addWidget(options)

        self.editor = QPlainTextEdit()
        self.editor.setAccessibleName('YouTube credit text')
        self.editor.setTabChangesFocus(True)
        self.editor.setStyleSheet('QPlainTextEdit {padding:10px;font-size:14px;}')
        self.editor.setPlaceholderText('No audible songs found. Add music or unmute a music lane first.')
        layout.addWidget(self.editor, 1)
        self.review = label('', 'muted')
        self.review.setWordWrap(True)
        self.review.setTextFormat(Qt.PlainText)
        self.review.setStyleSheet('color:#e8c495;')
        layout.addWidget(self.review)
        self.count = label('', 'hint')
        layout.addWidget(self.count)

        actions, line = box(True)
        self.save = button('Save .txt…', self.save_file, '', 'save')
        line.addWidget(self.save)
        line.addStretch()
        line.addWidget(button('Close', self.reject, 'flat'))
        self.insert = button('Add to description', self.add_to_description)
        self.insert.setVisible(description is not None)
        line.addWidget(self.insert)
        self.copy = button('Copy credits', self.copy_text, 'accent', 'copy')
        line.addWidget(self.copy)
        layout.addWidget(actions)

        self.generated = ''
        self.links.toggled.connect(self.generate)
        self.repeats.toggled.connect(self.generate)
        self.editor.textChanged.connect(self.update_actions)
        self.generate(initial=True)

    def with_description(self, text):
        before = self.description.toPlainText() if self.description is not None else ''
        return before + ('\n\n' if before.strip() else '') + text

    def generate(self, *, initial=False):
        try:
            cues = timeline(self.project, self.stock, self.repeats.isChecked())
        except ValueError as exc:
            with QSignalBlocker(self.repeats):
                self.repeats.setChecked(False)
            self.count.setText(str(exc))
            return
        self.generated = format_credits(cues, self.links.isChecked())
        if initial and len(self.with_description(self.generated)) > 5000:
            with QSignalBlocker(self.links):
                self.links.setChecked(False)
            self.generated = format_credits(cues, False)
        missing = list(dict.fromkeys(row['name'] for _, row in cues
                                     if not row.get('artist') or not row.get('license')))
        self.has_links = any(r.get('license_url') or str(r.get('source','')).startswith('http')
                             for _, r in cues)
        self.has_songs = bool(cues)
        self.review.setVisible(bool(missing))
        if missing:
            names = ', '.join(missing[:3])
            if len(missing)>3:
                names += f' and {len(missing)-3} more'
            self.review.setText('Review imported audio and add any required artist, license and source credits for ' + names + '.')
        self.editor.setPlainText(self.generated)
        self.update_actions()

    def update_actions(self):
        text = self.editor.toPlainText()
        changed = text != self.generated
        self.reset.setEnabled(changed)
        self.links.setEnabled(self.has_links and not changed)
        self.repeats.setEnabled(self.has_songs and not changed)
        self.copy.setText('Copy credits')
        self.copy.setEnabled(bool(text.strip()))
        self.save.setEnabled(bool(text.strip()))
        before = self.description.toPlainText() if self.description is not None else ''
        # A previous insert may have had the links switched off.
        tracklist = text.partition('\n\nSong sources\n')[0].partition('\n\nLicenses & public domain\n')[0]
        duplicate = bool(tracklist.strip() and tracklist in before)
        total = len(before) if duplicate else len(self.with_description(text))
        status = f'{len(text):,} characters'
        if before:
            status += f'   ·   {total:,} with description'
        if duplicate:
            status += '   ·   Already in description'
        elif total > 5000:
            status += f'   ·   {total-5000:,} over the YouTube limit. Shorten the text or omit links.'
        elif '<' in text or '>' in text:
            status += '   ·   Remove < and > for YouTube.'
        elif changed:
            status += '   ·   Reset edits to change options.'
        else:
            status += '   ·   5,000 character limit'
        self.count.setText(status)
        self.count.setWordWrap(True)
        self.insert.setEnabled(bool(text.strip()) and not duplicate and total<=5000
                               and '<' not in text and '>' not in text)

    def copy_text(self):
        QApplication.clipboard().setText(self.editor.toPlainText())
        self.copy.setText('Copied')

    def add_to_description(self):
        if self.description is None or not self.insert.isEnabled():
            return
        cursor = self.description.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(('\n\n' if self.description.toPlainText().strip() else '') + self.editor.toPlainText())
        self.description.setTextCursor(cursor)
        self.accept()

    def save_file(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Save music credits', 'Music credits.txt', 'Text files (*.txt)')
        if path:
            try:
                path = Path(path)
                if path.suffix.lower() != '.txt':
                    self.count.setText('Choose a .txt filename for the credits.')
                    return
                path.write_text(self.editor.toPlainText()+'\n', encoding='utf-8')
                self.count.setText('Saved ' + path.name)
            except OSError as exc:
                self.count.setText(str(exc))
