"""Exercise normal Qt shutdown without accessing the user's library or settings."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec("PySide6"), "PySide6 is not installed")
class ShutdownTests(TestCase):
    def test_close_stops_local_shortcuts_and_timers(self):
        with mock.patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}):
            from PySide6.QtCore import QSettings
            from PySide6.QtGui import QShortcut
            from PySide6.QtWidgets import QApplication
            from shelfy_app import App

            app = QApplication.instance() or QApplication([])
            with TemporaryDirectory() as folder:
                settings = QSettings(str(Path(folder) / "settings.ini"), QSettings.Format.IniFormat)
                with (
                    mock.patch("data_manager.get_base_path", return_value=folder),
                    mock.patch("shelfy_app.QSettings", return_value=settings),
                ):
                    window = App()
                    try:
                        window.show()
                        app.processEvents()
                        window.search_timer.start()
                        window.resize_timer.start()
                        shortcuts = window.findChildren(QShortcut)
                        self.assertTrue(shortcuts)
                        self.assertTrue(all(s.isEnabled() for s in shortcuts))
                        self.assertTrue(window.close())
                        app.processEvents()
                        self.assertFalse(window.isVisible())
                        self.assertFalse(window.search_timer.isActive())
                        self.assertFalse(window.resize_timer.isActive())
                        self.assertTrue(all(not s.isEnabled() for s in shortcuts))
                        self.assertTrue(settings.contains("geometry"))
                    finally:
                        if window.isVisible():
                            window.close()
