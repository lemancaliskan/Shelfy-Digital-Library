"""Regression tests for the sidebar language popup."""
import importlib.util
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class LanguageMenuTests(TestCase):
    def test_catalog_order_current_marker_and_theme(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QFrame, QVBoxLayout, QPushButton
        from language_menu import LanguageMenu
        from translations import LANGUAGE_CODES, get_language, set_language
        from theme import PALETTES
        app = QApplication.instance() or QApplication([])
        previous = get_language()
        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 16, 16, 14)
        anchor = QPushButton('RU')
        anchor.setAccessibleName('Language')
        layout.addWidget(anchor)
        try:
            set_language('RU')
            for theme, highlight in (('Light', '#E9E1FA'), ('Dark', '#3E325A')):
                menu = LanguageMenu(sidebar, anchor, theme)
                self.assertEqual([menu.rows.item(i).data(Qt.ItemDataRole.UserRole)
                                  for i in range(menu.rows.count())], list(LANGUAGE_CODES))
                self.assertEqual(menu.rows.currentItem().data(Qt.ItemDataRole.UserRole), 'RU')
                self.assertTrue(menu.rows.currentItem().font().bold())
                self.assertEqual(sum(menu.rows.item(i).font().bold() for i in range(menu.rows.count())), 1)
                self.assertIn(PALETTES[theme]['surface'], menu.styleSheet())
                self.assertIn(highlight, menu.styleSheet())
                menu.reject()
                self.assertIsNone(menu.selected_code)
                self.assertEqual(get_language(), 'RU')
                menu.deleteLater()
        finally:
            set_language(previous)
            sidebar.close()
            app.processEvents()

    def test_sidebar_alignment_and_explicit_activation(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtWidgets import QApplication, QFrame, QVBoxLayout, QPushButton
        from language_menu import LanguageMenu
        from translations import get_language
        app = QApplication.instance() or QApplication([])
        previous = get_language()
        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        sidebar.resize(224, 550)
        sidebar.move(40, 40)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.addStretch()
        anchor = QPushButton('Language')
        anchor.setFixedSize(78, 34)
        layout.addWidget(anchor)
        sidebar.show()
        app.processEvents()
        menu = LanguageMenu(sidebar, anchor, 'Light')
        try:
            with mock.patch.object(menu, 'exec', return_value=0):
                menu.open_at_anchor()
            screen = anchor.screen().availableGeometry()
            self.assertEqual(menu.width(), min(sidebar.width()-32, screen.width()-16))
            expected_left = sidebar.mapToGlobal(QPoint(16, 0)).x()
            if screen.left()+8 <= expected_left <= screen.right()+1-8-menu.width():
                self.assertEqual(menu.x(), expected_left)
            self.assertTrue(screen.contains(menu.geometry()))
            item = menu.rows.item(5)
            self.assertEqual(item.data(Qt.ItemDataRole.UserRole), 'JA')
            menu._activate(item)
            self.assertEqual(menu.selected_code, 'JA')
            self.assertEqual(get_language(), previous)  # App commits selection after popup closes.
        finally:
            menu.close()
            menu.deleteLater()
            sidebar.close()
            app.processEvents()
