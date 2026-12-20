"""Offline security regressions. All data, images and network replies are synthetic."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import stat
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, MagicMock
import zipfile

import backup_manager as backup
import cover_security as security
from benchmarks.phase2_fixture import png_cover
from data_manager import JSONManager, download_cover_file


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        with patch('data_manager.get_base_path', return_value=self.temp.name):
            self.db = JSONManager()
        self.source = self.root / 'input.png'
        self.source.write_bytes(png_cover(9, 24, 36))

    def add(self, path):
        self.db.add_book('Demo', 'Author', '', '', '', '', '', '', True, 'unread', cover_path=str(path))

    def test_https_url_rules(self):
        for url in ('http://example.com/a.png', 'file:///tmp/a.png', 'https://user:secret@example.com/a',
                    'https://example.com:8443/a', 'https://localhost/a', 'https://foo.local/a',
                    'https://example.com\\@other.example/a', 'https://example.com/a\n'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                security.parse_https(url)
        self.assertEqual(security.parse_https('HTTPS://Example.COM/a.png')[1], 'example.com')

    def test_private_special_and_mapped_addresses_rejected(self):
        for address in ('127.0.0.1', '0.0.0.0', '10.0.0.1', '172.16.0.1', '192.168.1.2', '169.254.169.254',
                        '100.64.0.1', '224.0.0.1', '::1', 'fc00::1', 'fe80::1', '::ffff:127.0.0.1', '64:ff9b::7f00:1'):
            with self.subTest(address=address), self.assertRaises(ValueError):
                security.public_ip(address)
        self.assertEqual(security.public_ip('8.8.8.8'), '8.8.8.8')

    def test_mixed_dns_results_fail_closed(self):
        replies = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, 443)) for ip in ('8.8.8.8', '127.0.0.1')]
        with patch('cover_security.socket.getaddrinfo', return_value=replies), self.assertRaises(ValueError):
            security.resolve_public('example.com')

    def test_connection_uses_checked_ip_and_tls_hostname(self):
        with patch('cover_security.socket.create_connection') as dial, patch('cover_security.ssl.create_default_context') as context:
            conn = security.PublicHTTPSConnection('example.com', '8.8.8.8', 5)
            conn.connect()
            dial.assert_called_once_with(('8.8.8.8', 443), timeout=5)
            context.return_value.wrap_socket.assert_called_once_with(dial.return_value, server_hostname='example.com')

    def test_redirect_revalidated_before_connection(self):
        reply = MagicMock(status=302)
        reply.__enter__.return_value = reply
        reply.getheader.return_value = 'http://example.com/a'
        with patch('cover_security.resolve_public', return_value=['8.8.8.8']) as dns, patch('cover_security.PublicHTTPSConnection') as connect:
            connect.return_value.getresponse.return_value = reply
            with self.assertRaises(ValueError):
                security.fetch_cover('https://example.com/a', io.BytesIO(), user_agent='Test')
            dns.assert_called_once_with('example.com')
            connect.assert_called_once()
            connect.return_value.close.assert_called_once()

    def test_redirect_to_private_dns_fails_closed(self):
        reply = MagicMock(status=302)
        reply.__enter__.return_value = reply
        reply.getheader.return_value = 'https://other.example/a'
        with patch('cover_security.resolve_public', side_effect=[['8.8.8.8'], ValueError('Private')]), patch('cover_security.PublicHTTPSConnection') as connect:
            connect.return_value.getresponse.return_value = reply
            with self.assertRaises(ValueError):
                security.fetch_cover('https://example.com/a', io.BytesIO(), user_agent='Test')
            connect.assert_called_once()

    def test_offline_mode_stops_before_dns(self):
        with patch.dict(os.environ, SHELFY_OFFLINE='1'), patch('cover_security.resolve_public') as dns:
            with self.assertRaises(ValueError):
                security.fetch_cover('https://example.com/a', io.BytesIO(), user_agent='Test')
            dns.assert_not_called()

    def test_stream_size_limit_and_download_temp_cleanup(self):
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.getheader.side_effect = lambda name, default=None: default
        response.read1.side_effect = [b'x'*6, b'y'*6, b'']
        with patch('cover_security.MAX_COVER_BYTES', 10), patch('cover_security.resolve_public', return_value=['8.8.8.8']), patch('cover_security.PublicHTTPSConnection') as connect:
            connect.return_value.getresponse.return_value = response
            with self.assertRaises(ValueError):
                download_cover_file('https://example.com/a', self.db.covers_folder, 'id')
        self.assertEqual(list(Path(self.db.covers_folder).iterdir()), [])

    def test_successful_bounded_mock_download(self):
        payload = self.source.read_bytes()
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.getheader.side_effect = lambda name, default=None: str(len(payload)) if name == 'Content-Length' else default
        response.read1.side_effect = [payload, b'']
        with patch('cover_security.resolve_public', return_value=['8.8.8.8']), patch('cover_security.PublicHTTPSConnection') as connect:
            connect.return_value.getresponse.return_value = response
            path = Path(download_cover_file('https://example.com/a', self.db.covers_folder, 'id'))
        self.assertEqual(path.suffix, '.png')
        self.assertEqual(path.read_bytes(), payload)

    def test_unc_device_and_stream_paths_rejected_without_stat(self):
        for path in ('//server/share/a.png', r'\\server\share\a.png', r'\\?\C:\a.png', 'C:relative.png', 'file:///a.png', 'file.png:alternate'):
            with self.subTest(path=path), patch('cover_security.Path.lstat') as stat_call, self.assertRaises(ValueError):
                security.local_cover_path(path)
            stat_call.assert_not_called()

    def test_disguised_svg_and_invalid_local_cover_do_not_mutate(self):
        self.add(self.source)
        before = Path(self.db.db_path).read_bytes()
        files = set(Path(self.db.covers_folder).iterdir())
        bad = self.root/'fake.png'
        bad.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg"/>')
        with self.assertRaises(ValueError):
            self.add(bad)
        with self.assertRaises(ValueError):
            self.db.update_book(self.db.get_all_books()[0]['id'], {'cover':str(bad)})
        self.assertEqual(Path(self.db.db_path).read_bytes(), before)
        self.assertEqual(set(Path(self.db.covers_folder).iterdir()), files)

    def test_local_size_and_pixel_bounds(self):
        # Real valid signature but an implausibly large declared image.
        bad = self.root/'large.png'
        bad.write_bytes(b'\x89PNG\r\n\x1a\n' + struct.pack('>I4sII',13,b'IHDR',100000,100000) + b'\0'*12)
        with self.assertRaises(ValueError):
            security.validate_raster(bad)
        with self.assertRaises(ValueError):
            security.validate_raster(self.source, limit=8)
        with self.assertRaises(ValueError):
            security.bounded_copy(io.BytesIO(b'abcde'), io.BytesIO(), limit=4)

    def test_local_format_uses_signature_not_extension(self):
        path = self.root/'misnamed.jpg'
        path.write_bytes(self.source.read_bytes())
        self.add(path)
        cover = Path(self.db.get_books_for_display()[0]['cover'])
        self.assertEqual(cover.suffix, '.png')
        self.assertEqual(cover.read_bytes(), path.read_bytes())

    def test_duplicate_json_keys_fail_without_overwrite(self):
        primary = Path(self.db.db_path)
        raw = b'{"books":[],"books":[]}'
        primary.write_bytes(raw)
        with self.assertRaises(ValueError):
            self.db.validate_storage()
        with self.assertRaises(ValueError):
            self.add(self.source)
        self.assertEqual(primary.read_bytes(), raw)

    def _archive(self, *, cover_info=None, payload=b'', manifest_override=None, compression=zipfile.ZIP_DEFLATED):
        data = {'books': [{'id':'demo','cover':'data/covers/demo.png'}] if cover_info else []}
        raw = json.dumps(data).encode()
        files = {'library.json': hashlib.sha256(raw).hexdigest()}
        if cover_info:
            files[cover_info.filename] = hashlib.sha256(payload).hexdigest()
        dest = self.root/'archive.zip'
        with zipfile.ZipFile(dest, 'w', compression) as archive:
            archive.writestr('library.json', raw)
            if cover_info:
                archive.writestr(cover_info, payload)
            archive.writestr('manifest.json', manifest_override or json.dumps({'format':1,'files':files,'missing_covers':[]}))
        return dest

    def test_zip_symlink_and_unsupported_compression_rejected(self):
        link = zipfile.ZipInfo('covers/demo.png')
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for archive in (self._archive(cover_info=link, payload=b'elsewhere'),):
            with self.assertRaises(ValueError):
                backup.read_backup(self.db, archive, None)
        archive = self._archive(compression=zipfile.ZIP_BZIP2)
        with self.assertRaises(ValueError):
            backup.read_backup(self.db, archive, None)

    def test_zip_per_entry_limit_and_duplicate_manifest_rejected(self):
        entry = zipfile.ZipInfo('covers/demo.png')
        archive = self._archive(cover_info=entry, payload=b'12345')
        before = Path(self.db.db_path).read_bytes()
        with patch('backup_manager.MAX_LEGACY_COVER_BYTES', 4), self.assertRaises(ValueError):
            backup.restore_backup(self.db, archive)
        self.assertEqual(Path(self.db.db_path).read_bytes(), before)
        archive = self._archive(manifest_override='{"format":1,"format":1,"files":{}}')
        with self.assertRaises(ValueError):
            backup.read_backup(self.db, archive, None)

    def test_zip_directory_limit_before_zipfile_constructor(self):
        archive = self._archive()
        with patch('backup_manager.MAX_CENTRAL_DIRECTORY', 1), patch('backup_manager.zipfile.ZipFile') as parser:
            with self.assertRaises(ValueError):
                backup.read_backup(self.db, archive, None)
            parser.assert_not_called()

    def test_windows_reserved_names(self):
        for value in ('CONIN$.png', 'CONOUT$.png', 'COM¹.png', 'NUL .png', 'LPT².png'):
            with self.subTest(name=value), self.assertRaises(ValueError):
                backup.cover_name(value)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class SecurityQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_native_decoder_rejects_corrupt_raster(self):
        with TemporaryDirectory() as folder:
            bad = Path(folder)/'broken.png'
            bad.write_bytes(png_cover(1, 16, 24)[:33])
            with self.assertRaises(ValueError):
                security.validate_raster(bad)

    def test_display_uses_placeholder_for_disguised_svg(self):
        from PySide6.QtCore import QSize
        from book_card import cover_pixmap
        with TemporaryDirectory() as folder:
            bad = Path(folder)/'fake.png'
            bad.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"/>')
            book = {'title':'Demo','author':'Author','cover':str(bad)}
            size = QSize(80, 100)
            actual = cover_pixmap(book, size, 'Light')
            expected = cover_pixmap(dict(book, cover='default'), size, 'Light')
            self.assertFalse(actual.isNull())
            self.assertEqual(actual.toImage(), expected.toImage())
