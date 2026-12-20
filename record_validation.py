"""Validate known persisted fields without normalizing or deleting legacy data."""
import re
from reading_features import FORMATS, MAX_PAGES


def invalid(field):
    raise ValueError(f'Invalid library field: {field}. Restore a valid backup or repair a copy.')


def validate_book_fields(book):
    for field in ('title', 'author', 'publisher', 'category', 'subcategory', 'language',
                  'summary', 'review', 'series', 'translator', 'edition'):
        if field in book and book[field] is not None and not isinstance(book[field], str):
            invalid(field)
    for field in ('isbn', 'year'):
        if field in book and type(book[field]) not in (str, int, type(None)):
            invalid(field)
    for field in ('owned', 'is_favorite'):
        if field in book and type(book[field]) is not bool:
            invalid(field)
    if book.get('reading_status', 'unread') not in ('read', 'unread', 'in_progress'):
        invalid('reading_status')
    for field, maximum in (('rating', 5), ('series_number', 10000), ('queue_position', 1000000)):
        if field in book and (type(book[field]) is not int or not 0 <= book[field] <= maximum):
            invalid(field)
    if 'tags' in book and (not isinstance(book['tags'], list) or any(not isinstance(t, str) for t in book['tags'])):
        invalid('tags')
    for field in ('notes', 'quotes'):
        raw = book.get(field, [])
        if raw is None or isinstance(raw, str):
            continue
        if not isinstance(raw, list):
            invalid(field)
        for entry in raw:
            if isinstance(entry, str):
                continue
            if not isinstance(entry, dict):
                invalid(field)
            if 'text' in entry and not isinstance(entry['text'], str):
                invalid(field + '.text')
            if 'page' in entry and entry['page'] is not None:
                page = entry['page']
                if isinstance(page, str) and page.isascii() and page.isdecimal() and len(page) <= 7:
                    page = int(page)
                if type(page) is not int or not 0 <= page <= MAX_PAGES:
                    invalid(field + '.page')
            for flag in ('pinned', 'favorite'):
                if flag in entry and type(entry[flag]) is not bool:
                    invalid(field + '.' + flag)
            if 'created_on' in entry and entry['created_on'] is not None and not isinstance(entry['created_on'], str):
                invalid(field + '.created_on')
    # Called after reading_of and loan_of validate container structure.
    for session in book.get('reading', {}).get('sessions', []):
        if 'format' in session and session['format'] not in FORMATS:
            invalid('reading.sessions.format')
        if 'completed' in session and type(session['completed']) is not bool:
            invalid('reading.sessions.completed')
        for field in ('started_on', 'finished_on'):
            if field in session and not isinstance(session[field], str):
                invalid('reading.sessions.' + field)
        for entry in session.get('page_log', []):
            if abs(entry['delta']) > MAX_PAGES:
                invalid('reading.sessions.page_log.delta')
    for field in ('date', 'due_date'):
        if field in book.get('loan', {}) and not isinstance(book['loan'][field], str):
            invalid('loan.' + field)


def validate_goals(goals):
    if not isinstance(goals, dict) or any(not re.fullmatch(r'\d{4}(?:-(?:0[1-9]|1[0-2]))?', k) or
                                          type(v) is not int or not 0 <= v <= 100000 for k,v in goals.items()):
        invalid('reading_goals')
