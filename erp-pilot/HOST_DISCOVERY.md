# Host Application Discovery — ERP Pilot

Last checked: 2026-12-23

## Result

No verified, deployable ERP host application was found in the connected repositories inspected. The following are useful assets, but none is currently the real ERP host:

| Repository | What was found | Assessment |
|---|---|---|
| `mihir862/myrepo` | Minimal static HTML/CSS page | Not an application host |
| `mihir862/gittest-repo` | Small Flask Hello World / Armstrong-number example | Not ERP; not suitable for deployment as-is |
| `mihir862/myrepoDocker2` | Isolated Docker frontend/backend starter on `devops-ai-dashboard-safe-starter` | Possible future deployment foundation, but not an ERP host |

## Important limitations of the Docker starter

- Backend currently exposes a generic sample form endpoint; it has no ERP data model.
- Its deployment-readiness checklist explicitly states that authentication/authorization and persistence are absent.
- Its frontend port is published on all host interfaces by default and needs an approved exposure design.
- Its current rate limiter is process-local and is not shared across replicas.
- The hardening PR is a Draft and must remain isolated until product, identity, data, network, and operational gates are approved.

Do not merge it or expose it publicly as an ERP service based only on CI success.

## Desktop availability

The three connected Desktop Commander devices were offline during this check. Therefore no local Windows project folder, existing hosting configuration, or running service could be inspected.

## Next integration requirements

1. Locate the actual host application and its deployment entry point.
2. Confirm its login/session model and database ownership.
3. Register `erp-pilot/flask_po_blueprint.py` only after adapting the host identity/session contract.
4. Run two-customer isolation tests against the real database.
5. Deploy to private staging only after the host and access boundary are verified.

This is a discovery record, not a deployment approval. No local machine or hosting environment was changed.
