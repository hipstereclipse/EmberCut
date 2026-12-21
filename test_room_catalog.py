"""Catalog tests use fake HTTP responses, a tiny embedded GLB and temporary storage."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from dataclasses import replace
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QBuffer, QIODevice, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QDialog

import room_catalog as catalog


def glb(external=False):
    doc = {'asset': {'version': '2.0'}, 'meshes': [{'primitives': []}],
           'buffers': [{'byteLength': 4}]}
    if external:
        doc['images'] = [{'uri':'external.png'}]
    text = json.dumps(doc).encode()
    text += b' ' * (-len(text) % 4)
    return (struct.pack('<4sIII4s', b'glTF', 2, len(text)+32, len(text), b'JSON')
            + text + struct.pack('<I4sI', 4, b'BIN\0', 0))


class Response:
    def __init__(self, data, etag='', status=200):
        self.data = data
        self.headers = {'ETag': f'"{etag}"', 'Content-Length': str(len(data))}
        self.status_code = status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, block):
        yield self.data[:16]
        yield self.data[16:]


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.enterContext(patch.object(catalog, 'MODELS', self.root))
        self.get = self.enterContext(patch.object(catalog.requests, 'get'))
        self.job = Mock(cancel=False)
        self.model = replace(catalog.catalog()[0], size=len(glb()))
        self.dialog = None

    def flush(self):
        self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
        self.app.processEvents()

    def tearDown(self):
        if self.dialog:
            self.dialog.reject()
            self.flush()
            self.dialog.deleteLater()

    def test_index_is_local_and_distinct(self):
        rows = catalog.catalog()
        self.assertEqual(len(rows), 7913)
        self.assertEqual(len({m.url for m in rows}), len(rows))
        for m in rows:
            self.assertTrue(0 < m.size <= catalog.MAX_MODEL)
            self.assertTrue(0 < min(m.dimensions) <= max(m.dimensions) < 40)
            self.assertTrue(0 < len(m.title) <= 128)
            self.assertGreaterEqual(m.texture, 1024)
            self.assertGreater(m.faces, 0)
            self.assertEqual(m.path.parent, self.root)
        self.assertEqual(rows[0].dimensions, (.928, .843, .773))
        self.get.assert_not_called()

    def test_one_model_is_pinned_and_reused(self):
        self.get.return_value = Response(glb(), self.model.etag)
        path = catalog.download(self.job, self.model)
        self.assertEqual(path, str(self.model.path))
        self.assertEqual(self.model.path.read_bytes(), glb())
        self.assertEqual(catalog.download(self.job, self.model), path)
        self.get.assert_called_once()
        args, opts = self.get.call_args
        self.assertEqual(args[0], catalog.SOURCE+'/3dmodels/original/4/B075X4N4S4.glb')
        self.assertEqual(opts['headers']['If-Match'], '"'+self.model.etag+'"')
        self.assertFalse(opts['allow_redirects'])
        self.job.events.progress.emit.assert_called_with(100)

    def test_failures_do_not_replace_existing_file_or_leave_partial_downloads(self):
        self.model.path.write_bytes(b'prior')
        for data, status, tag in ((glb(), 302, self.model.etag), (glb(), 200, 'wrong'),
                                  (glb()[:-2], 200, self.model.etag),
                                  (glb()+b'extra', 200, self.model.etag),
                                  (b' ' * self.model.size, 200, self.model.etag)):
            self.get.return_value = Response(data, tag, status)
            self.get.return_value.headers['Content-Length'] = str(self.model.size)
            with self.assertRaises(ValueError):
                catalog.download(self.job, self.model)
        external = glb(True)
        self.get.return_value = Response(external, self.model.etag)
        with self.assertRaises(ValueError):
            catalog.download(self.job, replace(self.model, size=len(external)))
        self.job.cancel = True
        self.get.return_value = Response(glb(), self.model.etag)
        with self.assertRaises(InterruptedError):
            catalog.download(self.job, self.model)
        self.assertEqual(self.model.path.read_bytes(), b'prior')
        self.assertEqual(list(self.root.iterdir()), [self.model.path])

    def test_small_previews_and_offline_reuse(self):
        self.assertIsNone(catalog.preview(self.job, self.model, True))
        self.get.assert_not_called()
        photo = QImage(64, 45, QImage.Format_RGB32)
        photo.fill(0)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        self.assertTrue(photo.save(buf, 'JPEG'))
        self.get.return_value = Response(bytes(buf.data()))
        for offline in (False,True):
            self.assertEqual(catalog.preview(self.job, self.model, offline).size(), photo.size())
        self.get.assert_called_once()
        self.assertEqual(self.get.call_args.args[0], catalog.SOURCE+'/images/small/a3/a3348950.jpg')
        self.get.return_value = Response(b'bad image')
        with self.assertRaises(ValueError):
            catalog.preview(self.job, catalog.catalog()[1], False)
        self.get.return_value = Response(b' '*(catalog.MAX_PHOTO+1))
        with self.assertRaises(ValueError):
            catalog._fetch(self.job, self.model.photo, catalog.MAX_PHOTO, BytesIO())

    def test_search_pagination_sort_and_offline_filter(self):
        self.model.path.write_bytes(glb())
        d = self.dialog = catalog.RoomCatalog()
        d.page.setValue(2)
        self.assertEqual(d.current, catalog.catalog()[catalog.PAGE])
        d.search.setText('green VELVET')
        self.assertEqual(d.page.value(), 1)
        self.assertEqual(d.current.asin, self.model.asin)
        d.group.setCurrentText('Chairs & stools')
        d.sort.setCurrentText('Smallest file')
        self.assertTrue(all(m.group == 'Chairs & stools' for m in d.matches))
        self.assertEqual(d.current.size, min(m.size for m in d.matches))
        d.local.setChecked(True)
        self.assertEqual(len(d.matches), 1)
        d.group.setCurrentText('Beds')
        d.accept()
        self.assertFalse(d.submit.isEnabled())
        self.assertIsNone(d.current)
        self.get.assert_not_called()

    def test_page_change_ignores_stale_images_and_offers_retry(self):
        d = self.dialog = catalog.RoomCatalog()
        first, second = catalog.catalog()[:2]
        photo = QImage(30, 30, QImage.Format_RGB32)
        photo.fill(0)
        with patch.object(catalog, 'preview', return_value=photo):
            d.search.setText(first.asin)
            d.timer.stop()
            d.load_photos()
            d.search.setText(second.asin)
            d.timer.stop()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(5000))
        with patch.object(catalog, 'preview', side_effect=OSError('offline')):
            self.app.processEvents()
            self.flush()
        self.assertEqual(d.current, second)
        self.assertEqual(d.art.text(), 'No preview')
        self.assertFalse(d.retry.isHidden())
        with patch.object(catalog, 'preview', return_value=photo):
            d.retry.click()
            self.flush()
        self.assertFalse(d.art.original.isNull())
        self.assertFalse(d.loading)

    def test_dialog_only_returns_after_success(self):
        with patch.object(catalog, 'catalog', return_value=(self.model,)):
            d = self.dialog = catalog.RoomCatalog()
            d.timer.stop()
            self.get.return_value = Response(b'unavailable', status=503)
            d.accept()
            self.flush()
            self.assertEqual(d.path, '')
            self.assertTrue(d.submit.isEnabled())
            self.assertIn('503', d.message.text())
            self.get.return_value = Response(glb(), self.model.etag)
            d.accept()
            self.flush()
            self.assertEqual(d.result(), QDialog.Accepted)
            self.assertEqual(d.title, self.model.title)
            self.assertEqual(d.path, str(self.model.path))
            self.assertEqual(d.dimensions, self.model.dimensions)
            for required in ('Amazon.com', 'CC BY 4.0', self.model.asin, catalog.LICENSE):
                self.assertIn(required, d.credit)

    def test_late_download_after_cancel_is_ignored(self):
        d = self.dialog = catalog.RoomCatalog()
        with patch.object(catalog, 'download', return_value='late.glb'):
            d.accept()
            d.reject()
            self.flush()
        self.assertFalse(d.result())
        self.assertEqual(d.path, '')


if __name__ == '__main__':
    unittest.main()
