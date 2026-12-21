"""Keep test runs away from the user's Embercut drafts, recovery history and settings.

Every test module imports this first. The XDG data and config locations used by
util.DATA, QStandardPaths and QSettings, and the temporary folder, point at a
fresh directory that is removed when the test process exits. Native renderer
builds stay in the shared XDG cache because each build is keyed by its source hash.
A child process inherits the same sandbox instead of creating its own.
"""
import atexit
import os
import shutil
import tempfile

if not os.environ.get('EMBERCUT_TEST_SANDBOX'):
    _root = tempfile.mkdtemp(prefix='embercut-tests-')
    _paths = {name: os.path.join(_root, name) for name in ('data', 'config', 'tmp')}
    for _path in _paths.values():
        os.mkdir(_path)
    os.environ.update(EMBERCUT_TEST_SANDBOX=_root, XDG_DATA_HOME=_paths['data'],
                      XDG_CONFIG_HOME=_paths['config'], TMPDIR=_paths['tmp'])
    tempfile.tempdir = None  # Read TMPDIR again on the next temporary file.
    atexit.register(shutil.rmtree, _root, ignore_errors=True)
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
