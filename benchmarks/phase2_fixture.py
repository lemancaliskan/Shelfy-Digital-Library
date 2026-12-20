"""Synthetic benchmark data. No network, third-party image tools or user files."""
import struct
import zlib
from pathlib import Path


def png_cover(index, width=360, height=540):
    """A valid, deterministic RGB PNG with a simple geometric pattern."""
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    a = bytes(((index * 37 + 50) % 256, (index * 59 + 80) % 256, (index * 79 + 120) % 256))
    b = bytes(255 - x for x in a)
    row1 = b'\0' + a * (width // 2) + b * (width - width // 2)
    row2 = b'\0' + b * (width // 2) + a * (width - width // 2)
    pixels = b''.join(row1 if (y // 30) % 2 else row2 for y in range(height))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(pixels, 3)) + chunk(b'IEND', b''))


def seed(db, count, cover_count):
    cover_count = min(count, cover_count)
    for i in range(cover_count):
        (Path(db.covers_folder) / f'benchmark-{i}.png').write_bytes(png_cover(i))
    books = [{'id': str(i), 'title': f'İstanbul unique-{i:06d}', 'author': f'Demo author {i % 50}',
              'category': 'Fiction' if i % 2 else 'History', 'language': 'English',
              'reading_status': ('unread', 'in_progress', 'read')[i % 3],
              'cover': f'benchmark-{i % cover_count}.png' if cover_count else 'default',
              'lists': [], 'notes': [{'text': 'Gökyüzü · fictional sample'}], 'tags': ['Demo']}
             for i in range(count)]
    db._save_data({'books': books, 'custom_lists': []})
    return cover_count
