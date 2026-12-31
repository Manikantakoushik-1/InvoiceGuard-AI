import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient

from app.main import app
from app import review
from app.extract import parse
from app.fees import fixed_charge

BASE = Path(__file__).resolve().parents[1]


class TestDesk(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = patch.object(review, 'DB', Path(tmp.name)/'ledger.sqlite')
        path.start()
        self.addCleanup(path.stop)
        self.client = self.enterContext(TestClient(app))

    def upload(self, data):
        return self.client.post('/invoices/inspect', files={'file':('anonymous.pdf',data,'application/pdf')})

    def read(self, n):
        return self.upload((BASE/'examples'/f'{n:02}.pdf').read_bytes()).json()

    def draft(self,n):
        res = self.read(n)
        return {key:res[key] for key in ('fields','inspection_id')}

    def check(self,draft):
        response = self.client.post('/invoices/check',json=draft)
        self.assertEqual(response.status_code,200)
        return response.json()

    def test_examples(self):
        expected = json.loads((BASE/'tests/expected.json').read_text())
        levels = ['clear','clear','hold','hold','hold','review','review','review']
        for n, level in enumerate(levels, 1):
            with self.subTest(case=n):
                result = self.read(n)
                want = expected[f'{n:02}.pdf']
                want.pop('review_hint')
                for row in want['items']:
                    row['quantity'] = str(row['quantity'])
                    row['kind'] = 'item'
                want['invoice_number'] = want['invoice_number'] or ''
                self.assertEqual(result['fields'],want)
                self.assertEqual(result['review']['level'],level)
                self.assertEqual(result['method'],'PDF text' if n<7 else 'Tesseract OCR')
                if n in (3,4):
                    self.assertIn('paid' if n==3 else 'pending',str(result['review']))
                if n==5:
                    self.assertEqual(result['review']['calculated'],'108.00')
                if n==8:
                    self.assertIn('due_date_raw',str(result['review']))

    def test_second_layout_with_fee(self):
        res = self.read(9)
        self.assertEqual(res['fields']['invoice_number'],'C-905')
        self.assertEqual(res['fields']['total_printed'],'135.00')
        self.assertEqual(res['review']['level'],'clear')
        self.assertEqual(res['review']['lines_total'],'125.00')
        self.assertEqual(res['review']['calculated'],'135.00')
        self.assertEqual(len(res['fields']['items']),2)
        self.assertEqual(res['fields']['items'][1], dict(description='Setup fee',amount='25.00',
                         unit_price='25.00',quantity='1',kind='fee'))

    def test_reference_persists(self):
        draft = self.draft(1)
        self.assertEqual(self.client.post('/invoices/reference',json=draft).status_code,201)
        review.initialize()
        self.assertIn('recorded',str(self.read(1)['review']))
        self.assertEqual(self.client.post('/invoices/reference',json=draft).status_code,409)

    def test_ledger_failure(self):
        review.DB.unlink()
        self.assertIn('unavailable',str(self.read(1)['review']))

    def test_corrupt_or_empty(self):
        for data in [b'',b'fake',b'%PDF-broken']:
            self.assertEqual(self.upload(data).status_code,422)

    def test_limit(self):
        self.assertEqual(self.upload(b'x'*(10*1024**2+1)).status_code,413)

    def test_multipage_and_password(self):
        with pymupdf.open() as d:
            d.new_page()
            locked=d.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256,owner_pw='owner',user_pw='reader')
            self.assertEqual(self.upload(locked).status_code,422)
            d.new_page()
            self.assertEqual(self.upload(d.tobytes()).status_code,422)

    def test_ocr_unavailable(self):
        with patch('app.extract.subprocess.run',side_effect=FileNotFoundError):
            self.assertIn('OCR unavailable',self.read(7)['detail'])

    def test_changed_total_and_case(self):
        draft=self.draft(1)
        fields=draft['fields']
        fields['invoice_number']=' inv- 1042 '
        fields['total_printed']='63.00'
        fields['items'][0]['unit_price']='4.00'
        res=self.client.post('/invoices/check',json=draft).json()
        self.assertEqual(res['level'],'hold')
        for reason in ['paid','Total mismatch','Line 1']:
            self.assertIn(reason,str(res))

    def test_critical_fields(self):
        draft=self.draft(1)
        fields=draft['fields']
        for key,value in [('currency','EUR'),('supplier_id','S99'),('vendor','Someone else'),
                          ('tax','NaN'),('subtotal',''),('due_date_raw','2025-01-01'),('items',[])]:
            draft['fields']={**fields,key:value}
            self.assertNotEqual(self.client.post('/invoices/check',json=draft).json()['level'],'clear')
            self.assertEqual(self.client.post('/invoices/reference',json=draft).status_code,409)

    def test_frontend_and_health(self):
        for path in ('/','/app.js','/style.css','/health','/version','/examples/09.pdf'):
            self.assertEqual(self.client.get(path).status_code,200)
        self.assertEqual(self.client.get('/health').json(),{'status':'ok'})



    def test_shipping_after_subtotal(self):
        res=self.read(10)
        self.assertEqual(res['fields']['items'][1]['kind'],'extra')
        for k, v in dict(level='clear',lines_total='80.00',additional='12.50',calculated='98.90').items():
            self.assertEqual(res['review'][k],v)

    def test_ambiguous_percentage_blocks_save(self):
        draft=self.draft(11)
        self.assertEqual(len(draft['fields']['items']),1)
        draft['fields']['invoice_number']='NEW-1'
        draft['confirm_edits']=True
        self.assertIn('5%',str(self.check(draft)['checks']))
        self.assertEqual(self.client.post('/invoices/reference',json=draft).status_code,409)

    def test_fee_formats(self):
        for label,value in [('Shipping & handling: $1,200.50','1200.50'),('Delivery charge 4','4.00'),
                            ('SERVICE FEE USD 12.5','12.50'),('Freight: $6.95','6.95'),
                            ('Installation fee: 3.00 USD','3.00'),('Set-up fee 0.00','0.00')]:
            with self.subTest(label=label):
                self.assertEqual(fixed_charge(label)[1],value)

    def test_never_infer_fee(self):
        for line in ['Subtotal 125.00','Tax 5.00','Amount due USD 130.00','Setup fee -5.00',
                     'Service fee: 5%', 'Shipping 12.999','Delivery EUR 15','Credit 25.00',
                     'Custom fee: USD 300','Setup fee (25.00)','Payment due 2026-01-01']:
            with self.subTest(line=line):
                self.assertIsNone(fixed_charge(line))
        fields=parse('Design 1 100 100\nSubtotal 125\nTax 10\nTotal USD 135')
        self.assertEqual(len(fields.items),1)
        self.assertIn('Line amounts',str(review.review(fields)))

    def test_multiple_and_tabular_fees(self):
        notices=[]
        fields=parse('Setup fee 1 20.00 20.00\nHandling $2.50\nFreight USD 3.00',notices)
        self.assertFalse(notices)
        self.assertEqual([r.kind for r in fields.items],['item','fee','fee'])
        self.assertEqual([r.amount for r in fields.items],['20.00','2.50','3.00'])

    def test_ambiguous_and_repeated_charge_notes(self):
        for line in ['Shipping $5.00\nShipping $5.00','Shipping: TBD','Discount 10%',
                     'Service fee EUR 9.00','Custom fee USD 50.00','Handling -1.00']:
            notes=[]
            parse(line,notes)
            self.assertTrue(notes,line)

    def test_resolved_warning_and_reset(self):
        draft=self.draft(5)
        fields=draft['fields']
        fields['total_printed']='108.00'
        check=self.check(draft)
        self.assertEqual(check['level'],'review')
        self.assertTrue(check['can_record'])
        self.assertFalse(check['checks'])
        self.assertEqual(check['resolved'][0]['key'],'total_printed')
        fields['total_printed']='118.00'
        reset=self.check(draft)
        self.assertEqual(reset['level'],'hold')
        self.assertFalse(reset['resolved'])
        self.assertFalse(reset['edited'])

    def test_corrected_reference_requires_confirmation(self):
        draft=self.draft(6)
        draft['fields']['invoice_number']='E-150'
        self.assertTrue(self.check(draft)['can_record'])
        self.assertEqual(self.client.post('/invoices/reference',json=draft).status_code,409)
        draft['confirm_edits']=True
        self.assertEqual(self.client.post('/invoices/reference',json=draft).status_code,201)
        self.assertEqual(self.client.post('/invoices/reference',json=draft).status_code,409)

    def test_original_duplicate_survives_edit(self):
        for n in [3,4]:
            draft=self.draft(n)
            draft['fields']['invoice_number']='DIFFERENT'
            draft['confirm_edits']=True
            check=self.check(draft)
            self.assertEqual(check['level'],'hold')
            self.assertFalse(check['resolved'])
            self.assertEqual(self.client.post('/invoices/reference',json=draft).status_code,409)

    def test_no_stale_transient_hold(self):
        draft=self.draft(9)
        fee=draft['fields']['items'].pop()
        self.assertEqual(self.check(draft)['level'],'hold')
        draft['fields']['items'].append(fee)
        self.assertEqual(self.check(draft)['level'],'clear')
        draft['fields']['items'][1]['amount']='25.50'
        self.assertEqual(self.check(draft)['level'],'hold')

    def test_scan_confirmation_cannot_bypass_review(self):
        draft=self.draft(8)
        draft['fields'].update(invoice_date_raw='2026-03-04',due_date_raw='2026-04-05')
        draft.update(ocr=False,confirm_edits=True)
        result=self.check(draft)
        self.assertEqual([x['key'] for x in result['checks']],['scan'])
        self.assertEqual(len(result['resolved']),2)
        self.assertEqual(self.client.post('/invoices/reference',json=draft).status_code,409)

    def test_expired_review(self):
        draft=self.draft(1)
        draft['inspection_id']='expired'
        for path in ('check','reference'):
            self.assertEqual(self.client.post('/invoices/'+path,json=draft).status_code,409)


