"""Offline catalog and optional isolated Qt integration checks."""
import ast
from copy import deepcopy
import importlib.util
from pathlib import Path
from string import Formatter
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless
import translations as t


class LocalizationTests(TestCase):
    def tearDown(self):
        t.set_language('TR')

    def test_language_order_and_core_catalogs(self):
        self.assertEqual(t.LANGUAGE_CODES, ('TR','EN','BG','RU','KO','JA','ES','PT','IT','DE','FR','ZH'))
        self.assertEqual(len(t.language_options()), 12)
        base = t._catalog('BG')
        for code in t.LANGUAGE_CODES[2:]:
            catalog = t._catalog(code)
            self.assertEqual(set(catalog['keys']), set(t.LANG_EN), code)
            self.assertEqual(set(catalog['phrases']), set(base['phrases']), code)
            self.assertEqual(set(catalog['pairs']), set(base['pairs']), code)
            t.set_language(code)
            self.assertTrue(t.get_text('app_title'))
            self.assertNotEqual(t.translate('Ayarlar', 'Settings'), 'Settings')
            self.assertNotEqual(t.translate('Kütüphanem','My library'), 'My library')
            self.assertTrue(all(isinstance(v,str) and v.strip() for values in catalog.values() for v in values.values()))

    def test_placeholders(self):
        def fields(s):
            return sorted(field for _,field,_,_ in Formatter().parse(s) if field is not None)
        for code in t.LANGUAGE_CODES[2:]:
            c=t._catalog(code)
            for key,value in c['keys'].items():
                self.assertEqual(fields(t.LANG_EN[key]),fields(value),(code,key))
            for key,value in c['phrases'].items():
                self.assertEqual(fields(key),fields(value),(code,key))
            t.set_language(code)
            self.assertIn('3',t.format_book_count(3))
            self.assertIn('Demo {title}',t.translate_format('Sıradaki kayıtlı kitap: {0}','Next recorded book: {0}','Demo {title}'))

    def test_unchanged_tr_en_and_fallback(self):
        t.set_language('TR'); self.assertEqual(t.translate('Kütüphanem','My library'),'Kütüphanem')
        t.set_language('EN'); self.assertEqual(t.translate('Kütüphanem','My library'),'My library')
        t.set_language('JA'); self.assertEqual(t.translate('TEST_TR','TEST_EN'),'TEST_EN')
        t.set_language('invalid'); self.assertEqual(t.get_language(),'TR')

    def test_direct_ui_literals_and_format_templates(self):
        root=Path(t.__file__).parent
        exceptions={'J F M A M J J A S O N D','January February March April May June July August September October November December'}
        for p in root.glob('*.py'):
            for node in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
                if not isinstance(node,ast.Call) or len(node.args)<2: continue
                if getattr(node.func,'id',getattr(node.func,'attr','')) not in ('tx','txf','localized_label','localized_button','localized_check','add_tab'): continue
                if not all(isinstance(a,ast.Constant) and isinstance(a.value,str) for a in node.args[:2]): continue
                tr,en=(a.value for a in node.args[:2])
                if en in exceptions: continue
                for code in t.LANGUAGE_CODES[2:]:
                    c=t._catalog(code)
                    self.assertTrue(en in c['phrases'] or tr+'\x1f'+en in c['pairs'],(p.name,node.lineno,code,en))


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class LocalizationQtTests(TestCase):
    def test_live_language_switch_and_record_integrity(self):
        with mock.patch.dict('os.environ', {'QT_QPA_PLATFORM':'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            app=QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings=QSettings(str(Path(folder)/'settings.ini'),QSettings.IniFormat)
                settings.setValue('automatic_backup',False)
                with mock.patch('data_manager.get_base_path',return_value=folder), mock.patch('shelfy_app.QSettings',return_value=settings):
                    w=App()
                    try:
                        w.db.add_book('Demo {title}', 'Demo Author', '', None, '', '', '', 'TR', True, 'unread')
                        w.refresh(); before=deepcopy(w.db.get_all_books())
                        self.assertEqual([w.settings_page.language.itemData(i) for i in range(w.settings_page.language.count())],list(t.LANGUAGE_CODES))
                        for code in t.LANGUAGE_CODES:
                            w.change_language(code); app.processEvents()
                            self.assertEqual(t.get_language(),code)
                            self.assertEqual(w.settings_page.language.currentData(),code)
                            self.assertEqual(w.lang_btn.text(),code)
                            self.assertEqual(w.db.get_all_books(),before)
                            self.assertEqual(w.settings_btn.text(),t.translate('Ayarlar','Settings'))
                        w.change_language('TR')
                    finally:
                        w.close(); app.processEvents(); t.set_language('TR')
