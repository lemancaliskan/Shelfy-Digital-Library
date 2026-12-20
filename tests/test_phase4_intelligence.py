"""Read-only local intelligence, catalog semantics and integration."""
from copy import deepcopy
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless
from library_intelligence import (recommendations, related_books, earlier_unread, reading_profile,
                                  collection_suggestions, series_context, isbn_identity)
from library_features import smart_matches, duplicates
from library_health import audit_library


def book(id_, **kwargs):
    return dict({'id': id_, 'title':id_, 'author':'Author', 'reading_status':'unread', 'ownership':'owned'}, **kwargs)


class IntelligenceTests(TestCase):
    def test_recommendations_respect_queue_availability_and_affinity(self):
        books = [book('liked', reading_status='read',rating=5,category='Mystery'),
                 book('other', author='Other'), book('match',category='Mystery'),
                 book('queue', author='Other',queue_position=1),
                 book('wishlist',ownership='wishlist',queue_position=2),
                 book('lent',ownership='loaned_out'),book('borrowed',ownership='borrowed_in'),
                 book('active',reading_status='in_progress')]
        before=deepcopy(books); rows=recommendations(books)
        self.assertEqual([r['id'] for r in rows],['queue','match','borrowed','other'])
        self.assertIn('category',rows[1]['reasons']); self.assertEqual(books,before)
        self.assertEqual(recommendations(books,limit=0),[])

    def test_cold_start_has_no_invented_affinity(self):
        books=[book('first'),book('second',rating=2),book('third',reading_status='read')]
        self.assertEqual(recommendations(books),[{'id':'first','reasons':('catalog_order',)}, {'id':'second','reasons':('catalog_order',)}])

    def test_series_order_gaps_and_explicit_queue(self):
        books=[book('one',series='S',series_number=1,reading_status='read'),book('two',series='s',series_number=2),
               book('four',series='S',series_number=4),book('missing_first',series='T',series_number=2),
               book('unknown',series='U'),book('u1',series='U',series_number=1),
               book('q',series='S',series_number=5,queue_position=1)]
        context=series_context(books,{'s':6})
        self.assertEqual(context['s']['gaps'],(3,6)); self.assertEqual(context['s']['next_id'],'two')
        self.assertIsNone(context['t']['next_id']); self.assertTrue(context['u']['uncertain'])
        self.assertEqual([r['id'] for r in recommendations(books)],['q','two'])
        duplicate=books+[book('dup',series='S',series_number=2)]
        self.assertIsNone(series_context(duplicate)['s']['next_id'])
        self.assertTrue(series_context(books,{'s':2})['s']['uncertain'])

    def test_series_gap_preview_is_bounded(self):
        s=series_context([book('a',series='A',series_number=10000)])['a']
        self.assertEqual(s['gap_count'],9999); self.assertEqual(s['gaps'],tuple(range(1,21)))

    def test_related_books_are_metadata_based_and_exclude_self(self):
        anchor=book('anchor',author='İPEK',category='Novel',tags=['Gizem'])
        books=[anchor,book('same',author='ipek',category='novel',tags=['gizem']),book('category',author='Other',category='Novel'),book('none',author='Other')]
        rows=related_books(books,anchor)
        self.assertEqual([r['id'] for r in rows],['same','category'])
        self.assertEqual(set(rows[0]['reasons']),{'author','category','tag'})
        self.assertEqual(related_books(books,anchor,limit=1),rows[:1])

    def test_earlier_unread_does_not_invent_dates(self):
        books=[book('later-id'),book('already',reading_status='read'),book('unavailable',ownership='wishlist'),book('first-id')]
        before=deepcopy(books)
        self.assertEqual(earlier_unread(books),['later-id','first-id']); self.assertEqual(books,before)

    def test_profile_uses_read_records_and_explicit_ratings(self):
        p=reading_profile([book('a',reading_status='read',rating=5,author='İpek'),book('b',reading_status='read',author='ipek'),book('c',rating=1)])
        self.assertEqual((p['read'],p['rated'],p['average']),(2,1,5)); self.assertEqual(p['author'],[('İpek',2)])
        self.assertIsNone(reading_profile([])['average'])

    def test_suggestions_skip_equivalent_rules_and_count_matches(self):
        books=[book(str(i),category='Novel',tags=['A','a']) for i in range(4)]+[book('read',reading_status='read',category='Novel')]
        existing=[{'name':'Already','rules':{'category':'NOVEL','reading_status':'unread'}}]
        rows=collection_suggestions(books,existing)
        self.assertEqual({r['field'] for r in rows},{'author','tag'})
        for row in rows: self.assertEqual(row['count'],sum(smart_matches(b,row['rules']) for b in books))
        self.assertEqual(collection_suggestions(books[:2],[]),[])

    def test_isbn_equivalence_and_title_variants_are_review_only(self):
        self.assertEqual(isbn_identity('0-14-143951-3'),'9780141439518')
        self.assertEqual(isbn_identity('bad'),'')
        self.assertEqual([b['id'] for b in duplicates([book('x',isbn='0-14-143951-3')],{'isbn':'9780141439518'})], ['x'])
        books=[book('a',title='A Tale',isbn='0-14-143951-3'),book('b',title='A-Tale',isbn='9780141439518'),book('c',isbn='bad')]
        before=deepcopy(books); issues=audit_library(books)
        self.assertIn(('a','b'),[i['ids'] for i in issues if i['kind']=='duplicate_isbn'])
        self.assertIn(('a','b'),[i['ids'] for i in issues if i['kind']=='variant_title'])
        self.assertIn(('c',),[i['ids'] for i in issues if i['kind']=='invalid_isbn']); self.assertEqual(books,before)

    def test_large_library_is_bounded_and_deterministic(self):
        books=[book(str(i),author=f'A{i%50}',category=f'C{i%20}') for i in range(10000)]
        rows=recommendations(books)
        self.assertEqual(len(rows),20); self.assertEqual(rows,recommendations(books))
        self.assertLessEqual(len(collection_suggestions(books,[])),12)


