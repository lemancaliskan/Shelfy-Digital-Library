"""Local-only maintenance and display helpers; no UI or network dependency."""
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime
import json
import re
import uuid
from backup_manager import cover_names
from atomic_io import reject_json_constant
from library_features import canonical, tags_of


def tag_choices(books):
    values = {}
    for book in books:
        for tag in tags_of(book):
            values.setdefault(canonical(tag), tag)
    return sorted(values.values(), key=canonical)


def adjacent_book(books, book_id, delta):
    for i, book in enumerate(books):
        if book['id'] == book_id:
            target = i + delta
            return books[target] if 0 <= target < len(books) else None
    return None


def backup_snapshot(db):
    # The worker never shares the live JSONManager cache. Cover files are immutable
    # under normal editing; restore/maintenance are blocked while the job runs.
    data = db._load_data()
    return SimpleNamespace(data_folder=db.data_folder, covers_folder=db.covers_folder,
                           _load_data=lambda: data, validate_data=db.validate_data)


MANAGED = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}-[0-9a-f]{8}\.(?:jpg|jpeg|png|webp|bmp)', re.I)


def unused_covers(db):
    """Fail closed on unreadable recovery data. Never consider unknown files."""
    root = Path(db.data_folder)
    keep = {n.casefold() for n in cover_names(db._load_data())}
    recovery = set(root.glob('library.json*.bak')) | set((root/'backups').glob('*.json'))
    for path in recovery:
        if path.is_symlink() or not path.is_file():
            raise ValueError('Unsafe recovery file; cleanup cancelled.')
        data = db.validate_data(json.loads(path.read_text(encoding='utf-8-sig'), parse_constant=reject_json_constant))
        keep.update(n.casefold() for n in cover_names(data))
    folder = Path(db.covers_folder)
    if folder.is_symlink() or folder.resolve().parent != root.resolve():
        raise ValueError('Unsafe cover folder.')
    return sorted(p for p in folder.iterdir() if not p.is_symlink() and p.is_file()
                  and MANAGED.fullmatch(p.name) and p.name.casefold() not in keep)


def quarantine_covers(db, approved):
    """Move only still-unused managed files, never permanently delete them."""
    approved = {Path(p).name for p in approved}
    paths = [p for p in unused_covers(db) if p.name in approved]
    if not paths:
        return None, 0
    parent = Path(db.data_folder)/'unused-covers'
    if parent.is_symlink():
        raise ValueError('Unsafe quarantine folder.')
    target = parent / f'{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}'
    target.mkdir(parents=True, exist_ok=False)
    moved = []
    try:
        for path in paths:
            path.rename(target/path.name)
            moved.append(path)
    except OSError:
        for path in reversed(moved):
            (target/path.name).rename(path)
        raise
    return target, len(moved)
