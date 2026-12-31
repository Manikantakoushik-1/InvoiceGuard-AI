# InvoiceGuard AI v0.2.1 • Windows test guide

## Start in a fresh folder

1. Stop the old app with Ctrl+C. Leave its files and database untouched.
2. Extract the ZIP into a new directory. In VS Code, choose File → Open Folder and open the folder containing start.cmd, app, tests and examples.
3. Open a new PowerShell terminal there. Check that Python 3.12 and Tesseract with English data are available. If your installation is elsewhere, replace the path below.

```powershell
py -3.12 --version
$env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
& $env:TESSERACT_CMD --list-langs
```

4. Look for eng. Run the command below. It creates .venv if missing, installs the requirements, and runs 50 checks (23 original, 20 invoice-number and 7 additional context checks) in temporary databases. Internet is needed to install missing packages. A Starlette deprecation warning may appear. Look for OK at the end.

```powershell
.\test-windows.cmd
```

5. Use a new ledger for this session, then run the server in the same terminal. Each run of the first line chooses a fresh file so previous saves cannot affect the demo.

```powershell
$env:INVOICE_DB = Join-Path $PWD ("trial-" + [guid]::NewGuid().ToString() + ".sqlite")
.\start.cmd
```

6. Open http://127.0.0.1:8010/version and verify 0.2.1. Open http://127.0.0.1:8010/ and press Ctrl+F5. If you see an older version, stop the old server and check your folder. Keep the server terminal open.

## Verify the fixes in order

1. Choose **Alternative layout** or upload examples/09.pdf. Expect two rows. Map revision is 100.00. Setup fee is 1 × 25.00. Items sum to 125.00, tax is 10.00 and total is 135.00. Expect **Ready for clerk review** on the fresh ledger.
2. Remove the fee with ×. The red subtotal hold should return. Click **Reset edits**. Both rows and the clear status should return.
3. Choose **Total mismatch** (05). Change the printed total from 118.00 to 108.00 only as a test. Wait for **Verify corrections**. Expand **Resolved in this draft** to inspect the original 118.00 discrepancy. Choose **Export JSON**. Verify extracted.total_printed is 118.00, reviewed.total_printed is 108.00, initial_checks.level is hold, current_checks.level is review, current_checks.checks is empty and authorized_for_payment is false. Reset the draft. The printed amount is genuinely inconsistent, so do not save this edit as a real correction.
4. Select **Paid duplicate** (03). Change INV-1042 to INV-9999. The original paid match should remain on hold with saving disabled. Repeat for 04 to check pending duplicates.
5. Choose **Shipping after subtotal** (10). The 12.50 shipping charge is added once. Expect 80.00 + 12.50 + 6.40 = 98.90.
6. Choose **Unclear service fee** (11). Expect a warning about the 5% fee. No amount should be invented. Saving stays disabled.
7. Select **Skewed scan** (08). Enter 2026-03-04 and 2026-04-05 as test values only. Both date warnings move to resolved history. The scan warning stays active and saving stays disabled.
8. Finally test a local save with **Missing number** (06). Enter a fictional number such as E-901. Click **Review & save**, inspect the changes and confirm in this synthetic test. Expect **Reference saved**. Reopen 06 via another sample and enter E-901 again. It should now match a recorded reference. Saving never initiates a payment.

## Verify invoice-number extraction with the five additional PDFs

If you have the original dataset, extract the separate `invoiceguard_synthetic_invoices_bundle.zip`. In the running app, open `/docs`, expand `POST /invoices/inspect`, and upload each PDF using the `file` field. The invoice-number extraction should return:

| File | Expected invoice number |
|---|---|
| `clean_invoice.pdf` | `JV-2026-1183` |
| `scanned_invoice.pdf` | `INV-SCAN-2046` |
| `incorrect_total_invoice.pdf` | `HVAC-8841` |
| `standalone_fee_invoice.pdf` | `HPL-3307` |
| `ambiguous_date_invoice.pdf` | `CATER-0419` |

These identifiers are expected to be extracted, not automatically approved. The scans and other unresolved checks still require clerk review. The current parser deliberately leaves multiple or conflicting candidates blank.

The ledger is local. Restarting the server clears in-memory review sessions. Reopen the PDF if the server restarts. Use Ctrl+C to stop. A new PowerShell session will no longer inherit this trial database setting.
