"""Local JSON persistence, cover storage and library queries."""
import json
import os
import uuid
import shutil
import sys
import tempfile


def normalize(value):
    """Normalize Turkish dotted and dotless I for library searches."""
    return str(value or "").replace("İ", "i").replace("I", "ı").casefold()


def is_favorite(book):
    # Preserve compatibility with libraries that stored favorites as a list.
    return bool(book.get("is_favorite") or "Favorilerim" in book.get("lists", []))


def filter_books(books, *, scope=("all", ""), query="", filters=None, sort_by="sort_newest"):
    """Filter and sort display records without modifying the source records."""
    filters = filters or {}
    kind, name = scope
    query = normalize(query.strip())
    searchable = ("title", "author", "isbn", "publisher", "category", "subcategory", "language")

    def matches(book):
        status = book.get("reading_status", "unread")
        owned = book.get("owned", True)
        if kind in ("read", "unread", "in_progress") and status != kind:
            return False
        if kind == "favorites" and not is_favorite(book):
            return False
        if kind == "borrowed" and owned:
            return False
        if kind == "list" and name not in book.get("lists", []):
            return False
        if query and not any(query in normalize(book.get(field)) for field in searchable):
            return False
        for field in ("category", "subcategory", "language"):
            if filters.get(field) and filters[field] != book.get(field):
                return False
        if filters.get("stock") and owned != (filters["stock"] == "available"):
            return False
        if filters.get("status") and status != filters["status"]:
            return False
        return True

    results = [book for book in books if matches(book)]
    if sort_by == "sort_newest":
        results.reverse()
    elif sort_by in ("sort_az", "sort_za"):
        results.sort(key=lambda book: normalize(book.get("title")), reverse=sort_by == "sort_za")
    return results


def get_base_path():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


class JSONManager:
    def __init__(self):
        self.base_dir = get_base_path()
        self.data_folder = os.path.join(self.base_dir, 'data')
        self.db_path = os.path.join(self.data_folder, 'library.json')
        self.covers_folder = os.path.join(self.data_folder, 'covers')

        os.makedirs(self.covers_folder, exist_ok=True)

        if not os.path.exists(self.db_path):
            self._save_data({"books": [], "custom_lists": []})

    def _load_data(self):
        # Never interpret damaged data as an empty library.
        with open(self.db_path, 'r', encoding='utf-8-sig') as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get('books'), list) or not isinstance(data.get('custom_lists', []), list):
            raise ValueError('Invalid library.json. Restore a valid backup before continuing.')
        if any(not isinstance(book, dict) for book in data['books']):
            raise ValueError('Invalid book record in library.json.')
        return data

    def _save_data(self, data):
        # Atomic replace and previous-version backup in the same directory.
        os.makedirs(self.data_folder, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.data_folder, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            if os.path.exists(self.db_path):
                self._load_data()
                shutil.copy2(self.db_path, self.db_path + '.bak')
            os.replace(temp, self.db_path)
        finally:
            if os.path.exists(temp):
                os.remove(temp)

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
                 cover_path=None):
        data = self._load_data()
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

        data["books"].append(new_book)
        self._save_data(data)
        return True

    def delete_book(self, book_id):
        data = self._load_data()
        book_to_delete = next((b for b in data["books"] if b['id'] == book_id), None)

        if book_to_delete:
            data["books"] = [b for b in data["books"] if b['id'] != book_id]
            self._save_data(data)
            # Keep cover files so the previous JSON backup is still recoverable.
            return True
        return False

    def update_book(self, book_id, updated_data):
        data = self._load_data()
        for i, book in enumerate(data['books']):
            if book['id'] == book_id:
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
                self._save_data(data)
                return True
        return False

    def get_custom_lists(self):
        data = self._load_data()
        return data.get("custom_lists", [])

    def add_custom_list(self, list_name):
        data = self._load_data()
        if "custom_lists" not in data:
            data["custom_lists"] = []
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
        from urllib.request import urlopen, Request
        from PySide6.QtGui import QImageReader
        # TLS validation stays enabled; only user-triggered image downloads.
        fd, tmp = tempfile.mkstemp(dir=self.covers_folder, suffix='.tmp')
        try:
            with os.fdopen(fd, 'wb') as f:
                with urlopen(Request(url, headers={'User-Agent': 'Shelfy/3.1.4'}), timeout=10) as response:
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
            dest = os.path.join(self.covers_folder, f'{book_id}-{uuid.uuid4().hex[:8]}{ext}')
            os.replace(tmp, dest)
            return os.path.relpath(dest, self.base_dir)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def get_all_books(self):
        data = self._load_data()
        return data.get("books", [])
