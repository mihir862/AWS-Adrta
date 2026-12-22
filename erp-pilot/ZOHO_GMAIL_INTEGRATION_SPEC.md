# Zoho Books + Gmail Integration Specification

Status: implementation specification only — not connected or deployed
Owner decision recorded: 2026-12-23
Repository: mihir862/AWS-Adrta

## 1. System ownership (do not change without owner approval)

- **Zoho Books is the system of record** for Customers/Contacts, Estimates, Invoices, invoice balances and payment status.
- **Gmail is the communication source** for client messages, replies and PO correspondence/attachments.
- **ERP is the coordination layer**: customer timeline, PO intake/review, links between records, reminders, follow-ups, audit trail and consolidated status.
- Initial sync direction is **Zoho Books -> ERP (read-only)** and **Gmail -> ERP (read-only intake)**.
- ERP must not create, edit, email, void or delete Zoho Estimates/Invoices in the initial release.
- ERP must not auto-send Gmail replies/reminders in the initial release. Draft-first / admin-approved sending is a later separately approved capability.
- Never treat a document as approved just because it arrived by email. PO approval remains an explicit ERP Admin action with audit history.

## 2. Initial data to read from Zoho Books

All requests must be scoped to the explicitly authorized Zoho Books organization. Store the organization ID with every imported Zoho record. Use the correct regional Zoho API data-center domain returned/configured for that organization; do not hardcode the US domain.

| Zoho resource | Read API | ERP fields to normalize |
|---|---|---|
| Contacts/customers | `GET /books/v3/contacts?organization_id=...` | `zoho_contact_id`, contact name, company name, active status, contact emails/contact-person emails, phone (optional) |
| Estimates | `GET /books/v3/estimates?organization_id=...`; fetch detail by ID when needed | `zoho_estimate_id`, estimate number, estimate date, expiry date, status, customer ID/name, currency code, reference number, total, line-item summary, last-modified marker if returned |
| Invoices | `GET /books/v3/invoices?organization_id=...`; fetch detail by ID when needed | `zoho_invoice_id`, invoice number, invoice date, due date, status, customer ID/name, currency code, reference/estimate reference when present, total, balance, last-modified marker if returned |

Implementation notes:
- The Zoho Books API requires an organization ID on these list/get operations.
- Keep Zoho IDs as strings; do not convert them to numeric types.
- Preserve currency and exact decimal amounts. Do not use floating-point arithmetic for money.
- Import document state/status and balance from Zoho; do not infer payment completion from an email.
- Handle pagination, rate limits, expired/revoked OAuth, and partial sync failures. Persist a sync checkpoint only after a page/batch is safely committed.
- Deduplicate by `(zoho_organization_id, resource_type, zoho_record_id)`; updates must be idempotent.
- Initial scopes should be least-privilege READ scopes for contacts, estimates and invoices. Add other Zoho scopes only if a tested feature requires them.

## 3. Initial data to read from Gmail

Use Gmail messages/threads list and get methods. Start with a bounded, owner-approved time window and mailbox labels/search rules; do not ingest the entire mailbox by default.

Normalize:
- Gmail account/mailbox identifier
- message ID and thread ID (stable unique keys)
- Date, From, To, Cc, Subject, snippet/body text needed for matching
- attachment ID, filename, MIME type and declared size
- References / In-Reply-To headers when available

PO attachment handling:
- Download only supported attachment types and enforce configured size limits.
- Quarantine before parsing; validate actual file signature, not just extension/MIME header.
- Use tenant-private storage, malware scanning, access checks, retention/deletion rules and audit records before exposing a file in the ERP.
- Do not place attachment bytes, email bodies, OAuth files, access tokens or customer records in GitHub.
- Extracted PO number/date/amount/currency and estimate/reference numbers are **candidate values**, not trusted facts until a human verifies them.
- The current document-upload design is a plan, not a deployed upload service. Until secure storage/scanning exists, retain only the safe email metadata and a restricted reference; do not expose raw attachments through the public static demo.

For initial Gmail intake request only the read capability needed for message/thread and attachment retrieval. Sending capability is not part of the first integration. If sending is later approved, use a separate least-privilege send/compose scope and keep automatic sending disabled by default.

## 4. Matching policy — avoid false client associations

Apply matching in this order:
1. Exact Zoho Books customer/contact ID already mapped in ERP.
2. Exact normalized sender/participant email matching one unique Zoho contact-person email.
3. Exact Zoho estimate number, invoice number, PO number or explicit reference in message subject/body/verified attachment.
4. Manual Admin linking when evidence is incomplete.

Rules:
- Normalize email by trimming whitespace and lowercasing; do not use fuzzy name matching to silently attach data to a client.
- If one email maps to multiple contacts, or a thread mentions multiple clients/documents, mark it **Needs Review** and do not auto-link.
- Forwarded messages, shared procurement inboxes and generic email domains must not be considered a definitive client identity on their own.
- Keep the evidence used for each match (matched email, document number, Gmail message/thread ID, manual reviewer and timestamp).
- Permit an Admin to correct a link; preserve old and new values in the audit history.
- Do not merge contacts merely because their display names look similar.

