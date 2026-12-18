"""Qt integration regression tests, entirely isolated from personal settings."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class RefinementWidgetsTests(TestCase):
    def test_filters_columns_preview_collection_and_navigation(self):
        with mock.patch.dict('os.environ', {'QT_QPA_PLATFORM':'offscreen'}):
            from PySide6.QtWidgets import QApplication
            from PySide6.QtCore import QSettings
            from shelfy_app import App
            from book_details import BookDetails
            from modern_ui import set_combo
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder)/'settings.ini'),QSettings.Format.IniFormat)
                settings.setValue('automatic_backup',False)
                with mock.patch('data_manager.get_base_path',return_value=folder), mock.patch('shelfy_app.QSettings',return_value=settings):
                    w = App()
                    try:
                        w.db.add_custom_list('Mine')
                        for title, tag in [('A','Gizem'),('B','Aşk')]:
                            w.db.add_book(title,'Author','',None,'','Novel','','EN',True,'unread',tags=[tag])
                        w.rebuild_lists()
                        w.refresh()
                        w.show()
                        app.processEvents()
                        self.assertTrue(w.collections_btn.acceptDrops())
                        w.open_collections()
                        self.assertTrue(w.collections_page.cards[('list','Mine')].acceptDrops())
                        w.select_scope('all')
                        set_combo(w.filter_widgets['tag'],'Gizem')
                        self.assertEqual(len(w.results),1)
                        self.assertFalse(w.chip_scroll.isHidden())
                        w.chip_layout.itemAt(0).widget().click()
                        self.assertEqual(len(w.results),2)
                        self.assertTrue(w.chip_scroll.isHidden())
                        first, second = w.results
                        w.add_to_collection([first['id']],'Mine')
                        self.assertIn('Mine',next(x for x in w.db.get_all_books() if x['id']==first['id'])['lists'])
                        dialog = BookDetails(w,w.results[0])
                        dialog.browse_to(w.results[1])
                        self.assertEqual(dialog.next_book['id'],second['id'])
                        w.set_view('table')
                        w.table.setColumnWidth(1,190)
                        w.table.toggle_column(1,False)
                        self.assertTrue(w.table.isColumnHidden(1))
                        w.table.toggle_column(1,True)
                        self.assertEqual(w.table.columnWidth(1),190)
                        w.open_settings()
                        prefs = w.settings_page
                        set_combo(prefs.mode,'detailed')
                        set_combo(prefs.size,'large')
                        self.assertEqual(prefs.preview_card.mode,'detailed')
                        self.assertEqual(prefs.preview_card.progress_bar.value(),40)
                        self.assertEqual(w.card_mode,'standard')
                    finally:
                        w.close()
                        app.processEvents()

    def test_local_job_results_delivered_in_gui_thread(self):
        with mock.patch.dict('os.environ', {'QT_QPA_PLATFORM':'offscreen'}):
            import threading
            from PySide6.QtWidgets import QApplication, QWidget
            from PySide6.QtTest import QTest
            from local_jobs import LocalJobs
            app = QApplication.instance() or QApplication([])
            owner = QWidget()
            jobs = LocalJobs(owner)
            received = []
            gui_thread = threading.get_ident()
            try:
                self.assertTrue(jobs.start(threading.get_ident, lambda result,error: received.append((result,error,threading.get_ident()))))
                self.assertFalse(jobs.start(lambda: None, lambda *_: None))
                for _ in range(100):
                    if received:
                        break
                    QTest.qWait(20)
                self.assertEqual(len(received),1)
                worker, error, callback_thread = received[0]
                self.assertIsNone(error)
                self.assertNotEqual(worker,gui_thread)
                self.assertEqual(callback_thread,gui_thread)
                self.assertFalse(jobs.busy)
            finally:
                jobs.shutdown()
                owner.deleteLater()
