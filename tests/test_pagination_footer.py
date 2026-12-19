"""Regression tests for the single fixed, compact library pager."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class PaginationHeaderTests(TestCase):
    def test_fixed_header_without_footer(self):
        from PySide6.QtCore import QSettings, QPoint
        from PySide6.QtWidgets import QApplication
        from shelfy_app import App, PAGE_SIZE, SHELF_PAGE_SIZE
        from translations import get_language, set_language
        from modern_ui import tx
        app = QApplication.instance() or QApplication([])
        previous_language = get_language()
        with TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.IniFormat)
            settings.setValue('automatic_backup', False)
            settings.setValue('language', 'TR')
            with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                w = App()
                try:
                    w.resize(1365, 720)
                    w.show()
                    w.select_scope('all')
                    for i in range(PAGE_SIZE + 1):
                        w.db.add_book(f'Book {i}', 'Author', '', None, '', '', '', 'TR', True, 'unread')
                    w.refresh()

                    def check_header():
                        app.processEvents()
                        for name in ('pagination_footer', 'page_info_bottom', 'prev_bottom', 'next_bottom'):
                            self.assertFalse(hasattr(w, name))
                        for control in (w.page_info, w.prev, w.next):
                            self.assertTrue(control.isVisible())
                            self.assertIs(control.parentWidget(), w.pagination_header)
                        self.assertLess(w.pagination_header.mapTo(w, QPoint(0, w.pagination_header.height())).y(),
                                        w.stack.mapTo(w, QPoint(0, 0)).y())
                        expected_height = max(26, w.fontMetrics().height() + 6)
                        for control in (w.prev, w.next):
                            self.assertEqual(control.height(), expected_height)
                            self.assertEqual(control.width(), expected_height)
                        self.assertLessEqual(w.pagination_header.height(), expected_height + 2)
                        self.assertEqual(w.library_page.layout().contentsMargins().bottom(), 6)
                        results_layout = w.pagination_header.parentWidget().layout()
                        # The stack is the final item in the results layout, with no footer row.
                        def contains_last_stack(layout):
                            if not layout or not layout.count():
                                return False
                            last = layout.itemAt(layout.count() - 1)
                            return last.widget() is w.stack or contains_last_stack(last.layout())
                        self.assertTrue(contains_last_stack(results_layout))

                    for theme in ('Light', 'Dark'):
                        if w.theme != theme:
                            w.toggle_theme()
                        for view, size in (('grid', PAGE_SIZE), ('table', PAGE_SIZE), ('shelf', SHELF_PAGE_SIZE)):
                            w.set_view(view)
                            w.page = 0
                            w.render()
                            check_header()
                            self.assertFalse(w.prev.isEnabled())
                            self.assertEqual(len(w.shown), size)
                            bar = w.stack.currentWidget().verticalScrollBar()
                            header_pos = w.pagination_header.mapTo(w, QPoint(0, 0))
                            bar.setValue(bar.maximum())
                            app.processEvents()
                            self.assertEqual(w.pagination_header.mapTo(w, QPoint(0, 0)), header_pos)
                            w.next.click()
                            check_header()
                            self.assertEqual(w.page, 1)
                            self.assertEqual(w.stack.currentWidget().verticalScrollBar().value(), 0)
                            w.prev.click()
                            check_header()
                            self.assertEqual(w.page, 0)
                            self.assertEqual(w.stack.currentWidget().verticalScrollBar().value(), 0)
                            while w.next.isEnabled():
                                w.next.click()
                            check_header()
                            self.assertEqual(w.page, PAGE_SIZE // size)
                            self.assertEqual(len(w.shown), 1)
                    w.change_language('DE')
                    check_header()
                    self.assertEqual(w.prev.toolTip(), tx('Önceki sayfa', 'Previous page'))
                    self.assertEqual(w.next.toolTip(), tx('Sonraki sayfa', 'Next page'))
                    for query in ('Book 0', 'no matching book'):
                        w.search.setText(query)
                        w.refresh()
                        app.processEvents()
                        for control in (w.next, w.prev, w.page_info):
                            self.assertFalse(control.isVisible())
                    w.clear_filters()
                    check_header()
                finally:
                    w.close()
                    app.processEvents()
                    set_language(previous_language)
