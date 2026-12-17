import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from data_manager import JSONManager, filter_books


def write_bmp(path, color):
    # Minimal 1x1 24-bit BMP: four-byte padded BGR pixel row.
    pixel = bytes((*reversed(color), 0))
    header = struct.pack('<2sIHHI', b'BM', 58, 0, 0, 54)
    dib = struct.pack('<IiiHHIIiiII', 40, 1, 1, 1, 24, 0, 4, 0, 0, 0, 0)
    path.write_bytes(header + dib + pixel)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with patch('data_manager.get_base_path', return_value=self.temp.name): self.db = JSONManager()

    def add(self, title='Çalıkuşu', cover='default'):
        return self.db.add_book(
            title,
            'Reşat Nuri',
            '123',
            '1922',
            'Yayınevi',
            'Roman',
            'Klasik',
            'Türkçe',
            True,
            'unread',
            cover
        )

    def test_add_edit_delete(self):
        self.assertTrue(self.add())
        book = self.db.get_all_books()[0]
        self.assertTrue(self.db.update_book(book['id'], {'reading_status': 'read', 'is_favorite': True}))
        self.assertEqual(self.db.get_all_books()[0]['reading_status'], 'read')
        self.assertTrue(self.db.delete_book(book['id']))
        self.assertEqual(self.db.get_all_books(), [])

    def test_search_and_sort(self):
        self.add('Z')
        self.add('A')
        self.assertEqual(
            [b['title'] for b in filter_books(self.db.get_books_for_display(), sort_by='sort_az')],
            ['A', 'Z']
        )
        self.assertEqual(len(filter_books(self.db.get_books_for_display(), query='Reşat')), 2)

    def test_lists_and_favorites(self):
        self.add()
        book = self.db.get_all_books()[0]
        self.db.add_custom_list('Klasikler')
        self.db.update_book(book['id'], {'lists': ['Klasikler'], 'is_favorite': True})
        self.assertEqual(len(filter_books(self.db.get_books_for_display(), scope=('list', 'Klasikler'))), 1)
        self.assertEqual(len(filter_books(self.db.get_books_for_display(), scope=('favorites', ''))), 1)
        self.db.delete_custom_list('Klasikler')
        self.assertEqual(self.db.get_all_books()[0]['lists'], [])

    def test_backup(self):
        self.add()
        self.add('İkinci')
        backup = json.loads(Path(self.db.db_path+'.bak').read_text(encoding='utf8'))
        self.assertEqual(len(backup['books']), 1)

    def test_corruption_not_overwritten(self):
        Path(self.db.db_path).write_text('{invalid', encoding='utf8')
        self.assertRaises(json.JSONDecodeError, self.db.get_all_books)
        self.assertRaises(json.JSONDecodeError, self.add)
        self.assertEqual(Path(self.db.db_path).read_text(), '{invalid')

    def test_cover_portability(self):
        path = Path(self.temp.name)/'cover.bmp'
        write_bmp(path, (128, 0, 128))
        self.add(cover=str(path))
        b = self.db.get_all_books()[0]
        self.assertFalse(Path(b['cover']).is_absolute())
        resolved = self.db.get_books_for_display()[0]['cover']
        self.assertTrue(Path(resolved).exists())
        self.db.delete_book(b['id'])
        self.assertTrue(Path(resolved).exists())

    def test_edit_cover_preserves_backup(self):
        p = Path(self.temp.name)/'cover.bmp'
        write_bmp(p, (128, 0, 128))
        self.add(cover=str(p))
        b = self.db.get_books_for_display()[0]
        old = b['cover']
        write_bmp(p, (0, 128, 0))
        self.db.update_book(b['id'], {'cover': str(p)})
        new = self.db.get_books_for_display()[0]['cover']
        self.assertNotEqual(old, new)
        self.assertTrue(Path(old).exists())
        self.assertTrue(Path(new).exists())
if __name__ == '__main__':
    unittest.main()
