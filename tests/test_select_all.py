"""Bulk selection spans the current results, not unrelated library records."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class SelectAllTests(TestCase):
    def test_select_all_across_pages_and_filtered_results(self):
        from PySide6.QtCore import QSettings, Qt
        from PySide6.QtWidgets import QApplication
        from shelfy_app import App, PAGE_SIZE
        from translations import get_language, set_language
        from modern_ui import tx
        app = QApplication.instance() or QApplication([])
        previous = get_language()
        with TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.IniFormat)
            settings.setValue('automatic_backup', False)
            settings.setValue('language', 'TR')
            with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                w = App()
                try:
                    for i in range(PAGE_SIZE + 3):
                        w.db.add_book(f'Matching {i}' if i < PAGE_SIZE + 1 else f'Other {i}', 'Author', '', None, '', '', '', 'TR', True, 'unread')
                    w.select_scope('all')
                    w.set_view('grid')
                    w.select_btn.click()
                    self.assertEqual(len(w.selected_ids), 0)
                    w.select_page_btn.click()
                    self.assertEqual(len(w.selected_ids), PAGE_SIZE)
                    w.select_all_btn.click()
                    self.assertEqual(len(w.selected_ids), PAGE_SIZE + 3)
                    self.assertEqual(w.select_all_btn.text(), tx('Tüm seçimleri kaldır', 'Deselect all'))
                    w.next.click()
                    self.assertEqual(len(w.selected_ids), PAGE_SIZE + 3)
                    self.assertTrue(all(b['id'] in w.selected_ids for b in w.shown))
                    w.set_view('table')
                    self.assertEqual(w.table.item(0, 0).checkState(), Qt.Checked)
                    w.select_all_btn.click()
                    self.assertFalse(w.selected_ids)
                    self.assertFalse(w.bulk_delete_btn.isEnabled())
                    # Search is intentionally still debounced when clicked.
                    w.search.setText('Matching')
                    w.select_all_btn.click()
                    self.assertEqual(len(w.selected_ids), PAGE_SIZE + 1)
                    self.assertEqual(w.selected_ids, {b['id'] for b in w.results})
                    self.assertTrue(all(b['title'].startswith('Matching') for b in w.results))
                    # Cancelling a bulk deletion must leave every record intact.
                    with mock.patch('shelfy_app.confirm_delete', return_value=False) as confirm:
                        w.bulk_delete()
                        confirm.assert_called_once()
                    self.assertEqual(len(w.db.get_all_books()), PAGE_SIZE + 3)
                    w.change_language('DE')
                    self.assertEqual(w.select_all_btn.text(), tx('Tüm seçimleri kaldır', 'Deselect all'))
                    w.search.setText('unmatched term')
                    w.search_timer.stop()
                    w.refresh()
                    self.assertFalse(w.select_all_btn.isEnabled())
                    self.assertFalse(w.selected_ids)
                finally:
                    w.close()
                    app.processEvents()
                    set_language(previous)
