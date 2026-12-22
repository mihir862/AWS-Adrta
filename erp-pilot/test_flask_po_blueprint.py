import os, tempfile, unittest
try:
    from flask import Flask, session
except ImportError:
    Flask = None

from po_approval_service import connect, install_schema
from flask_po_blueprint import register_po_blueprint

@unittest.skipIf(Flask is None, "Flask is not installed")
class FlaskPOBlueprintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(delete=False); self.tmp.close()
        con = connect(self.tmp.name); install_schema(con)
        con.execute("INSERT INTO customers(id,name) VALUES(1,'Customer A')")
        con.execute("INSERT INTO customers(id,name) VALUES(2,'Customer B')")
        con.execute("INSERT INTO estimates(id,customer_id,amount,currency) VALUES(10,1,'1000','INR')")
        con.execute("INSERT INTO estimates(id,customer_id,amount,currency) VALUES(20,2,'1000','INR')")
        con.commit(); con.close()
        self.app = Flask(__name__)
        self.app.secret_key = "test-only-secret"
        register_po_blueprint(self.app, lambda: connect(self.tmp.name))
        self.client = self.app.test_client()

    def tearDown(self):
        os.unlink(self.tmp.name)

    def login(self, role, customer_id=None):
        with self.client.session_transaction() as sess:
            sess["user_id"] = "test-user"
            sess["role"] = role
            if customer_id is not None:
                sess["customer_id"] = customer_id
            sess["csrf_token"] = "test-csrf-token"

    def test_dashboard_requires_login(self):
        self.assertEqual(self.client.get("/api/erp/dashboard").status_code, 401)

    def test_authenticated_customer_can_open_dashboard_without_caching(self):
        self.login("customer", 1)
        response = self.client.get("/api/erp/dashboard")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Customer", response.data)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("frame-ancestors 'none'", response.headers.get("Content-Security-Policy", ""))
        self.assertIn("default-src 'self'", response.headers.get("Content-Security-Policy", ""))

    def test_authenticated_admin_can_open_dashboard(self):
        self.login("admin")
        self.assertEqual(self.client.get("/api/erp/dashboard").status_code, 200)

    def test_security_headers_apply_to_json_and_error_responses(self):
        self.login("admin")
        response = self.client.get("/api/erp/admin/customer-pos")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertIn("Cookie", response.headers.get("Vary", ""))
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(response.headers.get("Cross-Origin-Resource-Policy"), "same-origin")
        self.assertEqual(
            response.headers.get("Permissions-Policy"),
            "camera=(), microphone=(), geolocation=()",
        )
        self.login("customer", 1)
        denied = self.client.get("/api/erp/admin/customer-pos")
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.headers.get("Cache-Control"), "no-store")
        self.assertIn("Cookie", denied.headers.get("Vary", ""))
        self.assertEqual(denied.headers.get("X-Frame-Options"), "DENY")

    def test_unauthenticated_request_denied_without_caching(self):
        response = self.client.get("/api/erp/invoices")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertIn("Cookie", response.headers.get("Vary", ""))

    def test_invalid_user_identity_is_rejected(self):
        for invalid_user_id in ("", "   ", 123, True):
            with self.client.session_transaction() as sess:
                sess["user_id"] = invalid_user_id
                sess["role"] = "admin"
            response = self.client.get("/api/erp/admin/customer-pos")
            self.assertEqual(
                response.status_code, 401, msg=f"user_id={invalid_user_id!r}"
            )

    def test_customer_cannot_access_admin_queue(self):
        self.login("customer", 1)
        self.assertEqual(self.client.get("/api/erp/admin/customer-pos").status_code, 403)

    def test_admin_can_access_review_queue(self):
        self.login("admin")
        self.assertEqual(self.client.get("/api/erp/admin/customer-pos").status_code, 200)

    def test_post_requires_csrf(self):
        self.login("customer", 1)
        response = self.client.post("/api/erp/customer-pos", json={
            "po_number":"PO-A-TEST", "estimate_id":10, "amount":"500"
        })
        self.assertEqual(response.status_code, 403)

    def test_wrong_csrf_token_blocks_all_write_routes(self):
        wrong_headers = {"X-CSRF-Token": "attacker-controlled-token"}
        self.login("customer", 1)
        po_response = self.client.post("/api/erp/customer-pos", headers=wrong_headers,
            json={"po_number": "PO-CSRF-WRONG", "estimate_id": 10, "amount": "100"})
        invoice_response = self.client.post("/api/erp/invoices", headers=wrong_headers,
            json={"invoice_number": "INV-CSRF-WRONG", "estimate_id": 10, "po_id": 1, "amount": "50"})
        self.login("admin")
        review_response = self.client.post("/api/erp/admin/customer-pos/1/review",
            headers=wrong_headers, json={"status": "Approved"})
        self.assertEqual(po_response.status_code, 403)
        self.assertEqual(invoice_response.status_code, 403)
        self.assertEqual(review_response.status_code, 403)


    def test_json_text_fields_reject_null_and_non_string_values(self):
        self.login("customer", 1)
        headers = {"X-CSRF-Token": "test-csrf-token"}
        bad_po = self.client.post("/api/erp/customer-pos", headers=headers, json={
            "po_number": None, "estimate_id": 10, "amount": "100"
        })
        bad_invoice = self.client.post("/api/erp/invoices", headers=headers, json={
            "invoice_number": {"unexpected": "object"}, "estimate_id": 10,
            "po_id": 1, "amount": "50"
        })
        self.assertEqual(bad_po.status_code, 400)
        self.assertIn("po_number must be text", bad_po.get_json()["error"])
        self.assertEqual(bad_invoice.status_code, 400)
        self.assertIn("invoice_number must be text", bad_invoice.get_json()["error"])

        self.login("admin")
        bad_review = self.client.post("/api/erp/admin/customer-pos/1/review",
            headers=headers, json={"status": "Approved", "note": ["not", "text"]})
        self.assertEqual(bad_review.status_code, 400)
        self.assertIn("note must be text", bad_review.get_json()["error"])

    def test_customer_po_starts_pending(self):
        self.login("customer", 1)
        response = self.client.post("/api/erp/customer-pos", headers={
            "X-CSRF-Token":"test-csrf-token"
        }, json={"po_number":"PO-A-TEST", "estimate_id":10, "amount":"500"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["status"], "Pending")

    def test_customer_without_session_customer_id_cannot_submit_po(self):
        self.login("customer")
        response = self.client.post("/api/erp/customer-pos", headers={
            "X-CSRF-Token": "test-csrf-token"
        }, json={"po_number": "PO-NO-CUSTOMER", "estimate_id": 10, "amount": "500"})
        self.assertEqual(response.status_code, 403)

    def test_admin_review_requires_csrf(self):
        self.login("admin")
        response = self.client.post("/api/erp/admin/customer-pos/1/review", json={
            "status": "Approved"
        })
        self.assertEqual(response.status_code, 403)

    def test_invalid_json_shape_returns_client_error(self):
        self.login("customer", 1)
        response = self.client.post("/api/erp/customer-pos", headers={
            "X-CSRF-Token": "test-csrf-token"
        }, json=["not", "an", "object"])
        self.assertEqual(response.status_code, 400)

    def test_po_rejects_non_integer_estimate_ids_without_truncation(self):
        self.login("customer", 1)
        headers = {"X-CSRF-Token": "test-csrf-token"}
        for bad_id in (10.5, True, 0, -1, "10.5"):
            response = self.client.post("/api/erp/customer-pos", headers=headers, json={
                "po_number": f"PO-BAD-ID-{str(bad_id)}",
                "estimate_id": bad_id,
                "amount": "100",
            })
            self.assertEqual(response.status_code, 400, msg=f"estimate_id={bad_id!r}")

    def test_invoice_rejects_non_integer_linked_record_ids(self):
        con = connect(self.tmp.name)
        con.execute("INSERT INTO customer_purchase_orders(customer_id,po_number,estimate_id,amount,currency,review_status) VALUES(1,'PO-BAD-INVOICE-ID',10,'500','INR','Approved')")
        con.commit()
        con.close()
        self.login("customer", 1)
        headers = {"X-CSRF-Token": "test-csrf-token"}
        for field, bad_value in (("estimate_id", 10.5), ("po_id", True)):
            payload = {
                "invoice_number": f"INV-BAD-{field}",
                "estimate_id": 10,
                "po_id": 1,
                "amount": "50",
            }
            payload[field] = bad_value
            response = self.client.post("/api/erp/invoices", headers=headers, json=payload)
            self.assertEqual(response.status_code, 400, msg=f"{field}={bad_value!r}")

    def test_session_endpoint_returns_role_and_csrf(self):
        self.login("customer", 1)
        response = self.client.get("/api/erp/session")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["role"], "customer")
        self.assertTrue(response.get_json()["csrf_token"])

    def test_customer_po_list_is_scoped_to_session_customer(self):
        con = connect(self.tmp.name)
        con.execute("INSERT INTO customer_purchase_orders(customer_id,po_number,estimate_id,amount,currency,review_status) VALUES(1,'PO-A-ONLY',10,'500','INR','Pending')")
        con.execute("INSERT INTO customer_purchase_orders(customer_id,po_number,estimate_id,amount,currency,review_status) VALUES(2,'PO-B-ONLY',20,'600','INR','Pending')")
        con.commit()
        con.close()
        self.login("customer", 1)
        response = self.client.get("/api/erp/customer-pos")
        self.assertEqual(response.status_code, 200)
        items = response.get_json()["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["po_number"], "PO-A-ONLY")

    def test_customer_invoice_write_requires_linked_customer_identity(self):
        self.login("customer")
        response = self.client.post("/api/erp/invoices", headers={
            "X-CSRF-Token": "test-csrf-token"
        }, json={"invoice_number": "I-NO-CUSTOMER", "estimate_id": 10, "po_id": 1, "amount": "100"})
        self.assertEqual(response.status_code, 403)

    def test_customer_reads_require_linked_customer_identity(self):
        self.login("customer")
        self.assertEqual(self.client.get("/api/erp/customer-pos").status_code, 403)
        self.assertEqual(self.client.get("/api/erp/invoices").status_code, 403)

    def test_invalid_session_customer_ids_are_rejected(self):
        for invalid_id in (True, 0, -1, 1.5, "not-an-id"):
            self.login("customer", invalid_id)
            response = self.client.get("/api/erp/customer-pos")
            self.assertEqual(
                response.status_code, 403, msg=f"customer_id={invalid_id!r}"
            )

    def test_duplicate_po_number_returns_conflict(self):
        self.login("customer", 1)
        headers = {"X-CSRF-Token": "test-csrf-token"}
        payload = {"po_number": "PO-DUPLICATE", "estimate_id": 10, "amount": "500"}
        self.assertEqual(self.client.post("/api/erp/customer-pos", headers=headers, json=payload).status_code, 201)
        response = self.client.post("/api/erp/customer-pos", headers=headers, json=payload)
        self.assertEqual(response.status_code, 409)
        self.assertIn("already exists", response.get_json()["error"])

    def test_duplicate_invoice_number_returns_conflict(self):
        con = connect(self.tmp.name)
        con.execute("INSERT INTO customer_purchase_orders(customer_id,po_number,estimate_id,amount,currency,review_status) VALUES(1,'PO-INV-DUP',10,'500','INR','Approved')")
        con.commit()
        con.close()
        self.login("customer", 1)
        headers = {"X-CSRF-Token": "test-csrf-token"}
        payload = {"invoice_number": "INV-DUPLICATE", "estimate_id": 10, "po_id": 1, "amount": "100"}
        self.assertEqual(self.client.post("/api/erp/invoices", headers=headers, json=payload).status_code, 201)
        response = self.client.post("/api/erp/invoices", headers=headers, json=payload)
        self.assertEqual(response.status_code, 409)
        self.assertIn("already exists", response.get_json()["error"])

    def test_customer_invoice_endpoint_is_session_scoped(self):
        self.login("customer", 1)
        response = self.client.get("/api/erp/invoices")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["items"], [])


    def test_admin_can_read_po_review_history_but_customer_cannot(self):
        con = connect(self.tmp.name)
        con.execute("INSERT INTO customer_purchase_orders(customer_id,po_number,estimate_id,amount,currency,review_status) VALUES(1,'PO-HISTORY-1',10,'500','INR','Pending')")
        con.commit()
        con.close()
        self.login("admin")
        reviewed = self.client.post("/api/erp/admin/customer-pos/1/review", headers={
            "X-CSRF-Token": "test-csrf-token"
        }, json={"status": "Approved", "note": "Verified"})
        self.assertEqual(reviewed.status_code, 200)
        history = self.client.get("/api/erp/admin/customer-pos/1/history")
        self.assertEqual(history.status_code, 200)
        items = history.get_json()["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["new_status"], "Approved")
        self.assertEqual(items[0]["reviewed_by"], "test-user")
        self.login("customer", 1)
        self.assertEqual(
            self.client.get("/api/erp/admin/customer-pos/1/history").status_code, 403
        )

    def test_customer_can_only_read_own_po_review_history(self):
        con = connect(self.tmp.name)
        con.execute("INSERT INTO customer_purchase_orders(customer_id,po_number,estimate_id,amount,currency,review_status) VALUES(1,'PO-HISTORY-A',10,'500','INR','Pending')")
        con.execute("INSERT INTO customer_purchase_orders(customer_id,po_number,estimate_id,amount,currency,review_status) VALUES(2,'PO-HISTORY-B',20,'600','INR','Pending')")
        con.commit()
        con.close()
        self.login("admin")
        self.client.post("/api/erp/admin/customer-pos/1/review", headers={
            "X-CSRF-Token": "test-csrf-token"
        }, json={"status": "Need More Info", "note": "Please clarify"})
        self.login("customer", 1)
        own = self.client.get("/api/erp/customer-pos/1/history")
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.get_json()["items"][0]["new_status"], "Need More Info")
        self.assertEqual(self.client.get("/api/erp/customer-pos/2/history").status_code, 404)

    def test_unauthenticated_user_cannot_read_po_history(self):
        self.assertEqual(
            self.client.get("/api/erp/customer-pos/1/history").status_code, 401
        )
        self.assertEqual(
            self.client.get("/api/erp/admin/customer-pos/1/history").status_code, 401
        )

if __name__ == "__main__":
    unittest.main(verbosity=2)
