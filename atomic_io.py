"""Durable local file replacement; never truncate the last good snapshot."""
import os
import shutil
import tempfile
from pathlib import Path
from filesystem_security import checked_path


def sync_directory(folder):
    """Best effort directory durability on systems that support directory fsync."""
    if os.name == 'nt':
        return
    fd = None
    try:
        fd = os.open(folder, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        os.fsync(fd)
    except OSError:
        pass  # Some filesystems do not support syncing directory handles.
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass  # Publication already happened; directory sync is best effort.


def replace_synced(source, destination):
    """Flush a closed temporary file, atomically replace, sync its directory."""
    source = checked_path(source, kind='file')
    destination = checked_path(destination, kind='file', missing=True)
    with open(source, 'r+b') as stream:
        os.fsync(stream.fileno())
    os.replace(source, destination)
    sync_directory(Path(destination).parent)


def copy_atomic(source, destination):
    """Copy to a sibling temporary file; leave existing destination on failure."""
    source = checked_path(source, kind='file')
    destination = checked_path(destination, kind='file', missing=True)
    fd, temp = tempfile.mkstemp(dir=destination.parent, prefix='.shelfy-', suffix='.tmp')
    os.close(fd)
    try:
        # Copy content rather than mode: a read-only source must not prevent sync.
        shutil.copyfile(source, temp)
        replace_synced(temp, destination)
    finally:
        Path(temp).unlink(missing_ok=True)


def reject_json_constant(value):
    """Reject non-standard JSON numbers rather than silently retaining corrupt data."""
    raise ValueError(f'Invalid JSON numeric constant: {value}')


MAX_JSON_BYTES = 64 * 1024**2

def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key.')
        result[key] = value
    return result
