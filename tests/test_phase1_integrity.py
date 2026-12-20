"""Phase 1 failure injection; all libraries and covers are synthetic and temporary."""
import errno
from benchmarks.phase2_fixture import png_cover
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from backup_manager import automatic_backup, make_backup, read_backup, restore_backup, restore_json_backup
from data_manager import JSONManager
from refinement_tools import backup_snapshot


class Phase1IntegrityTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        patch = mock.patch('data_manager.get_base_path', return_value=str(self.root))
        patch.start()
        self.addCleanup(patch.stop)
        self.db = JSONManager()
        self.primary = Path(self.db.db_path)
        self.covers = Path(self.db.covers_folder)
        self.source = self.root / 'source.png'
        self.source.write_bytes(png_cover(4, 16, 24))

    def add(self, title='First', cover=None, **kwargs):
        self.db.add_book(title, 'Author', '', '', '', '', '', '', True, 'unread',
                         cover_path=str(cover) if cover else None, **kwargs)
        return self.db.get_all_books()[-1]['id']

    def test_json_only_recovery_prevents_empty_initialization(self):
        self.add()
        folder = self.primary.parent / 'backups'
        folder.mkdir()
        recovery = folder / 'before-restore-20260101-120000-12345678.json'
        recovery.write_bytes(self.primary.read_bytes())
        self.primary.unlink()
        Path(str(self.primary) + '.bak').unlink()
        reopened = JSONManager()
        self.assertFalse(self.primary.exists())
        with self.assertRaises(FileNotFoundError):
            reopened.get_all_books()
        restore_json_backup(reopened, recovery)
        self.assertEqual(reopened.get_all_books()[0]['title'], 'First')

    def test_retention_counts_good_archives_not_corrupt_ones(self):
        self.add()
        now = datetime(2026, 1, 1, 12)
        good = automatic_backup(self.db, keep=2, now=now)
        bad = automatic_backup(self.db, keep=2, now=now + timedelta(days=1))
        bad.write_bytes(b'not a zip')
        new = automatic_backup(self.db, keep=2, now=now + timedelta(days=2))
        self.assertTrue(good.exists())
        self.assertTrue(new.exists())
        self.assertFalse(bad.exists())
        quarantined = list(bad.parent.glob(bad.name + '.*.unverified'))
        self.assertEqual(len(quarantined), 1)
        self.assertEqual(quarantined[0].read_bytes(), b'not a zip')
        for archive in (good, new):
            self.assertEqual(len(read_backup(self.db, archive, None)[0]['books']), 1)

    def test_retention_keeps_temporarily_unreadable_archive(self):
        self.add()
        now = datetime(2026, 1, 1, 12)
        old = automatic_backup(self.db, keep=1, now=now)
        original = read_backup
        def denied(db, source, stage):
            if Path(source) == old:
                raise PermissionError(errno.EACCES, 'simulated permission denial')
            return original(db, source, stage)
        with mock.patch('backup_manager.read_backup', side_effect=denied):
            new = automatic_backup(self.db, keep=1, now=now + timedelta(days=1))
        self.assertTrue(old.exists())
        self.assertTrue(new.exists())

    def test_failed_cover_add_and_edit_remove_only_new_file(self):
        ident = self.add(cover=self.source)
        before = self.primary.read_bytes()
        original = list(self.covers.iterdir())
        original_replace = os.replace
        def fail_primary(src, dst):
            if Path(dst) == self.primary:
                raise OSError(errno.ENOSPC, 'simulated disk full')
            return original_replace(src, dst)
        with mock.patch('os.replace', side_effect=fail_primary):
            with self.assertRaises(OSError):
                self.add('Second', cover=self.source)
            with self.assertRaises(OSError):
                self.db.update_book(ident, {'cover': str(self.source), 'title':'Changed'})
        self.assertEqual(self.primary.read_bytes(), before)
        self.assertEqual(list(self.covers.iterdir()), original)
        self.assertEqual(original[0].read_bytes(), self.source.read_bytes())
        self.assertFalse(list(self.primary.parent.glob('*.tmp')))
        self.assertFalse(list(self.covers.glob('*.tmp')))

    def test_invalid_metadata_does_not_create_cover(self):
        with self.assertRaises(ValueError):
            self.add(cover=self.source, ownership='invalid')
        self.assertEqual(list(self.covers.iterdir()), [])
        self.assertEqual(self.db.get_all_books(), [])

    def test_legacy_path_like_id_cannot_escape_cover_folder(self):
        old = {'schema_version':5, 'books':[{'id':'../../escaped','title':'Legacy'}]}
        self.primary.write_text(json.dumps(old), encoding='utf-8')
        self.db.update_book('../../escaped', {'cover': str(self.source)})
        book = self.db.get_books_for_display()[0]
        self.assertEqual(book['id'], '../../escaped')
        self.assertEqual(Path(book['cover']).parent, self.covers)
        self.assertEqual(Path(book['cover']).read_bytes(), self.source.read_bytes())
        self.assertFalse(list(self.root.glob('escaped-*.png')))

    def test_invalid_cover_reference_rejected_without_overwrite(self):
        for invalid in ({'file':'x'}, 42, 'data/covers/..'):
            raw = json.dumps({'books':[{'id':'a','cover':invalid}]}).encode()
            self.primary.write_bytes(raw)
            with self.assertRaises(ValueError):
                self.db.get_all_books()
            self.assertEqual(self.primary.read_bytes(), raw)

    def test_nonstandard_json_constants_rejected(self):
        self.primary.write_bytes(b'{"books":[],"extra":NaN}')
        with self.assertRaises(ValueError):
            self.db.get_all_books()
        self.assertEqual(self.primary.read_bytes(), b'{"books":[],"extra":NaN}')

    def test_restore_primary_failure_keeps_library_and_covers(self):
        ident = self.add(cover=self.source)
        archive = self.root / 'old.zip'
        make_backup(self.db, archive)
        previous_cover = Path(self.db.get_books_for_display()[0]['cover'])
        previous_cover.write_bytes(b'conflicting bytes')
        self.db.update_book(ident, {'title':'Current'})
        before = self.primary.read_bytes()
        cover_bytes = {p.name:p.read_bytes() for p in self.covers.iterdir()}
        original_replace = os.replace
        def fail_primary(src, dst):
            if Path(dst) == self.primary:
                raise PermissionError(errno.EACCES, 'simulated locked file')
            return original_replace(src, dst)
        with mock.patch('os.replace', side_effect=fail_primary):
            with self.assertRaises(PermissionError):
                restore_backup(self.db, archive)
        self.assertEqual(self.primary.read_bytes(), before)
        self.assertEqual({p.name:p.read_bytes() for p in self.covers.iterdir()}, cover_bytes)
        self.assertEqual(self.db.get_all_books()[0]['title'], 'Current')
        recovery = list((self.primary.parent/'backups').glob('before-restore-*.zip'))
        self.assertEqual(len(recovery), 1)
        self.assertEqual(read_backup(self.db, recovery[0], None)[0]['books'][0]['title'], 'Current')

    def test_background_snapshot_survives_add_edit_delete_and_cover_change(self):
        first = self.add(cover=self.source)
        second = self.add('Second', cover=self.source)
        snapshot = backup_snapshot(self.db)
        old = snapshot._load_data()
        old_cover = Path(self.db.get_books_for_display()[0]['cover'])
        started, resume = threading.Event(), threading.Event()
        original = snapshot._load_data
        def paused():
            started.set()
            if not resume.wait(5):
                raise TimeoutError('test synchronization failed')
            return original()
        snapshot._load_data = paused
        replacement = self.root/'replacement.png'
        replacement.write_bytes(png_cover(5, 16, 24))
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(automatic_backup, snapshot, now=datetime(2026,1,1,12))
            try:
                self.assertTrue(started.wait(5))
                self.add('Third')
                self.db.update_book(first, {'title':'Edited', 'cover':str(replacement)})
                self.db.delete_book(second)
            finally:
                resume.set()
            archive = future.result(timeout=5)
        data, missing = read_backup(self.db, archive, None)
        self.assertEqual(data, old)
        self.assertEqual(missing, [])
        self.assertEqual(old_cover.read_bytes(), self.source.read_bytes())
        self.assertEqual([b['title'] for b in self.db.get_all_books()], ['Edited','Third'])
        self.assertEqual(self.db.get_deleted_books()[0]['id'], second)

    def test_actual_363_fixture_roundtrip_keeps_all_fields(self):
        # Generated by the supplied 3.6.3 JSONManager; page-log date fixed for repeatability.
        fixture = Path(__file__).parent / 'fixtures' / 'library_3_6_3.json'
        raw = fixture.read_bytes()
        original = json.loads(raw)
        self.primary.write_bytes(raw)
        reopened = JSONManager()
        self.assertEqual(reopened._load_data(), original)
        self.assertEqual(self.primary.read_bytes(), raw)
        ident = original['books'][0]['id']
        self.assertTrue(reopened.update_book(ident, {'title':'Updated in 3.7.0'}))
        expected = json.loads(raw)
        expected['books'][0]['title'] = 'Updated in 3.7.0'
        self.assertEqual(reopened._load_data(), expected)
        self.assertEqual(Path(str(self.primary) + '.bak').read_bytes(), raw)
        archive = self.root / 'migration.zip'
        make_backup(reopened, archive)
        self.assertEqual(read_backup(reopened, archive, None)[0], expected)
        reopened.forget_deleted([original['deleted_batches'][0][0]['book']['id']])
        restore_backup(reopened, archive)
        self.assertEqual(reopened._load_data(), expected)
        self.assertTrue(reopened.undo_delete())
        self.assertEqual(reopened.get_all_books()[1], original['deleted_batches'][0][0]['book'])
