# Verification log

**Version 0.2.1** · 50/50 tests passed on [Windows](windows-v0.2.1.txt) and [Linux](test-run.txt). The five additional PDFs were assessed on an earlier build.

## Original eleven examples

The coding agent ran the API tests using Python 3.12.16, FastAPI 0.141.1, PyMuPDF 1.26.6, Pydantic 2.13.4, httpx 0.28.1 and Tesseract 5.5.0 with English data on Linux. Dependencies in requirements.txt allow compatible versions. A different OCR installation may produce different text.

The first eight files share a template. The expected field values came from the synthetic invoice inputs, separately from the runtime parser. For a missing number the test converts null to an empty string. Each file was posted to the inspection endpoint using the same anonymous filename. No answer key is available to the runtime. All eight matched their expected fields, including both item rows. This result is limited to these fixtures. Example 09 adds a second layout. Examples 10 and 11 test shipping beyond the subtotal and an unclear percentage.

| PDF | What was checked against the source | Observed result | Disposition |
|---|---|---|---|
| [01](../examples/01.pdf) | Two lines, 70 + 30, and 8 tax | 108.00, no prior match | Ready for clerk review |
| [02](../examples/02.pdf) | S02 and INV-1042, same amount as S01 paid record | No cross-supplier match | Ready for clerk review |
| [03](../examples/03.pdf) | S01 and INV-1042 against paid history | Paid match despite balanced totals | Hold |
| [04](../examples/04.pdf) | S03 and E-73 against pending history | Pending match at 54.00 | Hold |
| [05](../examples/05.pdf) | 100 subtotal + 8 tax against printed 118 | Calculated 108.00 and retained 118.00 | Hold |
| [06](../examples/06.pdf) | Blank invoice number before date | Empty number, incomplete lookup | Needs attention |
| [07](../examples/07.pdf) | Image only, compare quantity, price and total on each row | OCR found both rows after segmentation change | Needs attention |
| [08](../examples/08.pdf) | Skewed scan with 03/04/2026 and 04/05/2026 | Both raw dates preserved and flagged, plus scan warning | Needs attention |
| [09](../examples/09.pdf) | Map revision 100.00 and setup fee 25.00 | Two rows, subtotal 125.00, tax 10.00, total 135.00 | Ready for clerk review |
| [10](../examples/10.pdf) | Shipping 12.50 below subtotal | 80.00 + 12.50 + 6.40 = 98.90 | Ready for clerk review |
| [11](../examples/11.pdf) | Service fee of 5% without a fixed amount | No invented row. Unparsed adjustment warning despite matching arithmetic | Needs attention |

## Failures and changes

1. On 07, default automatic OCR segmentation separated the right-hand amounts from their descriptions. Tesseract page segmentation mode 6 kept both lines together in the rerun. This can be less suitable for complex multi-column pages. Every scan retains a manual-review warning.
2. In 09 the first parser expected the invoice number to end its line. The bill-to address occupied the same line, so the number was empty. Allowing a following Bill to label recovered C-905. The original Windows export showed one 100.00 line against a 125.00 subtotal. v0.2.0 recognizes the explicit fee and recovers the missing row. Deleting it reproduces the warning. The amount comes from the source label, never a computed gap.
3. Previously any original hold remained red after edits. Resolved checks now appear separately. Changed amounts require confirmation, and original duplicate matches still block recording.
4. The 23 tests also cover a missing ledger, unavailable OCR, invalid files, encryption, excessive size, multiple pages, changed amounts, duplicate persistence and rejected saves. See the [Windows test excerpt](windows-test-run.txt). One test client dependency emitted a deprecation warning.

## Windows verification on 29 December 2026

The [Windows test run](windows-test-run.txt) passed 23 of 23 tests in 7.180 seconds using Tesseract 5.5.6.20261219. Starlette reported a deprecation warning about the HTTP test client. The five dashboard screenshots provided a separate visual check of the following outcomes.

| PDF | What the clerk sees | What still needs a decision |
|---|---|---|
| 09 | Setup fee appears as a second row. The subtotal is 125.00 and the total is 135.00. | Quantity one represents a flat charge. The PDF gives only the fee amount. |
| 10 | Shipping of 12.50 appears after the 80.00 subtotal. The final total is 98.90. | Verify that shipping is added only once. |
| 11 | The warning quotes the 5% service fee. Saving is disabled. | Ask the supplier for the amount and basis. The warning also highlights the ordinary item row, which can be confusing. |
| 03 | Changing INV-1042 to INV-9999 leaves the original paid match visible and saving disabled. | Investigate the original reference before taking further action. |
| 05 | Changing the draft total to 108.00 shows Verify corrections. The PDF still shows 118.00. | This was a test of editing. Ask for clarification before recording any correction. |

