"""Verified, local library archives. Never extract untrusted ZIP paths."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from atomic_io import copy_atomic, replace_synced, reject_json_constant

MAX_TOTAL = 4 * 1024**3
MAX_JSON = 64 * 1024**2
AUTO_NAME = re.compile(r'auto-\d{8}-\d{6}-[a-f0-9]{8}\.zip')


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def cover_name(value):
    if value is None or value == '' or value == 'default':
        return None
    if not isinstance(value, str):
        raise ValueError('Invalid cover reference.')
    name = value.replace('\\', '/').rsplit('/', 1)[-1]
    if (not name or name in ('.', '..') or name.endswith((' ', '.')) or
            any(c in name for c in '<>:"/\\|?*') or any(ord(c) < 32 for c in name) or
            name.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}):
        raise ValueError('Unsafe cover filename.')
    return name


def records(data):
    yield from data['books']
    for batch in data.get('deleted_batches', []):
        for item in batch:
            yield item['book']


def cover_names(data):
    return {name for book in records(data) if (name := cover_name(book.get('cover')))}


def make_backup(db, destination):
    destination = Path(destination).resolve()
    root = Path(db.data_folder).resolve()
    if destination.suffix.lower() != '.zip' or (root in destination.parents and root / 'backups' not in destination.parents):
        raise ValueError('Choose a backup location outside the library files.')
    data = db._load_data()
    payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
    if len(payload) > MAX_JSON:
        raise ValueError('Library exceeds archive size limit.')
    manifest = {'format': 1, 'files': {'library.json': hashlib.sha256(payload).hexdigest()}, 'missing_covers': []}
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=destination.parent, suffix='.tmp')
    os.close(fd)
    try:
        total = len(payload)
        with zipfile.ZipFile(temp, 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            archive.writestr('library.json', payload)
            for name in sorted(cover_names(data)):
                path = Path(db.covers_folder) / name
                if not path.is_file() or path.is_symlink():
                    manifest['missing_covers'].append(name)
                    continue
                total += path.stat().st_size
                if total > MAX_TOTAL:
                    raise ValueError('Library exceeds archive size limit.')
                key = 'covers/' + name
                manifest['files'][key] = digest(path)
                archive.write(path, key)
            archive.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False))
        # Verify the complete archive before replacing an existing backup.
        read_backup(db, temp, None)
        replace_synced(temp, destination)
        return manifest['missing_covers']
    finally:
        Path(temp).unlink(missing_ok=True)


def read_backup(db, source, stage):
    stage = Path(stage) if stage is not None else None
    if stage is not None:
        stage.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        if len(names) != len(set(n.casefold() for n in names)) or len(names) > 100000:
            raise ValueError('Invalid or duplicate archive entries.')
        if sum(entry.file_size for entry in entries) > MAX_TOTAL + MAX_JSON:
            raise ValueError('Archive exceeds size limit.')
        for entry in entries:
            name = entry.filename
            if name not in ('library.json', 'manifest.json'):
                if not name.startswith('covers/') or name != 'covers/' + str(cover_name(name)):
                    raise ValueError('Unexpected archive entry.')
            elif entry.file_size > MAX_JSON:
                raise ValueError('Archive metadata exceeds size limit.')
        manifest = json.loads(archive.read('manifest.json'), parse_constant=reject_json_constant)
        if not isinstance(manifest, dict) or manifest.get('format') != 1 or not isinstance(manifest.get('files'), dict):
            raise ValueError('Unsupported backup format.')
        files = manifest['files']
        if set(names) != set(files) | {'manifest.json'} or 'library.json' not in files:
            raise ValueError('Backup manifest does not match archive.')
        data = db.validate_data(json.loads(archive.read('library.json'), parse_constant=reject_json_constant))
        missing = manifest.get('missing_covers', [])
        if not isinstance(missing, list) or any(not isinstance(n, str) or cover_name(n) != n for n in missing):
            raise ValueError('Invalid missing cover list.')
        required = cover_names(data)
        archived = {n[7:] for n in files if n.startswith('covers/')}
        if archived & set(missing) or archived | set(missing) != required:
            raise ValueError('Backup cover inventory does not match library.')
        for name, expected in files.items():
            if stage is None:
                checksum = hashlib.sha256()
                with archive.open(name) as incoming:
                    for chunk in iter(lambda: incoming.read(1024 * 1024), b''):
                        checksum.update(chunk)
                actual = checksum.hexdigest()
            else:
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as incoming, target.open('wb') as output:
                    shutil.copyfileobj(incoming, output, 1024 * 1024)
                actual = digest(target)
            if actual != expected:
                raise ValueError('Backup checksum mismatch.')
    return data, missing


def restore_backup(db, source):
    """Validate before writing; preserve original library and never overwrite covers."""
    root = Path(db.data_folder)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as stage:
        data, missing = read_backup(db, source, Path(stage))
        recovery = root / 'backups' / f'before-restore-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.zip'
        try:
            db._load_data()
        except (ValueError, OSError):
            # Retain damaged JSON byte-for-byte; existing covers remain untouched.
            recovery = recovery.with_suffix('.json')
            recovery.parent.mkdir(parents=True, exist_ok=True)
            if Path(db.db_path).exists():
                copy_atomic(db.db_path, recovery)
        else:
            make_backup(db, recovery)
        mapping = {}
        created = []
        try:
            for name in sorted(cover_names(data) - set(missing)):
                incoming = Path(stage) / 'covers' / name
                target = Path(db.covers_folder) / name
                if target.is_symlink() or (target.exists() and (not target.is_file() or digest(target) != digest(incoming))):
                    target = target.with_name(f'{uuid.uuid4().hex}{target.suffix}')
                if not target.exists():
                    created.append(target)
                    copy_atomic(incoming, target)
                mapping[name] = target.name
            for book in records(data):
                name = cover_name(book.get('cover'))
                if name:
                    # Missing files must not accidentally resolve to a different local cover.
                    book['cover'] = 'default' if name in missing else 'data/covers/' + mapping[name]
            db.replace_from_backup(data)
        except Exception:
            for path in created:
                path.unlink(missing_ok=True)
            raise
    return recovery, missing


def automatic_backup(db, keep=7, now=None):
    if type(keep) is not int or keep < 1:
        raise ValueError('Invalid backup retention.')
    now = now or datetime.now()
    folder = Path(db.data_folder) / 'backups'
    folder.mkdir(parents=True, exist_ok=True)
    existing = sorted(p for p in folder.iterdir() if p.is_file() and not p.is_symlink() and AUTO_NAME.fullmatch(p.name))
    # A damaged archive must not block today's automatic backup.
    for path in reversed(existing):
        if not path.name.startswith(f'auto-{now:%Y%m%d}-'):
            continue
        try:
            read_backup(db, path, None)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error):
            continue
        return None
    destination = folder / f'auto-{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.zip'
    make_backup(db, destination)
    # Retain *verified* archives rather than counting corrupt files against the quota.
    # A temporarily unreadable archive is not evidence of corruption; leave it alone.
    verified, damaged = [], []
    for path in existing:
        try:
            read_backup(db, path, None)
        except OSError:
            continue
        except (ValueError, KeyError, TypeError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error):
            damaged.append(path)
        else:
            verified.append(path)
    # Unverified archives can still contain recoverable bytes (or a newer schema).
    # Remove them from the automatic rotation without destroying their contents.
    for path in damaged:
        path.rename(path.with_name(f'{path.name}.{uuid.uuid4().hex[:8]}.unverified'))
    for path in verified[:max(0, len(verified) - keep + 1)]:
        path.unlink()
    return destination


def restore_json_backup(db, source):
    """Recover older JSON backups, using covers that remain in local storage."""
    source = Path(source)
    if source.stat().st_size > MAX_JSON:
        raise ValueError('Library exceeds recovery size limit.')
    data = db.validate_data(json.loads(source.read_text(encoding='utf-8-sig'), parse_constant=reject_json_constant))
    root = Path(db.data_folder)
    folder = root / 'backups'
    folder.mkdir(parents=True, exist_ok=True)
    recovery = folder / f'before-restore-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.json'
    if Path(db.db_path).exists():
        copy_atomic(db.db_path, recovery)
    missing = sorted(name for name in cover_names(data)
                     if not (Path(db.covers_folder) / name).is_file() or (Path(db.covers_folder) / name).is_symlink())
    db.replace_from_backup(data)
    return recovery, missing
