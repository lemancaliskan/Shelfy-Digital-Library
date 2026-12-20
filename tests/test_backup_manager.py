"""Library backup, restore, migration and snapshot regression tests."""
import json
from benchmarks.phase2_fixture import png_cover
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from backup_manager import make_backup, restore_backup, automatic_backup, restore_json_backup
from data_manager import JSONManager, get_base_path


class BackupTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        with mock.patch('data_manager.get_base_path', return_value=str(self.root)):
            self.db = JSONManager()
        self.archive = self.root / 'library.zip'

    def add(self, title='Book', cover=None):
        self.db.add_book(title, 'Author', '', '', '', '', '', '', True, 'unread', cover_path=cover, rating=4)
        return self.db.get_all_books()[-1]['id']

    def test_complete_restore_and_undo(self):
        cover = self.root / 'cover.png'
        cover.write_bytes(png_cover(1, 16, 24))
        ident = self.add(cover=str(cover))
        self.db.add_custom_list('My books')
        self.db.update_book(ident, {'lists': ['My books'], 'summary': 'Summary', 'review': 'Review'})
        self.db.save_reading_goal('2026', 20)
        self.db.delete_book(ident)
        self.assertEqual(make_backup(self.db, self.archive), [])
        self.add('Other')
        recovery, missing = restore_backup(self.db, self.archive)
        self.assertTrue(recovery.is_file())
        self.assertFalse(missing)
        self.assertEqual(self.db.get_reading_goals(), {'2026': 20})
        self.assertEqual(self.db.get_all_books(), [])
        self.assertTrue(self.db.undo_delete())
        book = self.db.get_books_for_display()[0]
        self.assertEqual(book['id'], ident)
        self.assertEqual(book['rating'], 4)
        self.assertEqual(book['review'], 'Review')
        self.assertEqual(book['lists'], ['My books'])
        self.assertEqual(Path(book['cover']).read_bytes(), png_cover(1, 16, 24))

    def test_cover_collision_preserves_existing_file(self):
        cover = self.root / 'cover.png'
        cover.write_bytes(png_cover(2, 16, 24))
        self.add(cover=str(cover))
        existing = Path(self.db.get_books_for_display()[0]['cover'])
        make_backup(self.db, self.archive)
        existing.write_bytes(b'changed')
        restore_backup(self.db, self.archive)
        restored = Path(self.db.get_books_for_display()[0]['cover'])
        self.assertNotEqual(existing, restored)
        self.assertEqual(existing.read_bytes(), b'changed')
        self.assertEqual(restored.read_bytes(), png_cover(2, 16, 24))

    def test_invalid_checksum_does_not_modify_library(self):
        self.add()
        make_backup(self.db, self.archive)
        before = Path(self.db.db_path).read_bytes()
        with zipfile.ZipFile(self.archive) as archive:
            contents = {name: archive.read(name) for name in archive.namelist()}
        data = json.loads(contents['library.json'])
        data['books'][0]['title'] = 'Tampered'
        contents['library.json'] = json.dumps(data).encode()
        with zipfile.ZipFile(self.archive, 'w') as archive:
            for name, value in contents.items():
                archive.writestr(name, value)
        with self.assertRaises(ValueError):
            restore_backup(self.db, self.archive)
        self.assertEqual(Path(self.db.db_path).read_bytes(), before)

    def test_traversal_rejected(self):
        make_backup(self.db, self.archive)
        with zipfile.ZipFile(self.archive, 'a') as archive:
            archive.writestr('covers/../../escaped.txt', 'bad')
        with self.assertRaises(ValueError):
            restore_backup(self.db, self.archive)
        self.assertFalse((self.root / 'escaped.txt').exists())

    def test_daily_retention_preserves_manual_backups(self):
        now = datetime(2025, 1, 1, 12)
        folder = Path(self.db.data_folder) / 'backups'
        folder.mkdir()
        manual = folder / 'manual.zip'
        make_backup(self.db, manual)
        first = automatic_backup(self.db, keep=2, now=now)
        self.assertIsNone(automatic_backup(self.db, keep=2, now=now))
        automatic_backup(self.db, keep=2, now=now+timedelta(days=1))
        automatic_backup(self.db, keep=2, now=now+timedelta(days=2))
        self.assertFalse(first.exists())
        self.assertTrue(manual.exists())
        self.assertEqual(len(list(folder.glob('auto-*.zip'))), 2)

    def test_recover_corrupt_json_from_zip(self):
        self.add()
        make_backup(self.db, self.archive)
        Path(self.db.db_path).write_bytes(b'{broken')
        recovery, _ = restore_backup(self.db, self.archive)
        self.assertEqual(recovery.read_bytes(), b'{broken')
        self.assertEqual(len(self.db.get_all_books()), 1)

    def test_missing_cover_reported(self):
        cover = self.root / 'cover.png'
        cover.write_bytes(png_cover(3, 16, 24))
        self.add(cover=str(cover))
        path = Path(self.db.get_books_for_display()[0]['cover'])
        path.unlink()
        self.assertEqual(make_backup(self.db, self.archive), [path.name])
        _, missing = restore_backup(self.db, self.archive)
        self.assertEqual(missing, [path.name])
        self.assertEqual(self.db.get_all_books()[0]['cover'], 'default')

    def test_cache_isolation_and_external_edit(self):
        self.add()
        books = self.db.get_all_books()
        books[0]['title'] = 'Unsaved'
        self.assertEqual(self.db.get_all_books()[0]['title'], 'Book')
        data = json.loads(Path(self.db.db_path).read_text())
        data['books'][0]['title'] = 'External change'
        Path(self.db.db_path).write_text(json.dumps(data))
        self.assertEqual(self.db.get_all_books()[0]['title'], 'External change')

    def test_restore_old_json_when_primary_missing(self):
        self.add('First')
        self.add('Second')
        backup = Path(self.db.db_path + '.bak')
        Path(self.db.db_path).unlink()
        with mock.patch('data_manager.get_base_path', return_value=str(self.root)):
            db = JSONManager()
        self.assertFalse(Path(db.db_path).exists())
        restore_json_backup(db, backup)
        self.assertEqual([b['title'] for b in db.get_all_books()], ['First'])

    def test_frozen_windows_storage(self):
        with mock.patch('data_manager.sys.platform', 'win32'), mock.patch('data_manager.sys.frozen', True, create=True), mock.patch.dict('os.environ', {'LOCALAPPDATA': str(self.root)}):
            self.assertEqual(Path(get_base_path()), self.root / 'Shelfy')

    def test_reject_backup_inside_covers(self):
        with self.assertRaises(ValueError):
            make_backup(self.db, Path(self.db.covers_folder) / 'bad.zip')
