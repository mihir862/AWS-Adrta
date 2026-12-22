import os, tempfile, unittest
from po_approval_service import (connect, install_schema, create_customer_po,
    review_customer_po, create_invoice, customer_invoices, po_review_history, GateError)

class ApprovalGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(delete=False); self.tmp.close()
        self.db = connect(self.tmp.name); install_schema(self.db)
        self.db.executemany("INSERT INTO customers(id,name) VALUES(?,?)", [(1,'A'),(2,'B')])
        self.db.executemany("INSERT INTO estimates(id,customer_id,amount,currency) VALUES(?,?,?,?)",
                            [(11,1,'1000','INR'),(22,2,'900','INR')]); self.db.commit()
        self.po = create_customer_po(self.db, customer_id=1, po_number='PO-A-1', estimate_id=11, amount='800')
    def tearDown(self):
        self.db.close(); os.unlink(self.tmp.name)
    def test_new_po_is_pending_and_invoice_blocked(self):
        self.assertEqual(self.db.execute('select review_status from customer_purchase_orders').fetchone()[0], 'Pending')
        with self.assertRaisesRegex(GateError, 'not Approved'):
            create_invoice(self.db, invoice_number='I-1', customer_id=1, estimate_id=11, po_id=self.po, amount=500)
    def test_approved_po_allows_matching_invoice(self):
        review_customer_po(self.db, po_id=self.po, status='Approved', admin_username='admin')
        self.assertEqual(create_invoice(self.db, invoice_number='I-1', customer_id=1, estimate_id=11, po_id=self.po, amount=500), 1)
    def test_wrong_customer_blocked(self):
        review_customer_po(self.db, po_id=self.po, status='Approved', admin_username='admin')
        with self.assertRaisesRegex(GateError, 'customer must match'):
            create_invoice(self.db, invoice_number='I-2', customer_id=2, estimate_id=22, po_id=self.po, amount=500)
    def test_currency_mismatch_blocked(self):
        review_customer_po(self.db, po_id=self.po, status='Approved', admin_username='admin')
        with self.assertRaisesRegex(GateError, 'currency must match'):
            create_invoice(self.db, invoice_number='I-2', customer_id=1, estimate_id=11, po_id=self.po, amount=500, currency='USD')

    def test_customer_po_rejects_non_inr_currency(self):
        self.db.execute(
            "INSERT INTO estimates(id,customer_id,amount,currency) VALUES(33,1,'100','USD')"
        )
        self.db.commit()
        with self.assertRaisesRegex(GateError, "Only INR currency is supported"):
            create_customer_po(self.db, customer_id=1, po_number="PO-USD",
                               estimate_id=33, amount="50", currency="USD")

    def test_invoice_rejects_non_inr_currency_even_when_records_match(self):
        self.db.execute(
            "INSERT INTO estimates(id,customer_id,amount,currency) VALUES(33,1,'100','USD')"
        )
        cur = self.db.execute(
            """INSERT INTO customer_purchase_orders
               (customer_id,po_number,estimate_id,amount,currency,review_status)
               VALUES(1,'PO-USD-APPROVED',33,'100','USD','Approved')"""
        )
        self.db.commit()
        with self.assertRaisesRegex(GateError, "Only INR currency is supported"):
            create_invoice(self.db, invoice_number="INV-USD", customer_id=1,
                            estimate_id=33, po_id=cur.lastrowid,
                            amount="50", currency="USD")
    def test_invoice_over_po_blocked(self):
        review_customer_po(self.db, po_id=self.po, status='Approved', admin_username='admin')
        with self.assertRaisesRegex(GateError, 'cannot exceed'):
            create_invoice(self.db, invoice_number='I-2', customer_id=1, estimate_id=11, po_id=self.po, amount=801)
    def test_cumulative_invoices_cannot_exceed_approved_po(self):
        review_customer_po(self.db, po_id=self.po, status='Approved', admin_username='admin')
        create_invoice(self.db, invoice_number='I-1', customer_id=1, estimate_id=11, po_id=self.po, amount=500)
        with self.assertRaisesRegex(GateError, 'Total invoices cannot exceed'):
            create_invoice(self.db, invoice_number='I-2', customer_id=1, estimate_id=11, po_id=self.po, amount=301)

    def test_inr_amount_rejects_fractional_paise_and_oversized_values(self):
        for amount in ("1.001", "9999999999999999", "1e20"):
            with self.subTest(amount=amount):
                with self.assertRaises(GateError):
                    create_customer_po(self.db, customer_id=1, po_number="PO-LIMIT-" + amount,
                                       estimate_id=11, amount=amount)

    def test_decimal_invoice_totals_use_exact_currency_arithmetic(self):
        po = create_customer_po(self.db, customer_id=1, po_number='PO-DECIMAL',
                                estimate_id=11, amount='0.30')
        review_customer_po(self.db, po_id=po, status='Approved', admin_username='admin')
        create_invoice(self.db, invoice_number='I-DECIMAL-1', customer_id=1,
                       estimate_id=11, po_id=po, amount='0.10')
        self.assertEqual(
            create_invoice(self.db, invoice_number='I-DECIMAL-2', customer_id=1,
                           estimate_id=11, po_id=po, amount='0.20'),
            2
        )

    def test_failed_invoice_check_rolls_back_write_transaction(self):
        with self.assertRaisesRegex(GateError, 'not Approved'):
            create_invoice(self.db, invoice_number='I-LOCK', customer_id=1, estimate_id=11, po_id=self.po, amount=100)
        self.assertFalse(self.db.in_transaction)
        review_customer_po(self.db, po_id=self.po, status='Approved', admin_username='admin')
        self.assertEqual(create_invoice(self.db, invoice_number='I-LOCK', customer_id=1, estimate_id=11, po_id=self.po, amount=100), 1)

    def test_rejected_po_blocked(self):
        review_customer_po(self.db, po_id=self.po, status='Rejected', admin_username='admin')
        with self.assertRaisesRegex(GateError, 'not Approved'):
            create_invoice(self.db, invoice_number='I-1', customer_id=1, estimate_id=11, po_id=self.po, amount=500)
    def test_customer_invoice_query_is_scoped(self):
        review_customer_po(self.db, po_id=self.po, status='Approved', admin_username='admin')
        create_invoice(self.db, invoice_number='I-1', customer_id=1, estimate_id=11, po_id=self.po, amount=500)
        self.assertEqual(len(customer_invoices(self.db, 2)), 0)
        self.assertEqual(len(customer_invoices(self.db, 1)), 1)
    def test_invalid_linked_estimate_amount_is_rejected_cleanly(self):
        self.db.execute("UPDATE estimates SET amount=? WHERE id=?", ("not-a-number", 11))
        self.db.commit()
        with self.assertRaisesRegex(GateError, "Linked estimate amount is invalid"):
            create_customer_po(self.db, customer_id=1, po_number="PO-BAD-EST",
                               estimate_id=11, amount="100")

    def test_service_rejects_non_text_po_number_and_currency(self):
        for po_number, currency in ((None, "INR"), ("PO-BAD", []), ("   ", "INR")):
            with self.subTest(po_number=po_number, currency=currency):
                with self.assertRaises(GateError):
                    create_customer_po(self.db, customer_id=1, po_number=po_number,
                                       estimate_id=11, amount="100", currency=currency)

    def test_service_rejects_non_text_review_status(self):
        for status in (None, [], {}):
            with self.subTest(status=status):
                with self.assertRaises(GateError):
                    review_customer_po(self.db, po_id=self.po, status=status,
                                       admin_username="admin")

    def test_service_rejects_non_text_invoice_number_and_currency(self):
        review_customer_po(self.db, po_id=self.po, status="Approved", admin_username="admin")
        for invoice_number, currency in ((None, "INR"), ("INV-BAD", {}), ("  ", "INR")):
            with self.subTest(invoice_number=invoice_number, currency=currency):
                with self.assertRaises(GateError):
                    create_invoice(self.db, invoice_number=invoice_number, customer_id=1,
                                   estimate_id=11, po_id=self.po, amount="10", currency=currency)

    def test_po_amount_cannot_exceed_linked_estimate(self):
        with self.assertRaisesRegex(GateError, 'cannot exceed linked estimate'):
            create_customer_po(self.db, customer_id=1, po_number='PO-OVER-ESTIMATE',
                               estimate_id=11, amount='1000.01')

    def test_po_estimate_customer_mismatch_blocked(self):
        with self.assertRaisesRegex(GateError, 'does not match estimate customer'):
            create_customer_po(self.db, customer_id=2, po_number='PO-B-X', estimate_id=11, amount=500)


    def test_admin_po_reviews_create_audit_history(self):
        review_customer_po(self.db, po_id=self.po, status='Approved',
                           admin_username='admin-1', note='Documents verified')
        review_customer_po(self.db, po_id=self.po, status='Need More Info',
                           admin_username='admin-2', note='Please resend signed PO')
        history = po_review_history(self.db, self.po)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]['previous_status'], 'Pending')
        self.assertEqual(history[0]['new_status'], 'Approved')
        self.assertEqual(history[0]['reviewed_by'], 'admin-1')
        self.assertEqual(history[0]['review_note'], 'Documents verified')
        self.assertEqual(history[1]['previous_status'], 'Approved')
        self.assertEqual(history[1]['new_status'], 'Need More Info')

    def test_issued_invoice_prevents_po_approval_reversal(self):
        review_customer_po(self.db, po_id=self.po, status='Approved', admin_username='admin')
        create_invoice(self.db, invoice_number='I-ISSUED', customer_id=1,
                       estimate_id=11, po_id=self.po, amount=100)
        with self.assertRaisesRegex(GateError, 'after an invoice has been issued'):
            review_customer_po(self.db, po_id=self.po, status='Rejected', admin_username='admin')
        self.assertEqual(
            self.db.execute('SELECT review_status FROM customer_purchase_orders WHERE id=?',
                            (self.po,)).fetchone()[0],
            'Approved'
        )
        self.assertEqual(len(po_review_history(self.db, self.po)), 1)

    def test_issued_invoice_also_blocks_need_more_info_transition(self):
        review_customer_po(self.db, po_id=self.po, status='Approved', admin_username='admin')
        create_invoice(self.db, invoice_number='I-ISSUED-INFO', customer_id=1,
                       estimate_id=11, po_id=self.po, amount=100)
        with self.assertRaisesRegex(GateError, 'after an invoice has been issued'):
            review_customer_po(self.db, po_id=self.po, status='Need More Info',
                               admin_username='admin')
        self.assertEqual(
            self.db.execute('SELECT review_status FROM customer_purchase_orders WHERE id=?',
                            (self.po,)).fetchone()[0],
            'Approved'
        )
        self.assertEqual(len(po_review_history(self.db, self.po)), 1)

    def test_missing_po_does_not_create_audit_event(self):
        with self.assertRaisesRegex(GateError, 'Customer PO not found'):
            review_customer_po(self.db, po_id=9999, status='Approved',
                               admin_username='admin')
        self.assertEqual(len(po_review_history(self.db, 9999)), 0)

    def test_invalid_reviewer_identity_is_rejected(self):
        with self.assertRaisesRegex(GateError, 'Reviewer identity is required'):
            review_customer_po(self.db, po_id=self.po, status='Approved',
                               admin_username='   ')
        self.assertEqual(len(po_review_history(self.db, self.po)), 0)

if __name__ == '__main__': unittest.main(verbosity=2)
