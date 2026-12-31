"""Bind edits to their source for the lifetime of this local server."""
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from uuid import uuid4

from .extract import Invoice
from .review import review


@dataclass
class Source:
    fields: Invoice
    ocr: bool
    notices: list[str]
    initial: list[dict]


# Bounded local cache. Keep no PDFs, previews or entire OCR text here.
_sources = OrderedDict()
_lock = Lock()


def register(source):
    key = uuid4().hex
    with _lock:
        _sources[key] = source
        if len(_sources) > 64:
            _sources.popitem(last=False)
    return key


def lookup(key):
    with _lock:
        return _sources.get(key)


def compare(fields, source):
    result = review(fields, source.ocr)
    active = result['checks']
    for message in source.notices:
        active.append(dict(level='review', key='items', message=message))

    # Never allow edits to the ID or number to erase a source ledger match.
    for issue in source.initial:
        if issue['key'] == 'invoice_number' and issue['level'] == 'hold' and issue not in active:
            active.append(issue)
    keys = {issue['key'] for issue in active}
    result['resolved'] = [old for old in source.initial if old['key'] not in keys]
    result['edited'] = fields != source.fields
    result['can_record'] = not active
    if any(issue['level'] == 'hold' for issue in active):
        result['level'] = 'hold'
    elif active or result['edited']:
        result['level'] = 'review'
    else:
        result['level'] = 'clear'
    return result
