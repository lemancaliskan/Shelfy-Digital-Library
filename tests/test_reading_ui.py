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
                        window.open_settings()
                        prefs = window.settings_page
                        prefs.mode.setCurrentIndex(prefs.mode.findData('detailed'))
                        prefs.size.setCurrentIndex(prefs.size.findData('large'))
                        prefs.auto.setChecked(False)
                        prefs.animations.setChecked(False)
                        prefs.apply()
                        self.assertIs(window.content_pages.currentWidget(), prefs)
                        window.select_scope('all')
                        self.assertFalse(window.cards[0].animations)
                        self.assertFalse(window.settings.value("automatic_backup", type=bool))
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

    def test_settings_page_navigation_and_pending_preferences(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication, QDialog
            from shelfy_app import App
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                settings.setValue('language', 'TR')
                settings.setValue('theme', 'Light')
                settings.setValue('automatic_backup', False)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        sidebar_layout = window.settings_btn.parentWidget().layout()
                        self.assertEqual(sidebar_layout.indexOf(window.settings_btn), sidebar_layout.indexOf(window.insights_btn) + 1)
                        self.assertLess(sidebar_layout.indexOf(window.collections_btn), sidebar_layout.indexOf(window.series_btn))
                        self.assertLess(sidebar_layout.indexOf(window.series_btn), sidebar_layout.indexOf(window.insights_btn))
                        preferences_index = next(i for i in range(sidebar_layout.count())
                                                 if sidebar_layout.itemAt(i).layout() is not None
                                                 and sidebar_layout.itemAt(i).layout().indexOf(window.theme_btn) >= 0)
                        self.assertLess(sidebar_layout.indexOf(window.settings_btn), preferences_index)
                        self.assertFalse(window.settings_btn.icon().isNull())
                        window.open_settings()
                        page = window.settings_page
                        self.assertIs(window.content_pages.currentWidget(), page)
                        self.assertFalse(page.isWindow())
                        self.assertNotIsInstance(page, QDialog)
                        self.assertTrue(window.settings_btn.isChecked())
                        self.assertFalse(window.insights_btn.isChecked())
                        self.assertFalse(any(nav.isChecked() for nav in window.nav.values()))
                        page.tabs.setCurrentIndex(1)
                        page.auto.setChecked(True)
                        window.toggle_language()
                        window.toggle_theme()
                        self.assertEqual(page.tabs.currentIndex(), 1)
                        self.assertEqual(page.tabs.tabText(1), 'Data & privacy')
                        self.assertEqual(page.language.currentData(), 'EN')
                        self.assertEqual(page.theme.currentData(), 'Dark')
                        self.assertTrue(page.auto.isChecked())
                        self.assertFalse(settings.value('automatic_backup', type=bool))
                        window.open_insights()
                        self.assertTrue(window.insights_btn.isChecked())
                        self.assertFalse(window.settings_btn.isChecked())
                        window.open_settings()
                        self.assertIs(window.content_pages.currentWidget(), page)
                        self.assertTrue(page.auto.isChecked())
                        page.reset_button.click()
                        self.assertFalse(page.auto.isChecked())
                        page.size.setCurrentIndex(page.size.findData('large'))
                        page.apply_button.click()
                        self.assertEqual(window.card_size, 'large')
                        self.assertIs(window.content_pages.currentWidget(), page)
                        self.assertTrue(window.settings_btn.isChecked())
                        window.select_scope('all')
                        self.assertIs(window.content_pages.currentWidget(), window.library_page)
                        self.assertTrue(window.nav[('all', '')].isChecked())
                        self.assertFalse(window.settings_btn.isChecked())
                        self.assertFalse(window.insights_btn.isChecked())
                    finally:
                        window.close()
                        app.processEvents()

    def test_completed_progress_display_does_not_create_page_activity(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            from book_details import BookDetails
            from reading_features import reading_of, all_time_insights
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                settings.setValue('automatic_backup', False)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        window.db.add_book('Legacy', 'Author', '', None, '', 'Novel', '', 'EN', True, 'read', reading_update={'total_pages': 450})
                        window.refresh()
                        window.set_card_preferences('medium', 'detailed')
                        self.assertEqual(window.cards[0].progress_bar.value(), 100)
                        detail = BookDetails(window, window.shown[0])
                        self.assertEqual(detail.reading_editor.page.value(), 450)
                        self.assertEqual(detail.reading_editor.payload(), {})
                        detail.save()
                        self.assertEqual(reading_of(window.db.get_all_books()[0])['sessions'], [])
                        self.assertEqual(all_time_insights(window.db.get_all_books())['pages'], 0)
                        window.db.add_book('New', 'Author', '', None, '', 'Novel', '', 'EN', True, 'unread', reading_update={'total_pages': 479})
                        window.refresh()
                        new = next(b for b in window.shown if b['title'] == 'New')
                        detail = BookDetails(window, new)
                        detail.reading_editor.page.setValue(20)
                        detail.status.setCurrentIndex(detail.status.findData('read'))
                        self.assertEqual(detail.reading_editor.page.value(), 479)
                        self.assertEqual(detail.reading_editor.payload()['page'], 20)
                        detail.save()
                        self.assertEqual(all_time_insights(window.db.get_all_books())['pages'], 20)
                    finally:
                        window.close()
                        app.processEvents()

    def test_unknown_total_completed_card_and_editor(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtCore import QSettings
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App
            from book_details import BookDetails
            from reading_features import reading_of, all_time_insights
            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
                settings.setValue('automatic_backup', False)
                with mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.QSettings', return_value=settings):
                    window = App()
                    try:
                        window.db.add_book('Unknown total', 'Author', '', None, '', 'Novel', '', 'EN', True, 'read')
                        window.refresh()
                        window.set_card_preferences('medium', 'detailed')
                        card = window.cards[0]
                        self.assertEqual(card.progress_caption.text(), '100%')
                        self.assertEqual(card.progress_bar.value(), 100)
                        self.assertFalse(card.progress_bar.isHidden())
                        detail = BookDetails(window, window.shown[0])
                        editor = detail.reading_editor
                        self.assertEqual(editor.total.value(), 0)
                        self.assertEqual(editor.progress_label.text(), '100%')
                        self.assertEqual(editor.progress.value(), 100)
                        self.assertFalse(editor.progress.isHidden())
                        self.assertEqual(editor.payload(), {})
                        detail.save()
                        self.assertEqual(reading_of(window.db.get_all_books()[0])['sessions'], [])
                        self.assertEqual(all_time_insights(window.db.get_all_books())['pages'], 0)
                    finally:
                        window.close()
                        app.processEvents()
