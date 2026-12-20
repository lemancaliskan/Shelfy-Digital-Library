"""Reading sessions, validated progress and date-based insights (no Qt dependency)."""
from copy import deepcopy
from datetime import date, datetime
from collections import Counter

FORMATS = ('unspecified', 'print', 'ebook', 'audio')
MAX_PAGES = 1_000_000


def normalize_date_input(value):
    """Convert a supported display format to ISO; preserve invalid input for validation."""
    value = value.strip()
    for pattern in ('%Y-%m-%d', '%d.%m.%Y', '%d/%m/%Y', '%Y/%m/%d'):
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


def recorded_progress(book):
    """Return recorded session page and current edition total, without inference."""
    reading = reading_of(book)
    page = reading['sessions'][-1].get('page', 0) if reading['sessions'] else 0
    return page, reading['total_pages']


def progress_of(book):
    """Display completion independently of the dated page-reading log."""
    page, total = recorded_progress(book)
    if book.get('reading_status') == 'read':
        return total if total else page, total, 100
    return page, total, min(100, round(100 * page / total)) if total else None


def progress_issue(book):
    page, total = recorded_progress(book)
    status = book.get('reading_status', 'unread')
    return bool((status == 'read' and total and current_session(book) and page != total) or
                (status == 'unread' and page) or
                (status != 'read' and total and page >= total))


def resets_progress(book, status):
    return status == 'unread' and book.get('reading_status', 'unread') != 'unread' and bool(progress_of(book)[0])


def apply_reading(book, changes, *, today=None):
    """Apply status/progress together without inventing historical dates or page logs.

    Marking read implies completion, not a dated page-reading event. Only an
    explicitly entered page change contributes to the page log.
    """
    today = today or date.today().isoformat()
    old_status = book.get('reading_status', 'unread')
    status = changes.get('reading_status', old_status)
    if status not in ('unread', 'in_progress', 'read'):
        raise ValueError('Invalid reading status.')
    edit = changes.get('reading_update') or {}
    if not edit and status == old_status:
        return {}
    reading = reading_of(book)
    total = count_value(edit.get('total_pages', reading['total_pages']))
    fmt = edit.get('format', reading['format'])
    if fmt not in FORMATS:
        raise ValueError('Invalid book format.')
    sessions = reading['sessions']
    previous = sessions[-1] if sessions else {}
    if edit.get('reconcile'):
        # This explicit review action changes the display counter only. No
        # date, completion flag, historical edition total or page log changes.
        if old_status == status == 'read' and total and previous and progress_issue(book):
            raw = deepcopy(book['reading'])
            raw['sessions'][-1]['page'] = total
            return {'reading': raw, 'reading_status': status}
        return {}
    # Explicit reset retains earlier logged work as a separate, unfinished
    # session; it does not record negative pages on the reset date.
    reset = status == 'unread' and old_status == 'in_progress' and not edit.get('page', 0)
    reread = bool(edit.get('reread')) or (old_status == 'read' and status != 'read')
    if reread and old_status != 'read' and not previous.get('finished_on'):
        raise ValueError('Complete the current reading first / Önce mevcut okumayı bitirin.')
    fresh = reset or reread
    base = {} if fresh else previous
    old_page = base.get('page', 0)
    page = count_value(edit.get('page', old_page))
    if reset:
        page = 0
    if total and page > total and not (status == 'read' and 'page' not in edit):
        raise ValueError('Current page exceeds total / Mevcut sayfa toplamı aşıyor.')
    started = date_value(edit.get('started_on', base.get('started_on', '')))
    finished = date_value(edit.get('finished_on', base.get('finished_on', '')))
    if reset:
        started = finished = ''
    if reread and status != 'read':
        finished = ''
    if page and status == 'unread':
        status = 'in_progress'
    if total and page == total and status != 'unread':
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
    # Preserve undated legacy completion when beginning another reading.
    if fresh and old_status == 'read':
        if not previous:
            sessions.append({'page': 0, 'total_pages': reading['total_pages'], 'format': reading['format'],
                             'started_on': '', 'finished_on': '', 'completed': True, 'page_log': []})
        elif not previous.get('completed'):
            previous['completed'] = True
    if fresh or previous or page or started or finished or (status != old_status and status == 'read'):
        # The implicit completion page is not a claim about today's reading.
        stored_page = total if status == 'read' and total else page
        session = dict(base, page=stored_page, total_pages=total, format=fmt, started_on=started,
                       finished_on=finished, completed=status == 'read')
        log = deepcopy(base.get('page_log', []))
        delta = page - old_page if 'page' in edit and not reset else 0
        # Re-saving an already completed book must not turn an inferred page
        # count into dated reading activity.
        if old_status == 'read' and status == 'read' and not fresh:
            delta = 0
        if delta:
            if log and log[-1]['date'] == today:
                log[-1]['delta'] += delta
                if not log[-1]['delta']:
                    log.pop()
            else:
                log.append({'date': today, 'delta': delta})
        session['page_log'] = log
        if fresh or not previous:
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
