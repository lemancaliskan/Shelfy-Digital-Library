"""Tests for console-free launcher selection without a Windows GUI."""
from pathlib import Path
import sys
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import main


class LauncherTests(TestCase):
    def test_prefers_project_environment(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            scripts = root / ".venv" / "Scripts"
            scripts.mkdir(parents=True)
            target = scripts / "pythonw.exe"
            target.touch()
            self.assertEqual(main.windowed_interpreter(root, root / "python.exe"), target)

    def test_uses_current_environment_without_project_venv(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "pythonw.exe"
            target.touch()
            self.assertEqual(main.windowed_interpreter(root, root / "python.exe"), target)

    def test_missing_windowed_interpreter_is_reported(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaises(FileNotFoundError):
                main.windowed_interpreter(root, root / "python.exe")

    def test_no_relaunch_when_already_windowed(self):
        with mock.patch.object(main.sys, "platform", "win32"), mock.patch.object(main.sys, "executable", "pythonw.exe"), mock.patch.object(main, "windowed_interpreter", return_value=Path("pythonw.exe")), mock.patch.object(main.subprocess, "Popen") as popen:
            self.assertFalse(main.launch_windowed())
            popen.assert_not_called()

    def test_console_launcher_spawns_without_special_process_flags(self):
        with (
            mock.patch.object(main.sys, "platform", "win32"),
            mock.patch.object(main.sys, "executable", "python.exe"),
            mock.patch.object(main.sys, "argv", ["main.py", "--example"]),
            mock.patch.object(main, "windowed_interpreter", return_value=Path("pythonw.exe")),
            mock.patch.object(main.subprocess, "Popen") as popen,
        ):
            self.assertTrue(main.launch_windowed())
            args, kwargs = popen.call_args
            self.assertEqual(args[0], ["pythonw.exe", str(main.ROOT / "Shelfy.pyw"), "--example"])
            self.assertNotIn("creationflags", kwargs)
            self.assertNotIn("shell", kwargs)
            self.assertEqual(kwargs["stdin"], main.subprocess.DEVNULL)
            popen.return_value.wait.assert_not_called()

    def test_windowed_entry_runs_application_directly(self):
        run = mock.Mock(return_value=0)
        with (
            mock.patch.object(main, "launch_windowed", return_value=False),
            mock.patch.dict(sys.modules, {"shelfy_app": SimpleNamespace(run=run)}),
        ):
            self.assertEqual(main.main(), 0)
            run.assert_called_once_with()

    def test_launcher_returns_after_starting_gui(self):
        with mock.patch.object(main, "launch_windowed", return_value=True):
            self.assertEqual(main.main(), 0)

    def test_non_windows_does_not_relaunch(self):
        with mock.patch.object(main.sys, "platform", "linux"), mock.patch.object(main.subprocess, "Popen") as popen:
            self.assertFalse(main.launch_windowed())
            popen.assert_not_called()
