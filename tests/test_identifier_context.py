"""Checks for conflicts and unrelated references in invoice headings."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import pymupdf

from app import review
from app.extract import parse
from app.main import app


class IdentifierContextTests(unittest.TestCase):
    def test_heading_with_supplier_or_vendor_id(self):
        for label in ("Supplier ID", "Vendor code"):
            with self.subTest(label=label):
                self.assertEqual(parse(f"INVOICE {label}: S03").invoice_number, "")

    def test_heading_with_purchase_order(self):
        for label in ("Purchase Order", "PO", "P.O."):
            with self.subTest(label=label):
                self.assertEqual(parse(f"INVOICE {label}: FH-GS-8107").invoice_number, "")

    def test_customer_and_address_tokens(self):
        for line in ("Customer No: C-1123", "Unit 4B", "Quote: QT-883", "Suite 7A"):
            with self.subTest(line=line):
                self.assertEqual(parse("INVOICE\n" + line).invoice_number, "")

    def test_same_line_explicit_conflict(self):
        for sep in (" | ", "; ", "   "):
            notices = []
            text = f"Invoice Number: INV-320{sep}Invoice ID: INV-321"
            with self.subTest(sep=sep):
                self.assertEqual(parse(text, notices).invoice_number, "")
                self.assertTrue(any("multiple plausible" in n.lower() for n in notices))

    def test_same_line_duplicated_label_is_consistent(self):
        text = "Invoice No. AB-300 | Invoice ID: AB-300"
        self.assertEqual(parse(text).invoice_number, "AB-300")

    def test_distinguish_heading_number_from_later_label(self):
        text = "INVOICE AA-103 | Purchase order: BB-220"
        self.assertEqual(parse(text).invoice_number, "AA-103")
        self.assertEqual(parse("INVOICE AA-103 | BB-220").invoice_number, "")

    def test_conflicting_numbers_cannot_create_ledger_reference(self):
        # Both numbers are new and the arithmetic balances. The conflict alone must block saving.
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((50, 55), """INVOICE
Vendor: Alder Office Supply
Supplier ID: S01
Invoice Number: INV-320 | Invoice ID: INV-321
Invoice date: 2026-11-17
Due date: 2026-12-17
Paper 2 35.00 70.00
Subtotal 70.00
Tax 0.00
Total USD 70.00""", fontsize=11)
            data = pdf.tobytes()
        with TemporaryDirectory() as folder, patch.object(review, "DB", Path(folder) / "test.sqlite"), TestClient(app) as client:
            response = client.post("/invoices/inspect", files={"file": ("doc.pdf", data, "application/pdf")})
            self.assertEqual(response.status_code, 200)
            result = response.json()
            self.assertFalse(result["review"]["can_record"])
            self.assertEqual(result["fields"]["invoice_number"], "")
            payload = {k: result[k] for k in ("inspection_id", "fields")}
            saved = client.post("/invoices/reference", json={**payload, "confirm_edits": True})
            self.assertEqual(saved.status_code, 409)
