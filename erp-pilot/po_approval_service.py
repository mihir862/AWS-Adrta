"""Customer PO approval and invoice gate for the ERP pilot.

This module is deliberately framework-neutral. It provides transactional SQLite
operations that a Flask route can call. It never sends mail or imports records.
"""
from __future__ import annotations
import sqlite3
from decimal import Decimal, InvalidOperation

VALID_REVIEW_STATES = {"Pending", "Approved", "Rejected", "Need More Info"}

class GateError(ValueError):
    pass

def connect(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def install_schema(con: sqlite3.Connection) -> None:
    con.executescript("""
    CREATE TABLE IF NOT EXISTS customers(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS estimates(
      id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
      amount TEXT NOT NULL, currency TEXT NOT NULL DEFAULT 'INR'
    );
    CREATE TABLE IF NOT EXISTS customer_purchase_orders(
      id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
      po_number TEXT NOT NULL UNIQUE, estimate_id INTEGER NOT NULL REFERENCES estimates(id),
      amount TEXT NOT NULL, currency TEXT NOT NULL DEFAULT 'INR',
      review_status TEXT NOT NULL DEFAULT 'Pending'
        CHECK(review_status IN ('Pending','Approved','Rejected','Need More Info')),
      reviewed_by TEXT, review_note TEXT,
      CHECK(CAST(amount AS REAL) >= 0)
    );
    CREATE TABLE IF NOT EXISTS po_review_audit(
      id INTEGER PRIMARY KEY,
      po_id INTEGER NOT NULL REFERENCES customer_purchase_orders(id),
      previous_status TEXT NOT NULL,
      new_status TEXT NOT NULL CHECK(new_status IN ('Approved','Rejected','Need More Info')),
      reviewed_by TEXT NOT NULL,
      review_note TEXT NOT NULL DEFAULT '',
      reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_po_review_audit_po_id
      ON po_review_audit(po_id, id);
    CREATE TABLE IF NOT EXISTS pilot_invoices(
      id INTEGER PRIMARY KEY, invoice_number TEXT NOT NULL UNIQUE,
      customer_id INTEGER NOT NULL REFERENCES customers(id),
      estimate_id INTEGER NOT NULL REFERENCES estimates(id),
      customer_po_id INTEGER NOT NULL REFERENCES customer_purchase_orders(id),
      amount TEXT NOT NULL, currency TEXT NOT NULL DEFAULT 'INR',
      CHECK(CAST(amount AS REAL) > 0)
    );
    """)
    con.commit()

def _required_text(value, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GateError(f"{field_name} is required and must be text")
    return value.strip()

def _currency(value) -> str:
    return _required_text(value, "Currency").upper()

def _require_supported_currency(currency: str) -> None:
    if currency != "INR":
        raise GateError("Only INR currency is supported in this pilot")

def _money(value) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise GateError("Amount must be a valid decimal")
    if not amount.is_finite() or amount <= 0:
        raise GateError("Amount must be greater than zero")
    # The current pilot is INR-only: reject sub-paise precision and values
    # beyond the supported 15-digit whole-rupee range. This also prevents
    # SQLite REAL casts in the schema checks from silently becoming infinity.
    exponent = amount.as_tuple().exponent
    whole_digits = max(amount.adjusted() + 1, 1)
    if exponent < -2:
        raise GateError("INR amounts cannot have more than 2 decimal places")
    if whole_digits > 15:
        raise GateError("Amount exceeds the supported INR limit")
    return amount

def create_customer_po(con, *, customer_id: int, po_number: str,
                       estimate_id: int, amount, currency: str = "INR") -> int:
    po_number = _required_text(po_number, "PO number")
    currency = _currency(currency)
    amt = _money(amount)
    est = con.execute("SELECT customer_id,currency,amount FROM estimates WHERE id=?", (estimate_id,)).fetchone()
    if not est:
        raise GateError("Linked estimate does not exist")
    if est["customer_id"] != customer_id:
        raise GateError("PO customer does not match estimate customer")
    if str(est["currency"]).upper() != currency:
        raise GateError("PO currency does not match estimate currency")
    _require_supported_currency(currency)
    try:
        estimate_amount = Decimal(str(est["amount"]))
    except (InvalidOperation, TypeError, ValueError):
        raise GateError("Linked estimate amount is invalid")
    if not estimate_amount.is_finite() or estimate_amount <= 0:
        raise GateError("Linked estimate amount is invalid")
    if amt > estimate_amount:
        raise GateError("PO amount cannot exceed linked estimate amount")
    cur = con.execute("""INSERT INTO customer_purchase_orders
      (customer_id,po_number,estimate_id,amount,currency,review_status)
      VALUES(?,?,?,?,?,'Pending')""", (customer_id, po_number, estimate_id, str(amt), currency))
    con.commit()
    return cur.lastrowid

def review_customer_po(con, *, po_id: int, status: str, admin_username: str,
                       note: str = "") -> None:
    if not isinstance(status, str) or status not in VALID_REVIEW_STATES or status == "Pending":
        raise GateError("Admin review must be Approved, Rejected, or Need More Info")
    if not isinstance(admin_username, str) or not admin_username.strip():
        raise GateError("Reviewer identity is required")
    if not isinstance(note, str):
        raise GateError("Review note must be text")
    try:
        con.execute("BEGIN IMMEDIATE")
        current = con.execute(
            "SELECT review_status FROM customer_purchase_orders WHERE id=?", (po_id,)
        ).fetchone()
        if not current:
            raise GateError("Customer PO not found")
        previous_status = current["review_status"]
        # Once an invoice exists, preserve the approved PO state. Reversing it
        # would make issued financial records appear to rely on a rejected PO.
        if previous_status == "Approved" and status != "Approved":
            issued = con.execute(
                "SELECT 1 FROM pilot_invoices WHERE customer_po_id=? LIMIT 1",
                (po_id,)
            ).fetchone()
            if issued:
                raise GateError("PO status cannot be changed after an invoice has been issued")
        con.execute("""UPDATE customer_purchase_orders
          SET review_status=?, reviewed_by=?, review_note=? WHERE id=?""",
          (status, admin_username.strip(), note, po_id))
        con.execute("""INSERT INTO po_review_audit
          (po_id,previous_status,new_status,reviewed_by,review_note)
          VALUES(?,?,?,?,?)""",
          (po_id, previous_status, status, admin_username.strip(), note))
        con.commit()
    except Exception:
        con.rollback()
        raise

def po_review_history(con, po_id: int):
    """Return review events for a PO; callers must authorize access."""
    return con.execute(
        "SELECT id,po_id,previous_status,new_status,reviewed_by,review_note,reviewed_at "
        "FROM po_review_audit WHERE po_id=? ORDER BY id", (po_id,)
    ).fetchall()

def create_invoice(con, *, invoice_number: str, customer_id: int,
                   estimate_id: int, po_id: int, amount, currency: str = "INR") -> int:
    invoice_number = _required_text(invoice_number, "Invoice number")
    currency = _required_text(currency, "Currency")
    amt = _money(amount)
    # Acquire the write reservation before reading PO status and existing invoices.
    # This prevents a concurrent admin rejection or another invoice from racing the checks.
    con.execute("BEGIN IMMEDIATE")
    try:
        po = con.execute("SELECT * FROM customer_purchase_orders WHERE id=?", (po_id,)).fetchone()
        if not po:
            raise GateError("Customer PO does not exist")
        est = con.execute("SELECT * FROM estimates WHERE id=?", (estimate_id,)).fetchone()
        if not est:
            raise GateError("Estimate does not exist")
        if po["review_status"] != "Approved":
            raise GateError("Invoice blocked: Customer PO is not Approved")
        if po["customer_id"] != customer_id or est["customer_id"] != customer_id:
            raise GateError("Invoice, PO and estimate customer must match")
        if po["estimate_id"] != estimate_id:
            raise GateError("Invoice estimate does not match the PO-linked estimate")
        if str(po["currency"]).upper() != currency or str(est["currency"]).upper() != currency:
            raise GateError("Invoice, PO and estimate currency must match")
        _require_supported_currency(currency)
        # Amounts are stored as decimal strings. Sum them with Decimal in Python
        # rather than SQLite NUMERIC/REAL aggregation, which can introduce
        # binary floating-point rounding at currency boundaries.
        invoice_rows = con.execute(
            "SELECT amount FROM pilot_invoices WHERE customer_po_id=?",
            (po_id,)
        ).fetchall()
        already_invoiced = sum((Decimal(row["amount"]) for row in invoice_rows), Decimal("0"))
        if already_invoiced + amt > Decimal(po["amount"]):
            raise GateError("Total invoices cannot exceed approved PO amount")
        cur = con.execute("""INSERT INTO pilot_invoices
          (invoice_number,customer_id,estimate_id,customer_po_id,amount,currency)
          VALUES(?,?,?,?,?,?)""", (invoice_number, customer_id, estimate_id, po_id, str(amt), currency))
        con.commit()
        return cur.lastrowid
    except Exception:
        con.rollback()
        raise

def customer_invoices(con, customer_id: int):
    """Customer-scoped read; callers must pass the authenticated session customer_id."""
    return con.execute("SELECT * FROM pilot_invoices WHERE customer_id=? ORDER BY id", (customer_id,)).fetchall()
