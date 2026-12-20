"""Pure library rules shared by persistence and the interface."""
import re
import unicodedata
from functools import lru_cache

APP_VERSION = '3.7.1'
SCHEMA_VERSION = 5


def canonical(value):
    value = unicodedata.normalize('NFKC', str(value or '')).casefold().replace('ı', 'i').replace('i\u0307', 'i')
    return ' '.join(value.split())


def _normalize_search(value):
    if value.isascii():
        return ' '.join(value.lower().split())
    return ''.join(c for c in unicodedata.normalize('NFKD', canonical(value)) if not unicodedata.combining(c))


_cached_search_key = lru_cache(maxsize=4096)(_normalize_search)


def search_key(value):
    # Reuse short repeated metadata, but do not retain unbounded journal text.
    value = str(value or '')
    return _cached_search_key(value) if len(value) <= 128 else _normalize_search(value)


def tags_of(book):
    raw = book.get('tags', [])
    if not isinstance(raw, list):
        return []
    return [x for x in raw if isinstance(x, str) and x.strip()]


def metadata_changes(details):
    result = {}
    for field in ('translator', 'edition'):
        if field in details:
            if not isinstance(details[field], str):
                raise ValueError('Invalid bibliographic field.')
            result[field] = details[field].strip()
    if 'series' in details:
        if not isinstance(details['series'], str):
            raise ValueError('Invalid series name.')
        result['series'] = details['series'].strip()
    if 'series_number' in details:
        number = details['series_number']
        if type(number) is not int or not 0 <= number <= 10000:
            raise ValueError('Invalid series number.')
        result['series_number'] = number
    if 'tags' in details:
        if not isinstance(details['tags'], list) or any(not isinstance(x, str) for x in details['tags']):
            raise ValueError('Invalid tags.')
        seen = set()
        result['tags'] = []
        for item in details['tags']:
            key = canonical(item)
            if key and key not in seen:
                result['tags'].append(item.strip())
                seen.add(key)
    return result


def journal_entries(book):
    for kind in ('notes', 'quotes'):
        raw = book.get(kind, [])
        for index, entry in enumerate(raw if isinstance(raw, list) else [raw] if raw else []):
            yield kind, index, entry if isinstance(entry, dict) else {'text': str(entry)}


def series_books(books, book):
    key = canonical(book.get('series'))
    if not key:
        return []
    def order(b):
        raw = b.get('series_number', 0)
        number = raw if type(raw) is int and raw > 0 else 0
        return not bool(number), number, canonical(b.get('title'))
    return sorted((b for b in books if canonical(b.get('series')) == key), key=order)


def isbn_key(value):
    return re.sub(r'[\s-]', '', str(value or '')).upper()


def valid_isbn(value):
    key = isbn_key(value)
    if not key:
        return True
    if re.fullmatch(r'\d{9}[\dX]', key):
        return sum((10-i)*(10 if c == 'X' else int(c)) for i, c in enumerate(key)) % 11 == 0
    if re.fullmatch(r'\d{13}', key):
        return sum(int(c)*(1 if i % 2 == 0 else 3) for i, c in enumerate(key)) % 10 == 0
    return False


def isbn_identity(value):
    """Compare valid ISBN-10 with its ISBN-13 (978) equivalent only."""
    key = isbn_key(value)
    if not key or not valid_isbn(key):
        return ''
    if len(key) == 10:
        prefix = '978' + key[:9]
        return prefix + str((-sum(int(c)*(1 if i%2 == 0 else 3) for i,c in enumerate(prefix))) % 10)
    return key


def duplicates(books, candidate, exclude_id=None):
    isbn = isbn_identity(candidate.get('isbn')) or isbn_key(candidate.get('isbn'))
    title, author = (canonical(candidate.get(k)) for k in ('title', 'author'))
    return [b for b in books if b.get('id') != exclude_id and (
        (isbn and isbn == (isbn_identity(b.get('isbn')) or isbn_key(b.get('isbn')))) or
        (title and author and title == canonical(b.get('title')) and author == canonical(b.get('author')))
    )]


def rating_of(book):
    value = book.get('rating', 0)
    return value if type(value) is int and 0 <= value <= 5 else 0


def smart_matches(book, rules):
    """All specified rules must match; empty rules are not a collection."""
    if not rules:
        return False
    for field, expected in rules.items():
        if field == 'min_rating':
            if rating_of(book) < expected:
                return False
        elif field == 'favorite':
            if bool(book.get('is_favorite') or 'Favorilerim' in book.get('lists', [])) != expected:
                return False
        elif field == 'tag':
            if not any(canonical(x) == canonical(expected) for x in tags_of(book)):
                return False
        elif field in ('format', 'pages', 'ownership', 'rating', 'loan_due'):
            from reading_features import reading_of
            from collection_features import ownership_of, overdue
            reading = reading_of(book)
            pages = reading['total_pages']
            actual = {'format': reading['format'], 'ownership': ownership_of(book), 'rating': rating_of(book),
                      'pages': 'unknown' if not pages else 'short' if pages <= 200 else 'medium' if pages <= 400 else 'long',
                      'loan_due': 'overdue' if overdue(book) else ''}[field]
            if actual != expected:
                return False
        elif field in ('category', 'subcategory', 'author', 'language', 'reading_status', 'series'):
            default = 'unread' if field == 'reading_status' else ''
            if canonical(book.get(field, default)) != canonical(expected):
                return False
        else:
            return False
    return True


def validate_rules(rules):
    if not isinstance(rules, dict) or not rules:
        raise ValueError('A smart collection requires at least one rule.')
    for key, value in rules.items():
        if key == 'min_rating':
            valid = type(value) is int and 1 <= value <= 5
        elif key == 'favorite':
            valid = type(value) is bool
        elif key == 'reading_status':
            valid = value in ('read', 'unread', 'in_progress')
        elif key == 'rating':
            valid = type(value) is int and 0 <= value <= 5
        elif key == 'format':
            valid = value in ('unspecified', 'print', 'ebook', 'audio')
        elif key == 'ownership':
            valid = value in ('owned', 'wishlist', 'borrowed_in', 'loaned_out', 'not_owned')
        elif key == 'pages':
            valid = value in ('unknown', 'short', 'medium', 'long')
        elif key == 'loan_due':
            valid = value == 'overdue'
        else:
            valid = key in ('category', 'subcategory', 'author', 'language', 'series', 'tag') and isinstance(value, str) and bool(value.strip())
        if not valid:
            raise ValueError('Invalid smart collection rule.')
