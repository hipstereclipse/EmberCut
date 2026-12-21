"""Object shelf behavior using small generated thumbnails and private settings."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QSettings, QThreadPool, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from catalog_ui import Catalog, PROP_MIME


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.settings = QSettings(str(folder/'catalog.ini'), QSettings.IniFormat)
        self.enterContext(patch('catalog_ui.QSettings', return_value=self.settings))
        self.image = str(folder/'preview.png')
        picture = QImage(32, 32, QImage.Format_RGBA8888)
        picture.fill(Qt.red)
        picture.save(self.image)
        self.entries = [
            dict(id='old', name='Original hearth', group='Fireplace', w=.4, preview=self.image),
            dict(id='opal', name='Opal lamp', group='Lighting', room='Study', w=.18, color='Blue',
                 material='Glass', tags='desk', animations=['Glow', 'Pulse'], preview=self.image),
            dict(id='sofa', name='Suède loveseat', group='Seating', room='Lounge', w=.35, color='Green',
                 material='Velvet', tags='sofa', animations=['Slide'], preview=self.image),
            dict(id='arc', name='Arc lamp', group='Lighting', room='Lounge', w=.1, color='Gold',
                 material='Brass', tags='floor', animations=['Glow'], preview=self.image),
        ]
        self.added, self.previews = [], []

    def shelf(self):
        c = Catalog(None, self.entries)
        self.addCleanup(c.deleteLater)
        self.addCleanup(c.close)
        c.added.connect(self.added.append)
        c.preview.connect(self.previews.append)
        c.resize(900, 320)
        c.show()
        self.app.processEvents()
        return c

    def tearDown(self):
        QThreadPool.globalInstance().waitForDone(4000)
        self.app.processEvents()

    def test_search_filters_and_sort_use_original_indices(self):
        initial = deepcopy(self.entries)
        c = self.shelf()
        g = c.grid
        c.search.setText('SOFA suede')
        self.assertEqual(g.count(), 1)
        QTest.keyClick(c.search, Qt.Key_Return)
        self.assertEqual(self.added, [2])
        c.search.clear()
        c.function.setCurrentText('Lighting')
        c.more.click()
        c.animation.setCurrentText('Glow')
        self.assertEqual(g.count(), 2)
        c.sort.setCurrentText('Name A–Z')
        self.assertEqual(c.selected_index(), 3)
        c.color.setCurrentText('Blue')
        c.material.setCurrentText('Glass')
        self.assertEqual(c.selected_index(), 1)
        c.room.setCurrentText('Lounge')
        self.assertTrue(c.no_matches.isVisible())
        self.assertEqual(c.selected_index(), -1)
        QTest.keyClick(c.search, Qt.Key_Return)
        self.assertEqual(self.added, [2])
        c.clear.click()
        self.assertEqual(g.count(), len(self.entries))
        c.sort.setCurrentText('Largest first')
        self.assertEqual(c.selected_index(), 0)
        c.search.setText('desk PULSE')
        self.assertEqual(c.selected_index(), 1)
        self.assertEqual(self.entries, initial)

    def test_preview_favorites_recent_and_click(self):
        c = self.shelf()
        c.sort.setCurrentText('Smallest first')
        g = c.grid
        self.app.processEvents()
        rect = g.visualItemRect(g.item(0))
        QTest.mouseClick(g.viewport(), Qt.LeftButton, pos=rect.topLeft()+QPoint(13, 12))
        QTest.mouseClick(g.viewport(), Qt.LeftButton, pos=rect.topRight()+QPoint(-13, 12))
        self.assertEqual(self.previews, [3])
        self.assertFalse(self.added)
        self.assertEqual(c.favorites, {'arc'})
        QTest.mouseClick(g.viewport(), Qt.LeftButton, pos=rect.center())
        self.assertEqual(self.added, [3])
        c.record_add(3)
        c.record_add(2)
        c.record_add(2)
        self.assertEqual(c.recent, ['sofa', 'arc'])
        c.close()
        other = self.shelf()
        other.sort.setCurrentText('Recent first')
        self.assertEqual(other.selected_index(), 2)
        other.stars.click()
        self.assertEqual(other.grid.count(), 1)
        self.assertEqual(other.selected_index(), 3)
        QTest.keyClick(other.search, Qt.Key_Down)
        self.assertTrue(other.grid.hasFocus())
        QTest.keyClick(other.grid, Qt.Key_Space)
        self.assertEqual(self.previews, [3, 3])
        QTest.keyClick(other.grid, Qt.Key_F)
        self.assertTrue(other.no_matches.isVisible())
        self.assertFalse(other.favorites)

    def test_drags_transfer_only_a_stable_id(self):
        c = self.shelf()
        c.search.setText('Arc')
        g = c.grid
        self.assertTrue(g.dragEnabled())
        data = g.mimeData([g.currentItem()])
        self.assertEqual(data.formats(), [PROP_MIME])
        self.assertEqual(bytes(data.data(PROP_MIME)), b'arc')
        origin = g.visualItemRect(g.currentItem()).center()
        with patch('catalog_ui.QDrag') as drag:
            QTest.mousePress(g.viewport(), Qt.LeftButton, pos=origin)
            QTest.mouseMove(g.viewport(), origin-QPoint(0, 35))
            QTest.mouseRelease(g.viewport(), Qt.LeftButton, pos=origin)
            drag.return_value.exec.assert_called_once_with(Qt.CopyAction)
            self.assertEqual(bytes(drag.return_value.setMimeData.call_args.args[0].data(PROP_MIME)), b'arc')
        self.assertFalse(self.added)

    def test_legacy_finishes_and_pre_rendered_thumbnails(self):
        self.entries[0]['id'] = 'stone'
        self.entries[1].update(preview='not-on-disk.png', thumbnail=self.image)
        c = self.shelf()
        c.material.setCurrentText('Stone')
        self.assertEqual(c.selected_index(), 0)
        self.assertEqual(c.grid.count(), 1)
        c.reset()
        c.search.setText('Opal')
        for _ in range(4):
            QThreadPool.globalInstance().waitForDone(3000)
            self.app.processEvents()
        self.assertFalse(c.grid.images[1].isNull())

    def test_long_catalog_decodes_only_visible_rows_and_scrolls(self):
        self.entries = [dict(self.entries[1], id=f'lamp-{i}') for i in range(550)]
        c = self.shelf()
        c.resize(570, 225)
        g = c.grid
        def settle():
            for _ in range(15):
                self.app.processEvents()
                if not g.job:
                    break
                QThreadPool.globalInstance().waitForDone(3000)
        settle()
        self.assertTrue(0 < len(g.images) < 100)
        self.assertNotIn(549, g.images)
        g.scrollToBottom()
        settle()
        self.assertFalse(g.images[549].isNull())
        c.search.setText('lamp-549')
        self.assertEqual(c.selected_index(), 549)
        QTest.keyClick(c.search, Qt.Key_Return)
        self.assertEqual(self.added, [549])
