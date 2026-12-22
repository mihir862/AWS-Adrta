"""Optional Flask blueprint for the ERP PO approval service.

Integration contract:
- Register with register_po_blueprint(app, db_factory).
- Existing login code must set session["role"] to "admin" or "customer"
  and session["customer_id"] for customers.
- Existing login code must rotate session["csrf_token"] after authentication.
- Every POST checks X-CSRF-Token using constant-time comparison.
- db_factory must return a sqlite3.Connection to the database containing the
  customer/estimate tables expected by po_approval_service.install_schema().
"""
from __future__ import annotations
import hmac
from pathlib import Path
import secrets
import sqlite3
from functools import wraps
from flask import Blueprint, current_app, jsonify, request, send_file, session

from po_approval_service import (
    GateError, connect, create_customer_po, review_customer_po,
    create_invoice, customer_invoices, po_review_history,
)

def _json_error(message: str, status: int):
    return jsonify({"ok": False, "error": message}), status

def _login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if (
            not isinstance(user_id, str)
            or not user_id.strip()
            or session.get("role") not in {"admin", "customer"}
        ):
            return _json_error("Authentication required", 401)
        return fn(*args, **kwargs)
    return wrapped

def _role_required(role):
    def decorate(fn):
        @_login_required
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if session.get("role") != role:
                return _json_error("Forbidden", 403)
            if role == "customer" and _session_customer_id() is None:
                return _json_error("Customer account is not linked", 403)
            return fn(*args, **kwargs)
        return wrapped
    return decorate

def _csrf_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        expected = session.get("csrf_token")
        supplied = request.headers.get("X-CSRF-Token", "")
        if not expected or not supplied or not hmac.compare_digest(str(expected), str(supplied)):
            return _json_error("CSRF validation failed", 403)
        return fn(*args, **kwargs)
    return wrapped

def _positive_int(value, field_name):
    """Parse a positive integer ID without silently truncating floats or bools."""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(f"{field_name} must be a positive integer")
    if isinstance(value, str) and not value.isdecimal():
        raise ValueError(f"{field_name} must be a positive integer")
    parsed = int(value)
    if parsed <= 0:
        raise ValueError(f"{field_name} must be a positive integer")
    return parsed

def _string_field(payload, key, *, required=True, default=""):
    """Read a JSON string without coercing null, arrays, or objects to text."""
    value = payload.get(key, default)
    if not isinstance(value, str):
        raise ValueError(f"{key} must be text")
    value = value.strip()
    if required and not value:
        raise ValueError(f"{key} is required")
    return value

def _session_customer_id():
    value = session.get("customer_id")
    if value is None:
        return None
    try:
        return _positive_int(value, "customer_id")
    except (TypeError, ValueError):
        return None