## 5. PO intake and approval states

Keep email intake separate from business approval:
- `Received`: a potential PO email/attachment was detected.
- `Needs Review`: extraction or client/document matching is ambiguous.
- `Pending Approval`: an Admin has verified the PO details and submitted it into the existing PO approval workflow.
- `Approved` / `Rejected` / `Need More Info`: explicit Admin decision recorded by the PO service.

Required PO fields where available:
- ERP customer ID and Zoho Books contact ID
- PO number, PO date, PO amount, currency
- related Zoho estimate ID/number (when identified)
- Gmail thread ID/message ID and private attachment reference (if safely stored)
- received timestamp, reviewed-by, review timestamp and audit history

An email-detected PO does not itself change an estimate or invoice in Zoho. Approved PO status is enforced inside ERP before an ERP-side invoice workflow is allowed. Zoho remains the source for the actual invoice document and amount.

## 6. Reminder and follow-up rules

- ERP computes reminders from an explicit, owner-approved rule or a due date entered/confirmed by an Admin.
- Do not assume every PO is due a fixed number of days after the estimate or email; the rule must be configured.
- Show overdue/upcoming reminders in the Admin dashboard and customer-scoped view as authorized.
- For the first release, reminders are in-app only. No automatic outgoing email.
- A future email action must show recipient, subject, body and linked client/documents for Admin review before sending; record the resulting Gmail message/thread ID.
- Do not send if the client match or referenced document match is ambiguous.

## 7. Security, tenant boundaries and operations

- OAuth tokens and client secrets must be stored only in server-side secret storage/environment, never in source code, browser JavaScript, GitHub, logs or user-visible responses.
- Use HTTPS and validate OAuth state/redirect URI. Refresh tokens must be encrypted at rest and revocable.
- Separate each tenant's Zoho organization and Gmail mailbox mapping. Never use a global mailbox query to disclose another tenant's client records.
- Every API request must enforce host authentication, role and customer/tenant authorization.
- Record sync actor, resource, external ID, result, timestamp and safe error code. Do not log tokens or full confidential message/document contents.
- Backoff on rate limits/transient errors; make retries idempotent; surface failed sync batches in an Admin health panel.
- Disconnect/revocation must stop sync and mark the integration disconnected without deleting ERP audit history.
- The static GitHub Pages preview has browser-local demo storage and is not a valid place for OAuth secrets or customer data.

## 8. Delivery sequence and acceptance checks

1. Resolve the real Flask host/runtime, production database owner and private staging boundary (current P0 blocker).
2. Add secure server-side Zoho/Gmail token storage and OAuth callbacks on that host.
3. Connect Zoho READ-only; verify contacts, estimates and invoices from the authorized organization.
4. Connect Gmail READ-only; verify thread metadata and controlled attachment retrieval in private storage.
5. Implement deterministic matching and an Admin **Needs Review** queue.
6. Connect PO intake to the existing PO service and its audit trail.
7. Add reminder rules and dashboard integration; keep external email sending off.
8. Run end-to-end tests with at least two separate customer identities and an Admin identity.

Acceptance tests:
- No Estimate/Invoice create/update/delete operation is called by ERP.
- Imported Zoho records are idempotent and are scoped to the authorized organization.
- A single exact email mapping links correctly; multiple/ambiguous mappings remain unlinked.
- A PO attachment never becomes Approved automatically.
- Customer A cannot see Customer B's Zoho records, emails, attachments, PO or invoice data.
- OAuth secrets and raw customer data do not appear in Git history, browser source or logs.
- Revoked OAuth and sync failure are clearly shown; partial sync does not silently mark the integration healthy.

## 9. Official API references

- Zoho Books API — Estimates: https://www.zoho.com/books/api/v3/estimates/
- Zoho Books API — Invoices: https://www.zoho.com/books/api/v3/invoices/
- Zoho Books API — Contacts: https://www.zoho.com/books/api/v3/contacts/
- Zoho Books API — OAuth and scopes: https://www.zoho.com/books/api/v3/oauth/
- Gmail API — List messages: https://developers.google.com/workspace/gmail/api/guides/list-messages
- Gmail API — Get thread: https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.threads/get
- Gmail API — Get attachment: https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages.attachments/get
- Gmail API — OAuth scopes: https://developers.google.com/workspace/gmail/api/auth/scopes

## 10. Current implementation boundary

This document is a reviewed design specification committed to the repository. It does not mean:
- Zoho Books is connected;
- Gmail is connected to the ERP backend;
- OAuth tokens have been installed on a server;
- PO attachment storage/scanning is live;
- reminders or automated emails are deployed.

The actual ERP host and database have not yet been identified/connected. Do not attempt production or public customer deployment until the P0 host/security gates in `MASTER_LOG.md` are closed.
