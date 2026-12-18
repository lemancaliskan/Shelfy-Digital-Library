"""Regression tests for the optional metadata and local recovery additions."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from data_manager import JSONManager, filter_books
from library_features import series_books, smart_matches, validate_rules, search_key, SCHEMA_VERSION
from reading_features import all_time_insights, insights
from backup_manager import make_backup, restore_backup


class RefinedExperienceTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = mock.patch('data_manager.get_base_path', return_value=self.temp.name)
        self.base.start()
        self.addCleanup(self.base.stop)
        self.db = JSONManager()

    def add(self, title, status='unread', **details):
        self.db.add_book(title, 'Yazar', '', None, '', '', '', '', True, status, **details)
        return self.db.get_all_books()[-1]['id']

    def test_metadata_round_trip_and_series_order(self):
        a = self.add('Second', series='Gece', series_number=2, tags=[' Aşk ', 'aşk', 'Gizem', ''])
        b = self.add('First', series='gece', series_number=1)
        c = self.add('Bonus', series='Gece')
        books = JSONManager().get_all_books()
        self.assertEqual(books[0]['tags'], ['Aşk', 'Gizem'])
        self.assertEqual([x['id'] for x in series_books(books, books[0])], [b, a, c])
        self.db.update_book(a, {'series_number': 3, 'tags': ['Yeni']})
        self.assertEqual(self.db.get_all_books()[0]['tags'], ['Yeni'])
        self.assertEqual(self.db.get_all_books()[0]['series'], 'Gece')

    def test_invalid_metadata_does_not_change_library(self):
        a = self.add('A')
        path = Path(self.db.db_path)
        before = path.read_bytes()
        for payload in ({'series_number': -1}, {'series_number': True}, {'tags': 'not a list'}, {'series': 2}):
            with self.assertRaises(ValueError):
                self.db.update_book(a, payload)
            self.assertEqual(path.read_bytes(), before)

    def test_accent_insensitive_search_metadata_and_journal(self):
        a = self.add('Işık', series='Gölge', tags=['Çocukluk'], notes=[{'text': 'Üzüntü'}], quotes=[{'text': 'Gökyüzü', 'page': 12}])
        self.add('Other', notes='legacy note')
        books = self.db.get_all_books()
        for query in ('isik', 'golge', 'cocukluk', 'uzuntu', 'gokyuzu', 'isik gokyuzu'):
            self.assertEqual([b['id'] for b in filter_books(books, query=query)], [a])
        self.assertEqual(len(filter_books(books, query='legacy note')), 1)
        self.assertEqual(search_key('İ I ı i Ş Ç Ö Ü Ğ'), 'i i i i s c o u g')

    def test_advanced_rules_and_filter_equivalence(self):
        a = self.add('A', series='S', tags=['Gizem'], ownership='wishlist', rating=0,
                     reading_update={'format': 'ebook', 'total_pages': 300})
        self.add('B', rating=3)
        books = self.db.get_all_books()
        rules = {'series': 's', 'tag': 'gizem', 'format': 'ebook', 'pages': 'medium', 'ownership': 'wishlist', 'rating': 0}
        validate_rules(rules)
        self.db.save_smart_collection('Match', rules)
        self.assertEqual([b['id'] for b in filter_books(books, scope=('smart', 'Match'), smart_rules=rules)], [a])
        self.assertEqual([b['id'] for b in filter_books(books, filters={'format':'ebook', 'pages':'medium','stock':'wishlist','rating':'0'})], [a])
        for key, value in [('rating', True), ('pages','bad'), ('ownership','bad'), ('tag',''), ('format','bad')]:
            with self.assertRaises(ValueError):
                validate_rules({key:value})

    def test_manual_collection_rename_reorder_and_membership(self):
        self.db.add_custom_list('First')
        self.db.add_custom_list('Second')
        a = self.add('A', collection='First')
        b = self.add('B', collection='First')
        self.db.delete_book(b)
        self.assertTrue(self.db.rename_collection('First', 'Yeni'))
        self.assertTrue(self.db.move_collection('Yeni', 1))
        self.assertEqual(self.db.get_custom_lists(), ['Second','Yeni'])
        self.assertEqual(self.db.get_all_books()[0]['lists'], ['Yeni'])
        self.assertEqual(self.db.get_deleted_books()[0]['lists'], ['Yeni'])
        with self.assertRaises(ValueError):
            self.db.rename_collection('Yeni', 'second')
        self.db.restore_deleted([b])
        self.assertEqual(self.db.get_all_books()[1]['lists'], ['Yeni'])

    def test_recovery_partial_and_all_keep_other_records(self):
        ids = [self.add(x, tags=[x]) for x in 'ABCD']
        self.db.delete_books([ids[0], ids[2]])
        self.db.delete_book(ids[3])
        self.assertTrue(self.db.restore_deleted([ids[3]]))
        self.assertEqual({x['id'] for x in self.db.get_deleted_books()}, {ids[0],ids[2]})
        self.assertTrue(self.db.restore_deleted([ids[0],ids[2]]))
        self.assertEqual([x['id'] for x in self.db.get_all_books()], ids)
        self.assertFalse(self.db.get_deleted_books())

    def test_forget_does_not_erase_previous_backup_or_live_records(self):
        a,b = [self.add(x) for x in 'AB']
        self.db.delete_books([a,b])
        path = Path(self.temp.name)/'before.zip'
        make_backup(self.db, path)
        self.assertTrue(self.db.forget_deleted([a]))
        self.assertEqual([x['id'] for x in self.db.get_deleted_books()], [b])
        self.assertFalse(self.db.restore_deleted([a]))
        self.db.undo_delete()
        self.assertEqual([x['id'] for x in self.db.get_all_books()], [b])
        restore_backup(self.db, path)
        self.assertEqual({x['id'] for x in self.db.get_deleted_books()}, {a,b})

    def test_schema_four_migration_backup_and_legacy_unknown_fields(self):
        path = Path(self.db.db_path)
        old = {'schema_version':4, 'books':[{'id':'old','title':'Old','extra':{'keep':True}}], 'custom_lists':[]}
        path.write_text(json.dumps(old), encoding='utf8')
        self.assertEqual(self.db.get_all_books(), old['books'])
        self.assertEqual(json.loads(path.read_text())['schema_version'],4)
        self.db.update_book('old', {'series':'S','tags':['T']})
        self.assertEqual(json.loads(path.read_text())['schema_version'],SCHEMA_VERSION)
        self.assertEqual(json.loads(Path(str(path)+'.pre-3.6.bak').read_text()),old)
        self.assertEqual(self.db.get_all_books()[0]['extra'], {'keep':True})

    def test_all_time_counts_undated_without_fabrication(self):
        self.add('Legacy', status='read')
        a=self.add('New')
        self.db.update_book(a, {'reading_status':'read','reading_update':{'finished_on':'2025-01-01'}})
        books=self.db.get_all_books()
        self.assertEqual(all_time_insights(books)['completed'],2)
        self.assertEqual(all_time_insights(books)['undated'],1)
        self.assertEqual(insights(books,2025)['completed'],1)
        self.assertNotIn('reading',books[0])
        self.db.update_book(books[0]['id'], {'reading_status':'in_progress'})
        self.assertEqual(all_time_insights(self.db.get_all_books())['completed'],2)

    def test_new_read_metadata_does_not_invent_date_and_loan_saved(self):
        self.add('A',status='read',ownership='borrowed_in',loan={'person':'Ada','date':'2025-01-01','due_date':'2099-01-01'},reading_update={'total_pages':200,'format':'print'})
        b=self.db.get_all_books()[0]
        self.assertEqual(b['reading']['total_pages'],200)
        self.assertEqual(b['reading']['sessions'],[])
        self.assertEqual(b['loan']['person'],'Ada')
        self.assertEqual(all_time_insights([b])['undated'],1)
