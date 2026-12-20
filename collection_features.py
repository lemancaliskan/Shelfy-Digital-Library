"""Ownership, loans and CSV catalog interchange (independent of Qt)."""
import csv
import io
import os
import tempfile
import uuid
from datetime import date
from library_features import canonical, valid_isbn, rating_of
from atomic_io import replace_synced
from reading_features import FORMATS, reading_of

OWNERSHIP = ('owned', 'wishlist', 'borrowed_in', 'loaned_out', 'not_owned')
LOAN_STATES = ('borrowed_in', 'loaned_out')
CATALOG_FIELDS = ('title', 'author', 'isbn', 'year', 'publisher', 'category', 'subcategory', 'language',
                  'ownership', 'reading_status', 'rating', 'format', 'total_pages', 'summary', 'review',
                  'loan_person', 'loan_date', 'due_date')
MAX_CSV_BYTES = 20 * 1024 * 1024
MAX_CSV_ROWS = 20000


def ownership_of(book):
    value = book.get('ownership')
    if value is None:
        return 'owned' if book.get('owned', True) else 'loaned_out'
    if value not in OWNERSHIP:
        raise ValueError('Invalid ownership / Geçersiz sahiplik.')
    return value


def iso_date(value):
    if not value:
        return ''
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError('Invalid loan date / Geçersiz ödünç tarihi.')
    return value


def loan_of(book):
    raw = book.get('loan', {})
    if not isinstance(raw, dict):
        raise ValueError('Invalid loan data / Geçersiz ödünç bilgisi.')
    person = raw.get('person', '')
    if not isinstance(person, str):
        raise ValueError('Invalid loan contact / Geçersiz kişi.')
    start, due = (iso_date(raw.get(k, '')) for k in ('date', 'due_date'))
    if start and start > date.today().isoformat():
        raise ValueError('Loan date cannot be in the future / Ödünç tarihi gelecekte olamaz.')
    if start and due and due < start:
        raise ValueError('Due date precedes loan date / İade tarihi ödünç tarihinden önce olamaz.')
    return {'person': person, 'date': start, 'due_date': due}


def ownership_changes(book, changes):
    if not any(k in changes for k in ('ownership', 'owned', 'loan')):
        return {}
    previous = ownership_of(book)
    state = ownership_of(changes) if 'ownership' in changes or 'owned' in changes else previous
    loan = changes.get('loan', book.get('loan', {}) if previous == state else {})
    if state not in LOAN_STATES:
        loan = {}
    else:
        loan = loan_of({'loan': loan})
    return {'ownership': state, 'owned': state == 'owned', 'loan': loan}


def returned_ownership(book):
    state = ownership_of(book)
    if state not in LOAN_STATES:
        raise ValueError('No active loan / Aktif ödünç kaydı yok.')
    return 'owned' if state == 'loaned_out' else 'not_owned'


def overdue(book, today=None):
    if ownership_of(book) not in LOAN_STATES:
        return False
    due = loan_of(book)['due_date']
    return bool(due and due < (today or date.today().isoformat()))


def safe_cell(value):
    # Escape spreadsheet formulas and preserve literal leading apostrophes on round-trip.
    value = str(value if value is not None else '')
    if value.startswith("'") or value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')):
        return "'" + value
    return value


def unsafed_cell(value):
    if value.startswith("'") and safe_cell(value[1:]) == value:
        return value[1:]
    return value


