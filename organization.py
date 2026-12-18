"""Local collection and series summaries, independent of Qt."""
from collections import defaultdict
from library_features import canonical, search_key, smart_matches, series_books


def collection_groups(books, manual, smart):
    memberships = defaultdict(list)
    for book in books:
        for name in set(book.get('lists', [])):
            memberships[name].append(book)
    result = [dict(kind='list', name=name, books=memberships[name], rules={}) for name in manual]
    result.extend(dict(kind='smart', name=e['name'], books=[b for b in books if smart_matches(b, e['rules'])],
                       rules=e['rules']) for e in smart)
    return result


def series_number(book):
    n = book.get('series_number')
    return n if type(n) is int and 1 <= n <= 10000 else 0


def series_groups(books, lengths=None):
    lengths = lengths or {}
    groups = defaultdict(list)
    for book in books:
        key = canonical(book.get('series'))
        if key:
            groups[key].append(book)
    result = []
    for key, items in groups.items():
        name = str(items[0]['series']).strip()
        ordered = series_books(items, items[0])
        numbers = {series_number(b) for b in ordered} - {0}
        total = lengths.get(key, 0)
        if type(total) is not int or not 1 <= total <= 10000:
            total = 0
        highest = max(numbers, default=0)
        # Gaps are missing *records*, not evidence of books that exist externally.
        missing = tuple(n for n in range(1, max(highest, total)+1) if n not in numbers)
        read = sum(b.get('reading_status') == 'read' for b in ordered)
        started = any(b.get('reading_status') in ('read', 'in_progress') for b in ordered)
        read_numbers = {series_number(b) for b in ordered if b.get('reading_status') == 'read'} - {0}
        complete = bool(total and highest <= total and all(n in read_numbers for n in range(1, total+1)))
        state = 'complete' if complete else 'reading' if started and read < len(ordered) else 'recorded_read' if read == len(ordered) else 'reading' if started else 'unstarted'
        result.append(dict(key=key, name=name, books=ordered, count=len(ordered), read=read, total=total,
                           missing=missing, inconsistent=bool(total and highest > total), state=state,
                           next_book=next((b for b in ordered if b.get('reading_status') != 'read'), None),
                           authors=sorted({str(b['author']) for b in ordered if b.get('author')}, key=canonical)))
    return sorted(result, key=lambda g: canonical(g['name']))


def organization_match(group, query):
    haystack = search_key(' '.join([group['name']] + group.get('authors', [])))
    return all(term in haystack for term in search_key(query).split())
