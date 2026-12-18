# Phase 2–4 engineering status

This document records what is implemented in the current development branch and what remains open. A working prototype is not a production hospital information system.

## Phase 2 — REST API

**Status: Expanded prototype API; not a complete production API.**

Implemented:
- Versioned \`/api/v1/\` routes for patients and appointments.
- Admission endpoints for creating admissions, transferring beds and discharging active admissions.
- Vital-sign create/read/update routes.
- Read-only departments, doctors, wards, beds and invoices.
- Session authentication, CSRF protection, active-staff checks and explicit Django model permissions.
- Per-resource search and ordering allow-lists; page-number pagination.
- DELETE is disabled. Admission status, ward and bed cannot be directly patched; lifecycle actions go through service functions.
- API read access is written to the application audit table for selected list/detail routes.
- Automated workflow and authorization tests.

Still open:
- OpenAPI schema, versioning/deprecation policy and external API conformance tests.
- OAuth2/service credentials, token rotation, API gateway and production rate limiting.
- Row-, department-, facility-, branch- and tenant-level authorization.
- Comprehensive audit coverage, tamper-resistant audit storage and external integration tests.

## Phase 3 — Hospital modules and integrations

**Status: One meaningful operational module added; other modules remain planned or contract-only.**

Implemented:
- Inpatient ADT prototype: admission to an available bed, attending doctor association, transfer to another ward/bed, discharge, retained transfer history and bed release.
- Database constraints prevent duplicate active admission rows for the same patient and bed.
- Transactional service functions serialize writes using database row locks on PostgreSQL.
- Legacy patient-level bed assignments are converted to active admission records by migration 0006.
- Staff pages and REST lifecycle actions use the same service layer.
- Vital-sign recording remains a narrow data-capture feature; it does not interpret values.

Not implemented/live:
- Nursing station, medication administration, e-prescribing, pharmacy dispensing/FEFO, labs, diagnostic results, blood bank, radiology/PACS, operating theatre, emergency triage, insurance claims, patient portal/mobile app, HR/rosters and executive analytics.
- Existing integration Protocols are interface contracts only. No real hospital, national registry, laboratory, imaging, pharmacy, insurer, messaging, ambulance or payment provider is configured.
- There is no HL7/FHIR conformance implementation, production-grade clinical terminology, clinical decision support or validated clinical workflow.

## Phase 4 — Deployment and production security

**Status: Configuration and CI foundations improved; production deployment and assurance are not complete.**

Implemented:
- Explicit SQLite/PostgreSQL selection through environment settings.
- PostgreSQL connection pool/health-check settings and SSL configuration.
- Production mode requires PostgreSQL and \`sslmode=verify-full\` by default; it rejects SQLite or weaker PostgreSQL SSL settings unless a deliberate configuration change is made.
- Production HTTPS/HSTS defaults, secure session/CSRF cookies, trusted-host configuration and opt-in trusted-proxy handling.
- Non-root Docker runtime with Gunicorn; local Compose remains marked development-only.
- CI includes SQLite and PostgreSQL test jobs, production-settings checks, migration consistency, lint, dependency audit and backup/restore smoke tests.

Not completed:
- No cloud or hospital environment was provisioned or deployed.
- No real TLS reverse proxy, domain, certificate, managed PostgreSQL, secret manager, private media store, shared cache, central logging or monitoring service is configured.
- No encrypted off-site immutable backup, disaster-recovery exercise, penetration test, load/failover test, external security audit, privacy/legal review or clinical safety validation has been performed.
- Row-level authorization, MFA/SSO and tamper-resistant external audit storage remain required before real-patient use.

## Production decision

**Do not use this branch for patient care or real patient information.** Passing automated CI validates only the tested code paths. A qualified hospital engineering, security, privacy, legal and clinical team must complete the remaining controls and validation before deployment.
