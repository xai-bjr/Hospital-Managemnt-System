# Security posture and responsible-use boundary

## Classification

This repository is a development prototype. It is not approved for clinical use or for processing real patient information. No regulatory, privacy or security certification is claimed.

## Controls implemented in code

- Django staff authentication, built-in password hashing and configured password validators.
- CSRF middleware and model-permission checks for staff pages and REST API resources.
- REST API resources for patient, appointment, admission, vital-sign, department, doctor, ward, bed and invoice records. Resource write permissions are explicit; reference and invoice endpoints are read-only.
- Admission, bed transfer and discharge operations run in database transactions; the database also prevents multiple active admissions for the same patient or active admission records sharing a bed.
- Bed transfer history and discharge timestamps/summaries are retained.
- Named role groups can be created with `python manage.py setup_hims_roles`. Group membership is assigned manually.
- Patient deactivation preserves linked appointments, vital signs and invoices.
- Basic duplicate-entry checks, unique bed labels, and exact doctor/time uniqueness for scheduled appointments.
- Application-level audit events record selected page/API reads and selected model writes without storing patient field contents in event metadata.
- General non-drug supply catalogue, lots and stock movements use dedicated model permissions; movement records are read-only in Django Admin and are created through the transactional service. A database constraint and service validation reject negative stock.
- Audit records are read-only through Django Admin.
- The secret key is required from the environment; `DEBUG` defaults to false; hosts and HTTPS settings are environment-controlled.
- PostgreSQL can be selected explicitly and production mode requires PostgreSQL with `sslmode=verify-full` by default.
- The Docker image uses a non-root runtime user and Gunicorn. Local Compose remains development-only.

## Known security limitations

- Permissions are model-wide. There is no row-, department-, facility-, branch-, tenant- or patient-level isolation. A user with `view_patient` can see all active patients in this prototype.
- Group bundles are starter roles, not a complete policy engine. Every user assignment must be reviewed and approved by the operator.
- The audit log and stock movement ledger are application-level records, **not cryptographically immutable or tamper-proof**. A database administrator or process with direct database access can alter them. Coverage is selected, not comprehensive.
- No MFA, SSO, external identity provider, privileged-access management, login throttling, managed secret rotation or centralized audit service is configured.
- SQLite is for local development only. PostgreSQL support does not itself provide high availability, backups, network isolation or managed key storage.
- Production TLS and database certificate verification depend on correctly supplied infrastructure, CA material, proxy configuration and environment values.
- No encryption-at-rest implementation or managed key lifecycle is delivered by the application.
- The legacy scan file field is not exposed in forms/Admin, and media is not served by an application view. Do not store medical images in it.
- The REST API uses session authentication and CSRF. OAuth, token lifecycle, service accounts, API gateway, row-level permissions and patient-facing APIs are not implemented.
- Integration interfaces are contracts only. No live national registry, lab, imaging/PACS, pharmacy, messaging, ambulance, insurer, FHIR/HL7 or payment provider is connected.
- No external penetration test, load/failover test, clinical safety assessment or regulatory assessment has been completed.

## Safe local operation

1. Use synthetic data only.
2. Keep `DJANGO_DEBUG=True` only for localhost development.
3. Keep `.env`, secrets, database files, media, backups and logs out of Git.
4. Apply migrations and run the full test suite before using a branch.
5. Restrict access to local backup archives; the supplied SQLite backup utility does not encrypt them.

## Production gate

Before any real healthcare deployment, a qualified engineering/security/privacy/legal/clinical team must implement and verify:

- Private networking, TLS with validated certificates, encrypted storage, managed keys and rotation.
- Verified identity, MFA/SSO, least privilege, row/tenant isolation, periodic access reviews and governed emergency access.
- Tamper-resistant centralized audit retention, complete read/write coverage, time synchronization and alerting.
- Data classification, consent, retention/deletion, subject access and jurisdiction-specific legal review.
- Private media delivery and malware/file validation.
- Encrypted off-site immutable backups with documented RPO/RTO and restore/disaster-recovery exercises.
- Monitoring, patching, dependency scanning, penetration testing, incident response and change control.
- Vendor integration testing and formal clinical safety validation of every workflow that could influence care.

Until these gates are met, this repository must not be used for patient care, diagnosis, treatment, triage, prescribing or other clinical decisions.
