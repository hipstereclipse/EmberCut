"""Entry point for Embercut.exe. Keep exceptions visible in a console-free app."""
import ctypes
import os
from pathlib import Path
import runpy
import sys
import traceback


def smoke_test():
    # Setup must not run any personal plugins from a previous installation.
    os.environ['EMBERCUT_NO_PLUGINS'] = '1'
    import tempfile
    import embercut
    import engine
    import live_mixer
    import scenery
    import transition_fx
    import firelight
    import room_catalog
    import room_data
    import room_render
    from style import Job
    from PySide6.QtCore import QThreadPool
    from PySide6.QtGui import QImage

    app = embercut.app_init()
    studio = embercut.Studio()
    studio.show()
    app.processEvents()
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'sample.mp4'
            clip = scenery.SCENES[0].clip()
            clip.update(duration=.25)
            project = dict(width=160, height=90, fps=24, clips=[clip])
            engine.render(project, path)
            engine.still(project, 0, path.with_suffix('.jpg'))
            if QImage(str(path.with_suffix('.jpg'))).isNull():
                raise RuntimeError('Could not load the test frame.')
            # Setup runs this before the media packs have been installed.
            draft = room_render.frame(room_data.default_room(), 160, 90, 0, Job(None), folder)
            if QImage(draft).isNull() or not room_catalog.catalog():
                raise RuntimeError('Could not render a 3D room or load the model catalog.')
        with live_mixer.LiveMixer([None]) as mixer:
            mixer.mix(bytes(live_mixer.BLOCK_BYTES), [None])
            mixer.flush()
        for plugin in (firelight, transition_fx):
            ctypes.CDLL(str(plugin.module() / (plugin.MODULE + '.dll'))).f0r_init
    finally:
        QThreadPool.globalInstance().waitForDone()
        studio.close()
        app.processEvents()


if __name__ == '__main__':
    check = sys.argv[1:] == ['--smoke-test']
    try:
        if check:
            smoke_test()
        else:
            runpy.run_module('embercut', run_name='__main__')
    except Exception:
        error = traceback.format_exc()
        log = Path(os.environ['LOCALAPPDATA']) / 'Embercut' / 'startup.log'
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(error, encoding='utf-8')
        except OSError:
            pass
        if not check:
            ctypes.windll.user32.MessageBoxW(None, f'Could not start Embercut.\n\n{error[-600:]}\n\n{log}',
                                            'Embercut', 0x10)
        sys.exit(1)
