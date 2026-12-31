# Questions & assumptions

These are proposed questions. No reply from the council or hiring team is assumed.

| Question for accounts staff | Working assumption | Consequence or next check |
|---|---|---|
| Which paid and pending records can the clerk query? How current are they? | One paid and one pending record in SQLite, plus manually saved references. | No match means only that the local ledger returned no match. Missing history requires review. |
| Does the council assign a stable supplier ID? Can invoice numbers restart each year? | Each known supplier uses a unique number per invoice. | A reused number is investigated. A mismatched supplier name also requires review. |
| Can invoices leave council infrastructure? What must be retained? | Process fictional PDFs locally. No external model calls. | The app does not intentionally archive PDFs. Temporary upload handling, exports and local references need retention controls before real use. |
| Does the AI requirement include on-device OCR with rules for mapping fields? | Use Tesseract for scan recognition and transparent parsing for structured fields. | Confirm whether extraction beyond OCR must use a learned model. |
| Which date formats, currencies and page counts occur? | English, USD and one page. Only YYYY-MM-DD is accepted without confirmation. | Other date strings stay visible and multi-page PDFs are rejected. |
| How should tax, freight, discounts and rounding differences be handled? | Two decimal places, positive quantities and explicit tax. Fixed fees use quantity one. Charges appearing after subtotal are added separately. Percentages and unsupported adjustments need verification. | Hold mismatches and preserve printed amounts. Ask for the adjustment policy. |
| Who clears an exception? Are purchase orders and receipts available? | A clerk reviews the source and escalates outside the app. | This tool neither verifies receipt of goods nor approves a payment. |
| Can a single tax rate apply to only some items? Where is the taxable base printed? | The check currently uses the printed tax amount. | Confirm exemptions, discounts and rounding before checking tax rates automatically. |
