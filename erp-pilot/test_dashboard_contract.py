"""Contract checks for the browser dashboard's API wiring.

These checks catch accidental drift between the static dashboard and Flask API.
They do not replace browser-based accessibility or end-to-end tests.
"""
from pathlib import Path
import unittest

DASHBOARD = Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")


class DashboardContractTests(unittest.TestCase):
    def test_customer_dashboard_uses_customer_scoped_history_route(self):
        self.assertIn('showHistory(p.id,"customer")', DASHBOARD)
        self.assertIn('"/customer-pos/"', DASHBOARD)
        self.assertIn('"/history"', DASHBOARD)
        self.assertIn('id="customer-history"', DASHBOARD)

    def test_admin_dashboard_uses_admin_history_route(self):
        self.assertIn('showHistory(p.id,"admin")', DASHBOARD)
        self.assertIn('"/admin/customer-pos/"', DASHBOARD)
        self.assertIn('"/history"', DASHBOARD)
        self.assertIn('id="admin-history"', DASHBOARD)

    def test_history_renders_actual_audit_schema_fields(self):
        for field in (
            "reviewed_at", "previous_status", "new_status",
            "reviewed_by", "review_note",
        ):
            self.assertIn("item." + field, DASHBOARD)

    def test_admin_review_refreshes_queue_and_history(self):
        self.assertIn('await loadAdmin();await showHistory(p.id,"admin")', DASHBOARD)

    def test_dashboard_uses_text_nodes_not_html_injection(self):
        self.assertNotIn(".innerHTML", DASHBOARD)
        self.assertIn("td.textContent", DASHBOARD)

    def test_mutations_send_csrf_token(self):
        self.assertIn('headers["X-CSRF-Token"]=csrfToken', DASHBOARD)


if __name__ == "__main__":
    unittest.main(verbosity=2)
