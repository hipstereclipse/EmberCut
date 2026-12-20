"""Manage local Python plugins and expose their commands in Tools."""
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (QDialog, QFileDialog, QListWidget, QMessageBox,
                               QPlainTextEdit, QScrollArea, QSizePolicy, QVBoxLayout)

import style
from style import box, button, label

EXAMPLE = style.ROOT / 'plugin_examples' / 'scene_markers.py'
GUIDE = style.ROOT / 'PLUGINS.md'


def _plain(text, kind=''):
    field = label('', kind)
    field.setTextFormat(Qt.PlainText)
    field.setText(text)
    field.setWordWrap(True)
    field.setTextInteractionFlags(Qt.TextSelectableByMouse)
    field.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return field


def _error(parent, exc):
    alert = QMessageBox(parent)
    alert.setWindowTitle('Embercut plugins')
    alert.setIcon(QMessageBox.Warning)
    alert.setTextFormat(Qt.PlainText)
    alert.setText(str(exc) or type(exc).__name__)
    alert.exec()


def _run(studio, entry, command):
    try:
        studio.plugins.run(entry, command)
    except Exception as exc:
        _error(studio, exc)


def add_menu(studio, tools_menu):
    tools_menu.addSeparator()
    menu = tools_menu.addMenu('Plugins')
    menu.setObjectName('pluginsMenu')

    def manage():
        dialog = PluginManager(studio)
        dialog.exec()
        dialog.deleteLater()

    def populate():
        # Rebuild on open so disabling or replacing a plugin drops its actions.
        menu.clear()
        menu.addAction('Manage plugins…', manage)
        for entry in studio.plugins.entries:
            if entry.enabled and entry.commands:
                menu.addSeparator()
                for key, title in entry.commands.items():
                    name = f'{entry.name}   ·   {title}'.replace('&', '&&')
                    menu.addAction(name, lambda checked=False, e=entry, k=key: _run(studio, e, k))

    menu.aboutToShow.connect(populate)
    return menu


