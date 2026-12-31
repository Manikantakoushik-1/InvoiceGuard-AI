"""Local PDF extraction. Only the OCR stage uses a learned model."""
import os
import re
import subprocess
from typing import Literal
from .fees import NUMBER, ADJUSTMENT, fixed_charge
from base64 import b64encode

import pymupdf
from pydantic import BaseModel, ConfigDict, Field


class Row(BaseModel):
    model_config = ConfigDict(str_max_length=250)
    description: str
    quantity: str
    unit_price: str
    amount: str
    kind: Literal["item", "fee", "extra"] = "item"


class Invoice(BaseModel):
    model_config = ConfigDict(str_max_length=250)
    vendor: str = ""
    supplier_id: str = ""
    invoice_number: str = ""
    invoice_date_raw: str = ""
    due_date_raw: str = ""
    currency: str = ""
    subtotal: str = ""
    tax: str = ""
    total_printed: str = ""
    items: list[Row] = Field(default_factory=list, max_length=100)


def search(pattern, text):
    match = re.search(pattern, text, re.I | re.M)
    return match[1].strip() if match else ""


_INVOICE_NUMBER_LABEL = re.compile(
    r"\b(?:invoice\s*(?:number|no\.?|id|ref(?:erence)?\.?|#)"
    r"|inv\.?\s*(?:number|no\.?|#))",
    re.I,
)
_IDENTIFIER_TOKEN = re.compile(r"(?<![A-Z0-9])([A-Z0-9][A-Z0-9._/-]{1,39})(?![A-Z0-9])", re.I)
_EXCLUDED_CONTEXT = re.compile(
    r"\b(?:purchase\s+order|customer\s+(?:id|code|reference|number|no)|reference|account|"
    r"quote|quotation|suite|unit|work\s+order|job\s+(?:number|no\.?|id)|contract\s+(?:number|no\.?|ref)|"
    r"supplier\s+(?:id|code)|vendor\s+(?:id|code)|"
    r"phone|telephone|tel\.?|fax|e-?mail|issued|issue\s+date|date|due|bill\s+to|ship\s+to|terms)\b",
    re.I,
)


def _valid_invoice_candidate(value, *, explicit=False):
    """Accept an identifier-shaped token, not a phone or purchase-order key."""
    token = value.strip("\t \r\n.,;:|()[]{}<>")
    if not 2 <= len(token) <= 40:
        return ""
    if re.match(r"^PO(?:\d|[-_./])", token.upper()) or token.upper().startswith("P.O."):
        return ""
    if re.match(r"^(?:PHONE|TEL|FAX)[-_./]", token.upper()):
        return ""
    has_letters = bool(re.search(r"[A-Z]", token, re.I))
    has_digits = bool(re.search(r"\d", token))
    # Most supplier invoice IDs contain letters and digits. Short numeric IDs
    # are accepted only beside an explicit invoice label; long digit strings
    # are deliberately rejected because they are indistinguishable from phones.
    if has_letters and has_digits:
        return token
    if explicit and token.isdigit() and len(token) <= 6:
        return token
    return ""


def _invoice_candidates(value, *, explicit=False):
    # Pipe/semicolon-separated columns often append PO or customer references.
    value = re.split(r"[|;]", value, maxsplit=1)[0]
    # An explicit label must be followed by an identifier, not explanatory
    # prose such as "with payment" followed later by an amount or phone number.
    value = value.lstrip(" \t:#-([{.")
    first = _IDENTIFIER_TOKEN.search(value)
    if not first or value[:first.start()].strip(" \t:#-([{."):
        return []
    first_candidate = _valid_invoice_candidate(first.group(1), explicit=explicit)
    if not first_candidate:
        return []
    found = [first_candidate]
    for match in _IDENTIFIER_TOKEN.finditer(value, first.end()):
        candidate = _valid_invoice_candidate(match.group(1), explicit=explicit)
        if candidate and candidate not in found:
            found.append(candidate)
    return found



def _context_line_is_excluded(line):
    po_label = re.search(r"\b(?:purchase\s+order|p\.?\s*o\.?)(?:\s|[:#-]|$)", line, re.I)
    return bool(_EXCLUDED_CONTEXT.search(line) or po_label)


