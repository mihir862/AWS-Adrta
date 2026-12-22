# ERP Early Access Pilot — Central Master Log

Last updated: 2026-12-23 (UTC date)
Repository: https://github.com/mihir862/AWS-Adrta
Default branch: main
Owner / release authority: repository owner

## Purpose and coordination rule

This file is the shared source of truth for all ChatGPT accounts, desktops, agents, and contributors working on this ERP pilot. ChatGPT conversations and memories are not automatically synchronized across accounts. Only information committed to this repository is shared with collaborators who have repository access.

Before starting a task, read this file and the linked checklist. After making a code or configuration change, commit it and update this log with:
- date, contributor/account or agent label (do not add personal secrets);
- exact files/commit changed;
- tests actually run and their result;
- remaining blockers and the next owner/action.

Do not report a task as complete merely because it was planned, drafted, or discussed. Distinguish implemented, tested, deployed, and customer-ready.

## Current verified state

### Available preview
- Public static preview: https://mihir862.github.io/AWS-Adrta/
- GitHub Pages deployment workflow previously completed successfully (run #3).
- This is a static demonstration only. Browser-local demo data is not shared between users.
- It is not connected to production authentication, a shared database, live Excel/OneDrive, Gmail, Zoho, or customer records.
- Do not enter real customer/confidential information.

### Backend pilot in repository
- PO approval and audit-history service implemented.
- Invoice creation is constrained to approved POs and cumulative approved amounts.
- Flask API adapter includes role/tenant/CSRF checks and expects the host session contract.
- Role-aware dashboard contract and automated tests exist.
- Prior recorded test baseline: 58 automated tests passed in CI run #80. Re-run current CI before any release claim.

### Not yet integrated / not release-ready
- Actual existing Flask host application and deployment entry point have not been identified.
- Production identity/login/session, shared database and tenant records are not connected.
- No verified private staging deployment or live customer backend.
- Gmail OAuth and Zoho Books/Mail integrations are not connected to this pilot.
- Live Excel/OneDrive sync, document upload/download, production backups/monitoring, and customer onboarding are not implemented.
- Render was selected as a temporary staging target, but its connector/account authorization is not currently available in this workspace. No Render deployment has been performed or verified.

## Priority queue

1. **P0 — Resolve deployable host/runtime**
   - Identify the real existing Flask app, entry point, deployment owner, host URL/provider, environment configuration, and database location/owner.
   - Do not substitute the unrelated static site, tiny Flask sample, or unreviewed Docker starter.
   - If existing host details cannot be retrieved from authorized connected accounts/repos, ask the owner for the exact repo/host connection needed.

2. **P0 — Host security and identity integration**
   - Review the legacy host risks documented in `FLASK_INTEGRATION_PLAN.md` before any deployment.
   - Remove default credentials and hard-coded secret fallbacks; enforce secure session lifecycle and CSRF on state-changing routes; fix payment overrun checks.
   - Adapt host identity to the blueprint contract: `user_id`, `role` (admin/customer), and customer-scoped `customer_id`.
   - Test with at least two customers and separate admin/customer sessions.

3. **P1 — Private staging**
   - Only after host and database ownership are verified, deploy behind authentication to private staging.
   - Verify migrations, backups/restore, HTTPS, access control, logs, and rollback.
   - Do not publish a customer portal until explicit owner approval.

4. **P1 — External integrations**
   - Gmail OAuth and Zoho OAuth must use server-side secret storage; never commit OAuth JSON, client secrets, refresh tokens, or mailbox/customer data.
   - Keep automated email replies disabled until rules and a test mailbox are approved.

5. **P2 — Attachments and Excel sync**
   - Follow `DOCUMENT_UPLOAD_DESIGN.md`; uploads are not implemented.
   - Define private storage, scanning, encryption, tenant authorization, backups, retention, and deletion before accepting documents.
   - Implement and test Excel/OneDrive synchronization separately.

## Release gates

Do not call this customer-ready until all of the following are verified:
- Real host and database identified and owner-approved.
- Production-grade authentication/session integration and tenant isolation tested.
- CSRF, validation, audit, backup/restore, HTTPS, and rollback verified.
- CI and host integration tests pass on private staging.
- Admin and Customer flows tested in separate sessions.
- Gmail/Zoho/Excel integrations only described as connected if live end-to-end tests prove they work.
- Owner explicitly approves customer access/public release.

## Sample data safety

The ABC Hotel row (Estimate 2026-12-08, AC Maintenance, INR 25,000, PO-ABC-101 dated 2026-12-10, reminder due 2026-12-12) is a practice example only. It must not be inserted into a real workbook or production database without explicit confirmation.

## Work log

### 2026-12-23 — Central coordination baseline
- Added this shared master log to make project state visible across authorized accounts and desktops.
- Verified repository README and integration checklist against the current release boundary.
- No backend deployment, Render authorization, Gmail/Zoho connection, or host integration was performed in this update.
- Next action: identify and connect the actual existing host application/repository and database; then execute P0 security integration.


### 2026-12-23 — Host/repository access re-check
- Re-queried the GitHub repositories visible to the connected GitHub account for the likely host candidates: `mihir862/myrepo`, `mihir862/gittest-repo`, and `mihir862/myrepoDocker2`.
- Existing inspection notes remain unchanged: these are respectively a static site, a minimal Flask sample, and an unapproved Docker starter; none is verified as the actual ERP host.
- Re-checked Desktop Commander device availability: all three registered `devopslab` devices are Offline (last seen 10h, 168h, and 631h ago at the time of this check).
- No device filesystem inspection or host deployment was possible while devices were offline.
- No new deployable ERP host was discovered in the connected repository search.
- Next required input/access boundary: the actual ERP repository name or hosting provider/app URL and an authorized live host connection. Until that is available, do not guess a host, deploy the wrong repository, or claim a live backend.


### 2026-12-23 — Confirmed business-system ownership split
- Owner confirmed the intended system-of-record architecture:
  - **Zoho Books is the source system for creating Estimates and Invoices.** ERP should read/sync their details and statuses; do not build duplicate Estimate/Invoice creation workflows in ERP in the initial scope.
  - **Gmail is the client communication channel.** ERP should associate incoming/outgoing client emails and replies with the relevant client, Estimate, PO, Invoice, and follow-up record where matching is reliable.
  - **ERP is the coordination and control dashboard.** It should consolidate Zoho Books records and Gmail communication, track PO receipt/review/status, reminders, follow-ups, pending work, and client-level visibility.
- Intended flow: Zoho Books (Estimate/Invoice) + Gmail (client emails/PO correspondence) -> ERP dashboard (matching, PO tracking, reminders, follow-up and consolidated status).
- This is a confirmed design decision, **not a claim that Zoho Books or Gmail is currently connected**. OAuth/API integration, field mapping, matching rules, sync direction, error handling, and end-to-end tests remain pending.
- Keep automated outgoing replies disabled until the owner approves the rules and test mailbox.
- Integration field mapping, read-only sync rules, safe matching, PO review states, security requirements and acceptance tests are specified in `ZOHO_GMAIL_INTEGRATION_SPEC.md`.
- Next implementation step: resolve the real host/runtime blocker, then implement server-side OAuth and read-only adapters against this specification.


### 2026-12-23 — Zoho Books + Gmail integration specification
- Added `erp-pilot/ZOHO_GMAIL_INTEGRATION_SPEC.md` with the confirmed system ownership, Zoho Contacts/Estimates/Invoices read mapping, Gmail thread/attachment intake, deterministic client matching, PO review states, reminder/email guardrails, security boundaries and acceptance tests.
- The initial integration is read-only from Zoho and Gmail into ERP; it does not duplicate Estimate/Invoice creation and does not auto-send mail.
- Used official Zoho Books API docs and Google Gmail API docs to ground resource endpoints and OAuth scope guidance.
- This is documentation/design work only. No OAuth credentials were connected, no customer data was fetched, and no backend adapter or live integration was deployed.
- Current blocker remains the unidentified real ERP host/runtime and database. Next: connect the approved host, then implement and test the server-side read-only adapters.
