"""Locale display, structural catalog checks, contrast and keyboard regressions."""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless
import translations as t
from localization_audit import audit_catalogs
from accessibility import contrast_ratio, selection_foreground
from assets_manager import PRIMARY_COLOR, HOVER_COLOR


class Phase5LocaleTests(TestCase):
    def tearDown(self):
        t.set_language('TR')

    def test_catalog_audit_and_placeholder_contract(self):
        report = audit_catalogs()
        self.assertEqual(report['languages'], list(t.LANGUAGE_CODES))
        self.assertEqual(len(report['external_catalogs']), 10)
        self.assertEqual(report['errors'], [])

    def test_catalog_audit_rejects_duplicate_or_broken_templates(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for code in t.LANGUAGE_CODES[2:]:
                (root / f'{code.lower()}.json').write_text(json.dumps(t._catalog(code)), encoding='utf-8')
            (root / 'bg.json').write_text('{"keys":{},"keys":{},"phrases":{},"pairs":{}}', encoding='utf-8')
            broken = json.loads((root / 'ru.json').read_text(encoding='utf-8'))
            broken['phrases']['Version {0} · MIT'] = 'Версия'
            (root / 'ru.json').write_text(json.dumps(broken), encoding='utf-8')
            errors = audit_catalogs(root)['errors']
            self.assertTrue(any('BG: Duplicate JSON key' in e for e in errors))
            self.assertTrue(any('RU/phrases/' in e and 'Placeholder' in e for e in errors))

    def test_decimal_grouping_all_existing_locales(self):
        expected = {'TR':'1.234,50','EN':'1,234.50','BG':'1\u00a0234,50','RU':'1\u00a0234,50',
                    'KO':'1,234.50','JA':'1,234.50','ES':'1.234,50','PT':'1.234,50',
                    'IT':'1.234,50','DE':'1.234,50','FR':'1\u202f234,50','ZH':'1,234.50'}
        for code, caption in expected.items():
            t.set_language(code)
            self.assertEqual(t.format_ui_decimal(1234.5,2), caption, code)
            self.assertEqual(t.format_ui_decimal(-1234.5,2), '-' + caption, code)
            self.assertEqual(t.format_ui_decimal(0,1), '0.0' if code in ('EN','KO','JA','ZH') else '0,0')

    def test_version_template_reusable_and_not_stale(self):
        for code in t.LANGUAGE_CODES:
            t.set_language(code)
            expected = t.translate('Sürüm','Version')
            for version in ('3.7.0', '4.0.0'):
                display = t.translate_format('Sürüm {0} · MIT','Version {0} · MIT',version)
                self.assertIn(expected,display,code)
                self.assertIn(version,display,code)
                self.assertNotIn('3.6.3',display,code)

    def test_new_calendar_and_shortcut_labels_in_all_languages(self):
        labels = (('1 yıldız', '1 star'), ('Önceki ay', 'Previous month'), ('Sonraki ay', 'Next month'),
                  ('Arama ve filtreleri temizle veya seçimden çık', 'Clear search and filters or exit selection'))
        for code in t.LANGUAGE_CODES:
            t.set_language(code)
            for tr, en in labels:
                value = t.translate(tr, en)
                self.assertTrue(value.strip())
                if code != 'EN':
                    self.assertNotEqual(value, en, code)

    def test_contrast_on_existing_accent_colors(self):
        self.assertAlmostEqual(contrast_ratio('#000000','#ffffff'),21.0)
        self.assertEqual(selection_foreground(PRIMARY_COLOR),'#FFFFFF')
        self.assertEqual(selection_foreground(HOVER_COLOR),'#17151B')
        for color in (PRIMARY_COLOR,HOVER_COLOR):
            self.assertGreaterEqual(contrast_ratio(color,selection_foreground(color)),4.5)


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class Phase5QtTests(TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        t.set_language('TR')

    def test_date_keyboard_shortcut_preserves_value(self):
        from date_input import DateInput
        from PySide6.QtCore import Qt, QCoreApplication, QEvent
        from PySide6.QtTest import QTest
        editor = DateInput('2024-02-29','Light')
        try:
            editor.show(); self.app.processEvents()
            with mock.patch.object(editor,'open_calendar') as open_calendar:
                QTest.keyClick(editor,Qt.Key.Key_Down,Qt.KeyboardModifier.AltModifier)
                open_calendar.assert_called_once_with()
                self.assertEqual(editor.date_text(),'2024-02-29')
                editor.setReadOnly(True)
                QTest.keyClick(editor,Qt.Key.Key_Down,Qt.KeyboardModifier.AltModifier)
                open_calendar.assert_called_once_with()
            self.assertIn('Alt+Down',editor.accessibleDescription())
        finally:
            editor.close(); editor.deleteLater(); QCoreApplication.sendPostedEvents(editor,QEvent.Type.DeferredDelete)

    def test_form_labels_and_buddies_all_languages(self):
        from PySide6.QtWidgets import QWidget, QLabel
        from PySide6.QtCore import QCoreApplication, QEvent
        from book_dialog import BookDialog
        class Catalog:
            def get_all_books(self): return []
        class Parent(QWidget):
            theme='Light'; scope=('library',None); db=Catalog()
            def values(self,*args): return []
        parent=Parent()
        try:
            for code in t.LANGUAGE_CODES:
                t.set_language(code)
                dialog=BookDialog(parent)
                try:
                    for field in dialog.fields.values():
                        self.assertTrue(field.accessibleName(), code)
                        self.assertTrue(any(l.buddy() is field for l in dialog.findChildren(QLabel)),code)
                    for field in (dialog.series,dialog.series_number,dialog.tags,dialog.format,dialog.pages,dialog.status,dialog.stock,dialog.loan_person,dialog.loan_date,dialog.loan_due):
                        self.assertTrue(field.accessibleName(),code)
                finally:
                    dialog.done(0); dialog.deleteLater(); QCoreApplication.sendPostedEvents(dialog,QEvent.Type.DeferredDelete)
        finally:
            parent.close(); parent.deleteLater(); QCoreApplication.sendPostedEvents(parent,QEvent.Type.DeferredDelete)

    def test_theme_selection_and_focus_styles(self):
        from theme import stylesheet, PALETTES
        for mode,palette in PALETTES.items():
            css=stylesheet(mode)
            self.assertIn('selection-color:'+selection_foreground(palette['accent']),css)
            self.assertIn('QTreeWidget:focus',css)
            self.assertGreaterEqual(contrast_ratio(palette['accent'],palette['surface']),3)

    def test_discovery_keyboard_action_and_accessible_names(self):
        from PySide6.QtWidgets import QWidget
        from PySide6.QtCore import Qt, QCoreApplication, QEvent
        from PySide6.QtTest import QTest
        from library_intelligence_ui import IntelligenceDialog
        from copy import deepcopy
        class Catalog:
            def __init__(self): self.books=[{'id':'b','title':'Demo','author':'Author','reading_status':'unread','ownership':'owned'}]
            def get_books_for_display(self): return deepcopy(self.books)
            def get_series_lengths(self): return {}
        class Parent(QWidget):
            def __init__(self): super().__init__(); self.db=Catalog()
        parent=Parent(); d=IntelligenceDialog(parent)
        try:
            before=deepcopy(parent.db.books)
            d.show(); self.app.processEvents()
            self.assertTrue(d.mode.accessibleName())
            self.assertTrue(d.tree.accessibleName())
            d.tree.setCurrentItem(d.tree.topLevelItem(0)); d.tree.setFocus()
            QTest.keyClick(d.tree,Qt.Key.Key_Return)
            self.app.processEvents()
            self.assertEqual(d.chosen,('book','b'))
            self.assertEqual(parent.db.books,before)
        finally:
            d.close(); d.deleteLater(); QCoreApplication.sendPostedEvents(d,QEvent.Type.DeferredDelete)
            parent.close(); parent.deleteLater(); QCoreApplication.sendPostedEvents(parent,QEvent.Type.DeferredDelete)
