"""Native text menu localization and action behavior regressions."""
import importlib.util
from unittest import TestCase, skipUnless
from text_context_menu import ACTION_IDS, LABELS, localized_action_text
from translations import LANGUAGE_CODES


class TextMenuCatalogTests(TestCase):
    def test_all_languages_and_shortcuts(self):
        self.assertEqual(tuple(LABELS), LANGUAGE_CODES)
        for code, labels in LABELS.items():
            self.assertEqual(len(labels), len(ACTION_IDS))
            self.assertTrue(all(labels))
            for key, label in zip(ACTION_IDS, labels):
                self.assertEqual(localized_action_text(key, 'Original\tCtrl+X', code), label+'\tCtrl+X')
        self.assertEqual(localized_action_text('custom-action', 'Unchanged', 'TR'), 'Unchanged')
        self.assertEqual(localized_action_text('edit-copy', '&Copy\tCtrl+C', 'TR'), 'Kopyala\tCtrl+C')


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class TextMenuQtTests(TestCase):
    def test_standard_menus_live_language_and_actions(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QApplication, QLineEdit, QTextEdit, QPlainTextEdit, QMenu
        from text_context_menu import install_text_context_menus
        from translations import get_language, set_language
        app = QApplication.instance() or QApplication([])
        previous = get_language()
        handler = install_text_context_menus(app)
        self.assertIs(install_text_context_menus(app), handler)
        try:
            for editor_type in (QLineEdit, QTextEdit, QPlainTextEdit):
                editor = editor_type('Demo text')
                editor.selectAll()
                editor.show()
                for code in LANGUAGE_CODES:
                    set_language(code)
                    menu = editor.createStandardContextMenu()
                    actions = {a.objectName(): a for a in menu.actions() if a.objectName() in ACTION_IDS}
                    self.assertIn('edit-copy', actions)
                    original = {k: (a.text(), a.isEnabled(), a.shortcut()) for k, a in actions.items()}
                    menu.popup(editor.mapToGlobal(QPoint(2, 2)))
                    app.processEvents()
                    for key, action in actions.items():
                        self.assertEqual(action.text(), localized_action_text(key, original[key][0], code))
                        self.assertEqual(action.isEnabled(), original[key][1])
                        self.assertEqual(action.shortcut(), original[key][2])
                    actions['edit-copy'].trigger()
                    self.assertEqual(app.clipboard().text(), 'Demo text')
                    menu.close()
                    menu.deleteLater()
                    app.processEvents()
                editor.close()
                editor.deleteLater()
            # An ordinary application menu must not be translated by this filter.
            menu = QMenu()
            action = menu.addAction('Custom')
            action.setObjectName('edit-copy')
            menu.popup(QPoint(0, 0))
            app.processEvents()
            self.assertEqual(action.text(), 'Custom')
            menu.close()
            menu.deleteLater()
        finally:
            set_language(previous)
            app.processEvents()