def export_catalog(path, books):
    """Write catalog CSV atomically. This is not a full library backup."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, temp = tempfile.mkstemp(dir=folder, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=CATALOG_FIELDS)
            writer.writeheader()
            for book in books:
                reading, loan = reading_of(book), loan_of(book)
                row = {key: book.get(key, '') for key in CATALOG_FIELDS}
                row.update(ownership=ownership_of(book), rating=rating_of(book), format=reading['format'],
                           total_pages=reading['total_pages'], loan_person=loan['person'], loan_date=loan['date'], due_date=loan['due_date'])
                writer.writerow({k: safe_cell(v) for k, v in row.items()})
        replace_synced(temp, path)
        return True
    finally:
        if os.path.exists(temp):
            os.remove(temp)


def parse_catalog_row(row, *, shelfy_export=False):
    row = {k: unsafed_cell(v or '') if shelfy_export else (v or '') for k, v in row.items()}
    title, author = (row.get(k, '').strip() for k in ('title', 'author'))
    if not title or not author:
        raise ValueError('Title and author are required / Kitap adı ve yazar gerekli.')
    isbn = row.get('isbn', '').strip()
    if not valid_isbn(isbn):
        raise ValueError('Invalid ISBN / Geçersiz ISBN.')
    year = row.get('year', '').strip()
    if year and (not year.isascii() or not year.isdecimal() or not 1 <= int(year) <= 9999):
        raise ValueError('Invalid year / Geçersiz yıl.')
    status = row.get('reading_status', '').strip() or 'unread'
    if status not in ('read', 'unread', 'in_progress'):
        raise ValueError('Invalid reading status / Geçersiz okuma durumu.')
    state = row.get('ownership', '').strip() or 'owned'
    fmt = row.get('format', '').strip() or 'unspecified'
    rating, pages = (row.get(k, '').strip() or '0' for k in ('rating', 'total_pages'))
    if fmt not in FORMATS or not rating.isascii() or not rating.isdecimal() or not 0 <= int(rating) <= 5 or not pages.isascii() or not pages.isdecimal() or not 0 <= int(pages) <= 1000000:
        raise ValueError('Invalid rating, format or page count / Geçersiz puan, format veya sayfa sayısı.')
    book = {k: row.get(k, '').strip() for k in ('publisher', 'category', 'subcategory', 'language')}
    book.update(summary=row.get('summary', ''), review=row.get('review', ''))
    book.update(title=title, author=author, isbn=isbn, year=int(year) if year else None, reading_status=status,
                rating=int(rating), cover='default', lists=[], reading={'format': fmt, 'total_pages': int(pages), 'sessions': []})
    book.update(ownership_changes({}, {'ownership': state, 'loan': {'person': row.get('loan_person', '').strip(), 'date': row.get('loan_date', '').strip(), 'due_date': row.get('due_date', '').strip()}}))
    return book


def preview_catalog(path, existing):
    """Return validated rows and row-specific issues; skip duplicates by default."""
    with open(path, 'rb') as stream:
        raw = stream.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise ValueError('CSV exceeds 20 MB / CSV 20 MB sınırını aşıyor.')
    source = raw.decode('utf-8-sig')
    try:
        dialect = csv.Sniffer().sniff(source[:8192], delimiters=',;\t')
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(source, newline=''), dialect=dialect, strict=True)
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    if not {'title', 'author'} <= set(headers) or len(headers) != len(set(headers)):
        raise ValueError('CSV requires unique title and author columns / CSV title ve author sütunlarını içermeli.')
    reader.fieldnames = headers
    accepted, issues = [], []
    # Indexed duplicates keep large imports responsive.
    from library_features import isbn_key
    keys = set()
    def book_keys(book):
        isbn = isbn_key(book.get('isbn'))
        title, author = canonical(book.get('title')), canonical(book.get('author'))
        return ({('isbn', isbn)} if isbn else set()) | ({('title', title, author)} if title and author else set())
    for book in existing:
        keys.update(book_keys(book))
    for index, row in enumerate(reader, 1):
        if index > MAX_CSV_ROWS:
            raise ValueError('CSV exceeds 20,000 records / CSV 20.000 kayıt sınırını aşıyor.')
        line = reader.line_num
        try:
            if None in row:
                raise ValueError('Unexpected columns / Fazla sütun.')
            book = parse_catalog_row(row, shelfy_export=tuple(headers) == CATALOG_FIELDS)
            candidate_keys = book_keys(book)
            if candidate_keys & keys:
                raise ValueError('Duplicate book / Mükerrer kitap.')
            keys.update(candidate_keys)
            book['id'] = str(uuid.uuid4())
            accepted.append((line, book))
        except (ValueError, TypeError) as error:
            issues.append((line, str(row.get('title') or ''), str(error)))
    return accepted, issues
