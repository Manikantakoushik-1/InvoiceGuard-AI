# Five-invoice synthetic regression comparison (prior 43-test build)

**Scope:** Invoice-number extraction only. The same five single-page fictional USD PDFs were sent to `POST /invoices/inspect` before and after the parser change. The test runs used an isolated temporary SQLite database; no project history database was changed.

**Environment for the post-change run:** Python 3.13.5, FastAPI 0.128.2, Pydantic 2.13.5, PyMuPDF 1.26.7, httpx 0.28.1, and Tesseract 5.5.0 with English data. The pre-change result file records the same Python, PyMuPDF and Tesseract versions.

## Invoice-number result

| Synthetic PDF | Expected | Before | After | Result |
|---|---|---|---|---|
| `clean_invoice.pdf` | `JV-2026-1183` | Empty | `JV-2026-1183` | Match |
| `scanned_invoice.pdf` | `INV-SCAN-2046` | Empty | `INV-SCAN-2046` | Match |
| `incorrect_total_invoice.pdf` | `HVAC-8841` | Empty | `HVAC-8841` | Match |
| `standalone_fee_invoice.pdf` | `HPL-3307` | Empty | `HPL-3307` | Match |
| `ambiguous_date_invoice.pdf` | `CATER-0419` | Empty | `CATER-0419` | Match |

**Result:** 0/5 invoice numbers matched before the change; 5/5 matched after the change. All five were processed by the actual FastAPI inspection endpoint (HTTP 200). Four used PDF text extraction and the image-only scan used Tesseract OCR.

## What did not change

The patch intentionally changes only invoice-number extraction and its regression tests. It does not make the invoices automatically recordable, and it does not fix unrelated extraction limitations exposed by the PDFs.

| PDF | Post-change review state | Remaining findings |
|---|---|---|
| `clean_invoice.pdf` | `hold` | Supplier not identified; supplier ID/currency/dates still need review; one `6 hrs` line item was not extracted, so parsed lines do not reconcile to the subtotal. |
| `scanned_invoice.pdf` | `review` | OCR route and invoice number work, but supplier, invoice date, currency and printed total remain missing; the scan warning still requires manual comparison. Due date text was detected but is not normalized to the app's required ISO form. |
| `incorrect_total_invoice.pdf` | `hold` | The printed $762.95 versus calculated $672.95 discrepancy ($90.00) remains correctly detected. The `4 hrs` labor row is still missed, causing an additional subtotal mismatch. Supplier/dates/currency are incomplete. |
| `standalone_fee_invoice.pdf` | `review` | Invoice number works, but the $35.00 freight/handling adjustment is still unstructured and the subtotal is missing. Supplier/dates/currency need review. |
| `ambiguous_date_invoice.pdf` | `review` | Invoice number works and the parser does not guess a date, but it also fails to preserve `04/05/2026` in `invoice_date_raw`. Supplier ID, dates and currency still need review. |

All five post-change results had `can_record=false`. This is expected for the current prototype because other required checks remain unresolved; the invoice-number change must not bypass those checks.

## Regression-test result

- The new invoice-number test class contains 20 tests.
- Against the original parser from the uploaded ZIP, 15 assertions failed across those tests (including the two subcases for `Invoice ID` and `Invoice Ref`); six test methods passed because the original parser already rejected the unrelated-reference cases.
- Against the updated parser, all 20 invoice-number tests pass.
- All 23 pre-existing application tests pass unchanged.
- Full updated suite: **43 tests passed, 0 failed**.

The baseline run is captured in [invoice-number-baseline-test.txt](invoice-number-baseline-test.txt). Full 43-test output is in [test-run.txt](test-run-43.txt). Structured endpoint responses are available in [before](synthetic-api-results-before.json) and [after](synthetic-api-results-after.json) JSON files.

## Interpretation and limitations

This is a deliberately small synthetic regression set, not a measured production accuracy rate. It shows that the current invoice-number parser now handles these five invoice-number presentations while maintaining conservative handling of unrelated references. It does not demonstrate broad coverage of supplier layouts, numeric-only invoice numbers longer than six digits, handwriting, low-quality scans, multi-page invoices, or mixed text/image pages. The five-document test set also does not evaluate duplicate detection against a real supplier/payment ledger because its fictional suppliers are not in the prototype supplier directory.
