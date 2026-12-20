"""Fault injection and locale regressions using fictional temporary data only."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from string import Formatter

import translations as t
from backup_manager import automatic_backup, make_backup, read_backup, restore_backup
from collection_features import export_catalog, preview_catalog
from data_manager import JSONManager, filter_books
from library_features import search_key, _cached_search_key
from library_tools import discovery
from reading_features import normalize_date_input


class DurabilityTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        with mock.patch('data_manager.get_base_path', return_value=str(self.root)):
            self.db = JSONManager()
        self.db.add_book('First', 'Demo', '', None, '', '', '', '', True, 'unread')
        self.db.add_book('Second', 'Demo', '', None, '', '', '', '', True, 'unread')

    def test_interrupted_snapshot_copy_preserves_primary_and_backup(self):
        primary = Path(self.db.db_path)
        backup = Path(str(primary) + '.bak')
        before = primary.read_bytes(), backup.read_bytes()
        def interrupted(source, target):
            Path(target).write_bytes(b'partial')
            raise OSError('simulated write failure')
        with mock.patch('atomic_io.shutil.copyfile', side_effect=interrupted):
            with self.assertRaises(OSError):
                self.db.add_book('Third', 'Demo', '', None, '', '', '', '', True, 'unread')
        self.assertEqual((primary.read_bytes(), backup.read_bytes()), before)
        self.assertEqual(list(primary.parent.glob('*.tmp')), [])
        self.assertEqual(len(self.db.get_all_books()), 2)

    def test_failure_replacing_primary_keeps_last_good_snapshot(self):
        import os
        original_replace = os.replace
        primary = Path(self.db.db_path)
        before = primary.read_bytes()
        def interrupted(source, target):
            if Path(target) == primary:
                raise OSError('simulated replace failure')
            return original_replace(source, target)
        with mock.patch('os.replace', side_effect=interrupted):
            with self.assertRaises(OSError):
                self.db.delete_book(self.db.get_all_books()[0]['id'])
        self.assertEqual(primary.read_bytes(), before)
        self.assertEqual(Path(str(primary) + '.bak').read_bytes(), before)
        self.assertEqual(len(self.db.get_all_books()), 2)

    def test_corrupt_daily_backup_is_replaced_without_losing_new_archive(self):
        now = datetime(2026, 1, 1, 12)
        first = automatic_backup(self.db, keep=1, now=now)
        first.write_bytes(b'broken')
        second = automatic_backup(self.db, keep=1, now=now)
        self.assertIsNotNone(second)
        self.assertTrue(second.exists())
        self.assertEqual(len(read_backup(self.db, second, None)[0]['books']), 2)
        self.assertFalse(first.exists())
        self.assertIsNone(automatic_backup(self.db, keep=1, now=now))

    def test_failed_archive_publication_preserves_existing_archive(self):
        archive = self.root / 'manual.zip'
        make_backup(self.db, archive)
        before = archive.read_bytes()
        with mock.patch('backup_manager.replace_synced', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                make_backup(self.db, archive)
        self.assertEqual(archive.read_bytes(), before)
        self.assertEqual(list(self.root.glob('*.tmp')), [])

    def test_failed_csv_publication_preserves_existing_export(self):
        path = self.root / 'books.csv'
        export_catalog(path, self.db.get_all_books())
        before = path.read_bytes()
        with mock.patch('collection_features.replace_synced', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                export_catalog(path, [])
        self.assertEqual(path.read_bytes(), before)
        rows, issues = preview_catalog(path, [])
        self.assertEqual(len(rows), 2)
        self.assertFalse(issues)

    def test_metadata_accessors_do_not_expose_cached_snapshot(self):
        self.db.add_custom_list('Demo collection')
        self.db.save_smart_collection('Unread', {'reading_status':'unread'})
        self.db.save_reading_goal('2026', 12)
        self.db.update_book(self.db.get_all_books()[0]['id'], {'series':'Demo series', 'series_number':1})
        self.db.set_series_length('Demo series', 2)
        self.db.get_custom_lists().clear()
        self.db.get_smart_collections()[0]['rules']['reading_status'] = 'read'
        self.db.get_reading_goals().clear()
        self.db.get_series_lengths().clear()
        self.assertEqual(self.db.get_custom_lists(), ['Demo collection'])
        self.assertEqual(self.db.get_smart_collections()[0]['rules']['reading_status'], 'unread')
        self.assertEqual(self.db.get_reading_goals(), {'2026':12})
        self.assertEqual(self.db.get_series_lengths(), {'demo series':2})

    def test_recovery_and_bulk_roundtrip(self):
        books = self.db.get_all_books()
        archive = self.root / 'manual.zip'
        make_backup(self.db, archive)
        self.db.delete_books([b['id'] for b in books])
        self.assertEqual(self.db.get_all_books(), [])
        restore_backup(self.db, archive)
        self.assertEqual(self.db.get_all_books(), books)


class LocalizationRefinementTests(TestCase):
    def tearDown(self):
        t.set_language('TR')

    def test_all_locale_dates_round_trip(self):
        for code in t.LANGUAGE_CODES:
            t.set_language(code)
            for iso in ('2025-01-09', '2024-02-29', '2099-12-31', '0001-01-02'):
                display = t.format_ui_date(iso)
                self.assertEqual(normalize_date_input(display), iso, code)
                self.assertEqual(len(display), len(t.date_placeholder()), code)
            self.assertEqual(t.format_ui_date(''), '')

    def test_integer_plural_examples(self):
        examples = {'TR': ('1 kitap','2 kitap','5 kitap'), 'EN': ('1 book','2 books','5 books'),
                    'BG': ('1 книга','2 книги','5 книги'), 'RU': ('1 книга','2 книги','5 книг'),
                    'DE': ('1 Buch','2 Bücher','5 Bücher'), 'FR': ('1 livre','2 livres','5 livres'),
                    'ES': ('1 libro','2 libros','5 libros'), 'PT': ('1 livro','2 livros','5 livros'),
                    'IT': ('1 libro','2 libri','5 libri'), 'KO': ('책 1권','책 2권','책 5권'),
                    'JA': ('1冊','2冊','5冊'), 'ZH': ('1 本书','2 本书','5 本书')}
        for code, expected in examples.items():
            t.set_language(code)
            self.assertEqual(tuple(t.format_book_count(i) for i in (1,2,5)), expected, code)
        t.set_language('RU')
        for n, word in ((0,'книг'), (11,'книг'),(12,'книг'),(21,'книга'),(22,'книги'),(111,'книг')):
            self.assertEqual(t.format_book_count(n),f'{n} {word}')

    def test_number_grouping(self):
        for code, expected in (('TR','12.345'), ('EN','12,345'), ('DE','12.345'), ('FR','12\u202f345'), ('RU','12\u00a0345'), ('JA','12,345')):
            t.set_language(code)
            self.assertEqual(t.format_ui_integer(12345), expected)

    def test_catalog_pair_placeholders(self):
        def fields(value):
            return sorted(field for _, field, _, _ in Formatter().parse(value) if field is not None)
        for code in t.LANGUAGE_CODES[2:]:
            for key, value in t._catalog(code)['pairs'].items():
                self.assertEqual(fields(key.split('\x1f', 1)[1]), fields(value), (code,key))


class PerformanceRefinementTests(TestCase):
    def test_large_library_search_and_filter(self):
        books = [{'id':str(i), 'title': f'İstanbul {i}', 'author':'Élan', 'category':'Roman' if i%2 else 'History', 'notes':[{'text':'Gökyüzü'}]} for i in range(10000)]
        found = filter_books(books, query='istanbul elan gokyuzu', filters={'category':'Roman'})
        self.assertEqual(len(found), 5000)
        self.assertEqual(found[0]['id'],'9999')
        self.assertEqual(books[0]['id'], '0')

    def test_bounded_normalization_cache(self):
        _cached_search_key.cache_clear()
        for i in range(5000):
            search_key('İstanbul '+str(i))
        self.assertLessEqual(_cached_search_key.cache_info().currsize, 4096)
        before = _cached_search_key.cache_info().currsize
        search_key('long journal text '*1000)
        self.assertEqual(_cached_search_key.cache_info().currsize, before)
        _cached_search_key.cache_clear()

    def test_discovery_limit_and_order(self):
        books = [{'id':str(i),'title':f'Book {i}', 'author':'Demo'} for i in range(200)]
        self.assertEqual([row[3] for row in discovery(books, [], [], 'book', limit=3)], ['0','1','2'])
        self.assertEqual(discovery(books, [], [], 'book', limit=0), [])
