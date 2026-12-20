"""Deterministic, read-only recommendations based solely on the local catalog."""
from collections import Counter, defaultdict
from itertools import islice
from library_features import canonical, tags_of, rating_of, isbn_identity
from collection_features import ownership_of
from organization import series_number


def features(book):
    out = {(field, canonical(book.get(field))) for field in ('author','category','subcategory','series') if canonical(book.get(field))}
    out.update(('tag', canonical(tag)) for tag in tags_of(book) if canonical(tag))
    return out


WEIGHTS = {'author': 5, 'category': 2, 'subcategory': 3, 'series': 6, 'tag': 2}


def positive(book):
    return bool(book.get('is_favorite') or 'Favorilerim' in book.get('lists', []) or rating_of(book) >= 4)


def available_unread(book):
    return book.get('reading_status', 'unread') == 'unread' and ownership_of(book) in ('owned','borrowed_in')


def series_context(books, lengths=None, include_gaps=True):
    """Only infer gaps in the catalog, not the existence of unpublished books."""
    lengths = lengths or {}
    groups = defaultdict(list)
    for b in books:
        if canonical(b.get('series')):
            groups[canonical(b['series'])].append(b)
    result = {}
    for key, items in groups.items():
        by_number = defaultdict(list)
        for b in items:
            n = series_number(b)
            if n: by_number[n].append(b)
        total = lengths.get(key, 0)
        if type(total) is not int or not 1 <= total <= 10000: total = 0
        highest = max(by_number, default=0)
        # Avoid guessing an ordering when the catalog is ambiguous.
        uncertain = len(items) != sum(len(v) for v in by_number.values()) or any(len(v)>1 for v in by_number.values()) or bool(total and highest > total)
        next_number = 1
        while next_number in by_number and len(by_number[next_number]) == 1 and by_number[next_number][0].get('reading_status') == 'read':
            next_number += 1
        candidate = by_number.get(next_number, [])
        next_id = candidate[0]['id'] if not uncertain and len(candidate)==1 and available_unread(candidate[0]) else None
        gap_count = max(highest,total) - len(by_number)
        gaps = tuple(islice((n for n in range(1, max(highest,total)+1) if n not in by_number), 20)) if include_gaps else ()
        result[key] = dict(name=items[0]['series'], next_id=next_id, gaps=gaps, gap_count=gap_count, total=total, uncertain=uncertain)
    return result


def recommendations(books, lengths=None, limit=20):
    """Explicit queue first, then safe series continuation and positive metadata affinity.
    No personal taste is fabricated for unrated or negative records.
    """
    affinity = Counter()
    for b in books:
        if positive(b):
            affinity.update(features(b))
    series = series_context(books, lengths, include_gaps=False)
    result = []
    for index,b in enumerate(books):
        if not available_unread(b): continue
        position = b.get('queue_position')
        queued = type(position) is int and position > 0
        key = canonical(b.get('series'))
        context = series.get(key)
        safe_next = bool(context and context['next_id'] == b['id'])
        # Explicit user queue overrides inference, never silently reorder it.
        if context and not safe_next and not queued: continue
        shared = {f for f in features(b) if affinity[f]}
        score = sum(WEIGHTS[f[0]] * min(affinity[f], 3) for f in shared)
        reasons = []
        if queued: reasons.append('queue')
        if safe_next: reasons.append('series_order')
        reasons.extend(sorted({f[0] for f in shared}))
        if not reasons: reasons.append('catalog_order')
        rank = (0,position,index) if queued else (1 if safe_next else 2,-score,index)
        result.append((rank, {'id':b['id'], 'reasons':tuple(reasons)}))
    result.sort(key=lambda row:row[0])
    return [r for _,r in result[:max(0,limit)]]


def related_books(books, anchor, limit=20):
    reference = features(anchor)
    rows = []
    for b in books:
        if b['id'] == anchor['id']: continue
        shared = reference & features(b)
        if shared:
            score = sum(WEIGHTS[f[0]] for f in shared)
            rows.append((-score, canonical(b.get('title')), b['id'], tuple(sorted({f[0] for f in shared}))))
    rows.sort()
    return [dict(id=id_, reasons=reasons) for _,_,id_,reasons in rows[:max(0,limit)]]


def earlier_unread(books, limit=20):
    """Catalog order only; legacy records do not have reliable acquisition dates."""
    return [b['id'] for b in books if available_unread(b)][:max(0,limit)]


def reading_profile(books):
    """Count recorded read books (not sessions or invented completion dates)."""
    counts = {f: Counter() for f in ('author','category')}
    names = {}
    rated = []
    for b in books:
        if b.get('reading_status') != 'read': continue
        for f in counts:
            value = b.get(f)
            if canonical(value):
                key = canonical(value); counts[f][key]+=1; names.setdefault((f,key),value)
        if rating_of(b): rated.append(rating_of(b))
    return dict(read=sum(b.get('reading_status')=='read' for b in books), rated=len(rated),
                average=sum(rated)/len(rated) if rated else None,
                **{f:[(names[f,k],n) for k,n in sorted(c.items(),key=lambda x:(-x[1],x[0]))[:5]] for f,c in counts.items()})


def collection_suggestions(books, existing, limit=12):
    """Validated existing rule vocabulary; skip equivalent saved rules."""
    def signature(rules):
        return tuple(sorted((k,canonical(v) if isinstance(v,str) else v) for k,v in rules.items()))
    seen = {signature(e['rules']) for e in existing}
    counts = Counter(); names = {}
    for b in books:
        if b.get('reading_status','unread') != 'unread': continue
        for f,v in features(b):
            if f not in ('author','category','tag'): continue
            counts[f,v]+=1
        for f in ('author','category'):
            if canonical(b.get(f)): names.setdefault((f,canonical(b[f])),b[f])
        for tag in tags_of(b): names.setdefault(('tag',canonical(tag)),tag)
    result=[]
    for (f,v),count in sorted(counts.items(),key=lambda x:(-x[1],x[0])):
        if count < 3: break
        rules = {f:names[f,v], 'reading_status':'unread'}
        sig=signature(rules)
        if sig not in seen:
            seen.add(sig); result.append(dict(rules=rules,count=count,field=f,value=names[f,v]))
        if len(result)>=limit: break
    return result if limit>0 else []
