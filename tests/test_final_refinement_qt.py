"""Exercise the main navigation in all supported locale/theme combinations."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class FinalRefinementQtTests(TestCase):
    def test_locale_theme_navigation_preserves_records(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        from shelfy_app import App
        from translations import LANGUAGE_CODES, get_language, set_language, format_book_count
        app = QApplication.instance() or QApplication([])
        previous = get_language()
        with TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.IniFormat)
            settings.setValue('automatic_backup', False)
            settings.setValue('theme', 'Light')
            settings.setValue('language', 'TR')
            with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                w = App()
                try:
                    w.resize(1365, 720)
                    w.db.add_book('İstanbul · 東京', 'Demo author', '', None, '', 'Fiction', '', 'TR', True, 'unread')
                    w.db.add_book('Demo two', 'Demo author', '', None, '', 'Fiction', '', 'EN', True, 'read')
                    before = w.db.get_all_books()
                    w.show()
                    for theme in ('Light', 'Dark'):
                        if w.theme != theme:
                            w.toggle_theme()
                        for code in LANGUAGE_CODES:
                            with self.subTest(theme=theme, language=code):
                                w.change_language(code)
                                for navigate, page in ((w.open_home,w.home_page), (w.open_collections,w.collections_page), (w.open_series,w.series_page), (w.open_insights,w.insights_page), (w.open_settings,w.settings_page)):
                                    navigate(); app.processEvents()
                                    self.assertIs(w.content_pages.currentWidget(), page)
                                w.select_scope('all')
                                for view in ('grid','table','shelf'):
                                    w.set_view(view); app.processEvents()
                                    self.assertEqual(len(w.shown),2)
                                    self.assertEqual(w.count.text(), format_book_count(2))
                                self.assertEqual(w.db.get_all_books(), before)
                                self.assertEqual(w.lang_btn.text(),code)
                finally:
                    w.close(); app.processEvents(); set_language(previous)
