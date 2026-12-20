"""Local JSON persistence, cover storage and library queries."""
import copy
import hashlib
import json
import os
import uuid
import sys
import tempfile
from pathlib import Path
from reading_features import apply_reading, reading_of
from cover_security import is_remote_source, local_cover_path, bounded_copy, validate_raster, fetch_cover
from atomic_io import MAX_JSON_BYTES
from safe_json import read_json, check_json_tree
from filesystem_security import checked_path
from record_validation import validate_book_fields, validate_goals
from atomic_io import copy_atomic, sync_directory, replace_synced
from collection_features import LOAN_STATES, ownership_of, ownership_changes, loan_of, overdue, preview_catalog
from library_features import APP_VERSION, SCHEMA_VERSION, canonical, isbn_key, rating_of, smart_matches, validate_rules, metadata_changes, tags_of, search_key, journal_entries


def _copy_json_tree(value):
    """Detach a tree read from JSON; immutable scalar values can be shared.

    JSON decoding creates plain dict/list containers without shared mutable
    references. Preserve unknown fields and all nested containers; do not use
    for arbitrary in-memory objects or for persistence transactions.
    """
    kind = type(value)
    if kind is dict:
        return {key: _copy_json_tree(item) for key, item in value.items()}
    if kind is list:
        return [_copy_json_tree(item) for item in value]
    if kind in (str, int, float, bool, type(None)):
        return value
    return copy.deepcopy(value)


def normalize(value):
    """Normalize Turkish dotted and dotless I for library searches."""
    return str(value or "").replace("İ", "i").replace("I", "ı").casefold()


def is_favorite(book):
    # Preserve compatibility with libraries that stored favorites as a list.
    return bool(book.get("is_favorite") or "Favorilerim" in book.get("lists", []))


def filter_books(books, *, scope=("all", ""), query="", filters=None, sort_by="sort_newest", smart_rules=None):
    """Filter and sort display records without modifying the source records."""
    filters = filters or {}
    kind, name = scope
    terms = search_key(query.strip()).split()
    series_key = canonical(name) if kind == "series" else ""
    tag_key = canonical(filters["tag"]) if filters.get("tag") else ""
    searchable = ("title", "author", "isbn", "publisher", "category", "subcategory", "language", "summary", "review", "series", "translator", "edition")

    def matches(book):
        status = book.get("reading_status", "unread")
        state = ownership_of(book)
        if kind in ("read", "unread", "in_progress") and status != kind:
            return False
        if kind == "favorites" and not is_favorite(book):
            return False
        if kind in ("borrowed", "borrowed_in", "wishlist") and state != {"borrowed": "loaned_out", "borrowed_in": "borrowed_in", "wishlist": "wishlist"}[kind]:
            return False
        if kind == "loans":
            if state not in LOAN_STATES:
                return False
            if name in LOAN_STATES and state != name:
                return False
            if name == "overdue" and not overdue(book):
                return False
        if kind == "smart" and not smart_matches(book, smart_rules or {}):
            return False
        if kind == "series" and (not series_key or canonical(book.get("series")) != series_key):
            return False
        if kind == "list" and name not in book.get("lists", []):
            return False
        for field in ("category", "subcategory", "language"):
            if filters.get(field) and filters[field] != book.get(field):
                return False
        if filters.get("stock") and state != {"available": "owned", "borrowed": "loaned_out"}.get(filters["stock"], filters["stock"]):
            return False
        if filters.get("status") and status != filters["status"]:
            return False
        if filters.get('tag') and not any(canonical(t) == tag_key for t in tags_of(book)):
            return False
        if filters.get('author') and book.get('author') != filters['author']:
            return False
        reading = reading_of(book) if filters.get('format') or filters.get('pages') else {}
        if filters.get('format') and reading['format'] != filters['format']:
            return False
        if filters.get('rating') and rating_of(book) != int(filters['rating']):
            return False
        pages = reading.get('total_pages', 0)
        if filters.get('pages') and not {'unknown': pages == 0, 'short': 0 < pages <= 200, 'medium': 200 < pages <= 400, 'long': pages > 400}.get(filters['pages'], False):
            return False
        if filters.get('loan_due') == 'overdue' and not overdue(book):
            return False
        if terms:
            # Empty fields cannot contain a nonempty search term. Avoid
            # normalizing them, but preserve the combined-field semantics.
            parts = [search_key(value) for field in searchable if (value := book.get(field))]
            person = loan_of(book)["person"]
            if person:
                parts.append(search_key(person))
            if book.get('isbn'):
                parts.append(isbn_key(book['isbn']).lower())
            parts.extend(search_key(x) for x in tags_of(book))
            parts.extend(search_key(entry.get('text')) for _, _, entry in journal_entries(book))
            haystack = " ".join(parts)
            if not all(term in haystack for term in terms):
                return False
        return True

    results = [book for book in books if matches(book)]
    if sort_by == "sort_series":
        from organization import series_number
        results.sort(key=lambda b: (canonical(b.get("series")) == "", canonical(b.get("series")), not bool(series_number(b)), series_number(b), canonical(b.get("title"))))
    elif sort_by == "sort_newest":
        results.reverse()
    elif sort_by in ("sort_az", "sort_za"):
        results.sort(key=lambda book: normalize(book.get("title")), reverse=sort_by == "sort_za")
    elif sort_by in ('sort_author', 'sort_rating', 'sort_pages', 'sort_due'):
        if sort_by == 'sort_author':
            results.sort(key=lambda b: (not bool(b.get('author')), normalize(b.get('author'))))
        elif sort_by == 'sort_rating':
            results.sort(key=rating_of, reverse=True)
        elif sort_by == 'sort_pages':
            results.sort(key=lambda b: reading_of(b)['total_pages'], reverse=True)
        else:
            results.sort(key=lambda b: (loan_of(b)['due_date'] or '9999-12-31') if ownership_of(b) in ('loaned_out', 'borrowed_in') else '9999-12-31')
    return results


