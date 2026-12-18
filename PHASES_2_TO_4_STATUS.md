# Phase 2–4 engineering status

This document records the current development prototype scope. Passing tests does not make the application a production hospital information system.

## Phase 2 — REST API

**Status: Expanded prototype API; not a complete production API.**

Implemented:
- Versioned `/api/v1/` routes for patients, appointments, admissions, vital signs, departments, doctors, wards, beds and read-only invoices.
- Admission create, transfer and discharge actions use the shared transactional service layer.
- Session authentication, CSRF protection, active-staff checks and explicit Django model permissions.
- Per-resource search and ordering allow-lists; page-number pagination.
- DELETE is disabled. Admission status, ward and bed cannot be directly patched; lifecycle actions go through service functions.
- Selected API reads and writes are recorded in the application audit table.

Still open:
- OpenAPI schema, versioning/deprecation policy and external API conformance tests.
- OAuth2/service credentials, token rotation, API gateway and production rate limiting.
- Row-, department-, facility-, branch- and tenant-level authorization.
- Comprehensive audit coverage, tamper-resistant audit storage and external integration tests.

## Phase 3 — Hospital modules and integrations

**Status: ADT plus a general-supplies stores module; clinical modules and live integrations remain incomplete.**

Implemented:
- Inpatient ADT prototype: admission to an available bed, attending doctor association, transfer to another ward/bed, discharge, retained transfer history and bed release.
- Database constraints prevent duplicate active admission rows for the same patient and bed. Transactional services use row locks on databases that support them.
- Staff pages and REST lifecycle actions share the same ADT service layer.
- General non-drug supplies catalogue with item codes, category, unit, reorder threshold and active/inactive state.
- Supply batch/lot records with per-item lot-code uniqueness, expiry date, storage location and non-negative on-hand balance.
- Receive, issue and controlled adjustment service operations. Each movement creates a dated ledger record with actor, type, quantity, reference and notes; over-issuing is rejected.
- Inventory staff page shows available quantities, low-stock indicators, expiry watch and recent movement history.
- Dedicated `HIMS Stores` model-permission group. Admin movement history is read-only; stock changes should go through the stock-movement service.
- Synthetic demo-data command is repeatable and labels the generated records as demo data.
- Legacy patient bed assignments are converted into active admission records by migration 0006.

Not implemented/live:
- No medication catalogue, prescribing, dispensing, controlled-drug vault, FEFO pharmacy workflow, eMAR or medication administration. The new inventory module is for general non-drug supplies only.
- Nursing station, ICU flowsheets, lab orders/results, blood bank, radiology/PACS, operating theatre, emergency triage, insurance claims, patient portal/mobile app, HR/rosters and executive analytics remain unimplemented.
- Existing integration Protocols are interface contracts only. No real hospital, national registry, laboratory, imaging, pharmacy, insurer, messaging, ambulance or payment provider is configured.
- There is no HL7/FHIR conformance implementation, production-grade clinical terminology, clinical decision support or validated clinical workflow.

## Phase 4 — Deployment and production security

**Status: Local device setup and deployment foundations improved; production deployment and assurance are not complete.**

Implemented:
- Explicit SQLite/PostgreSQL selection through environment settings.
- Production mode requires PostgreSQL and `sslmode=verify-full` by default; it rejects SQLite or weaker PostgreSQL SSL settings unless deliberately changed.
- Production HTTPS/HSTS defaults, secure session/CSRF cookies, trusted-host configuration and opt-in trusted-proxy handling.
- Non-root Docker runtime with Gunicorn; the root Compose file remains local-development-only.
- Windows PowerShell setup, run and test scripts: create a Python 3.12+ virtual environment, install dependencies, preserve/create local `.env`, migrate, provision roles, load synthetic demo data, run checks and start only on `127.0.0.1`.
- CI runs SQLite and PostgreSQL test jobs, production-settings checks, migration consistency, lint, dependency audit and backup/restore smoke tests.

Not completed:
- No cloud or hospital environment was provisioned or deployed.
- No real TLS reverse proxy, domain, certificate, managed PostgreSQL, secret manager, private media store, shared cache, central logging or monitoring service is configured.
- No encrypted off-site immutable backup, disaster-recovery exercise, penetration test, load/failover test, external security audit, privacy/legal review or clinical safety validation has been performed.
- Row-level authorization, MFA/SSO and tamper-resistant external audit storage remain required before real-patient use.

## Local device-testing boundary

Use a new checkout, the Windows setup script or the documented virtual-environment commands, and synthetic demo records only. The supplied local run script binds to loopback and is not a network deployment. Do not expose the development server to the LAN or Internet.

## Production decision

**Do not use this prototype for patient care or real patient information.** Passing automated CI validates only the tested code paths. A qualified hospital engineering, security, privacy, legal and clinical team must complete the remaining controls and validation before deployment.
