"""Check for updates from the Project menu, install them and restart."""
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QProcess, QProcessEnvironment, Qt
from PySide6.QtWidgets import QMessageBox, QProgressDialog

import update
from style import Job


def restart(w):
    """Reopen the project once this window has really closed."""
    program = update.ROOT / ('Embercut.exe' if update.WINDOWS else 'Launch-Embercut.sh')
    args = [str(w.path)] if w.path and Path(w.path).is_file() else []
    app = QCoreApplication.instance()
    launch = lambda: QProcess.startDetached(str(program), args, str(update.ROOT))
    app.aboutToQuit.connect(launch)
    if not w.close():
        app.aboutToQuit.disconnect(launch)


def install(w):
    if not w.confirm():
        return
    w.stop()
    progress = QProgressDialog('Starting the update…', '', 0, 0, w)
    progress.setWindowTitle('Updating Embercut')
    progress.setCancelButton(None)
    progress.setWindowFlag(Qt.WindowCloseButtonHint, False)
    progress.setWindowModality(Qt.ApplicationModal)
    progress.setMinimumWidth(460)
    progress.setMinimumDuration(0)
    process = QProcess(progress)
    process.setProcessChannelMode(QProcess.MergedChannels)
    process.setWorkingDirectory(str(update.ROOT))
    env = QProcessEnvironment.systemEnvironment()
    env.insert('PYTHONUNBUFFERED', '1')
    process.setProcessEnvironment(env)
    lines = []

    def read():
        for line in bytes(process.readAll()).decode(errors='replace').splitlines():
            if line.strip():
                lines.append(line.strip())
        if lines:
            progress.setLabelText(lines[-1][:200])

    def finished(code=1, *_):
        read()
        progress.close()
        progress.deleteLater()
        if code:
            QMessageBox.warning(w, 'Update Embercut', '\n'.join(lines[-4:]) or 'The updater could not start.')
            return
        answer = QMessageBox.question(w, 'Update Embercut', 'Embercut was updated. Restart it now?',
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if answer == QMessageBox.Yes:
            restart(w)

    process.readyRead.connect(read)
    process.finished.connect(finished)
    process.errorOccurred.connect(lambda e: finished() if e == QProcess.FailedToStart else None)
    process.start(update.python(), ['-B', '-X', 'utf8', str(update.ROOT / 'update.py'), '--in-app'])
    progress.show()


def offer(w, plan):
    if not plan['available']:
        QMessageBox.information(w, 'Update Embercut', 'Embercut is up to date.')
        return
    notes = plan['notes'][:10]
    if len(plan['notes']) > len(notes):
        notes.append(f'and {len(plan["notes"]) - len(notes)} more')
    box = QMessageBox(QMessageBox.Question, 'Update Embercut', 'An update is available. Install it now?',
                      QMessageBox.Yes | QMessageBox.Cancel, w)
    box.setTextFormat(Qt.PlainText)
    box.setInformativeText('\n'.join([plan['summary'], '', *(f'• {n}' for n in notes)]))
    box.button(QMessageBox.Yes).setText('Update')
    box.setDefaultButton(QMessageBox.Yes)
    if box.exec() == QMessageBox.Yes:
        install(w)


def open(w):
    """Contact GitHub only when asked. Embercut never checks by itself."""
    if getattr(w, 'update_job', None):
        return
    w.note('Looking for updates…')

    def done(plan):
        w.update_job = None
        w.note('')
        offer(w, plan)

    def failed(message):
        w.update_job = None
        w.note('')
        QMessageBox.warning(w, 'Update Embercut', message)

    w.update_job = Job(lambda job: update.check()).start(done, failed)
