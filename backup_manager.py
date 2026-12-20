"""Verified, local library archives. Never extract untrusted ZIP paths."""
from contextlib import nullcontext
import hashlib
import json
import os
import re
import stat
import struct
import tempfile
import uuid
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from atomic_io import copy_atomic, replace_synced, MAX_JSON_BYTES
from cover_security import MAX_LEGACY_COVER_BYTES
from safe_json import parse_json, read_json
from filesystem_security import checked_path, regular_local_file

MAX_TOTAL = 4 * 1024**3
MAX_JSON = MAX_JSON_BYTES
MAX_ENTRIES = 100000
MAX_CENTRAL_DIRECTORY = 64 * 1024**2
MAX_MANIFEST = 16 * 1024**2
MAX_ARCHIVE_BYTES = MAX_TOTAL + MAX_JSON + MAX_MANIFEST + 128 * 1024**2
AUTO_NAME = re.compile(r'auto-\d{8}-\d{6}-[a-f0-9]{8}\.zip')


def digest(path):
    h = hashlib.sha256()
    with checked_path(path, kind='file').open('rb') as stream:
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
            name.split('.')[0].rstrip(' ').upper() in {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$', *(f'COM{i}' for i in '123456789¹²³'), *(f'LPT{i}' for i in '123456789¹²³')}):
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
    destination = checked_path(destination, kind="file", missing=True).resolve()
    root = checked_path(db.data_folder, kind="dir").resolve()
    checked_path(db.covers_folder, kind="dir")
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
                if not regular_local_file(path):
                    manifest['missing_covers'].append(name)
                    continue
                size = path.stat().st_size
                if size > MAX_LEGACY_COVER_BYTES:
                    raise ValueError('Existing cover exceeds archive entry limit; original retained.')
                total += size
                if total > MAX_TOTAL:
                    raise ValueError('Library exceeds archive size limit.')
                key = 'covers/' + name
                manifest['files'][key] = digest(path)
                archive.write(path, key)
            manifest_payload = json.dumps(manifest, ensure_ascii=False).encode('utf-8')
            if len(manifest_payload) > MAX_MANIFEST:
                raise ValueError('Backup manifest exceeds size limit.')
            archive.writestr('manifest.json', manifest_payload)
        # Verify the complete archive before replacing an existing backup.
        read_backup(db, temp, None)
        replace_synced(temp, destination)
        return manifest['missing_covers']
    finally:
        Path(temp).unlink(missing_ok=True)


def preflight_zip(source):
    """Bound central directory allocation before ZipFile loads its entries.

    The archive format written by Shelfy is a single-disk ZIP/ZIP64 archive.
    Reject trailing data and malformed end records rather than guessing offsets.
    """
    with checked_path(source, kind='file').open('rb') as stream:
        size = stream.seek(0, 2)
        if size > MAX_ARCHIVE_BYTES:
            raise ValueError('Compressed archive exceeds size limit.')
        tail_size = min(size, 65557)
        stream.seek(size - tail_size)
        tail = stream.read(tail_size)
        pos = tail.rfind(b'PK\x05\x06')
        if pos < 0 or len(tail) - pos < 22:
            raise ValueError('Invalid archive end record.')
        _, disk, start_disk, disk_count, count, central_size, offset, comment = struct.unpack_from('<4s4H2IH', tail, pos)
        eocd = size - tail_size + pos
        if pos + 22 + comment != len(tail) or disk or start_disk or disk_count != count:
            raise ValueError('Unsupported archive end record.')
        # Python emits ZIP64 when the central directory exceeds its 2 GiB
        # threshold, or the entry count exceeds the classic ZIP limit.
        stream.seek(max(0, eocd - 20))
        locator = stream.read(20)
        if locator[:4] == b'PK\x06\x07':
            _, zip_disk, zip_offset, disks = struct.unpack('<4sIQI', locator)
            if zip_disk or disks != 1 or zip_offset + 56 > eocd - 20:
                raise ValueError('Invalid ZIP64 locator.')
            stream.seek(zip_offset)
            record = stream.read(56)
            if len(record) != 56:
                raise ValueError('Invalid ZIP64 record.')
            sig, record_size, _, _, disk, start_disk, disk_count, count, central_size, offset = struct.unpack('<4sQ2H2I4Q', record)
            if sig != b'PK\x06\x06' or record_size < 44 or zip_offset + 12 + record_size != eocd - 20 or disk or start_disk or disk_count != count:
                raise ValueError('Invalid ZIP64 end record.')
            eocd = zip_offset
        elif central_size == 0xffffffff or offset == 0xffffffff:
            raise ValueError('Missing ZIP64 end record.')
        if count > MAX_ENTRIES or central_size > MAX_CENTRAL_DIRECTORY or offset + central_size != eocd:
            raise ValueError('Archive directory exceeds limits or is inconsistent.')
        return count


def read_backup(db, source, stage):
    source = checked_path(source, kind="file")
    stage = Path(stage) if stage is not None else None
    if stage is not None:
        checked_path(stage, kind="dir", missing=True)
        stage.mkdir(parents=True, exist_ok=True)
    expected_entries = preflight_zip(source)
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        if len(names) != expected_entries or len(names) != len(set(n.casefold() for n in names)) or len(names) > MAX_ENTRIES:
            raise ValueError('Invalid or duplicate archive entries.')
        if sum(entry.file_size for entry in entries) > MAX_TOTAL + MAX_MANIFEST:
            raise ValueError('Archive exceeds size limit.')
        for entry in entries:
            name = entry.filename
            mode = (entry.external_attr >> 16) & 0xffff
            if (entry.orig_filename != name or entry.is_dir() or entry.flag_bits & 1 or
                    stat.S_IFMT(mode) not in (0, stat.S_IFREG) or
                    entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                raise ValueError('Unsupported archive entry type or compression.')
            if name not in ('library.json', 'manifest.json'):
                if not name.startswith('covers/') or name != 'covers/' + str(cover_name(name)):
                    raise ValueError('Unexpected archive entry.')
                if entry.file_size > MAX_LEGACY_COVER_BYTES:
                    raise ValueError('Archive cover exceeds entry size limit.')
            elif entry.file_size > (MAX_MANIFEST if name == 'manifest.json' else MAX_JSON):
                raise ValueError('Archive metadata exceeds size limit.')
        manifest = parse_json(archive.read('manifest.json'), limit=MAX_MANIFEST)
        if not isinstance(manifest, dict) or manifest.get('format') != 1 or not isinstance(manifest.get('files'), dict):
            raise ValueError('Unsupported backup format.')
        files = manifest['files']
        if ('manifest.json' in files or set(names) != set(files) | {'manifest.json'} or 'library.json' not in files or
                any(not isinstance(h, str) or not re.fullmatch(r'[0-9a-f]{64}', h) for h in files.values())):
            raise ValueError('Backup manifest does not match archive.')
        data = db.validate_data(parse_json(archive.read('library.json')), tree_checked=True)
        missing = manifest.get('missing_covers', [])
        if not isinstance(missing, list) or any(not isinstance(n, str) or cover_name(n) != n for n in missing):
            raise ValueError('Invalid missing cover list.')
        required = cover_names(data)
        archived = {n[7:] for n in files if n.startswith('covers/')}
        if (len(missing) != len(set(n.casefold() for n in missing)) or
                len(required) != len(set(n.casefold() for n in required)) or
                archived & set(missing) or archived | set(missing) != required):
            raise ValueError('Backup cover inventory does not match library.')
        for name, expected in files.items():
            checksum = hashlib.sha256()
            count = 0
            limit = archive.getinfo(name).file_size
            target = stage / name if stage is not None else None
            if target is not None:
                checked_path(target, kind="file", missing=True)
                target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(name) as incoming, (target.open('xb') if target is not None else nullcontext(None)) as output:
                for chunk in iter(lambda: incoming.read(1024 * 1024), b''):
                    count += len(chunk)
                    if count > limit:
                        raise ValueError('Archive entry exceeds declared size.')
                    checksum.update(chunk)
                    if output is not None:
                        output.write(chunk)
            if count != limit:
                raise ValueError('Archive entry size mismatch.')
            actual = checksum.hexdigest()
            if actual != expected:
                raise ValueError('Backup checksum mismatch.')
    return data, missing


def restore_backup(db, source):
    """Validate before writing; preserve original library and never overwrite covers."""
    root = checked_path(db.data_folder, kind="dir")
    checked_path(db.covers_folder, kind="dir")
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as stage:
        data, missing = read_backup(db, source, Path(stage))
        recovery = root / 'backups' / f'before-restore-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.zip'
        try:
            db._load_data()
        except (ValueError, OSError):
            # Retain damaged JSON byte-for-byte; existing covers remain untouched.
            recovery = recovery.with_suffix('.json')
            checked_path(recovery.parent, kind="dir", missing=True)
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
                if target.is_symlink() or (target.exists() and (not regular_local_file(target) or digest(target) != digest(incoming))):
                    target = target.with_name(f'{uuid.uuid4().hex}{target.suffix}')
                checked_path(target, kind="file", missing=True)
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
    checked_path(folder, kind="dir", missing=True)
    folder.mkdir(parents=True, exist_ok=True)
    existing = sorted(p for p in folder.iterdir() if regular_local_file(p) and AUTO_NAME.fullmatch(p.name))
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
        checked_path(path, kind="file").rename(path.with_name(f'{path.name}.{uuid.uuid4().hex[:8]}.unverified'))
    for path in verified[:max(0, len(verified) - keep + 1)]:
        checked_path(path, kind="file").unlink()
    return destination


def restore_json_backup(db, source):
    """Recover older JSON backups, using covers that remain in local storage."""
    data = db.validate_data(read_json(source), tree_checked=True)
    root = checked_path(db.data_folder, kind="dir")
    checked_path(db.covers_folder, kind="dir")
    folder = root / 'backups'
    checked_path(folder, kind="dir", missing=True)
    folder.mkdir(parents=True, exist_ok=True)
    recovery = folder / f'before-restore-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.json'
    if Path(db.db_path).exists():
        copy_atomic(db.db_path, recovery)
    missing = sorted(name for name in cover_names(data)
                     if not regular_local_file(Path(db.covers_folder) / name))
    db.replace_from_backup(data)
    return recovery, missing
