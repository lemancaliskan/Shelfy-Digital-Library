"""Reading sessions, validated progress and date-based insights (no Qt dependency)."""
from copy import deepcopy
from datetime import date, datetime
from collections import Counter

FORMATS = ('unspecified', 'print', 'ebook', 'audio')
MAX_PAGES = 1_000_000


def normalize_date_input(value):
    """Convert a supported display format to ISO; preserve invalid input for validation."""
    value = value.strip()
    for pattern in ('%Y-%m-%d', '%d.%m.%Y', '%d/%m/%Y'):
        try:
            return datetime.strptime(value, pattern).date().isoformat()
        except ValueError:
            continue
    return value


def date_value(value):
    if not value:
        return ''
    if not isinstance(value, str):
        raise ValueError('Invalid date / Geçersiz tarih.')
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value or parsed > date.today():
        raise ValueError('Use YYYY-MM-DD, not a future date / YYYY-AA-GG kullanın, gelecek tarih olamaz.')
    return value


def count_value(value):
    if type(value) is not int or not 0 <= value <= MAX_PAGES:
        raise ValueError('Invalid page count / Geçersiz sayfa sayısı.')
    return value


def reading_of(book):
    raw = book.get('reading', {})
    if not isinstance(raw, dict):
        raise ValueError('Invalid reading data.')
    result = deepcopy(raw)
    result.setdefault('format', 'unspecified')
    result.setdefault('total_pages', 0)
    result.setdefault('sessions', [])
    if result['format'] not in FORMATS or not isinstance(result['sessions'], list):
        raise ValueError('Invalid reading data.')
    count_value(result['total_pages'])
    for session in result['sessions']:
        if not isinstance(session, dict) or not isinstance(session.get('page_log', []), list):
            raise ValueError('Invalid reading session.')
        count_value(session.get('page', 0))
        count_value(session.get('total_pages', 0))
        for field in ('started_on', 'finished_on'):
            date_value(session.get(field, ''))
        for entry in session.get('page_log', []):
            if not isinstance(entry, dict) or type(entry.get('delta')) is not int:
                raise ValueError('Invalid page history.')
            if not date_value(entry.get('date')):
                raise ValueError('Missing page history date.')
    return result


def current_session(book):
    sessions = reading_of(book)['sessions']
    return sessions[-1] if sessions else {}


def progress_of(book):
    reading = reading_of(book)
    total = reading['total_pages']
    page = reading['sessions'][-1].get('page', 0) if reading['sessions'] else 0
    return page, total, min(100, round(100 * page / total)) if total else None


def apply_reading(book, changes, *, today=None):
    """Apply status/progress together. Legacy read books get no invented dates.

    Completion is recorded only on explicit status transition or entered date.
    Page changes are signed corrections; marking read alone does not invent pages.
    """
    today = today or date.today().isoformat()
    old_status = book.get('reading_status', 'unread')
    status = changes.get('reading_status', old_status)
    if status not in ('unread', 'in_progress', 'read'):
        raise ValueError('Invalid reading status.')
    edit = changes.get('reading_update')
    if edit is None and status == old_status:
        return {}
    edit = edit or {}
    reading = reading_of(book)
    total = count_value(edit.get('total_pages', reading['total_pages']))
    fmt = edit.get('format', reading['format'])
    if fmt not in FORMATS:
        raise ValueError('Invalid book format.')
    sessions = reading['sessions']
    previous = sessions[-1] if sessions else {}
    reread = bool(edit.get('reread')) or (old_status == 'read' and status != 'read')
    if reread and old_status != 'read' and not previous.get('finished_on'):
        raise ValueError('Complete the current reading first / Önce mevcut okumayı bitirin.')
    base = {} if reread else previous
    page = count_value(edit.get('page', base.get('page', 0)))
    if total and page > total:
        raise ValueError('Current page exceeds total / Mevcut sayfa toplamı aşıyor.')
    started = date_value(edit.get('started_on', base.get('started_on', '')))
    finished = date_value(edit.get('finished_on', base.get('finished_on', '')))
    if reread and status != 'read':
        finished = ''
    if page and status == 'unread':
        status = 'in_progress'
    if total and page == total and (page != base.get('page', 0) or total != reading['total_pages'] or reread):
        status = 'read'
    if finished and status != 'read':
        if 'finished_on' in edit and finished != base.get('finished_on', ''):
            status = 'read'
        else:
            finished = ''
    if status == 'in_progress' and not started and (old_status != status or reread or page):
        started = today
    if status == 'read' and not finished and (old_status != 'read' or reread):
        finished = today
    if started and finished and started > finished:
        raise ValueError('Finish date precedes start / Bitiş tarihi başlangıçtan önce olamaz.')
    # Preserve completed history when starting another reading. Do not synthesize
    # dates for a legacy record; a legacy completion is retained as undated.
    if reread and not previous and old_status == 'read':
        sessions.append({'page': 0, 'total_pages': reading['total_pages'], 'format': reading['format'],
                         'started_on': '', 'finished_on': '', 'completed': True, 'page_log': []})
    if reread or previous or page or started or finished or (status != old_status and status == 'read'):
        session = dict(base, page=page, total_pages=total, format=fmt, started_on=started,
                       finished_on=finished, completed=status == 'read')
        log = deepcopy(base.get('page_log', []))
        delta = page - base.get('page', 0)
        if delta:
            if log and log[-1]['date'] == today:
                log[-1]['delta'] += delta
                if not log[-1]['delta']:
                    log.pop()
            else:
                log.append({'date': today, 'delta': delta})
        session['page_log'] = log
        if reread or not previous:
            sessions.append(session)
        else:
            sessions[-1] = session
    reading.update(format=fmt, total_pages=total, sessions=sessions)
    return {'reading': reading, 'reading_status': status}


def insights(books, year, month=None):
    prefix = f'{year:04d}' + (f'-{month:02d}' if month else '')
    monthly = [0] * 12
    categories, authors = Counter(), Counter()
    completed = pages = 0
    ratings = []
    for book in books:
        matched = False
        for session in reading_of(book)['sessions']:
            finish = session.get('finished_on', '')
            if session.get('completed') and finish.startswith(f'{year:04d}-'):
                monthly[int(finish[5:7])-1] += 1
                if finish.startswith(prefix):
                    completed += 1
                    matched = True
                    if book.get('category'):
                        categories[str(book['category'])] += 1
                    if book.get('author'):
                        authors[str(book['author'])] += 1
            pages += sum(x['delta'] for x in session.get('page_log', []) if x['date'].startswith(prefix))
        rating = book.get('rating')
        if matched and type(rating) is int and 1 <= rating <= 5:
            ratings.append(rating)
    return dict(completed=completed, pages=pages, average_rating=sum(ratings)/len(ratings) if ratings else None,
                monthly=monthly, categories=categories.most_common(5), authors=authors.most_common(5))


def all_time_insights(books):
    completed = undated = pages = 0
    for book in books:
        sessions = reading_of(book)['sessions']
        finished = [s for s in sessions if s.get('completed')]
        completed += len(finished)
        undated += sum(not s.get('finished_on') for s in finished)
        if book.get('reading_status') == 'read' and (not sessions or not sessions[-1].get('completed')):
            completed += 1
            undated += 1
        pages += sum(e['delta'] for s in sessions for e in s.get('page_log', []))
    return dict(completed=completed, undated=undated, pages=pages)
