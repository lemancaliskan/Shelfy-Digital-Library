"""Bounded UTF-8 JSON parsing for library, recovery and archive metadata."""
import json
import math
from atomic_io import MAX_JSON_BYTES, reject_json_constant, unique_json_object
from filesystem_security import checked_path

MAX_DEPTH = 100


def check_json_tree(value):
    stack = [iter((value,))]
    while stack:
        try:
            node = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        if len(stack) - 1 > MAX_DEPTH:
            raise ValueError('JSON nesting exceeds the limit.')
        if isinstance(node, dict):
            if any(not isinstance(k, str) for k in node):
                raise ValueError('Invalid JSON object key.')
            for key in node:
                if not key.isascii():
                    key.encode("utf-8")  # reject lone escaped surrogates
            stack.append(iter(node.values()))
        elif isinstance(node, list):
            stack.append(iter(node))
        elif isinstance(node, str) and not node.isascii():
            node.encode("utf-8")
        elif type(node) is float and not math.isfinite(node):
            raise ValueError('Invalid JSON number.')
        elif type(node) not in (str, int, float, bool, type(None)):
            raise ValueError('Invalid JSON value.')
    return value


def parse_json(raw, *, limit=MAX_JSON_BYTES):
    if len(raw) > limit:
        raise ValueError('JSON exceeds the size limit.')
    try:
        return check_json_tree(json.loads(raw.decode('utf-8-sig'), parse_constant=reject_json_constant,
                                          object_pairs_hook=unique_json_object))
    except RecursionError as exc:
        raise ValueError('JSON nesting exceeds the limit.') from exc


def read_json(path, *, limit=MAX_JSON_BYTES):
    path = checked_path(path, kind='file')
    if path.stat().st_size > limit:
        raise ValueError('JSON exceeds the size limit.')
    with path.open('rb') as stream:
        return parse_json(stream.read(limit + 1), limit=limit)
