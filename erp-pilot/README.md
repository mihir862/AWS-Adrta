# ERP Pilot — Customer PO Approval Gate

This folder contains the tested, framework-neutral SQLite service layer for the ERP pilot.

## What it enforces
- Customer-issued purchase orders are stored separately from supplier purchase orders.
- New customer POs start in `Pending`.
- An admin review is required to mark a PO `Approved`, `Rejected`, or `Need More Info`.
- Invoice creation is blocked unless the linked customer PO is approved.
- Invoice, PO, estimate, customer, and currency relationships are checked.
- Invoice amount cannot exceed the approved PO amount.
- Customer invoice reads are scoped by customer ID; the caller must pass the authenticated session customer ID.

## Run tests
```powershell
python -m unittest -v test_po_approval_service.py
```

## Important deployment status
This is a tested service-layer candidate, **not a deployed ERP and not yet integrated into the existing Flask app**. It has no login routes or web UI. Before customer use, integrate it with authenticated Flask routes, add CSRF protection, remove default credentials, use secret-managed keys/passwords, and pass the complete Flask route/security and customer-isolation test suite.

This repository is public. Do not commit credentials, customer data, OAuth tokens, or other secrets here.
