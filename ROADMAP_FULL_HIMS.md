# Full HIMS delivery roadmap

## Product direction

Build one modular Hospital Information Management System that supports a small clinic first and can be expanded into a multi-department hospital. The web application will provide a modern operational dashboard and detailed role-specific workspaces. Deployment targets are private LAN use and controlled remote access over HTTPS.

This roadmap is a delivery plan, not a claim that planned capabilities already exist. Each release must include working UI/API behavior where appropriate, migrations, permission rules, audit coverage, automated tests, documentation and an explicit status update.

## Existing foundation retained

The repository already contains Django staff authentication, patient registration, appointment scheduling, departments and doctors, manual vital-sign records, invoices, basic admissions/transfers/discharges, general non-drug inventory, REST endpoints, audit events, synthetic demo data and Windows developer scripts. These are foundations and some remain limited prototype workflows.

## Delivery sequence

### Release 0 — Engineering and deployment foundation
- Correct existing test fixtures and establish a reliable green baseline.
- Standardize environment configuration, PostgreSQL deployment, static assets, health checks and service startup.
- Provide LAN deployment behind a reverse proxy and remote access only through HTTPS with a VPN or hardened edge gateway.
- Add deployment smoke checks and operational runbooks.

### Release 1 — Clinic front desk and OPD
- Patient registration, identity review, duplicate review and patient longitudinal chart.
- Provider directory, specialties, clinic rooms, configurable appointment durations and overlapping-slot prevention.
- Walk-in registration, token/queue workflow, check-in, waiting, in-consultation, completed and cancelled states.
- Encounter records with author, timestamps, structured sections and amendment history.
- Clinician-entered diagnoses and plans with terminology fields designed for later ICD-10/SNOMED integration; no automated diagnosis or treatment recommendation.
- Referral and follow-up scheduling.

### Release 2 — Clinical workspace
- Clinician and nursing workspaces, observations, allergies and history review.
- Structured clinical notes and review/sign-off lifecycle.
- Clinical document generation and secure access-controlled attachments.
- Patient timeline and encounter-linked records.
- Clinical workflows require qualified clinical design review before use in care.

### Release 3 — Revenue cycle
- Service catalogue and versioned tariffs.
- Encounter-linked charges, invoices, receipts, refunds and reconciliation controls.
- Payer/insurance eligibility and authorization workflow as staff-managed records before any external integration.
- Financial reports with permission-separated views.

### Release 4 — Diagnostics
- Laboratory orders, specimen collection, accessioning, result entry, verification and report delivery.
- Radiology orders, scheduling, reporting and secure PACS/DICOM integration boundary.
- Result amendments, critical-result acknowledgement and audit history.
- No analyzer or PACS connection until a named provider is configured and tested.

### Release 5 — Pharmacy and supply chain
- Medicine catalogue, prescription authorization, dispensing and returns.
- Batch, expiry, recall, controlled-drug and FEFO safeguards.
- Separate medication stock from general supplies.
- Medication administration records only after clinical and pharmacy workflow validation.

### Release 6 — Inpatient and hospital operations
- Expand ADT with bed states, housekeeping, nursing tasks, rounds and discharge planning.
- Emergency registration and clinician-approved triage workflow.
- OT scheduling and procedure records.
- Ward-level permissions and operational dashboards.

### Release 7 — Patient engagement and interoperability
- Patient portal with consent, identity verification and delegated access.
- Appointment requests, approved result release and secure messages.
- FHIR/HL7 adapters, national registry and payer integrations only where lawful and supported.
- External integration monitoring and reconciliation.

### Release 8 — Production assurance
- Tenant/branch/department-scoped authorization, MFA/SSO and secure secrets management.
- Encryption at rest, key rotation, tamper-evident audit export and retention controls.
- Monitoring, incident response, vulnerability management, backup encryption and tested disaster recovery.
- Independent penetration testing, privacy/legal review and clinical safety validation.

## Definition of done

A module is not complete because a model or menu item exists. A release is done only when the user workflow can be completed through the interface, permission boundaries are tested, invalid state transitions are rejected, audit events are recorded, APIs behave consistently, migrations are reversible where practical, and operator documentation is updated.

## Safety boundary

Until qualified clinical, privacy, security and regulatory reviews approve the relevant deployment, use synthetic data only. Do not enter real patient information or use the application to make or document real care decisions.