def register_po_blueprint(app, db_factory):
    bp = Blueprint("erp_po", __name__, url_prefix="/api/erp")

    def db():
        return db_factory()

    @bp.after_request
    def apply_security_headers(response):
        # Apply to API errors and JSON responses as well as the HTML dashboard.
        response.headers.setdefault("Cache-Control", "no-store")
        response.vary.add("Cookie")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @bp.get("/dashboard")
    @_login_required
    def dashboard():
        response = send_file(Path(__file__).with_name("dashboard.html"), max_age=0)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; connect-src 'self'; "
            "img-src 'self' data:; base-uri 'self'; form-action 'self'; "
            "frame-ancestors 'none'"
        )
        return response

    @bp.get("/session")
    @_login_required
    def session_info():
        token = session.get("csrf_token")
        if not token:
            token = secrets.token_urlsafe(32)
            session["csrf_token"] = token
        return jsonify({"ok": True, "role": session["role"], "csrf_token": token})

    @bp.get("/customer-pos")
    @_role_required("customer")
    def customer_list_pos():
        customer_id = _session_customer_id()
        if customer_id is None:
            return _json_error("Customer account is not linked", 403)
        con = db()
        try:
            rows = con.execute(
                "SELECT id,po_number,estimate_id,amount,currency,review_status,review_note "
                "FROM customer_purchase_orders WHERE customer_id=? ORDER BY id DESC",
                (customer_id,)
            ).fetchall()
            return jsonify({"ok": True, "items": [dict(row) for row in rows]})
        finally:
            con.close()

    @bp.get("/csrf-token")
    @_login_required
    def csrf_token():
        token = session.get("csrf_token")
        if not token:
            token = secrets.token_urlsafe(32)
            session["csrf_token"] = token
        return jsonify({"csrf_token": token})

    @bp.post("/customer-pos")
    @_role_required("customer")
    @_csrf_required
    def submit_po():
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            return _json_error("JSON body must be an object", 400)
        try:
            con = db()
            po_id = create_customer_po(
                con, customer_id=int(session["customer_id"]),
                po_number=_string_field(payload, "po_number"),
                estimate_id=_positive_int(payload["estimate_id"], "estimate_id"),
                amount=payload["amount"],
                currency=_string_field(payload, "currency", required=False, default="INR"),
            )
            return jsonify({"ok": True, "po_id": po_id, "status": "Pending"}), 201
        except sqlite3.IntegrityError:
            return _json_error("PO number already exists or conflicts with stored data", 409)
        except (KeyError, TypeError, ValueError, GateError) as exc:
            return _json_error(str(exc), 400)
        finally:
            if "con" in locals():
                con.close()

    @bp.get("/admin/customer-pos")
    @_role_required("admin")
    def admin_list_pos():
        con = db()
        try:
            rows = con.execute(
                "SELECT id,customer_id,po_number,estimate_id,amount,currency,review_status,reviewed_by,review_note "
                "FROM customer_purchase_orders ORDER BY id DESC"
            ).fetchall()
            return jsonify({"ok": True, "items": [dict(row) for row in rows]})
        finally:
            con.close()

    @bp.get("/customer-pos/<int:po_id>/history")
    @_role_required("customer")
    def customer_po_history(po_id):
        customer_id = _session_customer_id()
        con = db()
        try:
            owned = con.execute(
                "SELECT 1 FROM customer_purchase_orders WHERE id=? AND customer_id=?",
                (po_id, customer_id)
            ).fetchone()
            if not owned:
                return _json_error("Customer PO not found", 404)
            return jsonify({
                "ok": True,
                "items": [dict(row) for row in po_review_history(con, po_id)]
            })
        finally:
            con.close()

    @bp.get("/admin/customer-pos/<int:po_id>/history")
    @_role_required("admin")
    def admin_po_history(po_id):
        con = db()
        try:
            exists = con.execute(
                "SELECT 1 FROM customer_purchase_orders WHERE id=?", (po_id,)
            ).fetchone()
            if not exists:
                return _json_error("Customer PO not found", 404)
            return jsonify({
                "ok": True,
                "items": [dict(row) for row in po_review_history(con, po_id)]
            })
        finally:
            con.close()

    @bp.post("/admin/customer-pos/<int:po_id>/review")
    @_role_required("admin")
    @_csrf_required
    def admin_review_po(po_id):
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            return _json_error("JSON body must be an object", 400)
        con = db()
        try:
            review_customer_po(
                con, po_id=po_id, status=_string_field(payload, "status"),
                admin_username=str(session.get("user_id")),
                note=_string_field(payload, "note", required=False),
            )
            return jsonify({"ok": True, "po_id": po_id, "status": payload["status"]})
        except (KeyError, TypeError, ValueError, GateError) as exc:
            return _json_error(str(exc), 400)
        finally:
            con.close()

    @bp.post("/invoices")
    @_role_required("customer")
    @_csrf_required
    def customer_create_invoice():
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            return _json_error("JSON body must be an object", 400)
        con = db()
        try:
            invoice_id = create_invoice(
                con, invoice_number=_string_field(payload, "invoice_number"),
                customer_id=int(session["customer_id"]),
                estimate_id=_positive_int(payload["estimate_id"], "estimate_id"),
                po_id=_positive_int(payload["po_id"], "po_id"),
                amount=payload["amount"], currency=_string_field(payload, "currency", required=False, default="INR"),
            )
            return jsonify({"ok": True, "invoice_id": invoice_id}), 201
        except sqlite3.IntegrityError:
            return _json_error("Invoice number already exists or conflicts with stored data", 409)
        except (KeyError, TypeError, ValueError, GateError) as exc:
            return _json_error(str(exc), 400)
        finally:
            con.close()

    @bp.get("/invoices")
    @_role_required("customer")
    def customer_list_invoices():
        customer_id = _session_customer_id()
        if customer_id is None:
            return _json_error("Customer account is not linked", 403)
        con = db()
        try:
            rows = customer_invoices(con, customer_id)
            return jsonify({"ok": True, "items": [dict(row) for row in rows]})
        finally:
            con.close()

    app.register_blueprint(bp)
    return bp
