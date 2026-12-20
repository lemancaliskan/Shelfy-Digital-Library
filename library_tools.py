"""Local discovery and reading tools. No filesystem or network access here."""
from collections import Counter
from library_features import search_key, canonical, journal_entries
from reading_features import reading_of


def queue_books(books):
    return sorted((b for b in books if type(b.get('queue_position')) is int and b['queue_position'] > 0 and b.get('reading_status') != 'read'), key=lambda b:(b['queue_position'], b['id']))


def group_books(books, field):
    if field not in ('author', 'category', 'series', 'reading_status'):
        return [('', list(books))]
    groups = {}
    for b in books:
        value = str(b.get(field) or '')
        key = canonical(value)
        groups.setdefault(key, (value, []))[1].append(b)
    order = {'in_progress': 0, 'read': 1, 'unread': 2}
    keys = sorted(groups, key=lambda k:(order.get(k,3),k)) if field == 'reading_status' else sorted(groups, key=lambda k:(not bool(k), k))
    if field == 'series':
        # Respect numbered reading order inside a series; keep standalone books
        # and unnumbered entries in their original user-selected order.
        from organization import series_number
        for key in keys:
            if key:
                groups[key][1].sort(key=lambda b: (not bool(series_number(b)),series_number(b)))
    return [groups[k] for k in keys]


def discovery(books, collections, series, query, limit=100):
    terms = search_key(query).split()
    if not terms:
        return []
    rows = []
    limit = max(0, limit)
    if not limit:
        return rows
    def add(kind, title, subtitle, value):
        haystack = search_key(f'{title} {subtitle}')
        if all(t in haystack for t in terms):
            rows.append((kind, title, subtitle, value))
    for b in books:
        add('book', b.get('title',''), b.get('author',''), b['id'])
        if len(rows) >= limit:
            return rows
    authors = sorted({b.get('author') for b in books if b.get('author')}, key=canonical)
    for name in authors:
        add('author', name, '', name)
        if len(rows) >= limit:
            return rows
    for kind, name in collections:
        add(kind, name, '', name)
        if len(rows) >= limit:
            return rows
    for name in series:
        add('series', name, '', name)
        if len(rows) >= limit:
            return rows
    return rows[:limit]


def journal_text(book, entry):
    source = ' — '.join(str(book.get(k) or '') for k in ('title','author')).strip(' —')
    page = entry.get('page')
    return str(entry.get('text','')) + ('\n\n— '+source if source else '') + (f' · p. {page}' if page else '')


def journal_rows(books, kind='', flagged=False, newest=True):
    rows = [(b, k, i, e) for b in books for k,i,e in journal_entries(b) if (not kind or kind==k) and (not flagged or e.get('favorite' if k=='quotes' else 'pinned') is True)]
    # Undated legacy records are never assigned an invented date.
    def key(r):
        e=r[3]
        return str(e.get('created_on') or '')
    dated = [r for r in rows if key(r)]
    dated.sort(key=key, reverse=newest)
    rows = dated + [r for r in rows if not key(r)]
    return sorted(rows, key=lambda r: not bool(r[3].get('pinned') and r[1]=='notes'))


def recap(books, year, month=None):
    prefix=f'{year:04d}'+(f'-{month:02d}' if month else '')
    counts={k:Counter() for k in ('author','category','language','format')}
    completed=0
    rereads=0
    for b in books:
        reading=reading_of(b)
        seen=0
        for s in reading['sessions']:
            if not s.get('completed'):
                continue
            seen+=1
            if not str(s.get('finished_on') or '').startswith(prefix):
                continue
            completed+=1
            rereads+=seen>1
            for k in counts:
                value=(s.get('format') or reading['format']) if k=='format' else b.get(k)
                if value:
                    counts[k][str(value)]+=1
    return {'completed':completed,'rereads':rereads,**{k:v.most_common() for k,v in counts.items()}}
