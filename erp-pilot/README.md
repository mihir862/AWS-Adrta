# ERP Pilot — Customer PO Approval Gate

This folder contains the tested, framework-neutral SQLite service layer for the ERP pilot.

## What it enforces
- Customer-issued purchase orders are stored separately from supplier purchase orders.
- New customer POs start in `Pending`.
- An admin review is required to mark a PO `Approved`, `Rejected`, or `Need More Info`.
- Invoice creation is blocked unless the linked customer PO is approved.
- Invoice, PO, estimate, customer, and currency relationships are checked.
- Combined invoice total cannot exceed the approved PO amount.
- The current pilot supports INR only; non-INR PO and invoice operations are rejected even when linked records use the same non-INR currency.
- Customer invoice reads are scoped by customer ID; the caller must pass the authenticated session customer ID.

## Run tests
```powershell
python -m unittest -v test_po_approval_service.py
```

## Important deployment status
This is a tested service-layer candidate with a standalone Flask API adapter and browser dashboard preview. It is **not deployed and has not yet been integrated into the existing ERP application**. The adapter deliberately delegates login, account provisioning, and session management to the host application. Before customer use, integrate it with the real authenticated app and database schema, configure secure cookies and secret-managed keys, and run the complete security and customer-isolation test suite against that host app.

This repository is public. Do not commit credentials, customer data, OAuth tokens, or other secrets here.

## Flask API adapter (pilot candidate)

`flask_po_blueprint.py` exposes these routes when registered with the existing Flask app:

- `GET /api/erp/dashboard` — serves the dashboard only to an authenticated admin or customer; response is marked no-store.
- `GET /api/erp/session` — authenticated role and CSRF bootstrap for the dashboard.
- `GET /api/erp/csrf-token` — authenticated session CSRF token.
- `GET /api/erp/customer-pos` — customer-scoped PO list.
- `POST /api/erp/customer-pos` — customer submits a PO; it is created as Pending.
  - Duplicate PO numbers return HTTP `409 Conflict`.
- `GET /api/erp/admin/customer-pos` — admin review queue.
- `GET /api/erp/admin/customer-pos/<id>/history` — admin-only PO review audit history.
- `GET /api/erp/customer-pos/<id>/history` — customer review history, restricted to that customer's own PO.
- `POST /api/erp/admin/customer-pos/<id>/review` — admin approves/rejects/requests information.
- `POST /api/erp/invoices` and `GET /api/erp/invoices` — customer invoice operations.
  - Duplicate invoice numbers return HTTP `409 Conflict`.

Registration example (adapt database path and factory to the real application):

```python
from flask_po_blueprint import register_po_blueprint
register_po_blueprint(app, lambda: connect(DATABASE_PATH))
```

The example assumes `connect` from `po_approval_service`, which configures SQLite foreign keys and `sqlite3.Row` results. The host application must authenticate users and set `session["user_id"]`, `session["role"]`, and (for customers) `session["customer_id"]`. It must use a strong secret from environment/secret storage, secure cookie settings, and rotate the CSRF token on login/logout. Do not deploy this adapter until it has been integrated against the real app's schema and session model.

## Flask adapter tests

```powershell
python -m pip install Flask
python -m unittest -v test_flask_po_blueprint.py
```

These are test-client checks for this standalone blueprint. They are not evidence that the existing production Flask app has been integrated or deployed.

## Dashboard UI (integration preview)

`dashboard.html` is a role-aware browser UI for the PO workflow. It calls the Flask blueprint endpoints under `/api/erp` and relies on the host application's existing authenticated session; it does **not** implement login, account provisioning, password reset, or production session management.

To preview it inside the host app, serve this file from an authenticated route (for example, a route that returns the file from the `erp-pilot` directory after checking the user's session). Register the blueprint and use the same session cookie for the dashboard and API. Do not expose it as a public static page without the host app's access controls. The customer view lists only that session's POs; the admin view shows the review queue.

The customer preview includes PO submission, customer-scoped PO status, invoice creation against an Approved PO, and customer-scoped invoice listing. The invoice form offers only POs returned to that customer and marked Approved; selecting a PO automatically fills its linked estimate and currency to reduce entry mistakes. The server remains authoritative for all approval, ownership, currency, and cumulative amount checks. The UI is an integration preview, not a hosted customer URL. It has not yet been wired into the existing ERP application's login, database schema, or deployment.


## Document upload design (not implemented)

See [DOCUMENT_UPLOAD_DESIGN.md](DOCUMENT_UPLOAD_DESIGN.md) for the proposed secure Estimate / Customer PO attachment workflow. It is a design only: no upload endpoint, private storage bucket, malware scanning service, or document download route exists yet. Storage ownership, encryption keys, backups, and retention rules must be approved before implementation.

## Dashboard contract regression tests

The CI suite also runs `test_dashboard_contract.py`. These lightweight checks verify that the browser dashboard calls the role-scoped PO history routes, renders the current audit fields, refreshes history after an admin review, sends CSRF tokens, and uses text nodes rather than HTML injection. They do not replace browser end-to-end, accessibility, or host-integration testing.
