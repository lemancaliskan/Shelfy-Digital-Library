"""Book form regression: long metadata must not widen the entire dialog."""
import importlib.util
from unittest import TestCase, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class BookDialogLayout(TestCase):
    def test_long_suggestions_fit_and_new_fields_remain_empty(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QApplication, QComboBox, QWidget
        from book_dialog import BookDialog
        from theme import stylesheet
        from translations import get_language, set_language

        app = QApplication.instance() or QApplication([])
        previous = get_language()
        long_value = 'Very long existing metadata ' * 40

        class Catalog:
            def get_all_books(self):
                return []

        class Parent(QWidget):
            theme = 'Light'
            scope = ('library', None)
            db = Catalog()

            def values(self, key, category=None):
                return ['Existing value', long_value]

        parent = Parent()
        try:
            for theme in ('Light', 'Dark'):
                parent.theme = theme
                parent.setStyleSheet(stylesheet(theme))
                for language in ('TR', 'EN', 'DE', 'RU', 'KO', 'JA', 'ZH', 'BG', 'ES', 'PT', 'IT', 'FR'):
                    with self.subTest(theme=theme, language=language):
                        set_language(language)
                        dialog = BookDialog(parent)
                        try:
                            dialog.resize(680, 630)
                            dialog.show()
                            app.processEvents()
                            self.assertEqual(dialog.fields['title'].text(), '')
                            self.assertNotIn('translator', dialog.fields)
                            self.assertNotIn('edition', dialog.fields)
                            self.assertTrue(dialog.optional_panel.isVisible())
                            content = dialog.form_scroll.widget()
                            for field in (dialog.series, dialog.series_number, dialog.tags,
                                          dialog.format, dialog.pages, dialog.rating):
                                self.assertTrue(field.isVisible())
                                self.assertTrue(dialog.optional_panel.isAncestorOf(field))
                                self.assertLess(field.mapTo(content, QPoint(0, field.height())).y(),
                                                dialog.status.mapTo(content, QPoint(0, 0)).y())
                            for key, field in dialog.fields.items():
                                if isinstance(field, QComboBox):
                                    self.assertEqual(field.currentText(), '', key)
                                    self.assertEqual(field.sizeAdjustPolicy(), QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                                self.assertGreater(field.width(), 80, key)
                                x = field.mapTo(dialog.form_scroll.viewport(), QPoint(0, 0)).x()
                                self.assertGreaterEqual(x, 0, key)
                                self.assertLessEqual(x + field.width(), dialog.form_scroll.viewport().width(), key)
                            self.assertEqual(dialog.form_scroll.horizontalScrollBar().maximum(), 0)
                            dialog.fields['category'].setCurrentIndex(0)
                            self.assertEqual(dialog.fields['subcategory'].currentText(), '')
                            dialog.fields['author'].setEditText(long_value)
                            app.processEvents()
                            self.assertEqual(dialog.fields['author'].currentText(), long_value)
                            self.assertEqual(dialog.form_scroll.horizontalScrollBar().maximum(), 0)
                        finally:
                            dialog.done(0)
                            dialog.deleteLater()
                            app.processEvents()
            set_language('TR')
            dialog = BookDialog(parent, book={'title': 'Existing book', 'author': long_value, 'publisher': 'Existing value', 'subcategory': 'Custom value', 'series': long_value})
            try:
                self.assertEqual(dialog.fields['author'].currentText(), long_value)
                self.assertEqual(dialog.fields['publisher'].currentText(), 'Existing value')
                self.assertEqual(dialog.fields['subcategory'].currentText(), 'Custom value')
                self.assertEqual(dialog.series.currentText(), long_value)
            finally:
                dialog.done(0)
                dialog.deleteLater()
        finally:
            set_language(previous)
            parent.deleteLater()
            app.processEvents()
