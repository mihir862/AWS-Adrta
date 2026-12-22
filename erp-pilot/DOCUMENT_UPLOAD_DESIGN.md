# ERP Pilot — Estimate / Customer PO Document Upload Design

Status: design only. No upload endpoint, storage bucket, or document bytes are currently implemented.

## Decision required before implementation

Choose the private storage target and owner:
- Preferred production pattern: private object storage (not a public bucket or web-root directory).
- Local pilot fallback: a dedicated directory outside the repository and web root, with restrictive OS permissions and an explicit backup policy.
- Do not commit uploaded documents, sample customer files, credentials, or storage keys to this public repository.

## Supported first-release files

- PDF: `.pdf`, `application/pdf`
- JPEG: `.jpg`, `.jpeg`, `image/jpeg`
- PNG: `.png`, `image/png`
- Maximum size: 10 MiB per file for the first pilot.
- Reject archives, Office macro formats, executables, HTML, SVG, and unknown types in the first release.

The extension and browser-provided MIME type are not trusted. Validate file signatures / magic bytes on the server and reject mismatches. Never render an uploaded file inline from the application origin; serve downloads as attachments with a safe content type and `X-Content-Type-Options: nosniff`.

## Authorization model

- Customer upload: only to a PO belonging to the authenticated session's `customer_id`.
- Admin upload: may attach estimate documents only where the estimate/customer relationship is verified server-side.
- Download, list, replace, and delete must repeat the same tenant/role authorization checks. A guessed document ID must never grant access.
- Do not accept `customer_id`, storage paths, object keys, or ownership from the browser as authoritative values.
- Keep CSRF protection on every state-changing route.

## Storage and metadata

Store file bytes in private storage under a server-generated random object key. Do not use the submitted filename as a path. Keep metadata in the database, for example:

- document ID (opaque random identifier)
- owning customer ID
- document type (`estimate` or `customer_po`)
- linked estimate ID and/or customer PO ID
- original filename (display-only, sanitized)
- verified media type and byte size
- SHA-256 checksum
- private object key
- uploader user ID and upload timestamp
- malware scan status and scan timestamp
- deleted timestamp / retention state

Use a database migration with rollback instructions; do not silently alter an existing production database.

## Upload pipeline

1. Authenticate user and authorize the target record before accepting bytes.
2. Enforce request and per-file size limits at both reverse proxy and application.
3. Stream to a temporary quarantine area; do not load arbitrary-size files fully into memory.
4. Check extension, signature, file size, and checksum; reject malformed or mismatched content.
5. Scan with an approved malware scanner before making the document downloadable.
6. Move clean files to private storage using a generated key; record metadata transactionally.
7. On any failure, remove temporary bytes and avoid leaving an orphaned metadata row.
8. Record upload, download, replacement, and deletion events in an audit log.

If malware scanning is unavailable, keep files quarantined and do not expose a download link.

## Download and retention

- Authorize every download request against the current user and owning customer.
- Prefer an authenticated download proxy or short-lived signed URL; never expose permanent public object URLs.
- Use safe attachment disposition and a sanitized filename.
- Define retention, backup, restore, customer deletion, and legal-hold rules before production use.
- Log document metadata and access events, not document contents or access tokens.

## Required tests before enabling uploads

- Customer A cannot upload to, list, download, replace, or delete Customer B's documents.
- Customer cannot attach to another customer's estimate or PO by changing IDs.
- Admin access is role-gated and audited.
- Reject oversized files, empty files, spoofed MIME types, invalid signatures, path traversal filenames, and unsupported extensions.
- Quarantined / scan-failed files cannot be downloaded.
- Failed storage writes do not leave inconsistent database records or temporary files.
- Verify CSRF, rate limits, request size limits, backup/restore, and deletion behavior.

## Release gate

Implementation must wait until the owner selects private storage, confirms who owns encryption keys and backups, and approves retention rules. This design is not evidence of an upload feature or customer-ready document storage.
