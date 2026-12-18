from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from data_manager import JSONManager
from library_health import audit_library, metadata_values, next_series_number, merge_metadata


class HealthTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        patch = mock.patch('data_manager.get_base_path', return_value=temp.name)
        patch.start(); self.addCleanup(patch.stop)
        self.db = JSONManager()

    def add(self, title, author, **kw):
        self.db.add_book(title, author, '9780141439518', None, '', 'Novel', 'Classic', '', True, 'unread', **kw)
        return self.db.get_all_books()[-1]['id']

    def test_readonly_audit(self):
        self.add('A', 'J.K. Rowling', series='S', series_number=1, tags=['Gizem'])
        self.add('B', 'J. K. Rowling', series='s', series_number=1, tags=['gizem'])
        self.add('C', '', series='S')
        self.db.set_series_length('S', 2)
        self.add('D', 'Other', series='S', series_number=4)
        before = Path(self.db.db_path).read_bytes()
        issues = audit_library(self.db.get_books_for_display(), self.db.get_series_lengths())
        kinds = {i['kind'] for i in issues}
        self.assertTrue({'cover','author_missing','number_missing','number_range','duplicate_isbn','duplicate_number','variant_author','variant_tag'} <= kinds)
        self.assertEqual(Path(self.db.db_path).read_bytes(), before)

    def test_merge_preserves_notes_and_retargets_rule(self):
        a = self.add('A','J.K. Rowling', notes=[{'text':'private'}], tags=['A','B'])
        b = self.add('B','J. K. Rowling', tags=['B'])
        self.db.save_smart_collection('Writer', {'author':'J.K. Rowling'})
        self.assertEqual(self.db.preview_metadata_merge('author','J.K. Rowling','J. K. Rowling'), (1,1))
        self.db.merge_metadata('author','J.K. Rowling','J. K. Rowling',expected=(1,1))
        self.assertEqual(self.db.get_smart_collections()[0]['rules']['author'],'J. K. Rowling')
        self.assertEqual(self.db.get_all_books()[0]['notes'],[{'text':'private'}])
        self.assertEqual(metadata_values(self.db.get_all_books(),'author'),[('J. K. Rowling',2)])
        self.db.save_smart_collection('Tag', {'tag':'A'})
        self.db.merge_metadata('tag','A','B')
        self.assertEqual(self.db.get_all_books()[0]['tags'],['B'])
        self.assertEqual(self.db.get_smart_collections()[-1]['rules']['tag'],'B')

    def test_invalid_and_stale_merge_are_nonmutating(self):
        self.add('A','Writer')
        before = Path(self.db.db_path).read_bytes()
        for args in [('author','Writer',''), ('title','A','B'), ('author','Missing','Writer')]:
            with self.assertRaises(ValueError): self.db.merge_metadata(*args)
        with self.assertRaises(ValueError): self.db.merge_metadata('author','Writer','New',expected=(2,0))
        self.assertEqual(Path(self.db.db_path).read_bytes(),before)

    def test_next_series_number_first_gap(self):
        self.add('A','Writer',series='Gölge',series_number=1)
        self.add('B','Writer',series='gölge',series_number=3)
        self.assertEqual(next_series_number(self.db.get_all_books(),'Gölge'),2)
        self.assertEqual(next_series_number(self.db.get_all_books(),'New'),1)
        self.assertEqual(next_series_number(self.db.get_all_books(),''),0)

    def test_deleted_records_untouched(self):
        a = self.add('A','Writer')
        b = self.add('B','Writer')
        self.db.delete_book(a)
        before = self.db.get_deleted_books()
        self.db.merge_metadata('author','Writer','New')
        self.assertEqual(self.db.get_deleted_books(), before)
        self.assertEqual(self.db.get_all_books()[0]['author'],'New')

    def test_reading_audit_reports_saved_mismatch_without_changes(self):
        b = {'id': 'legacy', 'title': 'Old', 'author': 'Writer', 'reading_status': 'read',
             'reading': {'total_pages': 450, 'sessions': [{'page': 0, 'completed': True}]}}
        from copy import deepcopy
        before = deepcopy(b)
        self.assertIn('reading_progress', {i['kind'] for i in audit_library([b])})
        self.assertEqual(b, before)
