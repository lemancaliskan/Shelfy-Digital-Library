"""Qt smoke tests: only temporary, synthetic library data."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class RefinedUI(TestCase):
    def test_optional_fields_search_recovery_and_collection(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            from book_dialog import BookDialog
            from book_details import BookDetails
            from collection_dialog import SmartCollectionDialog
            from refined_ui import JournalDialog, DeletedBooksDialog
            from modern_ui import set_combo
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.Format.IniFormat)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        window.db.add_custom_list('Mine')
                        window.rebuild_lists()
                        window.select_scope('list','Mine')
                        dialog = BookDialog(window)
                        self.assertFalse(dialog.optional_panel.isHidden())
                        self.assertFalse(dialog.optional_panel.isWindow())
                        dialog.fields['title'].setText('First')
                        dialog.fields['author'].setCurrentText('Author')
                        dialog.series.setCurrentText('Series')
                        dialog.series_number.setValue(1)
                        dialog.tags.setText('Gizem, Aşk')
                        dialog.pages.setValue(120)
                        set_combo(dialog.format, 'ebook')
                        dialog.rating.set_value(4)
                        set_combo(dialog.stock,'borrowed_in')
                        dialog.loan_person.setText('Ada')
                        dialog.save()
                        self.assertEqual(dialog.result(), 1)
                        book = window.db.get_all_books()[0]
                        self.assertEqual(book['lists'],['Mine'])
                        self.assertEqual(book['series'],'Series')
                        self.assertEqual(book['reading']['total_pages'],120)
                        self.assertEqual(book['loan']['person'],'Ada')
                        self.assertEqual(book['rating'],4)
                        window.db.update_book(book['id'], {'translator': 'Existing translator', 'edition': '2'})
                        edit = BookDialog(window, window.db.get_all_books()[0])
                        self.assertNotIn('translator', edit.fields)
                        self.assertNotIn('edition', edit.fields)
                        edit.fields['title'].setText('First revised')
                        edit.save()
                        self.assertEqual(edit.result(), 1)
                        updated = window.db.get_all_books()[0]
                        self.assertEqual(updated['translator'], 'Existing translator')
                        self.assertEqual(updated['edition'], '2')
                        window.db.update_book(book['id'], {'notes':[{'text':'Gökyüzü'}]})
                        window.refresh()
                        detail=BookDetails(window, window.shown[0])
                        detail.reject()
                        journal=JournalDialog(window)
                        journal.search.setText('gokyuzu')
                        self.assertEqual(journal.list.count(),1)
                        self.assertEqual(journal.preview.toPlainText(),'Gökyüzü')
                        journal.accept()
                        smart=SmartCollectionDialog(window,{'rules':{'tag':'Gizem','format':'ebook'}})
                        smart.name.setText('New smart')
                        self.assertEqual(smart.current_rules(), {'tag':'Gizem','format':'ebook'})
                        smart.save()
                        self.assertEqual(smart.result_data[0], 'New smart')
                        window.db.delete_book(book['id'])
                        recovery=DeletedBooksDialog(window)
                        self.assertEqual(recovery.list.count(),1)
                        recovery.list.setCurrentRow(0)
                        recovery.restore(False)
                        self.assertEqual(recovery.list.count(),0)
                        self.assertEqual(window.db.get_all_books()[0]['id'], book['id'])
                        recovery.accept()
                        window.toggle_language()
                        window.toggle_theme()
                        self.assertFalse(window.journal_btn.icon().isNull())
                    finally:
                        window.close()
                        app.processEvents()