def _invoice_number_from_text(lines, notices):
    """Identify invoice numbers conservatively; ambiguous candidates stay blank."""
    explicit = []
    unresolved_explicit_label = False
    for index, line in enumerate(lines):
        # A PDF text line may contain several columns with separate labels.
        labels = list(_INVOICE_NUMBER_LABEL.finditer(line))
        for position, match in enumerate(labels):
            end = labels[position + 1].start() if position + 1 < len(labels) else len(line)
            tail = line[match.end():end].strip()
            candidates = _invoice_candidates(tail, explicit=True) if tail else []
            label_only = not tail.strip(" \t:#-")
            at_start = not line[:match.start()].strip()
            if label_only and at_start and len(labels) == 1 and index + 1 < len(lines):
                next_line = lines[index + 1]
                if not _context_line_is_excluded(next_line):
                    candidates = _invoice_candidates(next_line, explicit=True)
            explicit.extend(candidates)
            if not candidates and at_start:
                unresolved_explicit_label = True

    # An explicit field is stronger evidence than proximity to a heading.
    candidates = list(dict.fromkeys(explicit))
    if candidates:
        if len(candidates) == 1:
            return candidates[0]
        notices.append(
            "Multiple plausible invoice numbers found in explicitly labeled fields. "
            "Confirm the correct value against the original invoice."
        )
        return ""
    if unresolved_explicit_label:
        notices.append(
            "An invoice-number label was present but its value could not be identified safely. "
            "Verify the number against the original invoice."
        )
        return ""

    # Some suppliers print a conventional INV-... identifier without a label.
    # Restrict this fallback to the header area and ignore unrelated reference lines.
    prefixed = []
    for line in lines[:15]:
        if _context_line_is_excluded(line):
            continue
        without_email = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Z]{2,}", " ", line, flags=re.I)
        for match in _IDENTIFIER_TOKEN.finditer(without_email):
            token = _valid_invoice_candidate(match.group(1))
            if token and re.match(r"^INV(?:[-_./]|\d)", token, re.I):
                prefixed.append(token)
    prefixed = list(dict.fromkeys(prefixed))
    if prefixed:
        if len(prefixed) == 1:
            return prefixed[0]
        notices.append(
            "Multiple plausible invoice numbers found near the document header. "
            "Confirm the correct value against the original invoice."
        )
        return ""

    # Last resort: inspect only a few lines around an invoice heading. This
    # avoids treating arbitrary account, PO, customer, or telephone references
    # elsewhere in the document as invoice numbers.
    contextual = []
    heading_indexes = [
        i for i, line in enumerate(lines[:12])
        if re.search(r"\binvoice\b", line, re.I)
        and not re.search(r"\binvoice\s+(?:to|date|number|no\.?|id|ref)\b", line, re.I)
    ]
    for heading_index in heading_indexes:
        for line_index in range(heading_index, min(heading_index + 4, len(lines))):
            line = lines[line_index]
            if line_index == heading_index:
                # Only consider text after the word INVOICE on the heading line.
                split = re.search(r"\binvoice\b", line, re.I)
                line = line[split.end():] if split else ""
                # Keep ambiguous unlabelled values, but drop unrelated columns.
                columns = re.split(r"[|;]", line)
                line = " ".join(col for col in columns if not _context_line_is_excluded(col))
            if _context_line_is_excluded(line):
                continue
            line = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Z]{2,}", " ", line, flags=re.I)
            for match in _IDENTIFIER_TOKEN.finditer(line):
                token = _valid_invoice_candidate(match.group(1))
                if token:
                    contextual.append(token)

    contextual = list(dict.fromkeys(contextual))
    if len(contextual) == 1:
        return contextual[0]
    if len(contextual) > 1:
        notices.append(
            "Multiple plausible invoice numbers found near the invoice heading. "
            "Confirm the correct value against the original invoice."
        )
    return ""


