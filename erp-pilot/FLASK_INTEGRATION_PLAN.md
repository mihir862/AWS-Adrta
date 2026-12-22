# Flask integration plan — based on the current ERP Pilot app.py

Status: **design/review only**. This file is not a code patch and does not claim the Flask app is integrated or deployed.

## Findings in the existing app.py
- The current database has `purchase_orders(id, customer_id, po_no, po_date, estimate_id, status)`; it represents customer-issued POs in this prototype, despite its generic name.
- The separate approval service uses `customer_purchase_orders` and `pilot_invoices`. It cannot safely be dropped into the current app without a migration and a deliberate mapping.
- Existing invoices have no PO or estimate foreign keys, so the current invoice form can create invoices without an approved customer PO.
- Existing PO creation accepts a caller-supplied status field; it must be replaced by a server-forced Pending state.
- Existing admin bootstrap creates `admin / Admin@12345`; this must not run in any shared or cloud deployment.
- `ERP_SECRET_KEY` currently falls back to a known literal. Production startup must fail closed when the secret is absent.
- Login updates session values without first clearing the old session. Clear the session before setting authenticated identity.
- All state-changing POST routes lack CSRF validation.
- Payment handling does not reject cumulative payments greater than the invoice amount.
- `/logout` is a GET route; change to POST with CSRF protection.
- Existing customer invoice list is customer-filtered, but every new customer-facing route must derive customer_id from the authenticated session, never from a form/query parameter.

## Required schema migration
1. Create `customer_purchase_orders` with a unique PO number, customer_id, estimate_id, amount, currency, review_status, reviewed_by, and review_note.
2. Do not silently copy old PO rows into Approved. Migrate them as Pending and require an admin to review them.
3. Add `customer_po_id` and `estimate_id` to invoices only after checking existing rows and defining a manual reconciliation path for invoices without a PO.
4. Keep the existing supplier purchasing concept separate if it is added later; customer-issued POs are not supplier purchase orders.
5. Use SQLite transactions and foreign-key enforcement; back up the DB before migration.

## Required route changes
- `POST /pos`: admin-only; validate customer and estimate relationship; create a customer PO with Pending status. Ignore/reject any client-provided review status.
- `GET /pos`: admin sees all; customer sees only their own POs (if customer PO view is enabled).
- `POST /pos/<id>/review`: admin-only; accept only Approved, Rejected, or Need More Info; record authenticated admin username and optional note.
- `POST /invoices`: admin-only; call the approval service inside the same database transaction; require an Approved PO and exact customer/estimate/currency match; enforce invoice amount <= approved PO amount.
- Customer invoice reads: always filter by `session['customer_id']`; reject missing/invalid customer identity rather than falling back to all records.

## Security gates before any deployment
- No default admin password. Bootstrap an admin interactively or from a secret manager/environment variable; force password rotation.
- Require a strong `ERP_SECRET_KEY`; no hard-coded fallback.
- Add CSRF tokens to every state-changing form/route; logout must be POST.
- Clear session on successful login and use secure cookie settings when behind HTTPS.
- Validate roles and customer ownership on the server for every read and write.
- Validate positive finite decimal amounts and reject overpayments.
- Keep the app bound to loopback until all security tests pass; do not expose this prototype publicly.

## Acceptance tests
1. New customer PO is Pending regardless of submitted form values.
2. Pending, Rejected, and Need More Info POs cannot create invoices.
3. Only an authenticated admin can approve a PO.
4. Approved PO permits only matching customer + linked estimate + currency invoices.
5. Invoice amount greater than approved PO amount is rejected.
6. Customer A cannot read Customer B's PO or invoice by changing URL/form IDs.
7. Missing CSRF token rejects every state-changing request, including logout.
8. App refuses cloud startup with missing secret key or default credentials.
9. Cumulative payments cannot exceed invoice total.
10. Migration backup and rollback are verified on a copy of the existing DB.

## Current release decision
**Not customer-ready.** The service-layer tests are separate from the existing Flask app. The next safe implementation must update the Flask app and its database migration together, then run route-level tests against a temporary database. Do not publish a customer test URL until the security and data-isolation gates above pass.
