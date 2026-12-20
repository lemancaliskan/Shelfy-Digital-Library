"""Phase 3: compact-screen layout and non-destructive navigation regressions."""
import importlib.util
from unittest import TestCase, mock, skipUnless
from popup_geometry import fit_window_rect, preferred_dialog_size


class ScreenGeometryTests(TestCase):
    def test_preferred_size_unchanged_on_large_screen(self):
        self.assertEqual(preferred_dialog_size((680, 630), (1920, 1040)), (680, 630))

    def test_dialog_leaves_room_for_chrome(self):
        self.assertEqual(preferred_dialog_size((730, 620), (640, 480)), (600, 420))
        self.assertEqual(preferred_dialog_size((730, 620), (20, 20)), (1, 1))

    def test_recover_partial_window_on_negative_monitor(self):
        self.assertEqual(fit_window_rect((-2100, -100, 1200, 800), (-1920, 0, 1920, 1040)),
                         (-1920, 0, 1200, 800))
        self.assertEqual(fit_window_rect((1500, 850, 1200, 800), (0, 0, 1920, 1040)),
                         (720, 240, 1200, 800))

    def test_respect_minimum_when_screen_is_too_small(self):
        self.assertEqual(fit_window_rect((200, 200, 1240, 820), (0, 0, 800, 600), (920, 640)),
                         (0, 0, 920, 640))
        self.assertEqual(fit_window_rect((100, 100, 1240, 820), (0, 0, 1024, 768), (920, 640)),
                         (0, 0, 1024, 768))


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class Phase3QtTests(TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        # Keep a strong reference throughout this suite, including standalone runs.
        cls.app = QApplication.instance() or QApplication([])

    def test_heading_elides_and_restores_full_text(self):
        from modern_ui import ElidedLabel
        from theme import stylesheet
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtWidgets import QWidget, QVBoxLayout
        parent = QWidget()
        layout = QVBoxLayout(parent)
        title = ElidedLabel('A very long collection name ' * 5, 'heading', parent)
        layout.addWidget(title)
        try:
            for theme in ('Light', 'Dark'):
                parent.setStyleSheet(stylesheet(theme))
                parent.resize(240, 120); parent.show(); self.app.processEvents()
                self.assertNotEqual(title.text(), title.full_text)
                self.assertEqual(title.toolTip(), title.full_text)
                self.assertEqual(title.accessibleName(), title.full_text)
                self.assertLessEqual(title.fontMetrics().horizontalAdvance(title.text()), title.contentsRect().width())
                title.setText('Short')
                self.assertEqual(title.text(), 'Short')
                title.setText('A very long collection name ' * 5)
            parent.resize(4000, 120); self.app.processEvents()
            # The entire text should reappear whenever there is enough room.
            if title.fontMetrics().horizontalAdvance(title.full_text) <= title.contentsRect().width():
                self.assertEqual(title.text(), title.full_text)
        finally:
            parent.close(); parent.deleteLater()
            QCoreApplication.sendPostedEvents(parent, QEvent.Type.DeferredDelete)
            self.app.processEvents()

    def test_native_menu_font_has_valid_point_size_and_actions(self):
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QLineEdit, QMenu
        from PySide6.QtCore import QPoint
        from text_context_menu import install_text_context_menus
        from theme import stylesheet
        install_text_context_menus(self.app)
        editor = QLineEdit('example'); editor.selectAll()
        menu = None
        try:
            for theme in ('Light', 'Dark'):
                editor.setStyleSheet(stylesheet(theme)); editor.show(); self.app.processEvents()
                menu = editor.createStandardContextMenu()
                font = QFont(menu.font()); font.setPixelSize(13); menu.setFont(font)
                actions = {a.objectName(): (a.isEnabled(), a.shortcut()) for a in menu.actions()}
                menu.popup(editor.mapToGlobal(QPoint(0, 0))); self.app.processEvents()
                self.assertGreater(menu.font().pointSizeF(), 0)
                self.assertEqual({a.objectName(): (a.isEnabled(), a.shortcut()) for a in menu.actions()}, actions)
                menu.close(); menu.deleteLater(); self.app.processEvents(); menu = None
        finally:
            if menu is not None:
                menu.close(); menu.deleteLater()
            editor.close(); editor.deleteLater(); self.app.processEvents()

    def test_escape_respects_visible_page_and_selection(self):
        from shelfy_app import App
        window = mock.Mock()
        window.content_pages.currentWidget.return_value = window.settings_page
        App.clear_current_filters(window)
        window.clear_filters.assert_not_called()
        window.finish_selection.assert_not_called()
        window.content_pages.currentWidget.return_value = window.library_page
        window.selecting = True
        App.clear_current_filters(window)
        window.finish_selection.assert_called_once_with()
        window.clear_filters.assert_not_called()
        window.selecting = False
        App.clear_current_filters(window)
        window.clear_filters.assert_called_once_with()
        window.content_pages.currentWidget.return_value = window.collections_page
        App.clear_current_filters(window)
        window.collections_page.search.clear.assert_called_once_with()
        window.collections_page.set_mode.assert_called_once_with('all')

    def test_long_smart_collection_suggestions_do_not_expand_form(self):
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtWidgets import QWidget, QComboBox, QScrollArea
        from collection_dialog import SmartCollectionDialog
        from theme import stylesheet
        from translations import get_language, set_language
        long_value = 'Long author and series metadata ' * 40
        class Catalog:
            def get_all_books(self):
                return []

        class Parent(QWidget):
            theme = 'Dark'
            def __init__(self):
                super().__init__()
                self.db = Catalog()

            def values(self, key):
                return [long_value]

        parent = Parent(); parent.setStyleSheet(stylesheet('Dark'))
        previous = get_language(); dialog = None
        try:
            set_language('DE')
            dialog = SmartCollectionDialog(parent, {'name':'Test','rules':{'author':long_value}})
            dialog.resize(520, 470); dialog.show(); self.app.processEvents()
            self.assertEqual(dialog.fields['author'].currentText(), long_value)
            self.assertEqual(dialog.current_rules()['author'], long_value.strip())
            for widget in dialog.fields.values():
                self.assertEqual(widget.sizeAdjustPolicy(), QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.assertLess(dialog.width(), 800)
            self.assertEqual(dialog.findChild(QScrollArea).horizontalScrollBar().maximum(), 0)
        finally:
            set_language(previous)
            if dialog is not None:
                dialog.done(0)
                dialog.deleteLater()
                QCoreApplication.sendPostedEvents(dialog, QEvent.Type.DeferredDelete)
            parent.close(); parent.deleteLater()
            QCoreApplication.sendPostedEvents(parent, QEvent.Type.DeferredDelete)
            self.app.processEvents()