def parse(text, notices=None):
    if notices is None:
        notices = []
    # Keep line boundaries. A missing number must never consume the next line.
    text = "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())
    vendor = search(r"^(?:vendor|supplier) *: *(.+)$", text)
    if not vendor:
        vendor = search(r"^(.+?) +invoice$", text)
    inv = Invoice(
        vendor=vendor,
        supplier_id=search(r"\b(?:supplier|vendor) *(?:id|code) *[:#-]? *([\w./-]+)$", text),
        invoice_number=_invoice_number_from_text(text.splitlines(), notices),
        invoice_date_raw=search(r"\b(?:invoice date|issued|issue date) *:? *(.+)$", text),
        due_date_raw=search(r"\b(?:due date|payment due date|due) *:? *([0-9].*)$", text),
        currency=search(r"\b(USD|GBP|EUR|INR|CAD|AUD)\b", text).upper()
    )
    price = r"\$?(" + NUMBER + ")"
    currencies = set(re.findall(r"\b(?:USD|GBP|EUR|INR|CAD|AUD)\b", text.upper()))
    if len(currencies) > 1:
        notices.append("Multiple currency codes found. Confirm the currency and charges against the source.")
    for key, label in [('subtotal', r'sub[ -]?total'), ('tax', r'(?:sales tax|tax|vat)(?: *\([^)]*\))?'),
                       ('total_printed', r'(?:grand total|invoice total|total|amount due)')]:
        value = search(r'^' + label + r' *:? *(?:[A-Z]{3} *)?' + price + r' *(?:[A-Z]{3})?$', text)
        setattr(inv, key, value.replace(',', ''))
    after_subtotal = False
    seen = set()
    for line in text.splitlines():
        if re.match(r"sub[ -]?total\b", line, re.I):
            after_subtotal = True
            continue
        match = re.fullmatch(r"(.+?) +(\d+(?:\.\d+)?) +" + price + " +" + price, line)
        if match:
            desc, qty, rate, total = match.groups()
            row = Row(description=desc, quantity=qty, unit_price=rate.replace(',', ''),
                      amount=total.replace(',', ''))
        elif charge := fixed_charge(line):
            label, value = charge
            row = Row(description=label, quantity="1", unit_price=value, amount=value,
                      kind="extra" if after_subtotal else "fee")
        else:
            if ADJUSTMENT.search(line) and len(notices) < 8:
                notices.append(f"Check unparsed adjustment against the source: {line[:100]}")
            continue
        identity = (row.description.casefold().rstrip(":"), row.amount)
        if identity in seen and ADJUSTMENT.search(row.description):
            notices.append(f"Repeated charge for {row.description}. Verify both entries against the original.")
        seen.add(identity)
        inv.items.append(row)
        if len(inv.items) > 100:
            raise ValueError("Too many rows")
    return Invoice.model_validate(inv.model_dump())


def inspect_pdf(content):
    if not content.startswith(b'%PDF-'):
        raise ValueError('Choose a valid PDF document.')
    try:
        with pymupdf.open(stream=content, filetype='pdf') as doc:
            if doc.needs_pass:
                raise ValueError('Unlock the PDF before uploading.')
            if len(doc) != 1:
                raise ValueError('Use a single-page invoice. No pages were processed.')
            page = doc[0]
            if not 50 <= min(page.rect.width, page.rect.height) <= max(page.rect.width, page.rect.height) <= 3200:
                raise ValueError('Unsupported page dimensions.')
            scale = min(220 / 72, 2600 / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            image = pix.tobytes('png')
            raw = page.get_text(sort=True)
    except RuntimeError as exc:
        raise ValueError('Cannot read this PDF. Try an unlocked, undamaged copy.') from exc
    if len(raw) > 60000:
        raise ValueError('Too much text for a single invoice.')
    method = 'PDF text'
    if len(raw.strip()) < 60 or not re.search(r'invoice|total|amount due', raw, re.I):
        method = 'Tesseract OCR'
        try:
            proc = subprocess.run([os.getenv('TESSERACT_CMD', 'tesseract'), 'stdin', 'stdout',
                                   '-l', 'eng', '--psm', '6'], input=image, capture_output=True,
                                  check=True, timeout=18, env={**os.environ,'OMP_THREAD_LIMIT':'1'})
            raw = proc.stdout.decode('utf-8', errors='replace')
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError('OCR unavailable or timed out. Check Tesseract and English language data.') from exc
    if not raw.strip():
        raise ValueError('No readable text found. Request a clearer scan.')
    try:
        notices = []
        fields = parse(raw, notices)
    except ValueError as exc:
        raise ValueError('Unexpected layout or too many lines. Inspect the original manually.') from exc
    return dict(fields=fields.model_dump(), notices=notices, method=method, text=raw, preview=b64encode(image).decode())
