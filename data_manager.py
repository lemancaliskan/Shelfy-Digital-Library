"""Local JSON persistence, cover storage and library queries."""
import copy
import hashlib
import json
import os
import uuid
import shutil
import sys
import tempfile
from pathlib import Path
from reading_features import apply_reading, reading_of
from collection_features import LOAN_STATES, ownership_of, ownership_changes, loan_of, overdue, preview_catalog
from library_features import APP_VERSION, SCHEMA_VERSION, canonical, isbn_key, rating_of, smart_matches, validate_rules, metadata_changes, tags_of, search_key, journal_entries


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
    query = search_key(query.strip())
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
        if kind == "series" and (not canonical(name) or canonical(book.get("series")) != canonical(name)):
            return False
        if kind == "list" and name not in book.get("lists", []):
            return False
        if query:
            haystack = " ".join(search_key(book.get(field)) for field in searchable)
            haystack += " " + search_key(loan_of(book)["person"]) + " " + isbn_key(book.get('isbn')).lower()
            haystack += " " + " ".join(search_key(x) for x in tags_of(book))
            haystack += " " + " ".join(search_key(entry.get('text')) for _, _, entry in journal_entries(book))
            if not all(term in haystack for term in query.split()):
                return False
        for field in ("category", "subcategory", "language"):
            if filters.get(field) and filters[field] != book.get(field):
                return False
        if filters.get("stock") and state != {"available": "owned", "borrowed": "loaned_out"}.get(filters["stock"], filters["stock"]):
            return False
        if filters.get("status") and status != filters["status"]:
            return False
        if filters.get('tag') and not any(canonical(t) == canonical(filters['tag']) for t in tags_of(book)):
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

        os.makedirs(self.covers_folder, exist_ok=True)

        if not os.path.exists(self.db_path) and not (
            os.path.exists(self.db_path + '.bak') or
            any(Path(self.data_folder).glob('library.json.pre-*.bak')) or
            any((Path(self.data_folder) / 'backups').glob('*.zip'))
        ):
            self._save_data({"books": [], "custom_lists": []})

    def _load_data(self):
        # Cache validated snapshots, not mutable records returned to callers.
        stat = os.stat(self.db_path)
        signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino, stat.st_ctime_ns)
        if self._cache is not None and signature == self._cache_signature:
            return copy.deepcopy(self._cache)
        with open(self.db_path, 'r', encoding='utf-8-sig') as f:
            data = json.load(f)
        data = self.validate_data(data)
        self._cache, self._cache_signature = data, signature
        return copy.deepcopy(data)

    @staticmethod
    def validate_data(data):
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
        for book in data['books'] + deleted:
            if not isinstance(book.get('lists', []), list) or any(not isinstance(name, str) for name in book.get('lists', [])):
                raise ValueError('Invalid book collections.')
            reading_of(book)
            ownership_of(book)
            loan_of(book)
        if not isinstance(data.get('reading_goals', {}), dict):
            raise ValueError('Invalid reading goals.')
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
        os.makedirs(self.data_folder, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.data_folder, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            if os.path.exists(self.db_path) and not restoring:
                previous = self._load_data()
                if previous.get('schema_version', 1) < SCHEMA_VERSION:
                    migration_backup = self.db_path + {1: '.pre-3.2.bak', 2: '.pre-3.3.bak', 3: '.pre-3.4.bak', 4: '.pre-3.6.bak'}[previous.get('schema_version', 1)]
                    if not os.path.exists(migration_backup):
                        shutil.copy2(self.db_path, migration_backup)
                shutil.copy2(self.db_path, self.db_path + '.bak')
            os.replace(temp, self.db_path)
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

        if cover_path and cover_path != "default":
            if cover_path.startswith(("http://", "https://")):
                final_cover_path = self._download_cover(cover_path, book_id)
            elif os.path.exists(cover_path):
                ext = os.path.splitext(cover_path)[1]
                dest_path = os.path.join(self.covers_folder, f"{book_id}-{uuid.uuid4().hex[:8]}{ext}")
                shutil.copy(cover_path, dest_path)
                final_cover_path = os.path.relpath(dest_path, self.base_dir)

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
        data["books"].append(new_book)
        self._save_data(data)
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
        batches = self._load_data()['deleted_batches']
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
        return [item['book'] for batch in reversed(self._load_data()['deleted_batches']) for item in batch]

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
        return self._load_data()['series_lengths']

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
        return self._load_data()['smart_collections']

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
                if 'cover' in updated_data:
                    new_cover = updated_data.get('cover')

                    if new_cover and new_cover != "default":
                        old_cover_rel = book.get('cover', '')
                        is_same_file = False

                        if old_cover_rel and old_cover_rel != "default":
                            old_cover_abs = os.path.abspath(os.path.join(self.base_dir, old_cover_rel))
                            new_cover_abs = os.path.abspath(new_cover) if os.path.exists(new_cover) else new_cover
                            if old_cover_abs == new_cover_abs:
                                is_same_file = True

                        if not is_same_file:
                            if new_cover.startswith(("http://", "https://")):
                                updated_data['cover'] = self._download_cover(new_cover, book_id)
                            elif os.path.exists(new_cover):
                                ext = os.path.splitext(new_cover)[1]
                                dest_path = os.path.join(self.covers_folder, f"{book_id}-{uuid.uuid4().hex[:8]}{ext}")
                                shutil.copy(new_cover, dest_path)
                                updated_data['cover'] = os.path.relpath(dest_path, self.base_dir)
                            else:
                                updated_data['cover'] = book.get('cover')
                        else:
                            updated_data['cover'] = book.get('cover')
                    else:
                        updated_data['cover'] = "default" if not new_cover else new_cover

                data['books'][i].update(updated_data)
                if data['books'][i].get('reading_status') == 'read':
                    data['books'][i].pop('queue_position',None)
                self._save_data(data)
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
        data = self._load_data()
        return data.get("custom_lists", [])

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

    def _download_cover(self, url, book_id):
        return os.path.relpath(download_cover_file(url, self.covers_folder, book_id), self.base_dir)

    def get_reading_goals(self):
        return self._load_data()['reading_goals']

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
        data = self._load_data()
        return data.get("books", [])


def download_cover_file(url, folder, book_id):
    from urllib.request import urlopen, Request
    from PySide6.QtGui import QImageReader
    # TLS validation stays enabled; only user-triggered image downloads.
    fd, tmp = tempfile.mkstemp(dir=folder, suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as f:
            with urlopen(Request(url, headers={'User-Agent': f'Shelfy/{APP_VERSION}'}), timeout=10) as response:
                if not response.geturl().startswith(('http://', 'https://')):
                    raise ValueError('Unsupported cover URL.')
                size = 0
                while True:
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > 12 * 1024 * 1024:
                        raise ValueError('Cover image exceeds 12 MB.')
                    f.write(chunk)
        reader = QImageReader(tmp)
        reader.setDecideFormatFromContent(True)
        dimensions = reader.size()
        if not dimensions.isValid() or dimensions.width() * dimensions.height() > 30_000_000:
            raise ValueError('Invalid or oversized cover image.')
        fmt = bytes(reader.format()).lower()
        ext = {b'jpeg': '.jpg', b'jpg': '.jpg', b'png': '.png', b'webp': '.webp', b'bmp': '.bmp'}.get(fmt)
        if not ext or reader.read().isNull():
            raise ValueError('Unsupported or damaged cover image.')
        del reader
        dest = os.path.join(folder, f'{book_id}-{uuid.uuid4().hex[:8]}{ext}')
        os.replace(tmp, dest)
        return dest
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

