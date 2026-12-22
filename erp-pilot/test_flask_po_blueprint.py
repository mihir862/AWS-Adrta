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

    def test_unauthenticated_request_denied(self):
        self.assertEqual(self.client.get("/api/erp/invoices").status_code, 401)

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
        self.assertEqual(response.status_code, 400)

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

    def test_customer_invoice_endpoint_is_session_scoped(self):
        self.login("customer", 1)
        response = self.client.get("/api/erp/invoices")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["items"], [])

if __name__ == "__main__":
    unittest.main(verbosity=2)