def get_base_path():
    if getattr(sys, 'frozen', False):
        return os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'Shelfy') if sys.platform == 'win32' else os.path.join(os.path.expanduser('~'), '.local', 'share', 'Shelfy')
    return os.path.dirname(os.path.abspath(__file__))


class JSONManager:
    def __init__(self):
        self.base_dir = get_base_path()
        self._cache = None
        self._cache_signature = None
        self.data_folder = os.path.join(self.base_dir, 'data')
        self.db_path = os.path.join(self.data_folder, 'library.json')
        self.covers_folder = os.path.join(self.data_folder, 'covers')

        checked_path(self.covers_folder, kind="dir", missing=True)
        checked_path(self.db_path, kind="file", missing=True)
        checked_path(Path(self.data_folder)/"backups", kind="dir", missing=True)
        os.makedirs(self.covers_folder, exist_ok=True)

        if not os.path.exists(self.db_path) and not (
            os.path.exists(self.db_path + '.bak') or
            any(Path(self.data_folder).glob('library.json.pre-*.bak')) or
            any((Path(self.data_folder) / 'backups').glob('*.zip')) or
            any((Path(self.data_folder) / 'backups').glob('*.json'))
        ):
            self._save_data({"books": [], "custom_lists": []})

    def _snapshot(self):
        # Internal read-only snapshot. Never expose it to external callers.
        stat = checked_path(self.db_path, kind="file").stat()
        signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino, stat.st_ctime_ns)
        if self._cache is not None and signature == self._cache_signature:
            return self._cache
        data = read_json(self.db_path)
        data = self.validate_data(data, tree_checked=True)
        self._cache, self._cache_signature = data, signature
        return data

    def validate_storage(self):
        """Validate the stored snapshot without copying or exposing it."""
        self._snapshot()

    def _load_data(self):
        return copy.deepcopy(self._snapshot())

    @staticmethod
    def validate_data(data, *, tree_checked=False):
        if not tree_checked:
            check_json_tree(data)
        if not isinstance(data, dict) or not isinstance(data.get('books'), list) or not isinstance(data.get('custom_lists', []), list):
            raise ValueError('Invalid library.json. Restore a valid backup before continuing.')
        if any(not isinstance(book, dict) for book in data['books']):
            raise ValueError('Invalid book record in library.json.')
        version = data.get('schema_version', 1)
        if type(version) is not int or not 1 <= version <= SCHEMA_VERSION:
            raise ValueError('Unsupported library schema version.')
        for key in ('smart_collections', 'deleted_batches'):
            if not isinstance(data.get(key, []), list):
                raise ValueError('Invalid library metadata.')
        for entry in data.get('smart_collections', []):
            if not isinstance(entry, dict) or not isinstance(entry.get('name'), str):
                raise ValueError('Invalid smart collection.')
            validate_rules(entry.get('rules'))
        for batch in data.get('deleted_batches', []):
            if not isinstance(batch, list) or any(not isinstance(item, dict) or not isinstance(item.get('book'), dict) or type(item.get('index')) is not int for item in batch):
                raise ValueError('Invalid deleted book history.')
        ids = [book.get('id') for book in data['books']]
        if any(not isinstance(i, str) or not i for i in ids) or len(ids) != len(set(ids)):
            raise ValueError('Invalid or duplicate book ID.')
        if any(not isinstance(name, str) for name in data.get('custom_lists', [])):
            raise ValueError('Invalid collection name.')
        deleted = [item['book'] for batch in data.get('deleted_batches', []) for item in batch]
        all_ids = ids + [book.get('id') for book in deleted]
        if any(not isinstance(i, str) or not i for i in all_ids) or len(all_ids) != len(set(all_ids)):
            raise ValueError('Invalid or duplicate book ID in recovery history.')
        from backup_manager import cover_name
        for book in data['books'] + deleted:
            cover_name(book.get('cover'))
            if not isinstance(book.get('lists', []), list) or any(not isinstance(name, str) for name in book.get('lists', [])):
                raise ValueError('Invalid book collections.')
            reading_of(book)
            ownership_of(book)
            loan_of(book)
            validate_book_fields(book)
        validate_goals(data.get('reading_goals', {}))
        data.setdefault('reading_goals', {})
        data.setdefault('custom_lists', [])
        data.setdefault('smart_collections', [])
        data.setdefault('deleted_batches', [])
        lengths = data.setdefault('series_lengths', {})
        if not isinstance(lengths, dict) or any(not isinstance(k, str) or not k or canonical(k) != k or type(v) is not int or not 1 <= v <= 10000 for k, v in lengths.items()):
            raise ValueError('Invalid series lengths.')
        return data

    def _save_data(self, data, *, restoring=False):
        data = self.validate_data(dict(data, schema_version=SCHEMA_VERSION))
        # Atomic replace and previous-version backup in the same directory.
        checked_path(self.data_folder, kind="dir", missing=True)
        checked_path(self.db_path, kind="file", missing=True)
        os.makedirs(self.data_folder, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.data_folder, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False, allow_nan=False)
                f.flush()
                if f.tell() > MAX_JSON_BYTES:
                    raise ValueError('Library JSON exceeds the size limit.')
                os.fsync(f.fileno())
            if os.path.exists(self.db_path) and not restoring:
                previous = self._snapshot()
                if previous.get('schema_version', 1) < SCHEMA_VERSION:
                    migration_backup = self.db_path + {1: '.pre-3.2.bak', 2: '.pre-3.3.bak', 3: '.pre-3.4.bak', 4: '.pre-3.6.bak'}[previous.get('schema_version', 1)]
                    if not os.path.exists(migration_backup):
                        copy_atomic(self.db_path, migration_backup)
                copy_atomic(self.db_path, self.db_path + '.bak')
            os.replace(temp, self.db_path)
            sync_directory(self.data_folder)
            self._cache = None
            self._cache_signature = None
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    def replace_from_backup(self, data):
        """Called only after verified restore and a recovery snapshot."""
        self._save_data(data, restoring=True)

    def get_books_for_display(self):
        """Return books with local cover paths resolved for display."""
        books = self.get_all_books()
        for book in books:
            cover = book.get("cover")
            if cover and cover != "default":
                filename = os.path.basename(cover.replace("\\", "/"))
                book["cover"] = os.path.join(self.covers_folder, filename)
        return books

    def add_book(self, title, author, isbn, year, publisher, category, subcategory, language, owned, reading_status,
                 cover_path=None, **details):
        data = self._load_data()
        metadata = metadata_changes(details)
        if details.get('collection') and details['collection'] not in data['custom_lists']:
            raise ValueError('Unknown collection.')
        book_id = str(uuid.uuid4())
        final_cover_path = "default"

        new_book = {
            "id": book_id,
            "title": title,
            "author": author,
            "isbn": isbn,
            "year": year,
            "publisher": publisher,
            "category": category,
            "subcategory": subcategory,
            "language": language,
            "owned": owned,
            "reading_status": reading_status,
            "cover": final_cover_path,
            "lists": []
        }

        new_book.update(metadata)
        if details.get('collection'):
            new_book['lists'].append(details['collection'])
        new_book.update(ownership_changes(new_book, {'ownership': details.get('ownership', ownership_of(new_book)), 'loan': details.get('loan', {})}))
        for key in ('rating', 'summary', 'review', 'notes', 'quotes'):
            if key in details:
                new_book[key] = details[key]
        # Cataloguing an already-read book does not establish its completion date.
        if details.get('reading_update') is not None:
            new_book.update(apply_reading(new_book, {'reading_status': reading_status, 'reading_update': details['reading_update']}))
        # Validate metadata before creating a cover; only a committed record owns it.
        data["books"].append(new_book)
        if cover_path and cover_path != "default":
            self.validate_data(data)
        created_cover = self._store_new_cover(cover_path, book_id)
        if created_cover:
            new_book['cover'] = created_cover
        self._save_with_new_cover(data, created_cover)
        return True

    def delete_book(self, book_id):
        return self.delete_books([book_id])

    def delete_books(self, book_ids):
        data = self._load_data()
        ids = set(book_ids)
        batch = [{'index': i, 'book': book} for i, book in enumerate(data['books']) if book['id'] in ids]
        if not batch:
            return False
        data['books'] = [book for book in data['books'] if book['id'] not in ids]
        data['deleted_batches'].append(batch)
        self._save_data(data)
        return True

    def last_deletion(self):
        """Identify the latest undo batch without changing the library."""
        batches = self._snapshot()['deleted_batches']
        if not batches or not batches[-1]:
            return 0, ''
        ids = [item['book'].get('id') for item in batches[-1]]
        token = hashlib.sha256(json.dumps([len(batches), ids], ensure_ascii=False).encode('utf-8')).hexdigest()
        return len(ids), token

    def deleted_count(self):
        return self.last_deletion()[0]

    def undo_delete(self):
        data = self._load_data()
        if not data['deleted_batches']:
            return False
        batch = data['deleted_batches'][-1]
        existing = {book['id'] for book in data['books']}
        if any(item['book']['id'] in existing for item in batch):
            raise ValueError('Cannot restore a book whose ID already exists.')
        for item in sorted(batch, key=lambda item: item['index']):
            book = item['book']
            # Recreate a removed collection rather than lose original membership.
            for name in book.get('lists', []):
                if name != 'Favorilerim' and name not in data['custom_lists']:
                    data['custom_lists'].append(name)
            data['books'].insert(max(0, min(item['index'], len(data['books']))), book)
        data['deleted_batches'].pop()
        self._save_data(data)
        return True

    def get_deleted_books(self):
        return [copy.deepcopy(item['book']) for batch in reversed(self._snapshot()['deleted_batches']) for item in batch]

    def restore_deleted(self, book_ids):
        data = self._load_data()
        ids = set(book_ids)
        changed = False
        # Reverse chronological order preserves original insertion positions.
        for batch in reversed(data['deleted_batches']):
            still_missing = 0
            for item in sorted(batch, key=lambda x: x['index']):
                book = item['book']
                if book['id'] not in ids:
                    still_missing += 1
                    continue
                for name in book.get('lists', []):
                    if name != 'Favorilerim' and name not in data['custom_lists']:
                        data['custom_lists'].append(name)
                data['books'].insert(max(0, min(item['index'] - still_missing, len(data['books']))), book)
                changed = True
            batch[:] = [item for item in batch if item['book']['id'] not in ids]
        if changed:
            data['deleted_batches'] = [batch for batch in data['deleted_batches'] if batch]
            self._save_data(data)
        return changed

    def forget_deleted(self, book_ids):
        # Remove recovery entries only; existing backups and cover files are untouched.
        data = self._load_data()
        ids = set(book_ids)
        before = sum(len(b) for b in data['deleted_batches'])
        batches = [[item for item in batch if item['book']['id'] not in ids] for batch in data['deleted_batches']]
        if sum(map(len, batches)) == before:
            return False
        data['deleted_batches'] = [b for b in batches if b]
        self._save_data(data)
        return True

    def get_series_lengths(self):
        return copy.deepcopy(self._snapshot()['series_lengths'])

    def set_series_length(self, name, total):
        key = canonical(name)
        if not key or type(total) is not int or not 0 <= total <= 10000:
            raise ValueError('Invalid series length.')
        data = self._load_data()
        books = [b for b in data['books'] if canonical(b.get('series')) == key]
        if not books:
            return False
        from organization import series_number
        if total and total < max(map(series_number, books)):
            raise ValueError('Series length cannot be smaller than an existing book number.')
        if total:
            data['series_lengths'][key] = total
        else:
            data['series_lengths'].pop(key, None)
        self._save_data(data)
        return True

    def rename_series(self, old_name, new_name, *, merge=False):
        """One atomic save; preserve books, recovery history and smart rules."""
        old, new = canonical(old_name), canonical(new_name)
        if not old or not new or not isinstance(new_name, str):
            raise ValueError('Series name is required.')
        data = self._load_data()
        books = data['books'] + [item['book'] for batch in data['deleted_batches'] for item in batch]
        if not any(canonical(b.get('series')) == old for b in data['books']):
            return False
        target_exists = any(canonical(b.get('series')) == new for b in books) or new in data['series_lengths']
        if new != old and target_exists and not merge:
            raise ValueError('Series already exists. Use merge.')
        for book in books:
            if canonical(book.get('series')) == old or (merge and canonical(book.get('series')) == new):
                book['series'] = new_name.strip()
        for entry in data['smart_collections']:
            if canonical(entry['rules'].get('series')) == old:
                entry['rules']['series'] = new_name.strip()
        if old != new:
            lengths = data['series_lengths']
            total = max(lengths.pop(old, 0), lengths.get(new, 0))
            if total:
                lengths[new] = total
        self._save_data(data)
        return True

    def rename_collection(self, old_name, new_name):
        data = self._load_data()
        new_name = new_name.strip()
        if old_name not in data['custom_lists']:
            return False
        if not new_name or canonical(new_name) in {'favorilerim', 'favorites', 'all', 'all_list', 'favoriler', 'tümü', 'tüm kitaplar', 'all books'} or any(canonical(x) == canonical(new_name) for x in data['custom_lists'] if x != old_name) or any(canonical(x['name']) == canonical(new_name) for x in data['smart_collections']):
            raise ValueError('Collection name is empty or already in use.')
        if old_name == new_name:
            return False
        data['custom_lists'] = [new_name if x == old_name else x for x in data['custom_lists']]
        for book in data['books'] + [item['book'] for batch in data['deleted_batches'] for item in batch]:
            if 'lists' in book:
                book['lists'] = list(dict.fromkeys(new_name if x == old_name else x for x in book['lists']))
        self._save_data(data)
        return True

    def move_collection(self, name, delta):
        data = self._load_data()
        names = data['custom_lists']
        if name not in names or delta not in (-1, 1):
            return False
        index = names.index(name)
        target = index + delta
        if not 0 <= target < len(names):
            return False
        names[index], names[target] = names[target], names[index]
        self._save_data(data)
        return True

    def bulk_update(self, book_ids, *, status=None, favorite=None, collection=None):
        data = self._load_data()
        ids = set(book_ids)
        if status is not None and status not in ('read', 'unread', 'in_progress'):
            raise ValueError('Invalid reading status.')
        if collection is not None and collection not in data.get('custom_lists', []):
            raise ValueError('Unknown collection.')
        changed = False
        for book in data['books']:
            if book['id'] not in ids:
                continue
            changed = True
            if status is not None:
                book.update(apply_reading(book, {'reading_status': status}))
                if status == 'read':
                    book.pop('queue_position',None)
            if favorite is not None:
                book['is_favorite'] = bool(favorite)
                book['lists'] = [name for name in book.get('lists', []) if name != 'Favorilerim']
            if collection is not None and collection not in book.setdefault('lists', []):
                book['lists'].append(collection)
        if changed:
            self._save_data(data)
        return changed

    def get_smart_collections(self):
        return copy.deepcopy(self._snapshot()['smart_collections'])

    def save_smart_collection(self, name, rules, old_name=None):
        name = name.strip()
        validate_rules(rules)
        data = self._load_data()
        if not name or any(canonical(name) == canonical(x) for x in data.get('custom_lists', [])) or any(canonical(name) == canonical(x['name']) for x in data['smart_collections'] if x['name'] != old_name):
            raise ValueError('Collection name is empty or already in use.')
        entry = {'name': name, 'rules': dict(rules)}
        if old_name is not None:
            for i, current in enumerate(data['smart_collections']):
                if current['name'] == old_name:
                    data['smart_collections'][i] = entry
                    break
            else:
                return False
        else:
            data['smart_collections'].append(entry)
        self._save_data(data)
        return True

    def delete_smart_collection(self, name):
        data = self._load_data()
        data['smart_collections'] = [x for x in data['smart_collections'] if x['name'] != name]
        self._save_data(data)
        return True

    def update_book(self, book_id, updated_data):
        data = self._load_data()
        for i, book in enumerate(data['books']):
            if book['id'] == book_id:
                updated_data = dict(updated_data)
                updated_data.update(metadata_changes(updated_data))
                updated_data.update(ownership_changes(book, updated_data))
                reading_changes = apply_reading(book, updated_data)
                updated_data.pop('reading_update', None)
                updated_data.update(reading_changes)
                change_cover = 'cover' in updated_data
                requested_cover = updated_data.pop('cover', None)
                old_cover = book.get('cover')
                book.update(updated_data)
                if book.get('reading_status') == 'read':
                    book.pop('queue_position', None)
                created_cover = None
                if change_cover:
                    if not requested_cover or requested_cover == 'default':
                        book['cover'] = 'default'
                    elif requested_cover != old_cover:
                        old_abs = os.path.abspath(os.path.join(self.base_dir, old_cover or 'default'))
                        new_abs = requested_cover if is_remote_source(requested_cover) else os.path.abspath(local_cover_path(requested_cover))
                        if old_abs != new_abs:
                            self.validate_data(data)
                            created_cover = self._store_new_cover(requested_cover, book_id)
                            if created_cover:
                                book['cover'] = created_cover
                self._save_with_new_cover(data, created_cover)
                return True
        return False

    def preview_metadata_merge(self, field, source, target):
        from library_health import merge_metadata
        _, count, rules = merge_metadata(self._load_data(), field, source, target)
        return count, rules

    def merge_metadata(self, field, source, target, *, expected=None):
        from library_health import merge_metadata
        candidate, count, rules = merge_metadata(self._load_data(), field, source, target)
        if expected is not None and (count, rules) != expected:
            raise ValueError('Library changed; preview the operation again.')
        self._save_data(candidate)
        return count, rules

    def get_custom_lists(self):
        return copy.deepcopy(self._snapshot().get("custom_lists", []))

    def add_custom_list(self, list_name):
        data = self._load_data()
        if "custom_lists" not in data:
            data["custom_lists"] = []
        if any(canonical(list_name) == canonical(x['name']) for x in data['smart_collections']):
            raise ValueError('Collection name is already in use.')
        if list_name not in data["custom_lists"]:
            data["custom_lists"].append(list_name)
            self._save_data(data)

    def delete_custom_list(self, list_name):
        data = self._load_data()

        if "custom_lists" in data and list_name in data["custom_lists"]:
            data["custom_lists"].remove(list_name)

        for book in data.get("books", []):
            if "lists" in book and list_name in book["lists"]:
                book["lists"].remove(list_name)

        self._save_data(data)

    def _store_new_cover(self, source, book_id):
        """Create an immutable managed file, never derive a path from an unsafe ID."""
        if not source or source == 'default':
            return None
        if is_remote_source(source):
            return self._download_cover(source, book_id)
        source = local_cover_path(source)
        checked_path(self.covers_folder, kind="dir")
        fd, temp = tempfile.mkstemp(dir=self.covers_folder, suffix='.tmp')
        try:
            with os.fdopen(fd, 'wb') as output, source.open('rb') as incoming:
                bounded_copy(incoming, output)
            fmt, _ = validate_raster(temp)
            extension = {b'jpeg': '.jpg', b'png': '.png', b'bmp': '.bmp', b'webp': '.webp'}[fmt]
            destination = Path(self.covers_folder) / managed_cover_filename(book_id, extension)
            replace_synced(temp, destination)
            return os.path.relpath(destination, self.base_dir)
        finally:
            Path(temp).unlink(missing_ok=True)

    def _save_with_new_cover(self, data, created_cover):
        try:
            self._save_data(data)
        except Exception:
            # The primary JSON was not published. Never remove the previous cover.
            if created_cover:
                try:
                    (Path(self.base_dir) / created_cover).unlink(missing_ok=True)
                except OSError:
                    pass  # Unreferenced file can be quarantined later.
            raise

    def _download_cover(self, url, book_id):
        return os.path.relpath(download_cover_file(url, self.covers_folder, book_id), self.base_dir)

    def get_reading_goals(self):
        return copy.deepcopy(self._snapshot()['reading_goals'])

    def save_reading_goal(self, period, target):
        import re
        if not re.fullmatch(r'\d{4}(?:-(?:0[1-9]|1[0-2]))?', period) or type(target) is not int or not 0 <= target <= 100000:
            raise ValueError('Invalid reading goal.')
        data = self._load_data()
        if target:
            data['reading_goals'][period] = target
        else:
            data['reading_goals'].pop(period, None)
        self._save_data(data)
        return True

    def import_catalog(self, path, approved_rows):
        """Revalidate the source and commit all approved records in one write."""
        data = self._load_data()
        accepted, _ = preview_catalog(path, data['books'])
        # Compare normalized rows rather than generated IDs.
        strip_id = lambda rows: [(line, {k: v for k, v in book.items() if k != 'id'}) for line, book in rows]
        if strip_id(accepted) != strip_id(approved_rows):
            raise ValueError('CSV or library changed; preview again / CSV veya kütüphane değişti; yeniden önizleyin.')
        if accepted:
            data['books'].extend(book for _, book in accepted)
            self._save_data(data)
        return len(accepted)

    def save_reading_queue(self, ids):
        data = self._load_data()
        eligible = {b['id'] for b in data['books'] if b.get('reading_status') != 'read'}
        if not isinstance(ids, list) or any(not isinstance(i,str) or i not in eligible for i in ids) or len(ids) != len(set(ids)):
            raise ValueError('Invalid reading queue.')
        positions = {i:n for n,i in enumerate(ids,1)}
        for b in data['books']:
            if b['id'] in positions:
                b['queue_position'] = positions[b['id']]
            else:
                b.pop('queue_position',None)
        self._save_data(data)
        return True

    def get_all_books(self):
        return _copy_json_tree(self._snapshot().get("books", []))


def managed_cover_filename(book_id, extension):
    from backup_manager import cover_name
    try:
        prefix = str(uuid.UUID(str(book_id)))
    except (ValueError, AttributeError):
        # Older libraries may use non-UUID IDs; preserve the ID, not its path syntax.
        prefix = str(uuid.uuid4())
    name = f'{prefix}-{uuid.uuid4().hex[:8]}{extension}'
    if cover_name(name) != name:
        raise ValueError('Unsafe cover filename.')
    return name


def download_cover_file(url, folder, book_id):
    checked_path(folder, kind="dir")
    fd, tmp = tempfile.mkstemp(dir=folder, suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as output:
            fetch_cover(url, output, user_agent=f'Shelfy/{APP_VERSION}')
        fmt, _ = validate_raster(tmp)
        ext = {b'jpeg': '.jpg', b'png': '.png', b'webp': '.webp', b'bmp': '.bmp'}[fmt]
        dest = os.path.join(folder, managed_cover_filename(book_id, ext))
        replace_synced(tmp, dest)
        return dest
    finally:
        Path(tmp).unlink(missing_ok=True)
