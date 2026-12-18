"""Optional Qt smoke test for collection controls."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class CollectionManagementUI(TestCase):
    def test_new_scopes_filters_and_loan_dialog(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            from collection_management_ui import LoanDialog, CatalogPreview
            from modern_ui import set_combo
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        window.db.add_book('Example', 'Author', '', None, '', '', '', '', True, 'unread', ownership='wishlist')
                        window.refresh()
                        window.select_scope('wishlist')
                        self.assertEqual(len(window.shown), 1)
                        self.assertTrue(window.nav[('wishlist','')].isChecked())
                        dialog = LoanDialog(window, window.shown[0])
                        set_combo(dialog.state, 'borrowed_in')
                        dialog.person.setText('Ada')
                        dialog.due.set_date('2099-01-01')
                        dialog.save()
                        self.assertEqual(dialog.result_data['ownership'], 'borrowed_in')
                        window.db.update_book(window.shown[0]['id'], dialog.result_data)
                        window.select_scope('loans')
                        self.assertEqual(len(window.shown), 1)
                        self.assertFalse(window.loan_tabs_panel.isHidden())
                        self.assertNotIn(('borrowed_in', ''), window.nav)
                        self.assertNotIn(('borrowed', ''), window.nav)
                        window.loan_tab_buttons['loaned_out'].click()
                        self.assertEqual(len(window.shown), 0)
                        window.loan_tab_buttons['borrowed_in'].click()
                        self.assertEqual(len(window.shown), 1)
                        window.loan_tab_buttons['overdue'].click()
                        self.assertEqual(len(window.shown), 0)
                        window.loan_tab_buttons['borrowed_in'].click()
                        window.set_view('table')
                        self.assertEqual(window.table.rowCount(), 1)
                        window.toggle_theme()
                        window.toggle_language()
                        self.assertIn('format', window.filter_widgets)
                        self.assertTrue(window.nav[('loans','')].isChecked())
                        self.assertTrue(window.loan_tab_buttons['borrowed_in'].isChecked())
                        self.assertFalse(window.nav[('loans','')].icon().isNull())
                        window.select_scope('all')
                        self.assertTrue(window.loan_tabs_panel.isHidden())
                        preview = CatalogPreview(window, [], [(2, 'Bad', 'Invalid')])
                        preview.reject()
                    finally:
                        window.close()
                        app.processEvents()

    def test_collection_page_and_loan_tab_geometry(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QSettings, Qt
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        window.db.add_custom_list('World')
                        window.db.add_custom_list('Poetry')
                        window.db.save_smart_collection('Read', {'reading_status': 'read'})
                        window.rebuild_lists()
                        window.resize(1365, 820)
                        window.show()
                        app.processEvents()
                        window.open_collections()
                        app.processEvents()
                        self.assertIs(window.content_pages.currentWidget(), window.collections_page)
                        self.assertTrue(window.collections_btn.isChecked())
                        self.assertFalse(window.collections_page.isWindow())
                        self.assertFalse(hasattr(window, 'list_scroll'))
                        self.assertEqual(len(window.collections_page.groups), 3)
                        self.assertEqual(len(window.collections_page.cards), 3)
                        window.collections_page.tabs['smart'].click()
                        self.assertEqual(len(window.collections_page.cards), 1)
                        window.collections_page.tabs['all'].click()
                        window.select_scope('loans')

                        def assert_tab_geometry():
                            app.processEvents()
                            for tab in window.loan_tab_buttons.values():
                                self.assertEqual(tab.focusPolicy(), Qt.FocusPolicy.TabFocus)
                                self.assertEqual(tab.height(), 46)
                                self.assertGreaterEqual(tab.width(), 82)
                            self.assertEqual(window.loan_tabs_panel.layout().spacing(), 12)

                        assert_tab_geometry()
                        window.loan_tab_buttons['borrowed_in'].click()
                        self.assertTrue(window.loan_tab_buttons['borrowed_in'].isChecked())
                        assert_tab_geometry()
                        window.toggle_theme()
                        assert_tab_geometry()
                        window.toggle_language()
                        assert_tab_geometry()
                        window.open_collections()
                        window.collections_page.cards[('list','World')].click()
                        self.assertEqual(window.scope, ('list','World'))
                        self.assertTrue(window.collections_btn.isChecked())
                        window.organization_back.click()
                        self.assertIs(window.content_pages.currentWidget(), window.collections_page)
                    finally:
                        window.close()
                        app.processEvents()
