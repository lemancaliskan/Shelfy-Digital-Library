"""Launch Shelfy, using the standard windowed interpreter on Windows."""
import os
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def windowed_interpreter(root, executable):
    """Prefer the project environment; otherwise use the current Python's GUI executable."""
    scripts = root / ".venv" / "Scripts"
    current = Path(executable)
    if (scripts / "python.exe").is_file() or (scripts / "pythonw.exe").is_file():
        target = scripts / "pythonw.exe"
    else:
        target = current.with_name("pythonw.exe")
    if not target.is_file():
        raise FileNotFoundError("The selected Python environment has no pythonw.exe.")
    return target


def launch_windowed():
    """Use pythonw.exe for the GUI; do not change Windows console or input settings."""
    if sys.platform != "win32" or getattr(sys, "frozen", False):
        return False
    target = windowed_interpreter(ROOT, sys.executable)
    if os.path.normcase(os.path.abspath(sys.executable)) == os.path.normcase(os.path.abspath(target)):
        return False
    subprocess.Popen(
        [str(target), str(ROOT / "Shelfy.pyw"), *sys.argv[1:]],
        cwd=str(ROOT),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )
    return True


def main():
    try:
        if launch_windowed():
            return 0
        from shelfy_app import run
        return run()
    except Exception as error:
        if sys.stderr is not None:
            traceback.print_exc()
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(error), "Shelfy", 0x10)
        return 1


if __name__ == "__main__":
    sys.exit(main())