class PluginManager(QDialog):
    def __init__(self, studio):
        super().__init__(studio)
        self.host = studio.plugins
        self.setWindowTitle('Manage plugins')
        self.resize(740, 425)
        self.setMinimumSize(600, 340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        header, row = box(True, gap=10)
        row.addWidget(label('Plugins', 'head'))
        row.addStretch()
        self.example = button('Add example', lambda: self.install(EXAMPLE), 'ai', 'marker',
                              tip='Install the bundled Scene markers plugin')
        row.addWidget(self.example)
        row.addWidget(button('Install plugin…', self.choose, 'accent', 'plus'))
        layout.addWidget(header)

        self.error = _plain('', 'muted')
        self.error.setStyleSheet('color:' + style.ACCENT)
        layout.addWidget(self.error)
        self.empty, column = box(False, 16, 8, 'panel')
        column.addStretch()
        mark = label('')
        mark.setPixmap(style.icon('layers', style.ACCENT, 32).pixmap(32, 32))
        column.addWidget(mark, alignment=Qt.AlignCenter)
        column.addWidget(label('No plugins installed', 'title'), alignment=Qt.AlignCenter)
        hint = label('Add the Scene markers example or install a Python file.\n'
                     'New plugins stay off until you enable them.', 'muted')
        hint.setAlignment(Qt.AlignCenter)
        hint.setWordWrap(True)
        column.addWidget(hint)
        column.addStretch()
        layout.addWidget(self.empty, 1)

        self.body, row = box(True, gap=10)
        layout.addWidget(self.body, 1)
        left, column = box(False, 12, 8, 'panel')
        column.addWidget(label('INSTALLED', 'section'))
        self.list = QListWidget()
        self.list.setAccessibleName('Installed plugins')
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setSpacing(2)
        self.list.currentRowChanged.connect(self.show_entry)
        column.addWidget(self.list)
        row.addWidget(left, 1)
        self.details = QScrollArea()
        self.details.setWidgetResizable(True)
        self.details.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        row.addWidget(self.details, 2)

        footer, row = box(True, gap=12)
        row.addWidget(button('Open folder', lambda: self.open_path(self.host.folder), 'flat', 'folder'))
        row.addWidget(button('Rescan', self.rescan, 'flat', 'loop'))
        row.addWidget(button('API guide', lambda: self.open_path(GUIDE), 'flat', 'open'))
        row.addStretch()
        row.addWidget(button('Close', self.accept))
        layout.addWidget(footer)
        self.refresh()

    def refresh(self, path=None):
        self.error.setText(self.host.error)
        self.error.setVisible(bool(self.host.error))
        self.entries = list(self.host.entries)
        self.body.setVisible(bool(self.entries))
        self.empty.setVisible(not self.entries)
        self.example.setVisible(EXAMPLE.is_file() and
                                all(e.path.name != EXAMPLE.name for e in self.entries))
        current = 0 if self.entries else -1
        with QSignalBlocker(self.list):
            self.list.clear()
            for i, entry in enumerate(self.entries):
                state = 'Enabled' if entry.enabled else 'Paused' if entry.approved else 'Disabled'
                if entry.error:
                    state += '  ·  Review' if entry.id else '  ·  Invalid'
                self.list.addItem(f'{entry.name or entry.path.name}\n{state}')
                if entry.path == path:
                    current = i
            self.list.setCurrentRow(current)
        self.show_entry(current)

    def show_entry(self, index):
        if index < 0:
            return
        entry = self.entries[index]
        page, column = box(False, 16, 10, 'panel')
        header, row = box(True)
        row.addWidget(_plain(entry.name or entry.path.name, 'title'), 1)
        if entry.approved:
            row.addWidget(button('Disable', lambda: self.toggle(entry)))
        elif entry.id and not self.host.safe_mode:
            caption = 'Enable again…' if entry.error else 'Enable…'
            row.addWidget(button(caption, lambda: self.toggle(entry), 'ai'))
        column.addWidget(header)
        if entry.version:
            column.addWidget(_plain(f'Version {entry.version}   ·   API {entry.api}', 'muted'))
        if entry.description:
            column.addWidget(_plain(entry.description))
        if entry.error:
            problem = _plain(entry.error)
            problem.setStyleSheet('color:' + style.ACCENT)
            column.addWidget(problem)
        if entry.enabled and entry.commands:
            column.addWidget(style.line())
            column.addWidget(label('COMMANDS', 'section'))
            for key, title in entry.commands.items():
                action = button(title.replace('&', '&&'), lambda k=key: self.run(entry, k),
                                'flat', 'play', style.ACCENT)
                action.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
                action.setStyleSheet('text-align:left;')
                column.addWidget(action)
            column.addWidget(label('Also available in Tools → Plugins.', 'hint'))
        column.addStretch()
        footer, row = box(True)
        row.addWidget(_plain('   ·   '.join(filter(None, [entry.id, entry.path.name])), 'hint'), 1)
        if entry.id:
            row.addWidget(button('View code', lambda: self.view_code(entry), 'flat'))
        column.addWidget(footer)
        self.details.setWidget(page)

    def view_code(self, entry):
        try:
            source = self.host.source(entry)
        except Exception as exc:
            _error(self, exc)
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(entry.path.name)
        dialog.resize(800, 560)
        column = QVBoxLayout(dialog)
        preview = QPlainTextEdit()
        preview.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        preview.setReadOnly(True)
        preview.setLineWrapMode(QPlainTextEdit.NoWrap)
        preview.setPlainText(source)
        column.addWidget(preview)
        column.addWidget(button('Close', dialog.accept), alignment=Qt.AlignRight)
        dialog.exec()
        dialog.deleteLater()

    def toggle(self, entry):
        if not entry.approved:
            prompt = QMessageBox(self)
            prompt.setWindowTitle('Enable plugin')
            prompt.setIcon(QMessageBox.Warning)
            prompt.setTextFormat(Qt.PlainText)
            prompt.setText(f'Enable {entry.name}?')
            prompt.setInformativeText(
                'This Python code runs with full access to your files, network and user account. '
                'It can run now and each time Embercut starts. Only enable code you trust.\n\n'
                + str(entry.path))
            enable = prompt.addButton('Enable plugin', QMessageBox.AcceptRole)
            prompt.setStandardButtons(QMessageBox.Cancel)
            prompt.setDefaultButton(QMessageBox.Cancel)
            prompt.exec()
            if prompt.clickedButton() != enable:
                return
        try:
            if entry.approved:
                self.host.disable(entry)
            else:
                self.host.enable(entry)
        except Exception as exc:
            _error(self, exc)
        self.refresh(entry.path)

    def choose(self):
        source, _ = QFileDialog.getOpenFileName(self, 'Install plugin', '', 'Python plugins (*.py)')
        if source:
            self.install(Path(source))

    def install(self, source):
        try:
            self.refresh(self.host.install(source))
        except Exception as exc:
            _error(self, exc)

    def rescan(self):
        index = self.list.currentRow()
        path = self.entries[index].path if index >= 0 else None
        try:
            self.host.rescan()
        except Exception as exc:
            _error(self, exc)
        self.refresh(path)

    def open_path(self, path):
        try:
            if path == self.host.folder:
                path.mkdir(parents=True, exist_ok=True)
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                raise OSError(f'Could not open {path}')
        except OSError as exc:
            _error(self, exc)

    def run(self, entry, command):
        self.accept()
        _run(self.parent(), entry, command)
