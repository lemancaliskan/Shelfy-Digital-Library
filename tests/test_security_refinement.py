"""Security refinement: synthetic records, local temporary paths and mocked networking."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import threading
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from backup_manager import make_backup, restore_backup, restore_json_backup
from data_manager import JSONManager, download_cover_file
from filesystem_security import checked_path
from refinement_tools import unused_covers, quarantine_covers
from safe_json import parse_json, read_json, MAX_DEPTH
from tooltip_security import safe_tooltip
import cover_security as security


class PrivacyRefinementTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        with patch('data_manager.get_base_path', return_value=str(self.root/'library')):
            self.db = JSONManager()
        self.db.add_book('Example', 'Writer', '', None, '', '', '', '', True, 'unread')
        self.primary = Path(self.db.db_path)
        self.before = self.primary.read_bytes()

    def test_invalid_metadata_rejected(self):
        for field, value in [('author', {}), ('title', []), ('publisher', 4), ('language', {}),
                             ('category', []), ('summary', []), ('series', {}), ('year', []),
                             ('isbn', {}), ('reading_status', {}), ('rating', True),
                             ('owned', 'false'), ('series_number', -1), ('queue_position', []),
                             ('tags', ['ok', {}])]:
            with self.subTest(field=field):
                data = self.db._load_data()
                data['books'][0][field] = value
                with self.assertRaises(ValueError):
                    self.db.replace_from_backup(data)
                self.assertEqual(self.primary.read_bytes(), self.before)

    def test_invalid_deleted_record_rejected(self):
        data = self.db._load_data()
        book = data['books'].pop()
        book['author'] = {'bad': True}
        data['deleted_batches'] = [[{'book':book,'index':0}]]
        with self.assertRaises(ValueError):
            self.db.replace_from_backup(data)
        self.assertEqual(self.primary.read_bytes(), self.before)

    def test_invalid_journal_rejected(self):
        for value in ([{'text':{}}], [{'text':'Q','page':{}}], [{'text':'Q','favorite':'yes'}], [{} , 8]):
            data = self.db._load_data()
            data['books'][0]['quotes'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.db.replace_from_backup(data)
        self.assertEqual(self.primary.read_bytes(), self.before)

    def test_invalid_reading_session_rejected(self):
        for extra in ({'completed': 'false'}, {'format': []}, {'started_on': 0},
                      {'page_log':[{'date':'2020-01-01','delta':1000001}]}):
            data = self.db._load_data()
            data['books'][0]['reading'] = {'sessions':[dict(page=0, **extra)]}
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.db.replace_from_backup(data)
        self.assertEqual(self.primary.read_bytes(), self.before)

    def test_invalid_goal_rejected(self):
        for goal in ({'2025-13': 1}, {'2025': 'ten'}, {'2025': True}, {'2025': -1}):
            data = self.db._load_data()
            data['reading_goals'] = goal
            with self.subTest(goal=goal), self.assertRaises(ValueError):
                self.db.replace_from_backup(data)
        self.assertEqual(self.primary.read_bytes(), self.before)

    def test_legacy_journal_and_unknown_fields_preserved(self):
        data = self.db._load_data()
        data['books'][0].update(year=None, isbn=12345, notes='Legacy note', quotes=['old', {'text':'new','page':'5','extra':{'a':[1]}}])
        data['future_extension'] = {'opaque':[True, 7, 'Türkçe']}
        self.db.replace_from_backup(data)
        self.assertEqual(self.db._load_data(), data)

    def test_invalid_json_restore_nonmutating(self):
        source = self.root/'bad.json'
        data = self.db._load_data()
        data['books'][0]['author'] = {}
        source.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(ValueError):
            restore_json_backup(self.db, source)
        self.assertEqual(self.primary.read_bytes(), self.before)

    def test_invalid_zip_restore_even_with_matching_checksum(self):
        data = self.db._load_data()
        data['books'][0]['category'] = []
        raw = json.dumps(data).encode()
        source = self.root/'bad.zip'
        manifest = {'format':1,'files':{'library.json':hashlib.sha256(raw).hexdigest()},'missing_covers':[]}
        with zipfile.ZipFile(source, 'w') as z:
            z.writestr('library.json',raw)
            z.writestr('manifest.json',json.dumps(manifest))
        with self.assertRaises(ValueError):
            restore_backup(self.db, source)
        self.assertEqual(self.primary.read_bytes(), self.before)

    def test_parser_duplicate_and_nonfinite_numbers(self):
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1e9999}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_json(raw)

    def test_invalid_unicode_rejected(self):
        for raw in (br'{"x":"\ud800"}', br'{"\udfff":1}'):
            with self.assertRaises(ValueError):
                parse_json(raw)

    def test_parser_depth_limit(self):
        with self.assertRaises(ValueError):
            parse_json(b'['*(MAX_DEPTH+3)+b'0'+b']'*(MAX_DEPTH+3))

    def test_reader_size_limit_and_bom(self):
        path = self.root/'bom.json'
        path.write_bytes(b'\xef\xbb\xbf{"a":1}')
        self.assertEqual(read_json(path), {'a':1})
        with self.assertRaises(ValueError):
            read_json(path,limit=4)

    def test_cleanup_duplicate_keys_preserves_files(self):
        recovery = self.primary.with_name('library.json.extra.bak')
        recovery.write_bytes(b'{"books":[],"books":[]}')
        cover = Path(self.db.covers_folder)/'12345678-1234-1234-1234-123456789abc-12345678.png'
        cover.write_bytes(b'opaque')
        with self.assertRaises(ValueError):
            quarantine_covers(self.db,[cover])
        self.assertTrue(cover.exists())

    def test_cleanup_bounded_reader(self):
        recovery = self.primary.with_name('library.json.extra.bak')
        recovery.write_bytes(b'{}')
        with patch('refinement_tools.read_json',side_effect=ValueError('oversized')) as reader:
            with self.assertRaises(ValueError):
                unused_covers(self.db)
            self.assertTrue(reader.called)

    def test_reparse_point_ancestor_rejected(self):
        real = Path.lstat
        parent = self.primary.parent
        def fake(path, *args, **kwargs):
            info = real(path, *args, **kwargs)
            if path == parent:
                return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
            return info
        with patch.object(Path, 'lstat', fake):
            with self.assertRaises(ValueError):
                checked_path(self.primary,kind='file')
            with self.assertRaises(ValueError):
                make_backup(self.db,self.root/'new.zip')
            with self.assertRaises(ValueError):
                unused_covers(self.db)
        self.assertFalse((self.root/'new.zip').exists())

    def test_reparse_backup_destination_rejected(self):
        destination = self.root/'linked.zip'
        destination.write_bytes(b'original')
        real = Path.lstat
        def fake(path, *args, **kwargs):
            info = real(path, *args, **kwargs)
            if path == destination:
                return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
            return info
        with patch.object(Path,'lstat',fake), self.assertRaises(ValueError):
            make_backup(self.db,destination)
        self.assertEqual(destination.read_bytes(),b'original')

    def test_network_and_device_paths_rejected_before_io(self):
        with patch.object(Path,'lstat') as check:
            for path in ('//host/share/x',r'\\?\C:\x',r'C:\x:stream'):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    checked_path(path,kind='file')
            check.assert_not_called()

    def test_tooltip_escapes_html_and_preserves_simple_text(self):
        self.assertEqual(safe_tooltip('Normal title'), 'Normal title')
        self.assertEqual(safe_tooltip('<img src="file:///demo">\nA & B'),
                         '<span>&lt;img src=&quot;file:///demo&quot;&gt;<br/>A &amp; B</span>')

    def test_deadline_does_not_publish_late_bytes(self):
        release, finished = threading.Event(), threading.Event()
        output = io.BytesIO()
        def slow(url, buffer, **kwargs):
            try:
                release.wait(2)
                buffer.write(b'late bytes')
            finally:
                finished.set()
        try:
            with patch.object(security,'NETWORK_TIMEOUT',0.03), patch.object(security,'_fetch_cover',slow):
                with self.assertRaises(TimeoutError):
                    security.fetch_cover('https://example.com/a',output,user_agent='Test')
                self.assertEqual(output.getvalue(),b'')
                release.set()
                self.assertTrue(finished.wait(2))
                self.assertEqual(output.getvalue(),b'')
        finally:
            release.set()

    def test_download_slots_are_bounded(self):
        with patch.object(security,'_DOWNLOAD_SLOTS',threading.BoundedSemaphore(1)):
            security._DOWNLOAD_SLOTS.acquire()
            try:
                with patch.object(security,'_fetch_cover') as worker, self.assertRaises(TimeoutError):
                    security.fetch_cover('https://example.com/a',io.BytesIO(),user_agent='Test')
                worker.assert_not_called()
            finally:
                security._DOWNLOAD_SLOTS.release()

    def test_timeout_removes_temporary_cover(self):
        before = set(Path(self.db.covers_folder).iterdir())
        with patch('data_manager.fetch_cover',side_effect=TimeoutError('timeout')):
            with self.assertRaises(TimeoutError):
                download_cover_file('https://example.com/a',self.db.covers_folder,'example')
        self.assertEqual(set(Path(self.db.covers_folder).iterdir()),before)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class TooltipQtTests(unittest.TestCase):
    def test_untrusted_tooltip_remains_literal_in_qt(self):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QTextDocument
        from modern_ui import ElidedLabel
        app = QApplication.instance() or QApplication([])
        original = '<img src="file:///demo"> & ordinary title'
        label = ElidedLabel(original)
        doc = QTextDocument()
        doc.setHtml(label.toolTip())
        self.assertEqual(doc.toPlainText(), original)
        self.assertEqual(label.full_text, original)
        self.assertNotIn('<img', label.toolTip())
        label.deleteLater()


if __name__ == '__main__':
    unittest.main()
