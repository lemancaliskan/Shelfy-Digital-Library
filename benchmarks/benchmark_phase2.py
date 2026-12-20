"""Extended core benchmark: decoded JSON, search hit/miss and real PNG archives."""
import argparse
import json
import platform
import sys
import tracemalloc
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from data_manager import JSONManager, filter_books
from library_tools import discovery
from backup_manager import make_backup, read_backup
from benchmark_library import measure
from phase2_fixture import seed


def run(sizes, cover_count, repeats):
    rows = []
    for n in sizes:
        with TemporaryDirectory(prefix='shelfy-core-bench-') as folder, patch('data_manager.get_base_path', return_value=folder):
            db = JSONManager()
            covers = seed(db, n, cover_count)
            books = db.get_all_books()
            archive = Path(folder) / 'benchmark.zip'
            def cold():
                db._cache = None
                return db.get_all_books()
            def refresh():
                db.get_books_for_display(); db.get_smart_collections(); db.last_deletion()
            def filtered():
                return filter_books(books, query='istanbul demo gokyuzu', filters={'category':'Fiction'}, sort_by='sort_az')
            def quick(query):
                return discovery(books, [], [], query, limit=100)
            def missing():
                return filter_books(books, query='zznoresultzz')
            late = f'unique-{n-1:06d}'
            assert len(filtered()) == n // 2 and not missing()
            assert len(quick('istanbul demo')) == min(n, 100)
            assert not quick('zznoresultzz') and len(quick(late)) == 1
            assert quick(late)[0][-1] == str(n-1)
            row = {'books': n, 'distinct_png_files': covers,
                   'cover_bytes': sum(p.stat().st_size for p in Path(db.covers_folder).iterdir()),
                   'uncached_json_load_ms': measure(cold, repeats),
                   'refresh_data_ms': measure(refresh, repeats),
                   'filtered_hit_ms': measure(filtered, repeats),
                   'filtered_miss_ms': measure(missing, repeats),
                   'quick_first_100_ms': measure(lambda: quick('istanbul demo'), repeats),
                   'quick_last_book_ms': measure(lambda: quick(late), repeats),
                   'quick_miss_ms': measure(lambda: quick('zznoresultzz'), repeats),
                   'backup_ms': measure(lambda: make_backup(db, archive), repeats),
                   'verify_backup_ms': measure(lambda: read_backup(db, archive, None), repeats),
                   'archive_bytes': archive.stat().st_size}
            restored, missing_covers = read_backup(db, archive, None)
            assert len(restored['books']) == n
            # read_backup returns missing cover names, not a manifest.
            assert not missing_covers
            tracemalloc.start()
            try:
                refresh(); filtered(); missing(); quick(late)
                row['python_operation_peak_mib'] = round(tracemalloc.get_traced_memory()[1]/1024**2, 2)
            finally:
                tracemalloc.stop()
            rows.append(row)
    return {'python': platform.python_version(), 'platform': platform.platform(), 'repeats': repeats,
            'notes': 'Uncached JSON means process cache cleared, not OS disk cache. PNGs are synthetic, shared across records if covers < books. Python peak excludes Qt/native memory.', 'results': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--books', type=int, nargs='+', default=[100, 500, 1000, 5000, 10000])
    parser.add_argument('--covers', type=int, default=128)
    parser.add_argument('--repeats', type=int, default=3)
    args = parser.parse_args()
    if min(args.books) < 1 or args.covers < 0 or args.repeats < 1:
        parser.error('positive book/repeat counts and nonnegative cover count required')
    print(json.dumps(run(args.books, args.covers, args.repeats), ensure_ascii=False, indent=2))
