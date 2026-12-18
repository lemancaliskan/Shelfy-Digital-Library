"""Collection management regression tests without a GUI dependency."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from collection_features import (CATALOG_FIELDS, export_catalog, loan_of, overdue, ownership_changes,
                                 ownership_of, preview_catalog, returned_ownership)
from data_manager import JSONManager, filter_books


class CollectionManagementTests(TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        with mock.patch('data_manager.get_base_path', return_value=self.folder.name):
            self.db = JSONManager()
        self.path = Path(self.folder.name) / 'catalog.csv'

    def add(self, title, **details):
        self.db.add_book(title, 'İpek', '', None, '', 'Roman', '', 'Türkçe', True, 'unread', **details)
        return self.db.get_all_books()[-1]['id']

    def write_csv(self, rows, header=('title', 'author', 'isbn')):
        with self.path.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)

    def test_legacy_ownership_and_backup(self):
        path = Path(self.db.db_path)
        old = {'schema_version': 3, 'books': [{'id': 'a', 'title': 'Old', 'owned': False, 'rating': 4, 'custom': 7}], 'custom_lists': []}
        path.write_text(json.dumps(old), encoding='utf-8')
        self.assertEqual(ownership_of(self.db.get_all_books()[0]), 'loaned_out')
        self.db.update_book('a', {'ownership': 'loaned_out', 'loan': {'person': 'Ada', 'date': '2020-01-01'}})
        self.assertEqual(json.loads(Path(str(path)+'.pre-3.4.bak').read_text()), old)
        book = self.db.get_all_books()[0]
        self.assertEqual(book['custom'], 7)
        self.assertEqual(book['rating'], 4)
        self.assertEqual(loan_of(book)['person'], 'Ada')

    def test_ownership_scopes_and_filters(self):
        for state in ('owned', 'wishlist', 'borrowed_in', 'loaned_out', 'not_owned'):
            self.add(state, ownership=state)
        books = self.db.get_all_books()
        self.assertEqual([b['title'] for b in filter_books(books, scope=('borrowed', ''))], ['loaned_out'])
        self.assertEqual([b['title'] for b in filter_books(books, scope=('borrowed_in', ''))], ['borrowed_in'])
        self.assertEqual([b['title'] for b in filter_books(books, scope=('wishlist', ''))], ['wishlist'])
        self.assertEqual([b['title'] for b in filter_books(books, filters={'stock': 'owned'})], ['owned'])
        self.assertEqual(len(filter_books(books)), 5)

    def test_unified_loan_scope(self):
        self.add('Incoming', ownership='borrowed_in', loan={'person': 'Ada', 'due_date': '2000-01-01'})
        self.add('Outgoing', ownership='loaned_out', loan={'person': 'Deniz', 'due_date': '9999-01-01'})
        self.add('Undated', ownership='loaned_out')
        self.add('Owned', ownership='owned')
        self.add('Wish', ownership='wishlist')
        self.add('Returned', ownership='not_owned')
        books = self.db.get_all_books()
        def titles(tab='', **kwargs):
            return {b['title'] for b in filter_books(books, scope=('loans', tab), **kwargs)}
        self.assertEqual(titles(), {'Incoming', 'Outgoing', 'Undated'})
        self.assertEqual(titles('borrowed_in'), {'Incoming'})
        self.assertEqual(titles('loaned_out'), {'Outgoing', 'Undated'})
        self.assertEqual(titles('overdue'), {'Incoming'})
        self.assertEqual(titles(query='Deniz'), {'Outgoing'})
        self.assertEqual(titles('loaned_out', filters={'stock': 'owned'}), set())
        self.assertEqual(books, self.db.get_all_books())

    def test_loan_validation_and_return(self):
        book_id = self.add('Loan', ownership='borrowed_in', loan={'person': 'Ada', 'date': '2020-01-01', 'due_date': '2020-02-01'})
        book = self.db.get_all_books()[0]
        self.assertTrue(overdue(book, '2020-02-02'))
        self.assertFalse(overdue(book, '2020-02-01'))
        self.assertEqual(returned_ownership(book), 'not_owned')
        with self.assertRaises(ValueError):
            self.db.update_book(book_id, {'loan': {'date': '2020-02-01', 'due_date': '2020-01-01'}})
        with self.assertRaises(ValueError):
            self.db.update_book(book_id, {'loan': {'date': '9999-01-01'}})
        self.assertEqual(self.db.get_all_books()[0], book)
        self.db.update_book(book_id, {'ownership': returned_ownership(book)})
        returned = self.db.get_all_books()[0]
        self.assertEqual(ownership_of(returned), 'not_owned')
        self.assertFalse(loan_of(returned)['person'])
        self.assertEqual(returned['id'], book_id)
        self.assertEqual(returned_ownership({'owned': False}), 'owned')

    def test_edit_does_not_clear_unchanged_loan_and_undo(self):
        book_id = self.add('Loan', ownership='loaned_out', loan={'person': 'Ada', 'due_date': '2099-01-01'}, rating=5)
        self.db.update_book(book_id, {'title': 'Edited', 'owned': False, 'ownership': 'loaned_out'})
        book = self.db.get_all_books()[0]
        self.assertEqual(loan_of(book)['person'], 'Ada')
        self.db.delete_book(book_id)
        self.assertTrue(self.db.undo_delete())
        self.assertEqual(self.db.get_all_books()[0], book)

    def test_search_filters_and_sorts(self):
        a = {'title': 'İstanbul', 'author': 'A', 'rating': 5, 'reading': {'format': 'ebook', 'total_pages': 450}}
        b = {'title': 'Other', 'author': 'B', 'rating': 2, 'ownership': 'loaned_out', 'loan': {'person': 'Ada', 'due_date': '2000-01-01'}, 'reading': {'format': 'print', 'total_pages': 150}}
        c = {'title': 'Third', 'author': 'C'}
        self.assertEqual(filter_books([a,b,c], query='ISTANBUL A'), [a])
        self.assertEqual(filter_books([a,b,c], query='other ada'), [b])
        self.assertEqual(filter_books([a,b,c], filters={'format': 'ebook', 'pages': 'long', 'rating': '5'}), [a])
        self.assertEqual(filter_books([a,b,c], filters={'rating': '0', 'pages': 'unknown'}), [c])
        self.assertEqual(filter_books([a,b,c], filters={'loan_due': 'overdue', 'author': 'B'}), [b])
        self.assertEqual(filter_books([b,c,a], sort_by='sort_rating'), [a,b,c])
        self.assertEqual(filter_books([b,c,a], sort_by='sort_pages'), [a,b,c])
        self.assertEqual(filter_books([a,c,b], sort_by='sort_due')[0], b)

    def test_csv_preview_duplicates_and_invalid_rows(self):
        self.add('Existing')
        self.write_csv([('Existing','İpek',''), ('New','A',''), ('New','A',''), ('Bad','B','123'), ('','C','')])
        accepted, issues = preview_catalog(self.path, self.db.get_all_books())
        self.assertEqual([b['title'] for _,b in accepted], ['New'])
        self.assertEqual(len(issues), 4)
        self.assertEqual(len(self.db.get_all_books()), 1)
        self.assertEqual(self.db.import_catalog(self.path, accepted), 1)
        self.assertEqual(len(self.db.get_all_books()), 2)
        self.assertEqual(preview_catalog(self.path, self.db.get_all_books())[0], [])

    def test_csv_changed_after_preview_rejected(self):
        self.write_csv([('First','A','')])
        accepted, _ = preview_catalog(self.path, [])
        self.write_csv([('Different','B','')])
        with self.assertRaises(ValueError):
            self.db.import_catalog(self.path, accepted)
        self.assertEqual(self.db.get_all_books(), [])

    def test_csv_round_trip_and_spreadsheet_escaping(self):
        book = {'title': '=FORMULA()', 'author': 'İpek', 'summary': 'Satır 1\nSatır 2', 'review': "'Literal", 'rating': 4,
                'ownership': 'borrowed_in', 'loan': {'person': 'Ada', 'due_date': '2099-12-31'},
                'reading_status': 'read', 'reading': {'format': 'ebook', 'total_pages': 150}}
        export_catalog(self.path, [book])
        with self.path.open(encoding='utf-8-sig', newline='') as stream:
            row = next(csv.DictReader(stream))
        self.assertTrue(row['title'].startswith("'="))
        accepted, issues = preview_catalog(self.path, [])
        self.assertEqual(issues, [])
        imported = accepted[0][1]
        for key in ('title', 'author', 'summary', 'review', 'rating', 'ownership', 'reading_status'):
            self.assertEqual(imported[key], book[key])
        self.assertEqual(imported['reading']['sessions'], [])
        self.assertEqual(loan_of(imported)['due_date'], '2099-12-31')

    def test_semicolon_csv_and_literal_apostrophe(self):
        self.path.write_text("title;author\n'Quoted;Ada\n", encoding='utf-8-sig')
        accepted, issues = preview_catalog(self.path, [])
        self.assertEqual(issues, [])
        self.assertEqual(accepted[0][1]['title'], "'Quoted")

    def test_csv_invalid_header(self):
        self.write_csv([('First', 'A')], header=('title', 'title'))
        with self.assertRaises(ValueError):
            preview_catalog(self.path, [])
