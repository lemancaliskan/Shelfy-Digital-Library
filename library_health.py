"""Local, read-only library diagnostics and explicit metadata normalization."""
from collections import defaultdict
import copy
from pathlib import Path
import unicodedata
from library_features import canonical, isbn_key, isbn_identity, tags_of, validate_rules
from organization import series_number
from reading_features import progress_issue

FIELDS = ('author', 'category', 'subcategory', 'tag')


def spelling_key(value):
    # Suggestions only: punctuation/diacritics may distinguish real names.
    return ''.join(c for c in unicodedata.normalize('NFKD', canonical(value)) if c.isalnum())


def metadata_values(books, field):
    if field not in FIELDS:
        raise ValueError('Unsupported metadata field.')
    counts = defaultdict(int)
    for b in books:
        for v in set(tags_of(b) if field == 'tag' else [b.get(field, '')]):
            if isinstance(v, str) and v.strip():
                counts[v] += 1
    return sorted(counts.items(), key=lambda x: (canonical(x[0]), x[0]))


def next_series_number(books, name):
    key = canonical(name)
    if not key:
        return 0
    used = {series_number(b) for b in books if canonical(b.get('series')) == key}
    return next((n for n in range(1, 10001) if n not in used), 0)


def audit_library(books, lengths=None):
    """Return review groups, never delete/merge or guess missing data."""
    lengths = lengths or {}
    result = []
    def add(kind, value, items):
        result.append({'kind': kind, 'value': str(value), 'ids': tuple(dict.fromkeys(b['id'] for b in items))})
    isbn, names, numbers = defaultdict(list), defaultdict(list), defaultdict(list)
    variants_title = defaultdict(list)
    for b in books:
        title, author = canonical(b.get('title')), canonical(b.get('author'))
        key = isbn_key(b.get('isbn'))
        if key:
            identity = isbn_identity(key)
            if not identity: add('invalid_isbn', b.get('isbn', ''), [b])
            isbn[identity or key].append(b)
        if title and author:
            names[(title, author)].append(b)
            variant = spelling_key(title)
            if variant: variants_title[(variant, author)].append(b)
        cover = b.get('cover')
        try:
            valid_cover = bool(cover and cover != 'default' and Path(cover).is_file())
        except (OSError, ValueError, TypeError):
            valid_cover = False
        if not valid_cover: add('cover', b.get('title', ''), [b])
        if not author: add('author_missing', b.get('title', ''), [b])
        if progress_issue(b): add('reading_progress', b.get('title', ''), [b])
        series, n = canonical(b.get('series')), series_number(b)
        if series and not n: add('number_missing', b.get('title', ''), [b])
        if n and not series: add('series_missing', b.get('title', ''), [b])
        if series and n:
            numbers[(series, n)].append(b)
            if lengths.get(series, 0) and n > lengths[series]: add('number_range', b.get('title', ''), [b])
    for key, items in isbn.items():
        if len(items) > 1: add('duplicate_isbn', key, items)
    for _, items in names.items():
        if len(items) > 1: add('duplicate_title', items[0].get('title', ''), items)
    for items in variants_title.values():
        if len({canonical(b.get('title')) for b in items}) > 1:
            add('variant_title', items[0].get('title', ''), items)
    for (series, n), items in numbers.items():
        if len(items) > 1: add('duplicate_number', f'{items[0].get("series", series)} · #{n}', items)
    for field in FIELDS:
        variants = defaultdict(lambda: defaultdict(list))
        for b in books:
            for value in tags_of(b) if field == 'tag' else [b.get(field, '')]:
                if isinstance(value, str) and spelling_key(value):
                    variants[spelling_key(value)][value].append(b)
        for group in variants.values():
            if len(group) > 1:
                add('variant_' + field, ' / '.join(sorted(group)), [b for items in group.values() for b in items])
    return result


def merge_metadata(data, field, source, target):
    """Atomic candidate; active records only. Preserve associated smart rules."""
    if field not in FIELDS or not isinstance(source, str) or not isinstance(target, str):
        raise ValueError('Invalid metadata change.')
    target = target.strip()
    if not source.strip() or not target or source == target:
        raise ValueError('Choose distinct, non-empty values.')
    candidate = copy.deepcopy(data)
    count = 0
    for b in candidate['books']:
        if field == 'tag':
            tags = tags_of(b)
            if source not in tags:
                continue
            # Collapse collisions with the chosen spelling, leave unrelated tags alone.
            out = []
            for tag in tags:
                value = target if tag == source else tag
                if canonical(value) == canonical(target):
                    if any(canonical(x) == canonical(target) for x in out): continue
                    value = target
                out.append(value)
            b['tags'] = out
        elif b.get(field) == source:
            b[field] = target
        else:
            continue
        count += 1
    if not count:
        raise ValueError('Source value no longer exists.')
    rules_count = 0
    # If another active spelling still matches the old rule, keep its meaning;
    # otherwise retarget the rule explicitly as part of the confirmed merge.
    old_remains = any(canonical(v) == canonical(source) for v, _ in metadata_values(candidate['books'], field))
    for entry in candidate.get('smart_collections', []):
        rules = entry['rules']
        if field in rules and canonical(rules[field]) == canonical(source) and (not old_remains or canonical(source) == canonical(target)):
            if rules[field] != target:
                rules[field] = target
                validate_rules(rules)
                rules_count += 1
    return candidate, count, rules_count
