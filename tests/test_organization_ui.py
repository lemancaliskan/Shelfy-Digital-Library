"""Qt navigation, collection/series pages and prefilled form regressions."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class OrganizationUI(TestCase):
    def test_series_navigation_order_search_preferences_and_prefill(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM':'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            from book_dialog import BookDialog
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings=QSettings(str(Path(folder)/'settings.ini'),QSettings.Format.IniFormat)
                settings.setValue('automatic_backup',False)
                with mock.patch('data_manager.get_base_path',return_value=folder), mock.patch('shelfy_app.QSettings',return_value=settings):
                    w=App()
                    try:
                        for title,num in [('Third',3),('First',1)]:
                            w.db.add_book(title,'Author','',None,'','','','',True,'unread',series='Gölge',series_number=num)
                        w.db.add_book('Other','Author','',None,'','','','',True,'read')
                        w.db.set_series_length('Gölge',4)
                        w.show()
                        w.open_series()
                        app.processEvents()
                        self.assertIs(w.content_pages.currentWidget(),w.series_page)
                        self.assertTrue(w.series_btn.isChecked())
                        self.assertEqual(len(w.series_page.cards),1)
                        w.series_page.search.setText('golge')
                        self.assertEqual(len(w.series_page.cards),1)
                        w.series_page.search.setText('not a match')
                        self.assertFalse(w.series_page.cards)
                        w.series_page.search.clear()
                        w.series_page.cards[('series','Gölge')].click()
                        self.assertEqual(w.scope,('series','Gölge'))
                        self.assertEqual([b['title'] for b in w.results],['First','Third'])
                        self.assertEqual(w.sort_combo.currentData(),'sort_series')
                        self.assertIn('2',w.series_summary.text())
                        dialog=BookDialog(w,initial_series='Gölge')
                        self.assertEqual(dialog.series.currentText(),'Gölge')
                        self.assertFalse(dialog.optional_panel.isHidden())
                        dialog.reject()
                        w.toggle_theme()
                        w.toggle_language()
                        self.assertTrue(w.series_btn.isChecked())
                        w.organization_back.click()
                        self.assertIs(w.content_pages.currentWidget(),w.series_page)
                        w.select_scope('all')
                        self.assertEqual(w.sort_combo.currentData(),w.default_sort)
                    finally:
                        w.close()
                        app.processEvents()

    def test_collection_picker_and_sidebar_drop_selection(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM':'offscreen'}):
            from PySide6.QtCore import QSettings, Qt
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            from organization_ui import ExistingBooksDialog
            app=QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings=QSettings(str(Path(folder)/'settings.ini'),QSettings.Format.IniFormat)
                settings.setValue('automatic_backup',False)
                with mock.patch('data_manager.get_base_path',return_value=folder),mock.patch('shelfy_app.QSettings',return_value=settings):
                    w=App()
                    try:
                        w.db.add_custom_list('One')
                        w.db.add_custom_list('Two')
                        w.db.add_book('Example','Author','',None,'','','','',True,'unread',collection='One')
                        book=w.db.get_all_books()[0]
                        w.open_collections()
                        self.assertTrue(w.collections_btn.acceptDrops())
                        self.assertTrue(w.collections_page.cards[('list','Two')].acceptDrops())
                        picker=ExistingBooksDialog(w,'Two')
                        self.assertEqual(picker.list.count(),1)
                        picker.list.item(0).setCheckState(Qt.Checked)
                        picker.save()
                        self.assertEqual(picker.selected_ids,[book['id']])
                        with mock.patch('shelfy_app.QInputDialog.getItem',return_value=('Two',True)):
                            w.choose_drop_collection([book['id']])
                        self.assertEqual(set(w.db.get_all_books()[0]['lists']),{'One','Two'})
                        self.assertEqual([len(g['books']) for g in w.collections_page.groups],[1,1])
                    finally:
                        w.close()
                        app.processEvents()
