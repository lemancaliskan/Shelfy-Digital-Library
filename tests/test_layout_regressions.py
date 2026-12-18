"""Geometry and upgrade regressions use temporary data, not the user's library."""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless

from data_manager import JSONManager
from library_tools import group_books


class LayoutRules(TestCase):
    def test_series_shelves_follow_number_not_insertion_order(self):
        books=[{'id':'3','series':'A','series_number':3}, {'id':'0','series':'A'}, {'id':'1','series':'a','series_number':1}, {'id':'2','series':'A','series_number':2}, {'id':'x'}]
        groups=group_books(books,'series')
        self.assertEqual([b['id'] for b in groups[0][1]],['1','2','3','0'])
        self.assertEqual([b['id'] for b in groups[1][1]],['x'])
        self.assertEqual([b['id'] for b in books],['3','0','1','2','x'])

    def test_reading_status_shelves_have_predictable_order(self):
        books=[{'reading_status':x} for x in ('unread','read','in_progress')]
        self.assertEqual([name for name,_ in group_books(books,'reading_status')],['in_progress','read','unread'])

    def test_schema_four_upgrade_keeps_original_until_explicit_write(self):
        with TemporaryDirectory() as folder, mock.patch('data_manager.get_base_path',return_value=folder):
            db=JSONManager()
            db.add_book('A','Author','',None,'','','','TR',True,'read',notes=[{'text':'note'}],rating=4)
            path=Path(db.db_path); data=json.loads(path.read_text(encoding='utf-8')); data['schema_version']=4; data.pop('series_lengths',None)
            before=json.dumps(data,ensure_ascii=False).encode(); path.write_bytes(before)
            db=JSONManager()
            book=db.get_all_books()[0]
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(book['notes'][0]['text'],'note')
            db.update_book(book['id'],{'translator':'Translator'})
            self.assertEqual(Path(str(path)+'.pre-3.6.bak').read_bytes(),before)
            self.assertEqual(db.get_all_books()[0]['rating'],4)
            self.assertEqual(db.get_all_books()[0]['reading_status'],'read')
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['schema_version'],5)


