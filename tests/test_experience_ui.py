"""Offscreen smoke tests for the new Qt workflows when Qt is installed."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class ExperienceUI(TestCase):
    def test_library_workflows(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QEvent, QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            from book_details import BookDetails
            from book_dialog import BookDialog
            from collection_dialog import SmartCollectionDialog
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        window.db.add_book('Example', 'Author', '', None, '', 'Novel', '', 'EN', True, 'unread')
                        window.refresh()
                        book = window.shown[0]
                        self.assertTrue(window.cards[0].rating_label.isHidden())
                        details = BookDetails(window, book)
                        # Hover previews must not modify the actual rating.
                        QApplication.sendEvent(details.rating.stars[2], QEvent(QEvent.Type.Enter))
                        self.assertEqual(details.rating.value(), 0)
                        QApplication.sendEvent(details.rating.stars[2], QEvent(QEvent.Type.Leave))
                        details.rating.stars[4].click()
                        self.assertEqual(details.rating.value(), 5)
                        details.rating.clear.click()
                        self.assertEqual(details.rating.value(), 0)
                        details.rating.stars[4].click()
                        details.summary.setPlainText('Summary')
                        details.notes.entries.append({'text': 'Note'})
                        details.save()
                        self.assertEqual(window.db.get_all_books()[0]['rating'], 5)
                        self.assertFalse(window.cards[0].rating_label.isHidden())
                        self.assertFalse(window.cards[0].rating_label.pixmap().isNull())
                        reopened = BookDetails(window, window.shown[0])
                        self.assertEqual(reopened.rating.value(), 5)
                        reopened.reject()
                        self.assertEqual(window.db.get_all_books()[0]['notes'], [{'text': 'Note'}])
                        new = BookDialog(window)
                        self.assertEqual(new.fields['author'].currentText(), '')
                        new.reject()
                        smart = SmartCollectionDialog(window)
                        smart.name.setText('Best')
                        smart.rating.setCurrentIndex(5)
                        smart.save()
                        window.db.save_smart_collection(*smart.result_data)
                        window.rebuild_lists()
                        window.select_scope('smart', 'Best')
                        self.assertEqual(len(window.shown), 1)
                        window.toggle_selection(True)
                        window.select_page()
                        self.assertEqual(window.selected_ids, {book['id']})
                        window.set_view('table')
                        window.toggle_language()
                        window.toggle_theme()
                        window.db.delete_books(window.selected_ids)
                        window.finish_selection()
                        self.assertEqual(window.db.deleted_count(), 1)
                        window.undo_delete()
                        self.assertEqual(len(window.shown), 1)
                    finally:
                        window.close()
                        app.processEvents()

    def test_dismissed_notification_persists_and_keeps_recovery(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        for title in ('First', 'Second'):
                            window.db.add_book(title, 'Author', '', None, '', 'Novel', '', 'EN', True, 'unread')
                        a, b = [book['id'] for book in window.db.get_all_books()]
                        window.db.delete_book(a)
                        window.refresh()
                        self.assertFalse(window.undo_panel.isHidden())
                        window.undo_close.click()
                        self.assertTrue(window.undo_panel.isHidden())
                        self.assertFalse(window.undo_reopen.isHidden())
                        self.assertEqual(window.db.deleted_count(), 1)
                        window.select_scope('read')
                        window.toggle_theme()
                        window.toggle_language()
                        self.assertTrue(window.undo_panel.isHidden())
                        window.close()
                        window = App()
                        self.assertTrue(window.undo_panel.isHidden())
                        window.undo_reopen.click()
                        self.assertFalse(window.undo_panel.isHidden())
                        window.undo_close.click()
                        window.db.delete_book(b)
                        window.refresh()
                        self.assertFalse(window.undo_panel.isHidden())
                        window.undo_delete()
                        window.undo_delete()
                        self.assertEqual(len(window.db.get_all_books()), 2)
                        self.assertTrue(window.undo_panel.isHidden())
                        self.assertTrue(window.undo_reopen.isHidden())
                    finally:
                        window.close()
                        app.processEvents()
