"""Optional offscreen Qt integration test for reading and card preferences."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class ReadingUI(TestCase):
    def test_optional_date_input_and_calendar(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QDate, QTimer
            from PySide6.QtWidgets import QApplication, QCalendarWidget, QDialog
            from date_input import DateInput
            app = QApplication.instance() or QApplication([])
            field = DateInput('2025-01-09', 'Light')
            self.assertEqual(field.date_text(), '2025-01-09')
            field.setText('12.02.2025')
            self.assertEqual(field.date_text(), '2025-02-12')
            field.clear_action.trigger()
            self.assertEqual(field.date_text(), '')
            chosen = QDate(2025, 3, 10)
            def choose():
                dialog = app.activeModalWidget()
                if isinstance(dialog, QDialog):
                    calendar = dialog.findChild(QCalendarWidget)
                    calendar.setSelectedDate(chosen)
                    dialog.accept()
            QTimer.singleShot(0, choose)
            field.open_calendar()
            self.assertEqual(field.date_text(), '2025-03-10')
            field.deleteLater()

    def test_progress_insights_and_card_preferences(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            from book_details import BookDetails
            from reading_ui import CardPreferences
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        window.db.add_book('Example', 'Author', '', None, '', 'Novel', '', 'EN', True, 'unread')
                        window.refresh()
                        details = BookDetails(window, window.shown[0])
                        details.reading_editor.total.setValue(120)
                        details.reading_editor.page.setValue(60)
                        details.save()
                        self.assertEqual(window.db.get_all_books()[0]['reading_status'], 'in_progress')
                        prefs = CardPreferences(window)
                        prefs.mode.setCurrentIndex(prefs.mode.findData('detailed'))
                        prefs.size.setCurrentIndex(prefs.size.findData('large'))
                        prefs.save()
                        self.assertEqual(window.card_mode, 'detailed')
                        self.assertEqual(window.cards[0].progress_bar.value(), 50)
                        self.assertFalse(window.cards[0].progress_bar.isHidden())
                        window.set_card_preferences('small', 'minimal')
                        self.assertTrue(window.cards[0].title.isHidden())
                        window.toggle_theme()
                        window.toggle_language()
                        self.assertTrue(window.cards[0].progress_bar.isHidden())
                        details = BookDetails(window, window.shown[0])
                        details.reading_editor.page.setValue(120)
                        details.save()
                        self.assertEqual(window.db.get_all_books()[0]['reading_status'], 'read')
                        window.open_insights()
                        report = window.insights_page
                        self.assertIs(window.content_pages.currentWidget(), report)
                        self.assertFalse(report.isWindow())
                        self.assertTrue(window.insights_btn.isChecked())
                        self.assertFalse(any(nav.isChecked() for nav in window.nav.values()))
                        self.assertEqual(report.metrics[0].text(), '1')
                        report.goal.setValue(3)
                        report.save_goal()
                        self.assertEqual(window.db.get_reading_goals()[report.period()], 3)
                        report.month.setCurrentIndex(report.month.findData(1))
                        window.toggle_language()
                        window.toggle_theme()
                        self.assertEqual(report.month.currentData(), 1)
                        self.assertEqual(report.chart.theme, window.theme)
                        self.assertIs(window.content_pages.currentWidget(), report)
                        window.select_scope('all')
                        self.assertIs(window.content_pages.currentWidget(), window.library_page)
                        self.assertTrue(window.nav[('all', '')].isChecked())
                        self.assertFalse(window.insights_btn.isChecked())
                        details = BookDetails(window, window.shown[0])
                        details.reading_editor.restart.click()
                        details.save()
                        self.assertEqual(len(window.db.get_all_books()[0]['reading']['sessions']), 2)
                    finally:
                        window.close()
                        app.processEvents()
