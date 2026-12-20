"""Reproducible, offline core benchmark. All records are fictional and temporary.
Run from the project root: python benchmarks/benchmark_library.py
No GUI, network, or access to an existing library.
"""
import json
import statistics
import sys
import time
import tracemalloc
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from data_manager import JSONManager, filter_books
from library_tools import discovery
from backup_manager import make_backup, read_backup


def measure(operation, repeats=3):
    values = []
    for _ in range(repeats):
        started = time.perf_counter()
        operation()
        values.append((time.perf_counter() - started)*1000)
    return round(statistics.median(values), 2)


def run():
    rows = []
    for n in (100, 500, 1000, 5000, 10000):
        books = [{'id': str(i), 'title': f'İstanbul {i}', 'author': f'Demo author {i%50}',
                  'category':'Fiction' if i%2 else 'History', 'language':'English',
                  'reading_status': ('unread','in_progress','read')[i%3], 'cover':'default',
                  'lists': [], 'notes':[{'text':'Gökyüzü · fictional sample'}], 'tags':['Demo']}
                 for i in range(n)]
        with TemporaryDirectory() as folder, patch('data_manager.get_base_path', return_value=folder):
            db = JSONManager()
            db._save_data({'books': books, 'custom_lists': []})
            archive = Path(folder)/'benchmark.zip'
            def cold_load():
                db._cache = None
                return db.get_all_books()
            def refresh_data():
                db.get_books_for_display(); db.get_smart_collections(); db.last_deletion()
            def query():
                return filter_books(books, query='istanbul demo gokyuzu', filters={'category':'Fiction'}, sort_by='sort_az')
            def quick():
                return discovery(books, [], [], 'istanbul demo', limit=100)
            assert len(query()) == n//2
            assert len(quick()) == min(n,100)
            row = {'books':n, 'cold_load_ms':measure(cold_load), 'refresh_data_ms':measure(refresh_data),
                   'filtered_search_ms':measure(query), 'quick_search_ms':measure(quick),
                   'backup_ms':measure(lambda:make_backup(db,archive),2),
                   'verify_backup_ms':measure(lambda:read_backup(db,archive,None),2)}
            tracemalloc.start()
            try:
                refresh_data(); query(); quick()
                row['python_peak_mib'] = round(tracemalloc.get_traced_memory()[1]/1024**2, 2)
            finally:
                tracemalloc.stop()
            rows.append(row)
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    run()
