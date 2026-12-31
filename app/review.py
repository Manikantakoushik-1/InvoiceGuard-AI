"""Independent arithmetic, date and duplicate checks against a local demo ledger."""
import json
import os
from pathlib import Path
import re
import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .extract import Invoice

ROOT = Path(__file__).parent
DB = Path(os.getenv("INVOICE_DB", ROOT.parent / "review.sqlite"))
SEED = json.loads((ROOT / "history.json").read_text())


def normalize(value):
    return ''.join(value.upper().split())


def initialize():
    with closing(sqlite3.connect(DB)) as conn, conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS ledger
            (supplier TEXT, number TEXT, status TEXT, currency TEXT, total TEXT,
             PRIMARY KEY(supplier, number))''')
        for item in SEED['invoices']:
            conn.execute('INSERT OR IGNORE INTO ledger VALUES (?,?,?,?,?)',
                         (item['supplier_id'], normalize(item['invoice_number']),
                          item['status'], item['currency'], item['total']))


def review(inv: Invoice, ocr=False):
    checks = []

    def flag(level, key, message):
        checks.append(dict(level=level, key=key, message=message))

    sid, number = normalize(inv.supplier_id), normalize(inv.invoice_number)
    supplier = SEED['suppliers'].get(sid)
    if not supplier:
        flag('review', 'supplier_id', 'Supplier ID missing or outside the sample directory.')
    if not inv.vendor.strip() or (supplier and inv.vendor.strip().casefold() != supplier.casefold()):
        flag('review', 'vendor', 'Verify the supplier name against the directory.')
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9._/-]*', number):
        flag('review', 'invoice_number', 'Missing or invalid invoice number. Duplicate check incomplete.')
    elif supplier:
        try:
            with closing(sqlite3.connect(DB.resolve().as_uri() + '?mode=ro', uri=True)) as conn:
                hit = conn.execute('SELECT status, currency, total FROM ledger WHERE supplier=? AND number=?',
                                   (sid, number)).fetchone()
            if hit:
                status, currency, total = hit
                flag('hold', 'invoice_number', f'Possible duplicate · {sid} / {number} is {status} in the local ledger ({currency} {total}).')
        except sqlite3.Error:
            flag('review', 'invoice_number', 'Ledger unavailable. Duplicate check incomplete.')
    if inv.currency.strip().upper() != 'USD':
        flag('review', 'currency', 'Verify currency. This prototype checks USD invoices only.')
    dates = []
    for key, title in [('invoice_date_raw','Invoice date'),('due_date_raw','Due date')]:
        value = getattr(inv, key)
        try:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
                raise ValueError
            dates.append(date.fromisoformat(value))
        except ValueError:
            flag('review', key, title + ' requires confirmation. Use YYYY-MM-DD.')
    if len(dates) == 2 and dates[1] < dates[0]:
        flag('review','due_date_raw','Due date precedes the invoice date.')

    def money(value, key, title):
        if re.fullmatch(r'\d{1,12}(?:\.\d{1,2})?', value):
            return Decimal(value)
        flag('review',key, title + ' is missing or invalid.')
        return None

    if not inv.items:
        flag('review', 'items', 'No line items extracted. Compare the original and enter missing rows.')
    amounts = []
    extras = []
    complete = True
    for i, item in enumerate(inv.items,1):
        tag = f'Line {i}'
        if not item.description.strip():
            flag('review','items', tag + ' has no description.')
        q = money(item.quantity,'items',tag + ' quantity')
        rate = money(item.unit_price,'items',tag + ' unit price')
        amount = money(item.amount,'items',tag + ' amount')
        if q == 0:
            flag('review','items', tag + ' quantity must be positive.')
        if None not in [q, rate, amount]:
            calc = (q * rate).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
            if calc != amount:
                flag('hold','items',f'{tag} should be {calc:.2f}. Printed amount is {amount:.2f}.')
        if amount is not None:
            (extras if item.kind == 'extra' else amounts).append(amount)
        else:
            complete = False
    subtotal = money(inv.subtotal, 'subtotal','Subtotal')
    tax = money(inv.tax,'tax','Tax')
    total = money(inv.total_printed,'total_printed','Total')
    if inv.items and complete and subtotal is not None and sum(amounts) != subtotal:
        flag('hold','subtotal', f'Line amounts add to {sum(amounts):.2f}. Subtotal is {subtotal:.2f}.')
    calculated = None
    extra_sum = sum(extras, Decimal('0'))
    if subtotal is not None and tax is not None and complete:
        expected = subtotal + extra_sum + tax
        calculated = f'{expected:.2f}'
        if total is not None and total != expected:
            adjustment = f' + {extra_sum:.2f}' if extras else ''
            flag('hold','total_printed',f'Total mismatch · {subtotal:.2f}{adjustment} + {tax:.2f} = {calculated}. Draft total is {total:.2f}.')
    if total == 0:
        flag('review','total_printed','Verify a zero total manually.')
    if ocr:
        flag('review','scan','Scanned document. Compare all recognized values with the image.')
    level = 'hold' if any(c['level']=='hold' for c in checks) else 'review' if checks else 'clear'
    return dict(level=level, checks=checks, calculated=calculated,
                lines_total=f'{sum(amounts):.2f}' if complete and amounts else None,
                additional=f'{extra_sum:.2f}' if complete else None)


def remember(inv):
    # Add a comparison reference only. No PDF, payment instruction or approval is saved.
    if review(inv)['level'] != 'clear':
        raise ValueError('Resolve all field and ledger warnings first.')
    try:
        with closing(sqlite3.connect(DB)) as conn, conn:
            conn.execute('INSERT INTO ledger VALUES (?,?,?,?,?)',
                         (normalize(inv.supplier_id), normalize(inv.invoice_number),
                          'recorded', 'USD', inv.total_printed))
    except sqlite3.Error as exc:
        raise ValueError('Reference already exists or ledger is unavailable.') from exc
