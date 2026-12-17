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
                        window.select_scope('borrowed_in')
                        self.assertEqual(len(window.shown), 1)
                        window.toggle_theme()
                        window.toggle_language()
                        self.assertIn('format', window.filter_widgets)
                        self.assertTrue(window.nav[('borrowed_in','')].isChecked())
                        preview = CatalogPreview(window, [], [(2, 'Bad', 'Invalid')])
                        preview.reject()
                    finally:
                        window.close()
                        app.processEvents()
