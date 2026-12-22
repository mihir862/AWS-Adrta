# ERP Pilot Host Integration Checklist

This checklist is the handoff contract for connecting the ERP pilot to a real host application. The pilot is not a deployed customer service until every required gate below is verified.

## 1. Host application and identity

- [ ] Identify the actual Flask application entry point and deployment process.
- [ ] Confirm the host application owns login, logout, password reset, account provisioning, and session expiry.
- [ ] On every authenticated request, populate the session contract expected by `flask_po_blueprint.py`:
  - `user_id`: stable, non-empty user identifier.
  - `role`: exactly `admin` or `customer`.
  - `customer_id`: stable customer identifier for customer users; absent for admins.
- [ ] Ensure customer users cannot choose or override their own `customer_id` or role.
- [ ] Use HTTPS, secure/HttpOnly/SameSite session cookies, session rotation after login/privilege changes, and a strong server-side secret from the host's secret manager.
- [ ] Register the ERP blueprint only after the host's session/authentication middleware is configured.

## 2. Database and data ownership

- [ ] Decide whether the pilot SQLite database is acceptable for the first isolated test or whether the host database adapter must be implemented.
- [ ] Define backup, restore, retention, and deletion procedures before loading real customer data.
- [ ] Add migrations and a rollback plan before changing a live schema.
- [ ] Confirm customer, estimate, PO, and invoice identifiers map to authoritative host records.
- [ ] Never load the ABC Hotel practice example as production data.

## 3. Required integration tests

- [ ] Admin and Customer login flows work through the real host application.
- [ ] Customer A cannot list, read, review, or invoice Customer B's records (test with at least two customer accounts).
- [ ] Customer cannot access admin review routes, even by direct HTTP request.
- [ ] Missing/expired sessions are rejected.
- [ ] CSRF protection is enforced on every state-changing request.
- [ ] PO amount cannot exceed linked estimate amount.
- [ ] Invoice can only be created against an approved PO and cumulative invoices cannot exceed its approved amount.
- [ ] Duplicate PO and invoice numbers return conflict responses.
- [ ] Verify security headers, cache policy, request size limits, rate limits, and audit logging at the deployed reverse proxy and application.

## 4. Browser dashboard

- [ ] Serve `dashboard.html` from an authenticated host route; do not expose it as a public static file.
- [ ] Confirm the host route calls the dashboard API only after authentication.
- [ ] Test the Admin and Customer experiences in separate browser sessions.
- [ ] Check responsive layout, keyboard navigation, and accessible form labels.
- [ ] Do not treat a local HTML preview as a live customer URL.

## 5. External services (separate workstream)

- [ ] Connect Gmail OAuth using server-side secret storage; never commit OAuth JSON, client secrets, refresh tokens, or customer email data.
- [ ] Confirm the Google OAuth consent configuration and scopes match the minimum required workflow.
- [ ] Connect Zoho Books through its supported OAuth flow and map organization, estimates, and purchase-order records.
- [ ] Add retry, token refresh, duplicate-event/idempotency, and audit handling before enabling automation.
- [ ] Keep automatic email replies disabled until a human-reviewed rule set and test mailbox are approved.

## 6. Release gates

- [ ] Identify the actual hosting provider, app URL/domain, runtime, environment variables, and deployment owner.
- [ ] Deploy to a private staging environment first.
- [ ] Run the complete CI suite and the host integration tests against staging.
- [ ] Perform an access-control review and backup/restore test.
- [ ] Obtain explicit approval before enabling customer access or publishing a public portal.

## Current boundary

The repository currently contains the PO approval service, Flask API adapter, and role-aware dashboard preview. It does not contain the user's real host application, production identity provider, production database integration, Gmail/Zoho integration, or a verified deployment. Complete Sections 1–4 against the actual host before estimating a customer-ready release date.


## 7. Estimate / Customer PO document attachments (not implemented)

- [ ] Review `DOCUMENT_UPLOAD_DESIGN.md` and approve the private storage provider.
- [ ] Assign ownership for encryption keys, access policies, backups, restore tests, retention, and deletion.
- [ ] Implement server-side tenant authorization for upload, list, download, replace, and delete.
- [ ] Add streaming size limits, file signature validation, safe attachment downloads, and quarantine.
- [ ] Integrate malware scanning; do not make files downloadable until scan status is clean.
- [ ] Add metadata migrations and transactional cleanup for failed uploads.
- [ ] Test cross-customer access denial, spoofed MIME types, path traversal names, oversized files, scan failures, and backup/restore.

No document upload or download functionality is currently available. Do not accept real customer documents until all gates above are implemented and verified.
