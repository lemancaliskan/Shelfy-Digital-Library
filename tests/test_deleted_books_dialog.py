"""Recovery dialog: destructive actions must be explicit and recovery-only."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless
from data_manager import JSONManager
from backup_manager import make_backup


class RecoveryPurgeTests(TestCase):
    def test_purge_all_preserves_active_books_and_backup(self):
        with TemporaryDirectory() as folder, mock.patch('data_manager.get_base_path', return_value=folder):
            db = JSONManager()
            for title in ('A','B','Active'):
                db.add_book(title,'Author','',None,'','','','',True,'unread')
            a,b,active = [book['id'] for book in db.get_all_books()]
            db.delete_book(a)
            db.delete_book(b)
            backup = Path(folder)/'before.zip'
            make_backup(db, backup)
            before = backup.read_bytes()
            self.assertTrue(db.forget_deleted([x['id'] for x in db.get_deleted_books()]))
            self.assertEqual(db.get_deleted_books(), [])
            self.assertEqual([x['id'] for x in db.get_all_books()], [active])
            self.assertFalse(db.undo_delete())
            self.assertEqual(backup.read_bytes(), before)


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class RecoveryDialogTests(TestCase):
    def test_selection_and_explicit_purge_all_confirmation(self):
        from PySide6.QtWidgets import QApplication, QWidget
        from refined_ui import DeletedBooksDialog
        from theme import stylesheet
        from translations import get_language, set_language
        app = QApplication.instance() or QApplication([])
        previous = get_language()
        self.addCleanup(set_language, previous)
        set_language('TR')
        with TemporaryDirectory() as folder, mock.patch('data_manager.get_base_path', return_value=folder):
            window = QWidget()
            window.db = JSONManager()
            window.operation = lambda fn: fn()
            window.refresh = mock.Mock()
            window.rebuild_lists = mock.Mock()
            for title in ('A','B','Active'):
                window.db.add_book(title,'Author','',None,'','','','',True,'unread')
            a,b,active = [book['id'] for book in window.db.get_all_books()]
            window.db.delete_book(a)
            window.db.delete_book(b)
            try:
                dlg = DeletedBooksDialog(window)
                for theme in ('Light','Dark'):
                    qss=stylesheet(theme)
                    window.setStyleSheet(qss)
                    self.assertIn('QListWidget#deletedBooksList::item:selected',qss)
                    self.assertEqual(dlg.list.objectName(),'deletedBooksList')
                self.assertFalse(dlg.forget_btn.isEnabled())
                self.assertTrue(dlg.forget_all_btn.isEnabled())
                dlg.list.setCurrentRow(0)
                self.assertTrue(dlg.forget_btn.isEnabled())
                with mock.patch('refined_ui.confirm_delete',return_value=False) as confirm:
                    dlg.forget_all_btn.click()
                    self.assertIn('2',confirm.call_args.args[2])
                    self.assertEqual(dlg.list.count(),2)
                with mock.patch('refined_ui.confirm_delete',return_value=True):
                    dlg.forget_all_btn.click()
                self.assertEqual(dlg.list.count(),0)
                self.assertFalse(dlg.forget_all_btn.isEnabled())
                self.assertFalse(dlg.all_btn.isEnabled())
                self.assertEqual([x['id'] for x in window.db.get_all_books()],[active])
                dlg.close()
            finally:
                window.close()
                app.processEvents()
