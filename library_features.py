"""Pure library rules shared by persistence and the interface."""
import re
import unicodedata

APP_VERSION = '3.5.8'
SCHEMA_VERSION = 4


def canonical(value):
    value = unicodedata.normalize('NFKC', str(value or '')).casefold().replace('ı', 'i').replace('i\u0307', 'i')
    return ' '.join(value.split())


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


def duplicates(books, candidate, exclude_id=None):
    isbn = isbn_key(candidate.get('isbn'))
    title, author = (canonical(candidate.get(k)) for k in ('title', 'author'))
    return [b for b in books if b.get('id') != exclude_id and (
        (isbn and isbn == isbn_key(b.get('isbn'))) or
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
        elif field in ('category', 'subcategory', 'author', 'language', 'reading_status'):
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
        else:
            valid = key in ('category', 'subcategory', 'author', 'language') and isinstance(value, str) and bool(value.strip())
        if not valid:
            raise ValueError('Invalid smart collection rule.')
