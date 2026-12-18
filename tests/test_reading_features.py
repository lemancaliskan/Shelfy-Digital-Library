"""Reading history, migration, goals and statistics regression tests."""
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from data_manager import JSONManager
from reading_features import apply_reading, insights, progress_of, reading_of, normalize_date_input, date_value


class ReadingTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with mock.patch('data_manager.get_base_path', return_value=self.temp.name):
            self.db = JSONManager()

    def add(self, status='unread'):
        self.db.add_book('Book', 'Author', '', None, '', 'Novel', '', 'EN', True, status)
        return self.db.get_all_books()[-1]['id']

    def test_manual_date_formats_and_validation(self):
        for raw in ('2025-01-09', '09.01.2025', '09/01/2025', ' 9.1.2025 '):
            self.assertEqual(normalize_date_input(raw), '2025-01-09')
        self.assertEqual(normalize_date_input(''), '')
        invalid = normalize_date_input('31.02.2025')
        self.assertEqual(invalid, '31.02.2025')
        with self.assertRaises(ValueError):
            date_value(invalid)
        with self.assertRaises(ValueError):
            date_value(normalize_date_input('01.01.9999'))

    def test_old_read_book_has_no_fabricated_history(self):
        book_id = self.add('read')
        self.db.update_book(book_id, {'rating': 5})
        self.assertEqual(reading_of(self.db.get_all_books()[0])['sessions'], [])
        self.assertEqual(insights(self.db.get_all_books(), date.today().year)['completed'], 0)

    def test_progress_updates_status_and_finishes_at_total(self):
        book_id = self.add()
        self.db.update_book(book_id, {'reading_update': {'total_pages': 200, 'page': 50, 'format': 'ebook'}})
        book = self.db.get_all_books()[0]
        self.assertEqual(book['reading_status'], 'in_progress')
        self.assertEqual(progress_of(book), (50, 200, 25))
        self.db.update_book(book_id, {'reading_update': {'page': 200}})
        book = self.db.get_all_books()[0]
        self.assertEqual(book['reading_status'], 'read')
        self.assertEqual(book['reading']['sessions'][0]['finished_on'], date.today().isoformat())
        self.assertEqual(insights([book], date.today().year)['pages'], 200)

    def test_invalid_progress_preserves_file(self):
        book_id = self.add()
        before = Path(self.db.db_path).read_bytes()
        for edit in ({'total_pages': 20, 'page': 21}, {'page': -1}, {'format': 'bad'}, {'started_on': '9999-01-01'}):
            with self.assertRaises(ValueError):
                self.db.update_book(book_id, {'reading_update': edit})
            self.assertEqual(Path(self.db.db_path).read_bytes(), before)

    def test_reread_retains_completed_session(self):
        book = {'reading_status': 'unread'}
        book.update(apply_reading(book, {'reading_update': {'total_pages': 100, 'page': 100}}, today='2025-01-03'))
        book.update(apply_reading(book, {'reading_status': 'in_progress', 'reading_update': {'page': 0, 'reread': True}}, today='2025-02-01'))
        book.update(apply_reading(book, {'reading_update': {'page': 100}}, today='2025-02-10'))
        self.assertEqual(len(reading_of(book)['sessions']), 2)
        self.assertEqual(insights([book], 2025)['completed'], 2)
        self.assertEqual(insights([book], 2025, 2)['pages'], 100)
        self.assertEqual(insights([book], 2025)['monthly'][:2], [1, 1])

    def test_page_corrections_do_not_double_count(self):
        book = {'reading_status': 'unread'}
        for day, page in [('2025-01-01', 100), ('2025-01-02', 60), ('2025-01-03', 100)]:
            book.update(apply_reading(book, {'reading_update': {'total_pages': 200, 'page': page}}, today=day))
        self.assertEqual(insights([book], 2025, 1)['pages'], 100)
        self.assertEqual(insights([book], 2025)['completed'], 0)

    def test_bulk_status_and_undo_preserve_history(self):
        book_id = self.add()
        self.db.bulk_update([book_id], status='read')
        self.db.bulk_update([book_id], status='in_progress')
        before = self.db.get_all_books()
        self.assertEqual(len(before[0]['reading']['sessions']), 2)
        self.db.delete_book(book_id)
        self.db.undo_delete()
        self.assertEqual(self.db.get_all_books(), before)

    def test_schema_two_backup_and_goal_persistence(self):
        path = Path(self.db.db_path)
        old = {'schema_version': 2, 'books': [{'id': 'a', 'title': 'Old', 'rating': 4}], 'custom_lists': [], 'custom': 'kept'}
        path.write_text(json.dumps(old))
        self.db.save_reading_goal('2026', 20)
        self.db.save_reading_goal('2026-01', 2)
        self.assertEqual(json.loads(Path(str(path)+'.pre-3.3.bak').read_text()), old)
        self.assertEqual(self.db.get_reading_goals(), {'2026': 20, '2026-01': 2})
        self.assertEqual(json.loads(path.read_text())['custom'], 'kept')
        self.assertEqual(self.db.get_all_books(), old['books'])
        self.db.save_reading_goal('2026-01', 0)
        self.assertEqual(self.db.get_reading_goals(), {'2026': 20})
        with self.assertRaises(ValueError):
            self.db.save_reading_goal('2026-13', 3)

    def test_audiobook_can_have_unknown_pages(self):
        book_id = self.add()
        self.db.update_book(book_id, {'reading_status': 'in_progress', 'reading_update': {'format': 'audio'}})
        book = self.db.get_all_books()[0]
        self.assertEqual(progress_of(book), (0, 0, None))
        self.assertEqual(reading_of(book)['format'], 'audio')

    def test_explicit_historical_completion_and_rating(self):
        book_id = self.add('read')
        self.db.update_book(book_id, {'rating': 4, 'reading_update': {'started_on': '2025-01-01', 'finished_on': '2025-01-05'}})
        stats = insights(self.db.get_all_books(), 2025, 1)
        self.assertEqual(stats['completed'], 1)
        self.assertEqual(stats['average_rating'], 4)
        self.assertEqual(stats['categories'], [('Novel', 1)])
        self.assertEqual(stats['authors'], [('Author', 1)])
        self.assertEqual(stats['pages'], 0)

    def test_reversed_dates_rejected(self):
        with self.assertRaises(ValueError):
            apply_reading({'reading_status': 'read'}, {'reading_update': {'started_on': '2025-02-02', 'finished_on': '2025-01-01'}})

    def test_legacy_read_display_is_complete_without_mutating_history(self):
        from copy import deepcopy
        from reading_features import all_time_insights, progress_issue
        b = {'reading_status': 'read', 'reading': {'total_pages': 450, 'sessions': []}}
        before = deepcopy(b)
        self.assertEqual(progress_of(b), (450, 450, 100))
        self.assertFalse(progress_issue(b))  # no historical session is not an error
        self.assertEqual(apply_reading(b, {'reading_update': {}}), {})
        self.assertEqual(b, before)
        self.assertEqual(all_time_insights([b]), {'completed': 1, 'undated': 1, 'pages': 0})
        self.assertEqual(insights([b], 2026)['completed'], 0)

    def test_unknown_total_completed_display_without_inventing_pages(self):
        from copy import deepcopy
        from reading_features import all_time_insights, recorded_progress
        for page in (0, 20):
            b = {'reading_status': 'read', 'reading': {'total_pages': 0, 'sessions':
                 [{'page': page, 'completed': True}] if page else []}}
            before = deepcopy(b)
            self.assertEqual(progress_of(b), (page, 0, 100))
            self.assertEqual(recorded_progress(b), (page, 0))
            self.assertEqual(all_time_insights([b])['pages'], 0)
            self.assertEqual(b, before)
            for status in ('unread', 'in_progress'):
                self.assertEqual(progress_of(dict(b, reading_status=status)), (page, 0, None))

    def test_mark_read_sets_counter_but_only_logged_pages_count(self):
        b = {'reading_status': 'unread'}
        b.update(apply_reading(b, {'reading_update': {'total_pages': 450, 'page': 120}}, today='2025-01-01'))
        b.update(apply_reading(b, {'reading_status': 'read'}, today='2025-02-01'))
        self.assertEqual(progress_of(b), (450, 450, 100))
        self.assertEqual(reading_of(b)['sessions'][-1]['page'], 450)
        self.assertEqual(insights([b], 2025, 2)['pages'], 0)
        self.assertEqual(insights([b], 2025)['pages'], 120)
        self.assertEqual(insights([b], 2025, 2)['completed'], 1)
        b.update(apply_reading(b, {'reading_update': {'total_pages': 500}}, today='2025-03-01'))
        self.assertEqual(progress_of(b), (500, 500, 100))
        self.assertEqual(insights([b], 2025)['pages'], 120)

    def test_reconcile_preserves_dated_and_undated_history(self):
        from copy import deepcopy
        from reading_features import all_time_insights, progress_issue
        b = {'reading_status': 'read', 'reading': {'total_pages': 479, 'sessions': [
            {'page': 30, 'total_pages': 479, 'completed': True, 'started_on': '2025-01-01',
             'finished_on': '2025-01-02', 'page_log': [{'date': '2025-01-01', 'delta': 30}]}]}}
        for finish in ('2025-01-02', ''):
            b['reading']['sessions'][0].update(page=30, finished_on=finish)
            before = deepcopy(b)
            self.assertTrue(progress_issue(b))
            b.update(apply_reading(b, {'reading_update': {'reconcile': True}}, today='2025-02-01'))
            self.assertFalse(progress_issue(b))
            self.assertEqual(insights([b], 2025), insights([before], 2025))
            self.assertEqual(all_time_insights([b]), all_time_insights([before]))
            before['reading']['sessions'][0]['page'] = 479
            self.assertEqual(b, before)

    def test_explicit_reset_keeps_prior_page_log_and_completion_history(self):
        b = {'reading_status': 'unread'}
        b.update(apply_reading(b, {'reading_update': {'total_pages': 450, 'page': 60}}, today='2025-01-01'))
        b.update(apply_reading(b, {'reading_status': 'unread'}, today='2025-02-01'))
        self.assertEqual(progress_of(b), (0, 450, 0))
        self.assertEqual(b['reading_status'], 'unread')
        self.assertEqual(insights([b], 2025)['pages'], 60)
        self.assertEqual(insights([b], 2025, 2)['pages'], 0)
        b.update(apply_reading(b, {'reading_status': 'in_progress'}, today='2025-03-01'))
        b.update(apply_reading(b, {'reading_update': {'page': 450}}, today='2025-03-02'))
        b.update(apply_reading(b, {'reading_status': 'in_progress'}, today='2025-04-01'))
        self.assertEqual(progress_of(b), (0, 450, 0))
        self.assertEqual(insights([b], 2025)['completed'], 1)
        self.assertEqual(insights([b], 2025)['pages'], 510)
