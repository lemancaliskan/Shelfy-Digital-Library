"""Measure real Shelfy widgets on an isolated synthetic library, never user data.
Run in the normal Windows Qt platform for useful paint/layout measurements.
This is an in-process benchmark, not a process launch or FPS benchmark.
"""
import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from phase2_fixture import seed


def rss_mib():
    """Current process resident/working-set memory, including Qt/native memory."""
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
                'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
                'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage')]
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        psapi = ctypes.WinDLL('psapi', use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        info = Counters(); info.cb = ctypes.sizeof(info)
        if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(info), info.cb):
            return round(info.WorkingSetSize / 1024**2, 2)
    elif sys.platform.startswith('linux'):
        for line in Path('/proc/self/status').read_text().splitlines():
            if line.startswith('VmRSS:'):
                return round(int(line.split()[1]) / 1024, 2)
    return None


def run(sizes, covers, repeats, stress_cycles=0, intelligence=False):
    from PySide6.QtCore import QSettings, QCoreApplication, QEvent, qVersion
    from PySide6.QtGui import QPixmapCache
    from PySide6.QtWidgets import QApplication
    from shelfy_app import App, application_icon
    from book_details import BookDetails
    from data_manager import JSONManager
    from translations import get_language, set_language

    qt = QApplication.instance() or QApplication([])
    qt.setStyle('Fusion'); qt.setApplicationName('Shelfy Benchmark')
    qt.setWindowIcon(application_icon()); qt.setQuitOnLastWindowClosed(False)
    previous_language = get_language()
    results = []

    def settle(widget=None):
        qt.processEvents()
        if widget is not None:
            widget.repaint()
        qt.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        qt.processEvents()

    def measure(action, widget, prepare=None):
        times = []
        for _ in range(repeats):
            if prepare:
                prepare(); settle(widget)
            start = time.perf_counter()
            action(); settle(widget)
            times.append((time.perf_counter() - start) * 1000)
        return round(statistics.median(times), 2)

    try:
        for n in sizes:
            with TemporaryDirectory(prefix='shelfy-gui-bench-') as folder, patch('data_manager.get_base_path', return_value=folder), patch('shelfy_app.get_base_path', return_value=folder):
                db = JSONManager(); count = seed(db, n, covers)
                settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                for key, value in {'automatic_backup':False, 'theme':'Light', 'language':'TR', 'animations':False, 'start_page':'library', 'view':'grid'}.items():
                    settings.setValue(key, value)
                row = {'books':n, 'distinct_png_files':count}
                QPixmapCache.clear(); settle()
                row['rss_before_window_mib'] = rss_mib()
                with patch('shelfy_app.QSettings', return_value=settings):
                    w = None
                    try:
                        start = time.perf_counter()
                        w = App(); w.resize(1240, 720); w.show(); settle(w)
                        w.resize_timer.stop(); w.reflow(); settle(w)
                        row['window_create_show_layout_ms'] = round((time.perf_counter()-start)*1000, 2)
                        assert len(w.results) == n
                        def view(name):
                            w.set_view(name)
                            w.resize_timer.stop(); w.reflow()
                        def query(text):
                            w.search.setText(text)
                            w.search_timer.stop(); w.refresh()
                            w.resize_timer.stop(); w.reflow()
                        row['grid_refresh_ms'] = measure(lambda: query(''), w)
                        row['table_switch_ms'] = measure(lambda: view('table'), w, lambda: view('grid'))
                        row['shelf_switch_ms'] = measure(lambda: view('shelf'), w, lambda: view('grid'))
                        view('grid'); settle(w)
                        row['filtered_hit_render_ms'] = measure(lambda: query('istanbul demo'), w, lambda: query(''))
                        assert len(w.results) == n
                        row['no_result_render_ms'] = measure(lambda: query('zznoresultzz'), w, lambda: query(''))
                        assert not w.results
                        row['last_book_render_ms'] = measure(lambda: query(f'unique-{n-1:06d}'), w, lambda: query(''))
                        assert len(w.results) == 1 and w.results[0]['id'] == str(n-1)
                        query(''); settle(w)
                        if n > 48:
                            def next_page():
                                w.change_page(1); w.resize_timer.stop(); w.reflow()
                            def first_page():
                                w.page = 0; w.render(); w.resize_timer.stop(); w.reflow()
                            row['next_grid_page_ms'] = measure(next_page, w, first_page)
                            assert w.page == 1
                        row['home_navigation_ms'] = measure(w.open_home, w, lambda: w.select_scope('all'))
                        w.select_scope('all'); settle(w)
                        def detail():
                            dlg = BookDetails(w, w.shown[0])
                            dlg.show(); settle(dlg); dlg.done(0); dlg.deleteLater()
                        row['detail_create_show_close_ms'] = measure(detail, w)
                        row['rss_after_workflows_mib'] = rss_mib()
                        if intelligence:
                            from library_intelligence_ui import IntelligenceDialog
                            from modern_ui import set_combo
                            from library_health import audit_library
                            before = Path(w.db.db_path).read_bytes()
                            anchor = w.db.get_books_for_display()[0]
                            def open_discovery():
                                dlg = IntelligenceDialog(w)
                                try:
                                    dlg.show(); settle(dlg)
                                finally:
                                    dlg.close(); dlg.deleteLater(); settle(w)
                            metrics = {'open_close_ms': measure(open_discovery, w)}
                            dlg = IntelligenceDialog(w, anchor)
                            try:
                                dlg.show(); settle(dlg)
                                for mode in ('next', 'earlier', 'series', 'profile', 'collections', 'related'):
                                    set_combo(dlg.mode, mode); settle(dlg)
                                    assert dlg.mode.currentData() == mode
                                    metrics[mode + '_refresh_ms'] = measure(dlg.refresh, dlg)
                                    assert dlg.tree.topLevelItemCount() <= dlg.PAGE_SIZE
                            finally:
                                dlg.close(); dlg.deleteLater(); settle(w)
                            books = w.db.get_books_for_display()
                            lengths = w.db.get_series_lengths()
                            metrics['health_audit_ms'] = measure(lambda: audit_library(books, lengths), w)
                            assert Path(w.db.db_path).read_bytes() == before
                            metrics['library_unchanged'] = True
                            metrics['rss_after_intelligence_mib'] = rss_mib()
                            row['intelligence'] = metrics
                        row['qt_pixmap_cache_limit_kib'] = QPixmapCache.cacheLimit()
                        assert len(w.db.get_all_books()) == n
                        if stress_cycles:
                            query(''); view('grid'); settle(w)
                            slots = tuple(w.cards)
                            samples = [{'cycle':0,'rss_mib':rss_mib(),'pool_slots':len(w._card_pool)}]
                            durations = []
                            for cycle in range(1, stress_cycles+1):
                                started = time.perf_counter()
                                if n > 48:
                                    w.change_page(1); settle(w)
                                    w.change_page(-1); settle(w)
                                query('zznoresultzz'); settle(w); assert not w.cards
                                query(f'unique-{n-1:06d}'); settle(w); assert len(w.cards) == 1
                                query(''); settle(w)
                                assert tuple(w.cards) == slots
                                assert len(w._card_pool) <= 48
                                assert [c.book['id'] for c in w.cards] == [b['id'] for b in w.shown]
                                assert w.grid.count() == len(w.cards)
                                durations.append((time.perf_counter()-started)*1000)
                                if cycle in {max(1,stress_cycles//2), stress_cycles}:
                                    samples.append({'cycle':cycle,'rss_mib':rss_mib(),'pool_slots':len(w._card_pool)})
                            row['reuse_stress'] = {'cycles':stress_cycles,'median_cycle_ms':round(statistics.median(durations),2),'samples':samples,'same_slots_reused':True}
                            assert len(w.db.get_all_books()) == n
                    finally:
                        if w is not None:
                            w.close(); w.deleteLater(); settle()
                        settings.sync()
                QPixmapCache.clear(); settle()
                results.append(row)
    finally:
        set_language(previous_language)
    return {'python':platform.python_version(), 'qt':qVersion(), 'platform':platform.platform(),
            'qt_platform':qt.platformName(), 'repeats':repeats,
            'notes':'Includes synchronous widget operations, event processing and repaint; excludes 180 ms typing debounce, external process startup and compositor presentation. RSS is sampled current working set, not peak. Synthetic PNGs may be shared by many records. Animations disabled.', 'results':results}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--books', type=int, nargs='+', default=[100, 1000, 10000])
    parser.add_argument('--covers', type=int, default=128)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--stress-cycles', type=int, default=0, help='Optional repeated search/page cycles after standard measurements')
    parser.add_argument('--intelligence', action='store_true', help='Also measure discovery and catalog health (read-only)')
    args = parser.parse_args()
    if min(args.books) < 1 or args.covers < 0 or args.repeats < 1 or args.stress_cycles < 0:
        parser.error('positive book/repeat counts and nonnegative cover/stress counts required')
    print(json.dumps(run(args.books, args.covers, args.repeats, args.stress_cycles, args.intelligence), ensure_ascii=False, indent=2))
