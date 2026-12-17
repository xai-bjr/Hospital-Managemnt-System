# Security posture and responsible-use boundary

## Classification

This repository is a local development and educational prototype. It is not approved for clinical use or for processing real patient information. No compliance claim is made.

## Controls implemented in code

- Django authentication sessions, built-in password hashing and configured password validators.
- CSRF middleware; authenticated staff pages additionally require relevant Django model permissions.
- Patient and appointment API endpoints use explicit model permissions for read/add/change actions. Session-authenticated browser writes remain subject to CSRF.
- Named groups can be created with `python manage.py setup_hims_roles`. Group membership is assigned manually.
- A patient record can be deactivated rather than deleted; important patient-to-appointment/vital/invoice relationships use `PROTECT`.
- Unique local patient IDs, basic duplicate-entry checks, unique bed labels within a ward, one patient per bed, and exact doctor/time uniqueness for scheduled appointments.
- Application-level audit events record selected page/API reads and selected model writes without storing patient field contents in the event metadata.
- Audit records are read-only through Django Admin.
- Secret key is required from the environment; `DEBUG` defaults to false; host and HTTPS settings are environment-controlled.

## Known security limitations

- Permissions are model-wide. There is no row-, department-, facility-, branch-, tenant- or patient-level isolation. A user with `view_patient` can see all active patient records in this prototype.
- Groups are convenience bundles of Django model permissions, not a complete policy engine. The user must be active, marked staff for Admin, and explicitly assigned the right group/permissions.
- The audit log is **not cryptographically immutable or tamper-proof**. A database administrator or process with direct database access can alter it. It covers selected reads and writes only; background operations can have a null actor, and not every access path is logged.
- No MFA, SSO, external identity provider, login throttling, advanced session monitoring, centralized secret manager, or credential-rotation process is configured.
- SQLite is not suitable as a production multi-user database for this use case.
- There is no encryption-at-rest implementation, managed key lifecycle, data masking layer, or private object-storage integration.
- The legacy scan file field is not exposed in forms/Admin, and media is not served by an application view. Do not use it to store medical images.
- API traffic uses Django session authentication and CSRF. There is no OAuth, token lifecycle, mobile patient API, per-object authorization or API gateway.
- No formal threat model, penetration test, dependency vulnerability assessment, external audit or regulatory assessment has been completed.

## Safe local operation

1. Copy `.env.example` to `.env` and use a fresh random `DJANGO_SECRET_KEY`.
2. Keep `DJANGO_DEBUG=True` only for localhost development. Do not expose the development server to the Internet.
3. Use synthetic data only. Do not commit `.env`, SQLite files, media, backups or logs.
4. Run migrations and automated tests before using a branch.
5. Restrict access to local backup archives; the supplied script does not encrypt them.

## Production gate

Before any real healthcare deployment, a qualified engineering/security/privacy/legal/clinical team must implement and validate:

- A maintained production database, network segmentation, TLS, encrypted storage, managed key storage and rotation.
- Verified identity, MFA/SSO, least-privilege role design, row/tenant isolation, periodic access review and emergency access governance.
- Tamper-resistant centralized audit retention, complete read/write coverage, time synchronization and alerting.
- Data classification, consent, retention/deletion, subject access, breach response and jurisdiction-specific legal review.
- Secure private media handling and malware/file validation.
- Encrypted, off-site, immutable backups with documented RPO/RTO and tested restore/disaster-recovery exercises.
- Monitoring, patch management, dependency scanning, penetration testing, incident response and change control.
- Formal clinical safety review and validation for any workflow that could influence patient care.

Until those gates are met, this repository must not be used for patient care, diagnosis, treatment, triage, prescribing or other clinical decisions.
