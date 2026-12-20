"""Offline structural catalog audit; not a linguistic quality certification."""
import json
from collections import Counter
from pathlib import Path
from string import Formatter
from translations import LANGUAGE_CODES, LANG_TR, LANG_EN


def _unique_mapping(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key!r}')
        result[key] = value
    return result


def _fields(template):
    """Validate replacement fields including conversion and format specification."""
    return Counter((field, spec, conversion) for _, field, spec, conversion
                   in Formatter().parse(template) if field is not None)


def audit_catalogs(root=None):
    root = Path(root) if root is not None else Path(__file__).resolve().parent / 'i18n'
    errors = []
    counts = {}
    reference = None
    if set(LANG_TR) != set(LANG_EN):
        errors.append('TR/EN core key mismatch')
    for key in LANG_EN.keys() & LANG_TR.keys():
        if _fields(LANG_TR[key]) != _fields(LANG_EN[key]):
            errors.append(f'TR/EN placeholder mismatch: {key}')
    for code in LANGUAGE_CODES[2:]:
        try:
            catalog = json.loads((root / f'{code.lower()}.json').read_text(encoding='utf-8'), object_pairs_hook=_unique_mapping)
            if not isinstance(catalog, dict) or set(catalog) != {'keys', 'phrases', 'pairs'} or not all(isinstance(v, dict) for v in catalog.values()):
                raise ValueError('Invalid catalog structure')
        except (OSError, ValueError) as exc:
            errors.append(f'{code}: {exc}')
            continue
        counts[code] = {section: len(entries) for section, entries in catalog.items()}
        if set(catalog['keys']) != set(LANG_EN):
            errors.append(f'{code}: core key mismatch')
        if reference is None:
            reference = {section: set(catalog[section]) for section in ('phrases','pairs')}
        else:
            for section, keys in reference.items():
                if set(catalog[section]) != keys:
                    errors.append(f'{code}: {section} key mismatch')
        for section, entries in catalog.items():
            for key, value in entries.items():
                try:
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError('Empty or non-text translation')
                    if section == 'keys':
                        source = LANG_EN[key]
                    elif section == 'pairs':
                        if key.count('\x1f') != 1:
                            raise ValueError('Invalid paired source key')
                        tr, source = key.split('\x1f')
                        if _fields(tr) != _fields(source):
                            raise ValueError('TR/EN source placeholder mismatch')
                    else:
                        source = key
                    if _fields(source) != _fields(value):
                        raise ValueError('Placeholder or format mismatch')
                except (KeyError, ValueError) as exc:
                    errors.append(f'{code}/{section}/{key!r}: {exc}')
    return {'languages': list(LANGUAGE_CODES), 'external_catalogs': counts, 'errors': errors,
            'note': 'Structural checks only; native-language review is still required.'}


if __name__ == '__main__':
    report = audit_catalogs()
    print(json.dumps(report, ensure_ascii=True, indent=2))
    raise SystemExit(bool(report['errors']))