The screenshot of 05 shows the history panel collapsed. In a separate simulated client test against the local API, the exported JSON retained 118.00 as the extracted amount and 108.00 as the draft. The initial hold remained in resolved warnings, the draft required review and payment authorization was false. Reset restored the hold. A download from the Windows browser was not inspected.

## Additional experiment on 30 December 2026

A coding agent submitted three synthetic one-page PDFs through the inspection endpoint with an isolated ledger. This experiment is separate from the 23 automated tests. Each PDF had two taxable items totaling USD 100.00 and a printed rate of 8%. Only the tax amount and total changed.

| Printed tax | Printed total | Result | Interpretation |
|---|---|---|---|
| 8.00 | 108.00 | Clear | The rate and sum agree. |
| 9.00 | 108.00 | Hold | The amounts fail the addition check. |
| 9.00 | 109.00 | Clear | Missed inconsistency. The amounts add up despite the wrong tax for the stated rate. |

Upload [the third PDF](tax-rate-example.pdf) on a fresh ledger to reproduce the missed warning. The parser reads the tax amount but does not retain the rate. The review code checks addition. A clerk should check the taxable base and rate with accounts staff before relying on the total. A future check could flag a difference when the rate and taxable base are both explicit. Mixed rates or exemptions need their own handling.

## Reproduce and inspect

Run the README test command, then open each sample with a fresh ledger. Compare the source with [the API outputs](api-results.json) and [the first eight expected records](../tests/expected.json). As a separate smoke check the client logic ran in Node with simulated page elements against the live API. All eleven sample statuses, fee removal and reset, edited draft history, JSON export, original duplicate protection, save and repeat lookup passed. This did not test browser rendering, native file selection or media capture. The browser recording was completed separately before the final parser changes. The automated tests do not cover recording or playback.


## Invoice-number updates on 30 December 2026

### First update, 43 tests

The original parser missed all five invoice numbers on a separate set of new layouts. A coding assistant added 20 tests. The [baseline](invoice-number-baseline-test.txt) reports 15 failures including subtests. [All 43 tests](test-run-43.txt) passed after the change. An independent rerun of the attached ZIP passed all 43 on Linux with Python 3.12.16 and Tesseract 5.5.0.

The [saved five-invoice comparison](synthetic-test-comparison.md) reports 0/5 identifiers before and 5/5 after. The documents were used during development, so these results describe those examples only. All five had unresolved checks. Missed labor rows with units, a broken OCR total, an unparsed freight line and a lost ambiguous date remain limitations. Supplier IDs for the separate dataset were unavailable. The five source PDFs were absent from the uploaded project, so this result was checked against the supplied JSON and was not rerun on the final revision.

### Follow-up, version 0.2.1

The coding agent ran [seven extra tests](../tests/test_identifier_context.py) on the 43-test build. Six methods exposed problems, including multiple failing subtests. The repeated identical label already worked.

| Input | Earlier observation | Result in this version |
|---|---|---|
| INVOICE followed by Supplier ID on the same line | S03 selected as invoice number | Empty |
| INVOICE followed by a purchase order on the same line | FH-GS-8107 selected | Empty |
| Customer number, unit, suite or quote near the heading | Unrelated identifiers selected | Empty on the tested examples |
| Two labels with different numbers on one line | First value silently selected in pipe and semicolon layouts | Empty with a conflict notice |
| Same number on both labels | Single identifier | Still accepted |
| Heading AA-103 with a separate purchase order column | Valid identifier missed | AA-103. Two competing unlabelled codes stay unresolved in this example. |
| A balanced PDF with two conflicting identifiers | API allowed recording | Inspection blocks recording. An attempted confirmed save returns HTTP 409. |

The updated [test run](test-run.txt) passed 50 tests on Linux with Python 3.12.16 and Tesseract 5.5.0. The [Windows run](windows-v0.2.1.txt) passed the same 50 tests in 10.508 seconds using Tesseract 5.5.6.20261219. The test names match across both logs. The test client emitted a Starlette deprecation warning on both platforms. Docker remains unverified. No live payment system was queried.
