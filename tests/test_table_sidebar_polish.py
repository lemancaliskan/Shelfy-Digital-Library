"""Regression checks for the 3.6.3 table focus and full-height sidebar."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class TableSidebarPolish(TestCase):
    def test_cell_focus_does_not_replace_row_selection(self):
        from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem
        from refinement_widgets import LibraryRowDelegate
        with mock.patch.dict('os.environ', {'QT_QPA_PLATFORM': 'offscreen'}):
            app = QApplication.instance() or QApplication([])
            original = QStyleOptionViewItem()
            original.state = QStyle.StateFlag.State_HasFocus | QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_Enabled
            result = LibraryRowDelegate.row_option(original)
            self.assertFalse(result.state & QStyle.StateFlag.State_HasFocus)
            self.assertTrue(result.state & QStyle.StateFlag.State_Selected)
            self.assertTrue(original.state & QStyle.StateFlag.State_HasFocus)

    def test_status_messages_do_not_shorten_sidebar(self):
        from PySide6.QtCore import QSettings, Qt
        from PySide6.QtWidgets import QApplication, QScrollArea, QAbstractItemView
        from shelfy_app import App
        from refinement_widgets import LibraryRowDelegate
        with mock.patch.dict('os.environ', {'QT_QPA_PLATFORM': 'offscreen'}):
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.Format.IniFormat)
                settings.setValue('automatic_backup', False)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        window.resize(1365, 720)
                        window.show()
                        for theme in ('Light', 'Dark'):
                            if window.theme != theme:
                                window.toggle_theme()
                            for message in ('Local test message', ''):
                                if message:
                                    window.statusBar().showMessage(message)
                                else:
                                    window.statusBar().clearMessage()
                                app.processEvents()
                                sidebar = window.findChild(QScrollArea, 'sidebarScroll')
                                self.assertEqual(sidebar.height(), window.centralWidget().height())
                                self.assertEqual(window.statusBar().isVisible(), bool(message))
                                self.assertIsNot(window.statusBar().parentWidget(), window)
                        window.db.add_book('Example', 'Author', '', None, '', '', '', 'EN', True, 'unread')
                        window.refresh()
                        window.set_view('table')
                        window.table.setCurrentCell(0, 1)
                        window.table.setFocus()
                        app.processEvents()
                        self.assertIsInstance(window.table.itemDelegate(), LibraryRowDelegate)
                        self.assertEqual(window.table.selectionBehavior(), QAbstractItemView.SelectionBehavior.SelectRows)
                        self.assertTrue(window.table.selectionModel().isRowSelected(0, window.table.rootIndex()))
                        self.assertNotEqual(window.table.focusPolicy(), Qt.FocusPolicy.NoFocus)
                    finally:
                        window.close()
                        app.processEvents()
