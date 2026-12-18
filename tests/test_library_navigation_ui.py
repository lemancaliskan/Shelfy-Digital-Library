"""Offscreen tests for new local views; never use personal library or settings."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,mock,skipUnless

@skipUnless(importlib.util.find_spec('PySide6'),'PySide6 is not installed')
class LibraryNavigationUI(TestCase):
    def test_navigation_shelf_queue_and_journal(self):
        with mock.patch.dict('os.environ',{'QT_QPA_PLATFORM':'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            from library_navigation_ui import SearchDialog,QueueDialog
            from refined_ui import JournalDialog
            from book_details import BookDetails
            from modern_ui import set_combo
            app=QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings=QSettings(str(Path(folder)/'settings.ini'),QSettings.IniFormat); settings.setValue('automatic_backup',False)
                with mock.patch('data_manager.get_base_path',return_value=folder),mock.patch('shelfy_app.QSettings',return_value=settings):
                    w=App()
                    try:
                        w.db.add_book('Çığ','Yazar','',None,'','','','TR',True,'unread',series='Seri',notes=[{'text':'note'}],quotes=[{'text':'quote'}])
                        w.refresh(); w.show(); app.processEvents(); b=w.results[0]; w.toggle_queue(b); w.open_home(); self.assertIs(w.content_pages.currentWidget(),w.home_page); self.assertTrue(w.home_btn.isChecked())
                        w.select_scope('all'); w.set_view('shelf'); set_combo(w.shelf_view.group,'author'); self.assertIs(w.stack.currentWidget(),w.shelf_view); self.assertEqual(len(w.shelf_view.books),1)
                        d=SearchDialog(w); d.search.setText('cig'); self.assertEqual(d.rows[0][-1],b['id']); d.choose(); self.assertEqual(d.chosen[0],'book'); d.deleteLater()
                        q=QueueDialog(w); self.assertEqual(q.list.count(),1); q.deleteLater()
                        j=JournalDialog(w); set_combo(j.kind,'quotes'); j.toggle_flag(); self.assertTrue(w.db.get_all_books()[0]['quotes'][0]['favorite']); j.deleteLater()
                        d=BookDetails(w,w.results[0]); d.reading_editor.total.setValue(100); d.reading_editor.page.setValue(40); self.assertEqual(d.hero_progress.value(),40); d.deleteLater()
                        w.toggle_theme(); w.toggle_language(); self.assertEqual(len(w.shelf_view.books),1); w.set_view('grid'); self.assertEqual(len(w.cards),1)
                        w.open_settings(); set_combo(w.settings_page.start_page,'home'); w.settings_page.recent.setChecked(True); w.settings_page.apply(); self.assertEqual(settings.value('start_page'),'home'); self.assertTrue(w.remember_recent)
                    finally:
                        w.close(); app.processEvents()

    def test_reading_home_groups_actions_and_adapts(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication, QPushButton, QLabel, QProgressBar
        from shelfy_app import App
        from library_navigation_ui import HomeBookTile
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.IniFormat)
            settings.setValue('automatic_backup', False)
            with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                w = App()
                try:
                    w.db.add_book('Current book','Author A','',None,'','','','TR',True,'in_progress',reading_update={'total_pages':100,'page':20})
                    w.db.add_book('Queued book','Author B','',None,'','','','TR',True,'unread')
                    w.db.save_reading_queue([w.db.get_all_books()[-1]['id']])
                    w.resize(1360, 820)
                    w.show(); w.open_home(); app.processEvents()
                    home = w.home_page
                    def check_metrics():
                        metrics = home.metrics
                        self.assertEqual(len(metrics), 4)
                        self.assertIs(home.metric_row.parentWidget(), home.summary)
                        self.assertIsNot(home.summary.parentWidget(), home.scroll.widget())
                        self.assertEqual(home.metric_row.spacing(), 9)
                        self.assertEqual(home.metric_row.count(), 8)  # four metrics, three dots, stretch
                        for i in (1, 3, 5):
                            dot = home.metric_row.itemAt(i).widget()
                            self.assertEqual(dot.objectName(), 'headerDot')
                            self.assertEqual(dot.text(), '·')
                        self.assertEqual([p.isChecked() for p in metrics], [True, False, False, False])
                        for panel, count in zip(metrics, (2, 1, 0, 1)):
                            self.assertIsInstance(panel, QPushButton)
                            self.assertFalse(panel.findChildren(QPushButton))
                            self.assertFalse(panel.findChildren(QLabel))
                            self.assertIsNone(panel.layout())
                            self.assertTrue(panel.text().startswith(f'{count} '))
                            self.assertEqual(panel.objectName(), 'headerMetric')
                            self.assertEqual(panel.iconSize().width(), 14)
                            self.assertGreaterEqual(panel.height(), 25)
                            self.assertTrue(home.summary.rect().contains(panel.geometry()))
                            self.assertGreaterEqual(panel.height(), panel.fontMetrics().height()+6)
                            self.assertGreaterEqual(panel.width(), panel.fontMetrics().horizontalAdvance(panel.text())+34)
                        # A single line is preferred; wrap only if the measured
                        # full row cannot fit (large fonts / narrow windows).
                        if home.metric_row.sizeHint().width() <= home.summary.width():
                            self.assertEqual(len({p.y() for p in metrics}), 1)
                        else:
                            self.assertGreater(len({p.y() for p in metrics}), 1)
                        for i, panel in enumerate(metrics):
                            self.assertLess(panel.geometry().right(), home.summary.width()-20)
                            for other in metrics[i+1:]:
                                self.assertFalse(panel.geometry().intersects(other.geometry()))
                            if i:
                                self.assertGreaterEqual(panel.y(), metrics[i-1].y())
                        return metrics
                    metrics = check_metrics()
                    active = home.grids['active'][1]
                    self.assertEqual(len(active), 1)
                    self.assertIsInstance(active[0], HomeBookTile)
                    self.assertEqual(active[0].findChild(QLabel, 'homeBookTitle').accessibleName(), 'Current book')
                    self.assertIsNotNone(active[0].findChild(QProgressBar))
                    self.assertEqual(home.recent_grid.count(), 2)
                    for width, height in ((1364,717), (940,640)):
                        w.resize(width, height); app.processEvents()
                        metrics = check_metrics()
                        self.assertEqual(home.recent_grid.count(), 2)
                        self.assertEqual(home.grids['recent'][2], home.grids['queue'][2])
                        self.assertEqual(home.recent_grid.parentWidget().objectName(), 'homeQueuePanel')
                        recent = home.grids['recent'][1]
                        self.assertEqual([tile.book['title'] for tile in recent], ['Queued book', 'Current book'])
                        queue_cover = home.queue_tiles[0].findChild(QPushButton, 'coverButton')
                        for tile in recent:
                            self.assertIsInstance(tile, HomeBookTile)
                            self.assertIsNone(tile.findChild(QLabel, 'homeQueuePosition'))
                            cover = tile.findChild(QPushButton, 'coverButton')
                            self.assertTrue(tile.rect().contains(cover.geometry()))
                            self.assertEqual(cover.size(), queue_cover.size())
                            self.assertEqual(tile.findChild(QLabel, 'homeBookTitle').accessibleName(), tile.book['title'])
                            self.assertEqual(tile.findChild(QLabel, 'muted').accessibleName(), tile.book['author'])
                            with mock.patch.object(w, 'open_book') as open_book:
                                cover.click()
                                open_book.assert_called_once_with(tile.book)
                    # The fixed summary stays visible even at the bottom of the page.
                    home.scroll.verticalScrollBar().setValue(home.scroll.verticalScrollBar().maximum())
                    app.processEvents()
                    metrics = check_metrics()
                    with mock.patch.object(w,'select_metric') as select:
                        metrics[0].click(); select.assert_called_once_with('all')
                finally:
                    w.close(); app.processEvents()


    def test_summary_layout_wraps_only_when_needed(self):
        from PySide6.QtWidgets import QApplication, QFrame, QLabel
        from library_navigation_ui import HomeSummaryLayout, HomeMetricButton
        app = QApplication.instance() or QApplication([])
        frame = QFrame()
        layout = HomeSummaryLayout(frame)
        metrics, dots = [], []
        for index in range(4):
            if index:
                dot = QLabel('·', frame); dot.setObjectName('headerDot')
                layout.addWidget(dot); dots.append(dot)
            metric = HomeMetricButton('123 reading', frame)
            metric.setObjectName('headerMetric')
            metric.ensurePolished(); metric.sync_metrics()
            layout.addWidget(metric); metrics.append(metric)
        layout.addStretch(1)
        try:
            wide = layout.sizeHint().width() + 30
            narrow = max(p.width() for p in metrics) + layout.END_SPACE + 8
            for width in (wide, narrow, wide):
                height = layout.heightForWidth(width)
                frame.resize(width, height); frame.show(); app.processEvents()
                layout.setGeometry(frame.contentsRect())
                self.assertEqual(len({p.y() for p in metrics}), 1 if width == wide else 4)
                self.assertEqual(sum(not d.isHidden() for d in dots), 3 if width == wide else 0)
                for i, panel in enumerate(metrics):
                    self.assertTrue(frame.rect().contains(panel.geometry()))
                    self.assertGreaterEqual(panel.width(), panel.fontMetrics().horizontalAdvance(panel.text())+34)
                    for other in metrics[i+1:]:
                        self.assertFalse(panel.geometry().intersects(other.geometry()))
        finally:
            frame.close(); frame.deleteLater(); app.processEvents()


    def test_queue_pages_show_every_book_and_keep_order(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication, QLabel
        from shelfy_app import App
        from library_navigation_ui import ReadingHome
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.IniFormat)
            settings.setValue('automatic_backup', False)
            with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                w = App()
                try:
                    for i in range(14):
                        w.db.add_book(f'Queue {i}', 'Author', '', None, '', '', '', 'TR', True, 'unread')
                    ids = [b['id'] for b in w.db.get_all_books()]
                    w.db.save_reading_queue(ids)
                    w.resize(1360, 720); w.show(); w.open_home(); app.processEvents()
                    home = w.home_page
                    self.assertEqual(ReadingHome.QUEUE_PAGE_SIZE, 6)
                    self.assertEqual([tile.book['id'] for tile in home.grids['recent'][1]], list(reversed(ids[-4:])))
                    self.assertEqual(home.queue_range.text(), '1–6 / 14')
                    self.assertFalse(home.queue_prev.isEnabled())
                    self.assertTrue(home.queue_next.isEnabled())
                    seen = []
                    for start, stop in ((0,6),(6,12),(12,14)):
                        self.assertEqual(home.queue_range.text(), f'{start+1}–{stop} / 14')
                        self.assertEqual([t.book['id'] for t in home.queue_tiles], ids[start:stop])
                        self.assertEqual([t.findChild(QLabel,'homeQueuePosition').text() for t in home.queue_tiles], [f'{i:02d}' for i in range(start+1, stop+1)])
                        seen.extend(t.book['id'] for t in home.queue_tiles)
                        if stop < 14:
                            home.queue_next.click(); app.processEvents()
                    self.assertEqual(seen, ids)
                    self.assertFalse(home.queue_next.isEnabled())
                    self.assertTrue(home.queue_prev.isEnabled())
                    home.queue_prev.click(); app.processEvents()
                    self.assertEqual(home.queue_range.text(), '7–12 / 14')
                    home.refresh(); app.processEvents()
                    self.assertEqual(home.queue_range.text(), '7–12 / 14')
                    w.resize(940, 720); app.processEvents()
                    self.assertEqual([t.book['id'] for t in home.queue_tiles], ids[6:12])
                    w.db.save_reading_queue(ids[:2]); home.refresh(); app.processEvents()
                    self.assertEqual(home.queue_range.text(), '1–2 / 2')
                    self.assertEqual(home.queue_page, 0)
                    self.assertTrue(home.queue_prev.isHidden())
                    self.assertTrue(home.queue_next.isHidden())
                    self.assertEqual([t.book['id'] for t in home.queue_tiles], ids[:2])
                finally:
                    w.close(); app.processEvents()


    def test_recently_viewed_matches_compact_recent_layout(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication, QLabel, QPushButton
        from shelfy_app import App
        from library_navigation_ui import HomeBookTile
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.IniFormat)
            settings.setValue('automatic_backup', False)
            settings.setValue('remember_recent', True)
            with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                w = App()
                try:
                    for i in range(6):
                        w.db.add_book(f'Book {i}', f'Author {i}', '', None, '', '', '', 'TR', True, 'unread')
                    ids = [b['id'] for b in w.db.get_all_books()]
                    w.recent_ids = [ids[2], 'missing-id', ids[0], ids[5], ids[1], ids[3]]
                    w.resize(1360, 820); w.show(); w.open_home(); app.processEvents()
                    home = w.home_page
                    for width, height in ((1360, 820), (940, 640)):
                        w.resize(width, height); app.processEvents()
                        grid, tiles, columns = home.grids['viewed']
                        recent_grid, recent_tiles, recent_columns = home.grids['recent']
                        self.assertEqual(columns, recent_columns)
                        self.assertEqual(grid.parentWidget().objectName(), recent_grid.parentWidget().objectName())
                        self.assertEqual(grid.count(), 4)
                        self.assertEqual([t.book['id'] for t in tiles], [ids[2], ids[0], ids[5], ids[1]])
                        for tile in tiles:
                            self.assertIsInstance(tile, HomeBookTile)
                            self.assertIsNone(tile.findChild(QLabel, 'homeQueuePosition'))
                            cover = tile.findChild(QPushButton, 'coverButton')
                            self.assertEqual(cover.size(), recent_tiles[0].findChild(QPushButton, 'coverButton').size())
                            self.assertTrue(tile.rect().contains(cover.geometry()))
                            self.assertEqual(tile.findChild(QLabel, 'homeBookTitle').accessibleName(), tile.book['title'])
                            self.assertEqual(tile.findChild(QLabel, 'muted').accessibleName(), tile.book['author'])
                            with mock.patch.object(w, 'open_book') as open_book:
                                cover.click()
                                open_book.assert_called_once_with(tile.book)
                    w.remember_recent = False
                    home.refresh(); app.processEvents()
                    self.assertNotIn('viewed', home.grids)
                    self.assertIn('recent', home.grids)
                finally:
                    w.close(); app.processEvents()
