"""Behavioral regressions for Phase 2; no flaky wall-clock thresholds."""
import copy
import json
import random
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from data_manager import JSONManager, filter_books
from library_features import canonical, search_key, isbn_key, tags_of, journal_entries
from collection_features import loan_of


class Phase2PerformanceTests(TestCase):
    def test_public_snapshots_detach_nested_and_unknown_fields(self):
        with TemporaryDirectory() as folder, mock.patch('data_manager.get_base_path', return_value=folder):
            db = JSONManager()
            book = {'id':'1', 'title':'İstanbul', 'cover':'one.png', 'lists':['L'],
                    'notes':[{'text':'original', 'extra':[1, {'flag': True}]}],
                    'quotes':[{'text':'quote'}], 'tags':['tag'],
                    'future_field':{'array':[None, 2.5, {'nested':['keep']}], 'boolean':False}}
            db._save_data({'books':[book], 'custom_lists':['L']})
            original = copy.deepcopy(db._snapshot())
            self.assertIsNone(db.validate_storage())
            detached = db.get_all_books()
            display = db.get_books_for_display()
            self.assertEqual(detached, original['books'])
            self.assertEqual(display[0]['cover'], str(Path(db.covers_folder)/'one.png'))
            detached[0]['notes'][0]['extra'][1]['flag'] = False
            display[0]['future_field']['array'][2]['nested'].clear()
            detached[0]['lists'].append('new')
            display[0]['quotes'][0]['text'] = 'modified'
            self.assertEqual(db._snapshot(), original)
            self.assertEqual(db.get_all_books(), original['books'])
            db.update_book('1', {'title':'Changed'})
            self.assertEqual(db.get_all_books()[0]['title'], 'Changed')
            external = json.loads(Path(db.db_path).read_text(encoding='utf-8'))
            external['books'][0]['title'] = 'External longer title'
            Path(db.db_path).write_text(json.dumps(external), encoding='utf-8')
            self.assertEqual(db.get_all_books()[0]['title'], 'External longer title')

    def test_validate_storage_fails_closed_on_corrupt_json(self):
        with TemporaryDirectory() as folder, mock.patch('data_manager.get_base_path', return_value=folder):
            db = JSONManager()
            db.validate_storage()
            Path(db.db_path).write_bytes(b'{broken')
            with self.assertRaises(ValueError):
                db.validate_storage()
            self.assertEqual(Path(db.db_path).read_bytes(), b'{broken')

    def test_normalization_matches_previous_algorithm(self):
        samples = ['', '  A\tB \r\n C', 'I İ ı i', 'İstanbul', 'École', 'Straße', 'ＡＢＣ', '한글', '東京', 'Русский', 'a\x1cb', 'A\u0301', 'ß' * 160]
        rng = random.Random(37)
        samples += [''.join(chr(rng.randrange(128)) for _ in range(40)) for _ in range(200)]
        for sample in samples:
            old = ''.join(c for c in unicodedata.normalize('NFKD', canonical(sample)) if not unicodedata.combining(c))
            self.assertEqual(search_key(sample), old)

    def test_query_matches_original_combined_haystack(self):
        fields = ('title','author','isbn','publisher','category','subcategory','language','summary','review','series','translator','edition')
        books = [
            {'id':'1','title':'İstanbul','author':'Émile','isbn':'978-1-2345-6789-0','publisher':'Presse','tags':['KÜLTÜR'],'notes':[{'text':'Gökyüzü'}], 'loan':{'person':'Ayşe'}},
            {'id':'2','title':'Straße','translator':'東京','quotes':['Legacy quoted phrase'], 'notes':'legacy string'},
            {'id':'3','title':'A','author':'B','series':'  Saga  ','tags':['  Tag '], 'summary':'x'*200+' end'},
            {'id':'4','title':'한글','edition':'１','review':'Russian Русский'},
            {'id':'5','title':'','author':None,'isbn':0,'notes':[], 'tags':[]},
        ]
        for query in ('istanbul emile', '9781234567890', 'ayse kultur gokyuzu', 'strasse 東京 legacy phrase', 'ab', 'a b', 'end saga', '한글 1', 'русскии', 'notfound', '  ', 'x'*129):
            terms = search_key(query.strip()).split()
            expected=[]
            for b in books:
                haystack = ' '.join(search_key(b.get(f)) for f in fields)
                haystack += ' ' + search_key(loan_of(b)['person']) + ' ' + isbn_key(b.get('isbn')).lower()
                haystack += ' ' + ' '.join(search_key(x) for x in tags_of(b))
                haystack += ' ' + ' '.join(search_key(e.get('text')) for _,_,e in journal_entries(b))
                if all(t in haystack for t in terms): expected.append(b)
            self.assertEqual(filter_books(books, query=query, sort_by='sort_oldest'), expected, query)
        self.assertEqual(filter_books(books, scope=('series','SAGA'), filters={'tag':'tag'}), [books[2]])

    def test_real_png_fixture_and_archive_roundtrip(self):
        from benchmarks.phase2_fixture import seed
        from backup_manager import make_backup, read_backup
        with TemporaryDirectory() as folder, mock.patch('data_manager.get_base_path', return_value=folder):
            db = JSONManager()
            self.assertEqual(seed(db, 5, 3), 3)
            covers = list(Path(db.covers_folder).glob('*.png'))
            self.assertEqual(len(covers), 3)
            for cover in covers:
                self.assertTrue(cover.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
            archive = Path(folder)/'benchmark.zip'
            self.assertEqual(make_backup(db, archive), [])
            data, missing = read_backup(db, archive, None)
            self.assertEqual(data['books'], db.get_all_books())
            self.assertEqual(missing, [])

    def test_prevalidated_startup_db_can_be_reused(self):
        import importlib.util
        if not importlib.util.find_spec('PySide6'):
            self.skipTest('PySide6 unavailable')
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        from shelfy_app import App
        from translations import get_language, set_language
        app = QApplication.instance() or QApplication([])
        previous = get_language()
        with TemporaryDirectory() as folder, mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.get_base_path', return_value=folder):
            db = JSONManager()
            db.add_book('Temporary title','Author','','','','','','',True,'unread')
            db.validate_storage()
            original = db.get_all_books()
            settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.IniFormat)
            settings.setValue('automatic_backup', False)
            settings.setValue('start_page', 'library')
            with mock.patch('shelfy_app.QSettings', return_value=settings), mock.patch('shelfy_app.JSONManager', side_effect=AssertionError('Unexpected second manager')):
                w = App(db=db)
                try:
                    self.assertIs(w.db, db)
                    self.assertEqual(w.db.get_all_books(), original)
                    self.assertEqual(len(w.results), 1)
                finally:
                    w.close(); app.processEvents(); set_language(previous)