@skipUnless(importlib.util.find_spec('PySide6'),'PySide6 is not installed')
class LayoutGeometry(TestCase):
    def test_shelves_preserve_full_cover_geometry_across_grouping_and_resize(self):
        from PySide6.QtCore import QSettings, QPoint, Qt
        from PySide6.QtWidgets import QApplication, QWidget
        from shelfy_app import App
        from library_navigation_ui import ShelfBookTile
        from modern_ui import set_combo
        app=QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            settings=QSettings(str(Path(folder)/'settings.ini'),QSettings.IniFormat)
            settings.setValue('automatic_backup',False)
            with mock.patch('data_manager.get_base_path',return_value=folder),mock.patch('shelfy_app.QSettings',return_value=settings):
                w=App()
                try:
                    for i in range(9):
                        w.db.add_book(f'Book {i}',f'Author {i%7}','',None,'',f'Category {i%3}','','TR',True,('read','unread','in_progress')[i%3],series='Series' if i<3 else '',series_number=i+1 if i<3 else 0)
                    w.resize(1360,720); w.show(); w.refresh(); w.set_view('shelf'); app.processEvents()
                    shelf=w.shelf_view
                    for width in (1360,940):
                        w.resize(width,680); app.processEvents()
                        for group in ('','author','category','series','reading_status'):
                            set_combo(shelf.group,group); shelf._reflow(); app.processEvents()
                            expected = len(w.display_order)
                            self.assertGreater(expected, 0)
                            self.assertEqual(len(shelf.cover_buttons), expected)
                            self.assertEqual(sum(len(r) for r in shelf.shelf_rows), expected)
                            if group:
                                self.assertEqual(expected, len(group_books(w.results, group)[0][1]))
                            else:
                                self.assertEqual(expected, 9)
                            for cover in shelf.cover_buttons:
                                tile=cover.parentWidget(); row=tile.parentWidget()
                                self.assertIsInstance(tile,ShelfBookTile)
                                self.assertGreaterEqual(cover.height(),ShelfBookTile.COVER.height())
                                self.assertTrue(tile.rect().contains(cover.geometry()))
                                self.assertTrue(row.rect().contains(tile.geometry()))
                                pos=row.mapTo(shelf.widget(),QPoint(0,row.height()-1))
                                self.assertLess(pos.y(),shelf.widget().height())
                    w.toggle_theme(); w.toggle_language(); app.processEvents(); self.assertEqual(len(shelf.cover_buttons),len(w.display_order))
                    set_combo(shelf.group, 'author'); app.processEvents()
                    self.assertEqual(shelf.group_choice.count(), 7)
                    shelf.group_choice.setCurrentIndex(1); app.processEvents()
                    self.assertEqual(len(shelf.cover_buttons), len(w.display_order))
                    self.assertEqual({b['author'] for b in shelf.books}, {shelf.group_choice.currentData()})
                finally:
                    w.close(); app.processEvents()

    def test_table_fit_keeps_preferred_widths_and_hidden_columns(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        from shelfy_app import App
        app=QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            settings=QSettings(str(Path(folder)/'settings.ini'),QSettings.IniFormat); settings.setValue('automatic_backup',False)
            with mock.patch('data_manager.get_base_path',return_value=folder),mock.patch('shelfy_app.QSettings',return_value=settings):
                w=App()
                try:
                    w.db.add_book('Book','Author','',None,'','','','TR',True,'unread')
                    w.resize(1440,760); w.show(); w.refresh(); w.set_view('table'); app.processEvents()
                    table=w.table; table.fit_columns(); self.assertGreaterEqual(table.horizontalHeader().length(),table.viewport().width())
                    table.setColumnWidth(1,190); table.fit_columns(); self.assertEqual(table.columnWidth(1),190)
                    table.toggle_column(1,False); self.assertTrue(table.isColumnHidden(1)); table.toggle_column(1,True); self.assertEqual(table.columnWidth(1),190)
                    self.assertEqual(json.loads(settings.value('table_columns/library'))['widths'][0],240)
                    table.set_fit(False); self.assertEqual(table.columnWidth(0),240)
                finally:
                    w.close(); app.processEvents()

    def test_large_shelf_is_bounded_and_all_groups_accessible(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        from shelfy_app import App, SHELF_PAGE_SIZE
        from modern_ui import set_combo
        app=QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            settings=QSettings(str(Path(folder)/'settings.ini'),QSettings.IniFormat)
            settings.setValue('automatic_backup',False)
            with mock.patch('data_manager.get_base_path',return_value=folder),mock.patch('shelfy_app.QSettings',return_value=settings):
                w=App()
                try:
                    w.show(); w.set_view('shelf')
                    w.results=[{'id':str(i),'title':f'Book {i}','author':f'Author {i}','reading_status':'unread'} for i in range(240)]
                    w.total=len(w.results)
                    w.render(); app.processEvents()
                    self.assertEqual(len(w.shelf_view.cover_buttons),SHELF_PAGE_SIZE)
                    self.assertTrue(w.next.isEnabled())
                    w.page=9; w.render(); self.assertEqual(len(w.shown),24); self.assertFalse(w.next.isEnabled())
                    set_combo(w.shelf_view.group,'author'); app.processEvents()
                    self.assertEqual(w.shelf_view.group_choice.count(),240)
                    self.assertEqual(len(w.shown),1)
                    w.shelf_view.group_choice.setCurrentIndex(239); app.processEvents()
                    self.assertEqual(len(w.shown),1)
                    self.assertEqual(w.shown[0]['author'],w.shelf_view.group_choice.currentData())
                    self.assertFalse(w.next.isVisible())
                finally:
                    w.close(); app.processEvents()
