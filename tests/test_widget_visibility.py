"""Prevent transient top-level windows during library navigation."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class WidgetVisibilityTests(TestCase):
    def test_library_navigation_never_shows_detached_rating_or_collection(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QEvent, QObject, QSettings
            from PySide6.QtWidgets import QApplication, QWidget
            from shelfy_app import App

            class ShowObserver(QObject):
                def __init__(self):
                    super().__init__()
                    self.detached = []

                def eventFilter(self, obj, event):
                    if (event.type() == QEvent.Type.Show and isinstance(obj, QWidget)
                            and obj.objectName() in ('cardRating', 'collectionScroll')
                            and obj.isWindow()):
                        self.detached.append(obj.objectName())
                    return False

            app = QApplication.instance() or QApplication([])
            observer = ShowObserver()
            app.installEventFilter(observer)
            try:
                with TemporaryDirectory() as folder:
                    settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                    settings.setValue('automatic_backup', False)
                    with (mock.patch('data_manager.get_base_path', return_value=folder),
                          mock.patch('shelfy_app.QSettings', return_value=settings)):
                        window = App()
                        try:
                            window.db.add_custom_list('Test collection')
                            window.db.add_book('Rated', 'Author', '', None, '', 'Novel', '', 'EN', True, 'read', rating=5)
                            book = window.db.get_all_books()[0]
                            window.db.update_book(book['id'], {'is_favorite': True})
                            window.rebuild_lists()
                            window.show()
                            for scope in ('all', 'read', 'favorites', 'unread', 'all'):
                                window.select_scope(scope)
                                app.processEvents()
                                for card in window.cards:
                                    self.assertIs(card.rating_label.parentWidget(), card.card)
                                    self.assertFalse(card.rating_label.isWindow())
                            self.assertTrue(window.cards)
                            self.assertFalse(window.cards[0].rating_label.isHidden())
                            self.assertFalse(window.cards[0].rating_label.pixmap().isNull())
                            window.open_collections()
                            app.processEvents()
                            self.assertFalse(window.collections_page.isWindow())
                            window.open_series()
                            app.processEvents()
                            self.assertFalse(window.series_page.isWindow())
                            self.assertEqual(observer.detached, [])
                        finally:
                            window.close()
                            app.processEvents()
            finally:
                app.removeEventFilter(observer)
