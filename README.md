# The Invoice That Almost Got Paid: Balaki Manikanta Koushik

**InvoiceGuard AI v0.2.1** · [Windows test guide](TEST-WINDOWS.md) · [Browser recording][demo] · [Verification log](docs/verification.md) · [Questions & assumptions](docs/questions.md)

## The problem, in my words

A clerk can type every figure correctly and still pay a supplier twice. The review desk puts the source next to the extracted values, checks the arithmetic, and looks for earlier paid, pending or locally recorded references. A person still decides what happens next.

Compare examples 02 and 03. Both invoices say INV-1042 for USD 108.00. Only Alder Office Supply matches the paid record. The difference is the supplier ID.

## Questions I asked (and the answers), and questions I'd still ask

The [open questions](docs/questions.md) are proposed for the council. No customer answers were available for this build. The most important unknown is whether a clerk can search pending and paid invoices using stable supplier IDs.

## Assumptions I made

- A local demonstration uses fictional, one-page English PDFs in USD, up to 10 MiB. No customer files are needed.
- The supplier directory and two historical references in [history.json](app/history.json) stand in for the council's ledger.
- The supported layout prints quantity, rate and amount on each item line. Tax is explicit, including zero. Recognized fixed fees printed above the subtotal are included in it. Charges below the subtotal are added once to the final total. See [fee labels](app/fees.py).
- A scan, uncertain date or incomplete check always needs attention. No status authorizes payment.

## What I built and how to run it

Use Python 3.12 and Tesseract 5 with English data. Tesseract is a separate program. Check `tesseract --version` and `tesseract --list-langs` for `eng`. Without it the digital samples still work, and scan uploads show an OCR error.

**Windows.** In a fresh folder open PowerShell beside README.md and run the following commands. The scripts use Python 3.12, create a virtual environment if needed and check the standard Tesseract location. Stop any earlier server with Ctrl+C.

```powershell
.\test-windows.cmd
.\start.cmd
```

For another installation path, set `$env:TESSERACT_CMD` to the full path of tesseract.exe before running the scripts.

**Linux or macOS.** With Tesseract installed, run these commands.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --port 8010
```

**Docker alternative.** From the project root, run `docker build -t invoiceguard .` then `docker run --rm -p 127.0.0.1:8010:8010 invoiceguard`. The image includes Tesseract. Its ledger is temporary. This recipe has not been run in the build workspace.

Open [the review desk](http://127.0.0.1:8010/) or [API docs](http://127.0.0.1:8010/docs). Choose a sample or upload a fictional PDF. Zoom the source, compare fields and edit doubtful values. Checks run again after edits. Export JSON to retain the source digest, original fields, edits and both sets of checks. The app discards unsaved edits on file change.

**Save reference** stores a local comparison key, total, currency and recorded status. A clean digital draft can be recorded. Corrected drafts require explicit confirmation after the checks pass. Resolved warnings remain in history. A paid, pending or recorded match on the original document stays blocked even if the key changes. A successful save freezes the current view. Reopening the invoice finds the saved reference. It does not indicate a payment. For a fresh demo, point INVOICE_DB to a new writable SQLite file before startup.

### Design choices

- [extract.py](app/extract.py) renders the actual page as a PNG, reads PDF text first and uses local Tesseract when text is sparse or lacks key labels. The invoice-number parser reads explicit labels first and falls back to the header. Conflicting explicit values trigger review. Header clues can still be misleading, including an unfamiliar reference next to the heading. Check the PDF. Numeric-only identifiers longer than six digits require confirmation.
- [review.py](app/review.py) uses decimal arithmetic, rounds line extensions to cents, checks dates and verifies supplier IDs against the directory. Case and whitespace are normalized on invoice keys. Punctuation and leading zeros are retained. A changed amount cannot bypass a matching key.
- [main.py](app/main.py) serves a static HTML/JS client alongside three POST endpoints for inspection, rechecking and saving a reference. SQLite enforces one entry per normalized key. Pydantic checks structure. It cannot prove a value was read correctly.
- **Known limits.** A wrong OCR digit can hide a duplicate. Mixed text/image pages, unusual labels, supplier aliases, credits and separate fees can be missed. Arithmetic can agree even with incorrect source values. For example, the tool checks the tax amount in the sum but does not verify the printed tax rate or determine which items are taxable. No purchase order or receipt matching. This is a local single-user prototype without authentication, an audit service or production file isolation. The server keeps up to 64 recent inspections in memory, including the original structured fields, source warnings and OCR flag. The inspection ID expires on eviction or restart. Use one server process. Do not expose it as a public upload service or use real invoices.

### Working with the API

Send a PDF as multipart field `file` to `POST /invoices/inspect`. Use the returned `inspection_id` and edited `fields` in a JSON object for `POST /invoices/check` and `POST /invoices/reference`. An edited reference also requires `confirm_edits: true`. The local UI handles this automatically. An expired session needs a new inspection.

The parser records each explicit flat fee as quantity 1. Row kinds are `item`, `fee` (included in subtotal) and `extra` (after subtotal). A percentage or unrecognized adjustment may require manual review. The parser never treats a difference between sums as proof that a fee exists. Some unfamiliar layouts and labels will still fail.

## How I checked it works

All 50 automated tests passed on [Windows](docs/windows-v0.2.1.txt) and [Linux](docs/test-run.txt). The suite covers the original 23 application tests, 20 invoice-number tests and 7 additional checks for misleading or conflicting identifiers. See the [verification log](docs/verification.md) for the eleven bundled examples and [tax-rate counterexample](docs/tax-rate-example.pdf).

In an earlier five-PDF experiment, the parser missed every invoice number. After a first update, all five numbers matched but none of the documents could be recorded. Other fields were incomplete. The [comparison](docs/synthetic-test-comparison.md) and saved responses document that run. The separate five-PDF dataset is outside this archive.

A subsequent check found a more serious error. An otherwise valid PDF with two conflicting invoice numbers on one line could pass the checks. Version 0.2.1 detects this conflict and blocks recording. [Seven additional tests](tests/test_identifier_context.py) cover that case and unrelated references near the heading.

From an environment with the requirements installed, run `python -m unittest discover -s tests -v`. The tests use isolated ledgers. OCR output can vary by version.

## How I used AI tools

I used ChatGPT for planning and asked a coding agent to implement the prototype, create sample invoices, write tests and prepare documentation. I ran the application on Windows, compared the extracted fields with the PDFs and shared screenshots and test results. I recorded the browser walkthrough before the final parser changes.

A second ChatGPT conversation generated five additional invoices and implemented the first invoice-number update. A coding agent then found cases where the parser could select an unrelated ID or accept conflicting numbers. It added regression tests and fixed those cases. I ran the updated 50-test suite on Windows.

At runtime, Tesseract uses a trained OCR model to read scans. Explicit rules extract fields, validate amounts and check for duplicates. The app processes the PDF locally.

## What I'd do next with more time

First test anonymized layouts with accounts staff and measure missed duplicates and unnecessary holds separately. Then integrate the real supplier directory, pending queue and paid history, expand support for adjustments, and retain a permission-controlled change log with evidence for each correction.

## Demo: [InvoiceGuard browser walkthrough][demo]

The [illustrated API walkthrough](docs/InvoiceGuard-Demo.mp4) is supplementary. It pairs the API output with the corresponding invoice images. See the [local recording guide](docs/recording.md) to repeat the browser tour with fictional invoices.

[demo]: https://drive.google.com/file/d/1L-M7WG7xoYcBA-_az1i8dmHZT8MKJftw/view?usp=sharing