class TestInvoiceNumberExtraction(unittest.TestCase):
    """Regression coverage for conservative invoice-number identification."""

    def test_explicit_invoice_number_labels(self):
        examples = [
            ('Invoice Number: INV-1042', 'INV-1042'),
            ('Invoice No: INV-1042', 'INV-1042'),
            ('Invoice No. INV-1042', 'INV-1042'),
            ('Invoice ID: INV-1042', 'INV-1042'),
            ('Invoice Ref: INV-1042', 'INV-1042'),
            ('Invoice #: INV-1042', 'INV-1042'),
        ]
        for source, expected in examples:
            with self.subTest(source=source):
                self.assertEqual(parse(source).invoice_number, expected)

    def test_explicit_label_can_have_value_on_next_line(self):
        self.assertEqual(
            parse('Invoice Number:\nINV-1042').invoice_number,
            'INV-1042',
        )

    def test_date_line_near_invoice_heading_is_not_treated_as_identifier(self):
        source = 'INVOICE JV-2026-1183\nISSUED NOV 18, 2026JUNIPER VALE DIGITAL, INC.'
        self.assertEqual(parse(source).invoice_number, 'JV-2026-1183')

    def test_invoice_heading_same_line_contextual_fallback(self):
        self.assertEqual(
            parse('INVOICE JV-2026-1183').invoice_number,
            'JV-2026-1183',
        )

    def test_invoice_heading_nearby_identifier_contextual_fallback(self):
        source = 'NORTHSTAR HVAC INVOICE\nSERVICES CO. HVAC-8841\nAddress: 88 Foundry Road'
        self.assertEqual(parse(source).invoice_number, 'HVAC-8841')

    def test_unlabelled_identifier_near_invoice_heading(self):
        source = 'MERIDIAN PARK CATERING CO. INVOICE\n225 Wren Avenue, Phoenix AZ 85004 CATER-0419\naccounts@example.test'
        self.assertEqual(parse(source).invoice_number, 'CATER-0419')

    def test_purchase_order_phone_and_account_references_are_not_invoice_numbers(self):
        examples = [
            'PURCHASE ORDER: PO-8821',
            'Phone: 555-0188',
            'Account: AC-1045',
            'Customer Reference: EVT-2026-144',
            'INVOICE\nPURCHASE ORDER: PO-8821\nPhone: 555-0188',
        ]
        for source in examples:
            with self.subTest(source=source):
                self.assertEqual(parse(source).invoice_number, '')

    def test_invalid_explicit_invoice_value_does_not_fall_back_to_nearby_reference(self):
        source = 'Invoice Number: PO-8821\nINVOICE\nCANDIDATE-2026'
        notices = []
        result = parse(source, notices)
        self.assertEqual(result.invoice_number, '')
        self.assertTrue(any('could not be identified safely' in n.casefold() for n in notices))

    def test_invoice_label_does_not_accept_purchase_order_shaped_value(self):
        self.assertEqual(
            parse('Invoice Number: PO-8821').invoice_number,
            '',
        )

    def test_inv_prefixed_identifier_in_ocr_header_without_heading(self):
        source = 'OFFICE SUPPLY LLC INV-SCAN-2046\n902 Birch Loop, Des Moines'
        self.assertEqual(parse(source).invoice_number, 'INV-SCAN-2046')

    def test_payment_instruction_mentioning_invoice_number_does_not_mask_header_id(self):
        source = (
            'OFFICE SUPPLY LLC INV-SCAN-2046\n'
            'Please include invoice number with payment. Total due $448.16'
        )
        self.assertEqual(parse(source).invoice_number, 'INV-SCAN-2046')

    def test_explicit_invoice_number_is_not_confused_by_purchase_order_on_same_line(self):
        source = 'Invoice Number: INV-1042 | Purchase Order: PO-8821'
        self.assertEqual(parse(source).invoice_number, 'INV-1042')

    def test_contextual_other_reference_labels_are_not_invoice_numbers(self):
        source = 'INVOICE\nP.O. FH-GS-8107\nCUSTOMER ID C-1045\nWORK ORDER WO-909'
        self.assertEqual(parse(source).invoice_number, '')

    def test_contextual_supplier_id_is_not_mistaken_for_invoice_number(self):
        source = 'ELM CIVIC LIGHTING INVOICE\nSupplier ID S03\nBILL TO Brookmere City Council'
        self.assertEqual(parse(source).invoice_number, '')

    def test_contextual_prefixed_purchase_order_is_not_mistaken_for_invoice_number(self):
        source = 'INVOICE\nPO: FH-GS-8107\nBILL TO City Council'
        self.assertEqual(parse(source).invoice_number, '')

    def test_contextual_customer_reference_and_purchase_order_are_ignored(self):
        source = 'INVOICE\nPURCHASE ORDER: PO-8821\nCUSTOMER REFERENCE: EVT-2026-144'
        self.assertEqual(parse(source).invoice_number, '')

    def test_unrelated_reference_without_invoice_context_is_not_accepted(self):
        source = 'Customer Reference: CATER-0419\nAccount: AC-1045\nPhone: 555-0188'
        self.assertEqual(parse(source).invoice_number, '')

    def test_ambiguous_context_candidates_remain_unresolved(self):
        notices = []
        source = 'INVOICE\nINV-1042\nINV-1043'
        result = parse(source, notices)
        self.assertEqual(result.invoice_number, '')
        self.assertTrue(any('multiple plausible invoice numbers' in n.casefold() for n in notices))

    def test_multiple_values_in_one_explicit_field_remain_unresolved(self):
        notices = []
        result = parse('Invoice Number: INV-1042 / INV-1043', notices)
        self.assertEqual(result.invoice_number, '')
        self.assertTrue(any('multiple plausible invoice numbers' in n.casefold() for n in notices))

    def test_conflicting_explicit_labels_remain_unresolved(self):
        notices = []
        source = 'Invoice Number: INV-1042\nInvoice ID: INV-1043'
        result = parse(source, notices)
        self.assertEqual(result.invoice_number, '')
        self.assertTrue(any('multiple plausible invoice numbers' in n.casefold() for n in notices))


if __name__=='__main__':
    unittest.main()
