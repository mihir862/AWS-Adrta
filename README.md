# ERP Early Access Pilot

This repository contains the ERP pilot work and its public, static preview.

## Try the public preview

https://mihir862.github.io/AWS-Adrta/

The preview is a demonstration only. It uses browser-local demo data and is **not** connected to a production database, customer accounts, Zoho, or live Excel/OneDrive data. Do not enter confidential or real customer information.

## What is in this repository

- `public-preview/` — static browser demo published with GitHub Pages.
- `erp-pilot/` — backend PO approval/invoice pilot code, integration notes, and test coverage.
- `.github/workflows/erp-preview-pages.yml` — publishes the static preview.
- `.github/workflows/erp-pilot-tests.yml` — automated pilot tests.

## Current release boundary

Implemented and tested in the repository:
- PO approval workflow and audit history service.
- Invoice creation rules tied to approved purchase orders.
- Flask API blueprint with role, tenant, and CSRF checks.
- Role-aware dashboard contract and automated tests.

Not yet connected or released as a customer-ready service:
- The actual existing Flask host application and its database.
- Production Admin/Customer login and shared tenant data.
- Zoho Mail/Books and live Excel/OneDrive synchronization.
- Private staging, production monitoring, backups, and customer onboarding.

The existing host application, database ownership, and deployment entry point must be identified before integrating or deploying the backend. Do not deploy an unreviewed legacy application or expose demo credentials.

## Integration notes

Start with:
- [Host discovery](erp-pilot/HOST_DISCOVERY.md)
- [Flask integration plan](erp-pilot/FLASK_INTEGRATION_PLAN.md)
- [Integration checklist](erp-pilot/INTEGRATION_CHECKLIST.md)
- [Document upload design](erp-pilot/DOCUMENT_UPLOAD_DESIGN.md)

## Development

The backend pilot is framework-neutral at the service layer and has a Flask blueprint adapter. See the integration plan and test files in `erp-pilot/` for the current interfaces and local test instructions. The static preview deploys independently through GitHub Pages.
