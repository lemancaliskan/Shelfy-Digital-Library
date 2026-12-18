"""Qt regressions; run in a real PySide6 environment with offscreen platform."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class HealthUI(TestCase):
    def test_review_and_new_book_template(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM':'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from PySide6.QtTest import QTest
            from shelfy_app import App
            from book_dialog import BookDialog
            from library_health_ui import LibraryHealthDialog
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.Format.IniFormat)
                settings.setValue('automatic_backup',False)
                with mock.patch('data_manager.get_base_path',return_value=folder), mock.patch('shelfy_app.QSettings',return_value=settings):
                    w = App()
                    try:
                        w.db.add_book('First','Writer','9780141439518',None,'Publisher','Novel','','EN',True,'read',series='S',series_number=1,tags=['A'],rating=5,notes=[{'text':'Secret'}])
                        w.db.add_book('Second','Other','',None,'','','','',True,'unread')
                        w.refresh()
                        d = LibraryHealthDialog(w)
                        self.assertTrue(d.issues)
                        d.source.setCurrentIndex(d.source.findData('Writer'))
                        d.target.setCurrentText('Other')
                        d.update_preview()
                        self.assertEqual(d.expected,(1,0))
                        self.assertTrue(d.apply_button.isEnabled())
                        self.assertFalse(d.preview_timer.isActive())
                        with mock.patch.object(w.db, 'preview_metadata_merge', side_effect=FileNotFoundError):
                            d.update_preview()
                            self.assertIsNone(d.expected)
                            self.assertFalse(d.apply_button.isEnabled())
                        d.target.setCurrentText('Another writer')
                        self.assertTrue(d.preview_timer.isActive())
                        with mock.patch.object(w.db, 'preview_metadata_merge') as preview:
                            d.accept()
                            self.assertFalse(d.preview_timer.isActive())
                            QTest.qWait(250)
                            preview.assert_not_called()
                        d.deleteLater()
                        template = BookDialog(w,template=w.db.get_books_for_display()[0])
                        self.assertEqual(template.fields['title'].text(),'')
                        self.assertEqual(template.fields['isbn'].text(),'')
                        self.assertEqual(template.fields['author'].currentText(),'Writer')
                        self.assertEqual(template.series_number.value(),2)
                        self.assertEqual(template.rating.value(),0)
                        self.assertEqual(template.status.currentData(),'unread')
                        self.assertNotIn('notes',template.book)
                        template.accept()
                    finally:
                        w.close(); app.processEvents()

    def test_card_compact_uniform_slots(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM':'offscreen'}):
            from PySide6.QtWidgets import QApplication, QWidget
            from book_card import BookCard, card_rows
            from theme import stylesheet
            app = QApplication.instance() or QApplication([])
            parent = QWidget()
            parent.setStyleSheet(stylesheet('Light'))
            book = {'id':'a','title':'A long enough title to wrap on small cards','author':'Writer','reading':{'format':'ebook','total_pages':545}}
            rated = dict(book,id='b',rating=5)
            slots = card_rows([book,rated])
            a = BookCard(book,'Light',lambda *_:None,lambda *_:None,parent=parent,mode='detailed',reserved_rows=slots)
            b = BookCard(rated,'Light',lambda *_:None,lambda *_:None,parent=parent,mode='detailed',reserved_rows=slots)
            compact = BookCard(book,'Light',lambda *_:None,lambda *_:None,parent=parent,mode='detailed')
            for card in (a,b,compact):
                card.set_card_width(150)
            self.assertEqual(a.height(),b.height())
            self.assertLess(compact.height(),a.height())
            self.assertLess(a.card.height(),round(128*1.32)+195)
            parent.deleteLater()
