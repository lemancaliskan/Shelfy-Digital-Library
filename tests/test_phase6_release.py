"""Cross-library recovery and strict release gate regressions."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from backup_manager import make_backup, read_backup, restore_backup, records
from benchmarks.phase2_fixture import png_cover
from data_manager import JSONManager
from library_intelligence import recommendations, related_books, reading_profile, collection_suggestions, earlier_unread, series_context
from library_health import audit_library
from release_validate import suite_passed, MIN_TESTS


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fixture = Path(__file__).parent / 'fixtures' / 'library_3_6_3.json'

    def manager(self, name):
        with mock.patch('data_manager.get_base_path', return_value=str(self.root / name)):
            return JSONManager()

    def test_legacy_catalog_portable_restore_with_active_and_deleted_pngs(self):
        source = self.manager('source')
        old = json.loads(self.fixture.read_text(encoding='utf-8'))
        old['release_test_unknown'] = {'unicode': ['Türkçe', '한국어', '日本語']}
        expected_covers = {}
        for i, book in enumerate(records(old)):
            filename = f'fixture-{i}.png'
            payload = png_cover(i, 64, 96)
            (Path(source.covers_folder) / filename).write_bytes(payload)
            book['cover'] = 'data/covers/' + filename
            expected_covers[filename] = payload
        raw = json.dumps(old, ensure_ascii=False).encode('utf-8')
        Path(source.db_path).write_bytes(raw)
        source = self.manager('source')
        self.assertEqual(source._load_data(), old)
        self.assertEqual(Path(source.db_path).read_bytes(), raw)
        archive = self.root / 'portable.zip'
        self.assertEqual(make_backup(source, archive), [])
        self.assertEqual(read_backup(source, archive, None), (old, []))
        dest = self.manager('destination')
        dest.add_book('Existing', 'Demo', '', '', '', '', '', '', True, 'unread')
        prior = dest._load_data()
        recovery, missing = restore_backup(dest, archive)
        self.assertEqual(missing, [])
        self.assertEqual(read_backup(dest, recovery, None)[0], prior)
        dest = self.manager('destination')
        self.assertEqual(dest._load_data(), old)
        for filename, payload in expected_covers.items():
            self.assertEqual((Path(dest.covers_folder) / filename).read_bytes(), payload)
        self.assertTrue(dest.undo_delete())
        reopened = self.manager('destination')
        self.assertEqual(len(reopened.get_all_books()), 2)
        self.assertEqual(reopened.get_all_books()[1], old['deleted_batches'][0][0]['book'])
        self.assertEqual(Path(source.db_path).read_bytes(), raw)

    def test_intelligence_and_health_are_read_only_after_legacy_restore(self):
        db = self.manager('analysis')
        Path(db.db_path).write_bytes(self.fixture.read_bytes())
        db = self.manager('analysis')
        books = db.get_books_for_display()
        before = copy.deepcopy(books)
        raw = Path(db.db_path).read_bytes()
        lengths = db.get_series_lengths()
        recommendations(books, lengths)
        related_books(books, books[0])
        reading_profile(books)
        collection_suggestions(books, db.get_smart_collections())
        earlier_unread(books)
        series_context(books, lengths)
        audit_library(books, lengths)
        self.assertEqual(books, before)
        self.assertEqual(Path(db.db_path).read_bytes(), raw)

    def test_gate_rejects_skipped_failed_and_expected_failure_tests(self):
        result = unittest.TestResult()
        result.testsRun = MIN_TESTS
        self.assertTrue(suite_passed(result))
        for attr in ('skipped', 'errors', 'failures', 'expectedFailures', 'unexpectedSuccesses'):
            with self.subTest(attr=attr):
                setattr(result, attr, [('example', 'reason')])
                self.assertFalse(suite_passed(result))
                setattr(result, attr, [])

    def test_gate_rejects_incomplete_discovery(self):
        result = unittest.TestResult()
        result.testsRun = MIN_TESTS - 1
        self.assertFalse(suite_passed(result))
        result.testsRun = MIN_TESTS
        self.assertTrue(suite_passed(result))
