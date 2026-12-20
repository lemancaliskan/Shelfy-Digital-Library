"""Regression checks for 3.6.1; use only synthetic files in a temp directory."""
from pathlib import Path
from benchmarks.phase2_fixture import png_cover
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from data_manager import JSONManager, filter_books
from backup_manager import make_backup, read_backup
from refinement_tools import adjacent_book, backup_snapshot, tag_choices, unused_covers, quarantine_covers


class RefinementToolsTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        patch = mock.patch('data_manager.get_base_path', return_value=self.temp.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.db = JSONManager()

    def add(self, title, **details):
        self.db.add_book(title, 'Author', '', None, '', 'Novel', '', 'EN', True, 'unread', **details)
        return self.db.get_all_books()[-1]

    def test_tag_filter_exact_canonical_match_and_combine(self):
        a = self.add('First', tags=['Gizem', 'Aşk'])
        b = self.add('Second', tags=['gizem'])
        self.add('Other', tags=['Gizemli'])
        books = self.db.get_all_books()
        self.assertEqual(tag_choices(books), ['Aşk', 'Gizem', 'Gizemli'])
        self.assertEqual([x['id'] for x in filter_books(books, filters={'tag':'GİZEM'})], [b['id'], a['id']])
        self.assertEqual([x['id'] for x in filter_books(books, filters={'tag':'Gizem'}, query='first')], [a['id']])
        self.assertEqual([x['id'] for x in filter_books(books, scope=('smart','T'), smart_rules={'tag':'Gizem'})], [b['id'], a['id']])

    def test_adjacent_book_boundaries_and_absent(self):
        a, b, c = [self.add(x) for x in 'ABC']
        self.assertEqual(adjacent_book([a,b,c],b['id'],-1),a)
        self.assertEqual(adjacent_book([a,b,c],b['id'],1),c)
        self.assertIsNone(adjacent_book([a,b,c],c['id'],1))
        self.assertIsNone(adjacent_book([a,b,c],a['id'],-1))
        self.assertIsNone(adjacent_book([a,b,c],'missing',1))

    def test_snapshot_stays_independent_of_later_edits(self):
        book = self.add('Before')
        snapshot = backup_snapshot(self.db)
        self.db.update_book(book['id'], {'title':'After'})
        zip_path = Path(self.temp.name)/'snapshot.zip'
        make_backup(snapshot, zip_path)
        data, missing = read_backup(self.db, zip_path, None)
        self.assertEqual(data['books'][0]['title'],'Before')
        self.assertEqual(self.db.get_all_books()[0]['title'],'After')
        self.assertEqual(missing, [])

    def test_cleanup_preserves_live_deleted_recovery_and_unknown_files(self):
        source = Path(self.temp.name)/'sample.png'
        source.write_bytes(png_cover(7, 16, 24))
        a = self.add('Live', cover_path=str(source))
        b = self.add('Deleted', cover_path=str(source))
        self.db.delete_book(b['id'])
        folder = Path(self.db.covers_folder)
        orphan = folder/'12345678-1234-1234-1234-123456789abc-1234abcd.png'
        orphan.write_bytes(b'orphan')
        unknown = folder/'personal.png'
        unknown.write_bytes(b'unknown')
        self.assertEqual(unused_covers(self.db),[orphan])
        target, count = quarantine_covers(self.db,[orphan, unknown, Path(a['cover'])])
        self.assertEqual(count,1)
        self.assertEqual((target/orphan.name).read_bytes(),b'orphan')
        self.assertFalse(orphan.exists())
        for p in (unknown, folder/Path(a['cover']).name, folder/Path(b['cover']).name):
            self.assertTrue(p.exists())

    def test_cleanup_preserves_previous_json_cover_and_fails_closed(self):
        source = Path(self.temp.name)/'sample.png'
        source.write_bytes(png_cover(8, 16, 24))
        a = self.add('Book', cover_path=str(source))
        previous = Path(self.db.covers_folder)/Path(a['cover']).name
        self.db.update_book(a['id'], {'cover':'default'})
        self.assertNotIn(previous, unused_covers(self.db))
        (Path(self.db.data_folder)/'library.json.pre-test.bak').write_text('broken',encoding='utf-8')
        with self.assertRaises(ValueError):
            unused_covers(self.db)
        self.assertTrue(previous.exists())
