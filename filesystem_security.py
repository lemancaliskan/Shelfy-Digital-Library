"""Best-effort local path checks, not a sandbox against hostile local processes."""
import os
import re
import stat
from pathlib import Path


def checked_path(value, *, kind=None, missing=False):
    raw = os.fspath(value)
    normalized = raw.replace('\\', '/')
    if (not raw or any(ord(c) < 32 for c in raw) or normalized.startswith('//') or
            ':' in normalized[2 if re.match(r'^[A-Za-z]:/', normalized) else 0:]):
        raise ValueError('Choose a regular local path, not a network or device path.')
    path = Path(raw).absolute()
    if os.name == 'nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) not in (2, 3, 5, 6):
            raise ValueError('Choose a local drive.')
    for part in reversed((path, *path.parents)):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if missing:
                continue
            raise
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Linked or reparse-point paths are not supported.')
        if part != path or kind == 'dir':
            if not stat.S_ISDIR(info.st_mode):
                raise ValueError('Expected a directory.')
        elif kind == 'file' and not stat.S_ISREG(info.st_mode):
            raise ValueError('Expected a regular file.')
    return path


def regular_local_file(value):
    try:
        checked_path(value, kind='file')
        return True
    except (OSError, ValueError):
        return False
