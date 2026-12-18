"""Regression checks for the compact book details dialog."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class BookDetailsLayoutTests(TestCase):
    def test_header_leaves_room_for_journal_tabs(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication, QPushButton
        from book_details import BookDetails
        from shelfy_app import App

        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.IniFormat)
            settings.setValue('automatic_backup', False)
            with mock.patch('data_manager.get_base_path', return_value=folder), \
                    mock.patch('shelfy_app.QSettings', return_value=settings):
                window = App()
                try:
                    window.db.add_book('Example book', 'Example author', '', None,
                                       '', 'Novel', '', 'EN', True, 'unread',
                                       reading_update={'total_pages': 450})
                    window.refresh()
                    for theme in ('Light', 'Dark'):
                        if window.theme != theme:
                            window.toggle_theme()
                        dialog = BookDetails(window, window.db.get_all_books()[0])
                        try:
                            dialog.resize(900, 640)
                            dialog.show()
                            app.processEvents()
                            self.assertEqual(dialog.tabs.count(), 4)
                            self.assertLessEqual(dialog.hero_scroll.height(),
                                                 int(dialog.height() * .40))
                            self.assertGreater(dialog.tabs.height(), dialog.hero_scroll.height())
                            self.assertGreaterEqual(dialog.tabs.currentWidget().height(), 220)
                            original = dialog.payload()
                            # Every tab gets the same generous workspace.
                            for index in range(dialog.tabs.count()):
                                dialog.tabs.setCurrentIndex(index)
                                app.processEvents()
                                self.assertGreaterEqual(dialog.tabs.currentWidget().height(), 220)
                            action = next(b for b in dialog.hero_panel.findChildren(QPushButton)
                                          if b.text() in ('İlerlemeyi güncelle', 'Update progress'))
                            action.click()
                            self.assertEqual(dialog.tabs.currentIndex(), dialog.reading_tab_index)
                            self.assertEqual(dialog.payload(), original)
                            # Resizing must not let the header take over the dialog.
                            dialog.resize(760, 500)
                            app.processEvents()
                            self.assertLessEqual(dialog.hero_scroll.height(),
                                                 int(dialog.height() * .40))
                            dialog.hero_scroll.ensureWidgetVisible(action)
                            self.assertTrue(action.isVisible())
                        finally:
                            dialog.reject()
                            dialog.deleteLater()
                            app.processEvents()
                finally:
                    window.close()
                    app.processEvents()
