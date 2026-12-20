"""Regression tests for schema compatibility, recovery and new library rules."""
import json
from benchmarks.phase2_fixture import png_cover
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from data_manager import JSONManager, filter_books, is_favorite
from library_features import duplicates, valid_isbn, smart_matches, SCHEMA_VERSION


class ExperienceTests(TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.base = mock.patch('data_manager.get_base_path', return_value=self.folder.name)
        self.base.start()
        self.addCleanup(self.base.stop)
        self.db = JSONManager()

    def add(self, title, **details):
        self.db.add_book(title, 'İpek', '', None, '', 'Roman', '', 'Türkçe', True, 'unread', **details)
        return self.db.get_all_books()[-1]['id']

    def test_legacy_migration_and_unknown_fields(self):
        path = Path(self.db.db_path)
        legacy = {'books': [{'id': 'old', 'title': 'Old', 'custom': {'keep': True}}], 'custom_lists': [], 'extra': 42}
        path.write_text(json.dumps(legacy), encoding='utf8')
        self.assertEqual(self.db.get_all_books(), legacy['books'])
        self.assertNotIn('schema_version', json.loads(path.read_text()))
        self.db.update_book('old', {'rating': 5})
        self.db.update_book('old', {'review': 'test'})
        current = json.loads(path.read_text())
        self.assertEqual(current['schema_version'], SCHEMA_VERSION)
        self.assertEqual(current['extra'], 42)
        self.assertEqual(current['books'][0]['custom'], {'keep': True})
        self.assertEqual(json.loads(Path(str(path)+'.pre-3.2.bak').read_text()), legacy)

    def test_reject_future_schema(self):
        path = Path(self.db.db_path)
        path.write_text('{"schema_version":999,"books":[]}', encoding='utf8')
        with self.assertRaises(ValueError):
            self.db.get_all_books()

    def test_restore_full_book_after_restart(self):
        cover = Path(self.folder.name) / 'cover.png'
        cover.write_bytes(png_cover(6, 16, 24))
        book_id = self.add('A', cover_path=str(cover), rating=5, summary='summary', review='review', notes=[{'text': 'note'}], quotes=[{'text': 'quote', 'page': 4}])
        self.db.add_custom_list('Mine')
        self.db.update_book(book_id, {'lists': ['Mine'], 'is_favorite': True})
        before = self.db.get_all_books()
        self.db.delete_book(book_id)
        reopened = JSONManager()
        self.assertEqual(reopened.deleted_count(), 1)
        self.assertEqual(reopened.get_all_books(), [])
        self.assertTrue(reopened.undo_delete())
        self.assertEqual(reopened.get_all_books(), before)
        self.assertTrue(Path(reopened.get_books_for_display()[0]['cover']).is_file())
        self.assertFalse(reopened.undo_delete())

    def test_bulk_delete_restores_order_and_keeps_later_edits(self):
        ids = [self.add(x) for x in ('A', 'B', 'C', 'D')]
        self.db.delete_books([ids[0], ids[2]])
        self.db.update_book(ids[1], {'rating': 4})
        self.db.undo_delete()
        books = self.db.get_all_books()
        self.assertEqual([b['id'] for b in books], ids)
        self.assertEqual(books[1]['rating'], 4)

    def test_multiple_undo_batches(self):
        a, b = self.add('A'), self.add('B')
        self.db.delete_book(a)
        self.db.delete_book(b)
        self.db.undo_delete()
        self.assertEqual([x['id'] for x in self.db.get_all_books()], [b])
        self.db.undo_delete()
        self.assertEqual([x['id'] for x in self.db.get_all_books()], [a, b])

    def test_last_deletion_identity_is_stable_and_distinguishes_batches(self):
        a, b = self.add('A'), self.add('B')
        self.assertEqual(self.db.last_deletion(), (0, ''))
        self.db.delete_book(a)
        first = self.db.last_deletion()
        self.assertEqual(first[0], 1)
        self.assertEqual(JSONManager().last_deletion(), first)
        self.db.update_book(b, {'rating': 4})
        self.assertEqual(self.db.last_deletion(), first)
        self.db.delete_book(b)
        self.assertNotEqual(self.db.last_deletion()[1], first[1])
        self.db.undo_delete()
        self.assertEqual(self.db.last_deletion(), first)
        self.db.undo_delete()
        self.assertEqual(self.db.last_deletion(), (0, ''))

    def test_undo_recreates_collection(self):
        a = self.add('A')
        self.db.add_custom_list('Mine')
        self.db.update_book(a, {'lists': ['Mine']})
        self.db.delete_book(a)
        self.db.delete_custom_list('Mine')
        self.db.undo_delete()
        self.assertIn('Mine', self.db.get_custom_lists())
        self.assertEqual(self.db.get_all_books()[0]['lists'], ['Mine'])

    def test_bulk_updates_only_selected(self):
        a, b = self.add('A'), self.add('B')
        self.db.add_custom_list('Mine')
        self.db.bulk_update([a], status='read', favorite=True, collection='Mine')
        first, second = self.db.get_all_books()
        self.assertEqual(first['reading_status'], 'read')
        self.assertTrue(is_favorite(first))
        self.assertEqual(first['lists'], ['Mine'])
        self.assertEqual(second['reading_status'], 'unread')
        self.assertFalse(is_favorite(second))
        self.db.bulk_update([a], favorite=False)
        self.assertFalse(is_favorite(self.db.get_all_books()[0]))

    def test_smart_collection_dynamic_rules(self):
        a, b = self.add('A', rating=5), self.add('B', rating=3)
        rules = {'category': 'roman', 'min_rating': 4, 'reading_status': 'read'}
        self.db.save_smart_collection('Best', rules)
        self.assertFalse(filter_books(self.db.get_all_books(), scope=('smart', 'Best'), smart_rules=rules))
        self.db.bulk_update([a, b], status='read')
        self.assertEqual([x['id'] for x in filter_books(self.db.get_all_books(), scope=('smart', 'Best'), smart_rules=rules)], [a])
        self.db.save_smart_collection('New', {'min_rating': 3}, 'Best')
        self.assertEqual(self.db.get_smart_collections(), [{'name': 'New', 'rules': {'min_rating': 3}}])
        self.db.delete_smart_collection('New')
        self.assertEqual(len(self.db.get_all_books()), 2)

    def test_rule_validation_and_conflict(self):
        self.db.add_custom_list('Mine')
        with self.assertRaises(ValueError):
            self.db.save_smart_collection('mine', {'min_rating': 4})
        for invalid in ({}, {'min_rating': 6}, {'unknown': 'x'}):
            with self.assertRaises(ValueError):
                self.db.save_smart_collection('Bad', invalid)

    def test_duplicate_detection_and_self_exclusion(self):
        a = self.add('A book')
        books = self.db.get_all_books()
        self.assertEqual(len(duplicates(books, {'title': 'a  BOOK', 'author': 'ipek'})), 1)
        self.assertFalse(duplicates(books, books[0], a))
        self.assertTrue(duplicates([{'id': 'x', 'isbn': '978-0-306-40615-7'}], {'isbn': '9780306406157'}))

    def test_isbn_checks(self):
        for isbn in ('', '0-306-40615-2', '9780306406157', '0-8044-2957-X'):
            self.assertTrue(valid_isbn(isbn))
        for isbn in ('123', '9780306406158', '0-306-40615-X'):
            self.assertFalse(valid_isbn(isbn))

    def test_smart_favorite_legacy(self):
        self.assertTrue(smart_matches({'lists': ['Favorilerim']}, {'favorite': True}))
        self.assertFalse(smart_matches({}, {'favorite': True}))
