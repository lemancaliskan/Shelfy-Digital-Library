"""Local discovery, reading queue, journals and recap without Qt."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from data_manager import JSONManager, filter_books
from library_tools import queue_books, group_books, discovery, journal_rows, journal_text, recap
from backup_manager import make_backup, restore_backup

class LibraryToolsTests(TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        with mock.patch('data_manager.get_base_path',return_value=self.temp.name):self.db=JSONManager()
    def add(self,title,status='unread',**kw):
        self.db.add_book(title,'Çığ','',None,'','Roman','','TR',True,status,**kw)
        return self.db.get_all_books()[-1]['id']
    def test_queue_order_and_validation_are_atomic(self):
        a=self.add('A'); b=self.add('B'); c=self.add('C','read')
        self.db.save_reading_queue([b,a]); self.assertEqual([x['id'] for x in queue_books(self.db.get_all_books())],[b,a])
        before=Path(self.db.db_path).read_bytes()
        for bad in ([a,a],[c],[a,'unknown'],[[]]):
            with self.assertRaises(ValueError):self.db.save_reading_queue(bad)
            self.assertEqual(Path(self.db.db_path).read_bytes(),before)
        self.db.update_book(b,{'reading_status':'read'}); self.assertEqual([x['id'] for x in queue_books(self.db.get_all_books())],[a])
        self.db.update_book(b,{'reading_status':'in_progress'}); self.assertEqual([x['id'] for x in queue_books(self.db.get_all_books())],[a])
        self.db.bulk_update([a],status='read'); self.assertFalse(queue_books(self.db.get_all_books()))
    def test_queue_and_journal_in_backup(self):
        a=self.add('A',translator='T',edition='2'); self.db.save_reading_queue([a])
        self.db.update_book(a,{'notes':[{'text':'note','pinned':True}],'quotes':[{'text':'quote','favorite':True,'page':4}]})
        path=Path(self.temp.name)/'archive.zip'; make_backup(self.db,path); self.db.save_reading_queue([]); self.db.update_book(a,{'notes':[]}); restore_backup(self.db,path)
        book=self.db.get_all_books()[0]; self.assertEqual(queue_books([book])[0]['id'],a); self.assertTrue(book['notes'][0]['pinned']); self.assertTrue(book['quotes'][0]['favorite']); self.assertEqual(book['translator'],'T'); self.assertEqual(book['edition'],'2')
    def test_grouping_normalized_and_no_lost_books(self):
        books=[{'id':'a','author':'Çığ'},{'id':'b','author':'ÇIĞ'},{'id':'c'},{'id':'d','author':'Ada'}]
        groups=group_books(books,'author'); self.assertEqual([len(g) for _,g in groups],[1,2,1]); self.assertEqual({b['id'] for _,g in groups for b in g},{'a','b','c','d'}); self.assertEqual(group_books(books,''),[('',books)])
    def test_discovery_across_entity_types(self):
        a=self.add('Çığ'); rows=discovery(self.db.get_all_books(),[('list','Çığ'),('smart','Çığ')],['Çığ'],'cig')
        self.assertEqual({r[0] for r in rows},{'book','author','list','smart','series'}); self.assertEqual(rows[0][-1],a); self.assertEqual(discovery([],[],[],' '),[])
    def test_journal_pins_favorites_dates_and_attribution(self):
        b={'id':'1','title':'A','author':'B','notes':['legacy',{'text':'new','created_on':'2026-01-01'},{'text':'pinned','pinned':True}], 'quotes':[{'text':'Q','favorite':True,'page':4}]}
        rows=journal_rows([b]); self.assertEqual(rows[0][-1]['text'],'pinned'); self.assertEqual({r[-1]['text'] for r in journal_rows([b],flagged=True)},{'pinned','Q'}); self.assertIn('A — B',journal_text(b,b['quotes'][0])); self.assertNotIn('created_on',rows[-1][-1]); self.assertEqual(b['notes'][0],'legacy')
    def test_recap_excludes_unknown_dates_and_counts_rereads(self):
        b={'id':'1','author':'A','language':'TR','category':'Roman','reading_status':'read','reading':{'format':'ebook','total_pages':100,'sessions':[{'completed':True,'finished_on':'2025-01-01'},{'completed':True,'finished_on':'2026-02-01'},{'completed':True,'finished_on':''}]}}
        stats=recap([b,{'id':'legacy','reading_status':'read'}],2026); self.assertEqual(stats['completed'],1); self.assertEqual(stats['rereads'],1); self.assertEqual(stats['language'],[('TR',1)]); self.assertEqual(stats['format'],[('ebook',1)]); self.assertEqual(recap([b],2026,1)['completed'],0)
    def test_new_bibliographic_fields_searchable(self):
        a=self.add('A',translator='Çevirmen',edition='2'); self.assertEqual(filter_books(self.db.get_all_books(),query='cevirmen')[0]['id'],a)
        self.db.update_book(a,{'translator':'New','edition':'3'}); self.assertEqual(self.db.get_all_books()[0]['edition'],'3')