@skipUnless(importlib.util.find_spec('PySide6'),'PySide6 unavailable')
class IntelligenceQtTests(TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def test_dialog_modes_actions_and_no_write(self):
        from PySide6.QtCore import QSettings, QCoreApplication, QEvent
        from shelfy_app import App
        from library_intelligence_ui import IntelligenceDialog
        from modern_ui import set_combo
        with TemporaryDirectory() as folder:
            settings=QSettings(str(Path(folder)/'settings.ini'),QSettings.IniFormat)
            settings.setValue('automatic_backup',False)
            with mock.patch('data_manager.get_base_path',return_value=folder),mock.patch('shelfy_app.QSettings',return_value=settings):
                w=App(); dialogs=[]
                try:
                    for i in range(4): w.db.add_book(f'Book {i}','Author','',None,'','Novel','','TR',True,'read' if i==0 else 'unread',rating=5 if i==0 else 0)
                    w.refresh(); w.open_home()
                    before=Path(w.db.db_path).read_bytes()
                    d=IntelligenceDialog(w); dialogs.append(d); d.show(); self.app.processEvents()
                    self.assertEqual(len(d.rows),3)
                    for mode in ('earlier','series','profile','collections','next'):
                        set_combo(d.mode,mode); self.app.processEvents()
                    set_combo(d.mode,'collections'); d.tree.setCurrentItem(d.tree.topLevelItem(0)); d.choose()
                    self.assertEqual(d.chosen[0],'collection')
                    anchor=w.db.get_books_for_display()[0]
                    related=IntelligenceDialog(w,anchor); dialogs.append(related)
                    self.assertEqual(related.mode.currentData(),'related'); self.assertEqual(len(related.rows),3)
                    related.tree.setCurrentItem(related.tree.topLevelItem(0)); related.choose()
                    self.assertEqual(related.chosen[0],'book'); self.assertNotEqual(related.chosen[1],anchor['id'])
                    self.assertEqual(Path(w.db.db_path).read_bytes(),before)
                finally:
                    for d in dialogs:
                        d.close(); d.deleteLater(); QCoreApplication.sendPostedEvents(d,QEvent.Type.DeferredDelete)
                    w.close(); w.deleteLater(); QCoreApplication.sendPostedEvents(w,QEvent.Type.DeferredDelete); self.app.processEvents()
