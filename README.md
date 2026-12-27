# Hospital Information Management System (HIMS)

[![Django CI](https://github.com/xai-bjr/Hospital-Managemnt-System/actions/workflows/django-ci.yml/badge.svg?branch=main)](https://github.com/xai-bjr/Hospital-Managemnt-System/actions/workflows/django-ci.yml) · [Project website](https://xai-bjr.github.io/Hospital-Managemnt-System/) · [Security policy](SECURITY.md) · [Feature catalogue](FEATURES.md)

A Django-based educational and development prototype for basic hospital administration. It is **not** a production electronic health record, clinically validated product, or healthcare deployment.

**Project website:** <https://xai-bjr.github.io/Hospital-Managemnt-System/>

The 100-item capability catalogue in [FEATURES.md](FEATURES.md) records implementation status. The full product delivery sequence is tracked in [ROADMAP_FULL_HIMS.md](ROADMAP_FULL_HIMS.md), and the target LAN/remote deployment topology is documented in [DEPLOYMENT_LAN_REMOTE.md](DEPLOYMENT_LAN_REMOTE.md). The current clinic front-desk and OPD workflow is documented in [CLINIC_OPD_GUIDE.md](CLINIC_OPD_GUIDE.md). The clinic charge, invoice and receipt workflow is documented in [CLINIC_BILLING_GUIDE.md](CLINIC_BILLING_GUIDE.md). The manual laboratory order, sample and result workflow is documented in [LABORATORY_GUIDE.md](LABORATORY_GUIDE.md). The inpatient nursing station and observation workflow is documented in [NURSING_WORKFLOW_GUIDE.md](NURSING_WORKFLOW_GUIDE.md). The clinician referral coordination and hand-off workflow is documented in [REFERRAL_GUIDE.md](REFERRAL_GUIDE.md). The limited patient portal and staff-verified account-linking workflow is documented in [PATIENT_PORTAL_GUIDE.md](PATIENT_PORTAL_GUIDE.md). [PHASES_2_TO_4_STATUS.md](PHASES_2_TO_4_STATUS.md) summarizes the recent API, inpatient workflow and deployment-foundation work. A feature name in either document does not imply a complete clinical workflow, external provider connection or production approval.

**Readiness:** educational/development prototype only. It is not suitable for real patient care, live clinical records or production hospital operations. Use synthetic data only; clinical, regulatory, privacy and independent security validation remain out of scope.

## Current implemented prototype scope

- Staff sign-in with Django sessions, password hashing and CSRF protection.
- Named Django model permissions on dashboard, patient and appointment pages; a staff flag alone is not enough.
- Optional standard role groups provisioned by `python manage.py setup_hims_roles`. A superuser can assign a group to a staff account in Django Admin.
- Patient registration, search, pagination, editing and soft deactivation.
- Unique local `HIM-...` health IDs and a basic duplicate warning using name, date of birth and contact number when all are supplied. This is not a national or cross-hospital identity service.
- Soft deactivation releases an assigned bed and retains linked appointments, vital-sign entries and invoices.
- Appointment listing and scheduling with configurable slot durations (5–240 minutes), overlapping-slot validation in forms and API serializers, transactional per-doctor scheduling, and a database constraint for exact duplicate starts.
- Department, doctor, ward and bed administration through Django Admin, including bed uniqueness, one-to-one assignments and bed occupancy synchronization.
- Manually entered vital-sign records in Django Admin. No device capture or clinical interpretation.
- Clinic billing workspace with a priced service catalogue, encounter-linked charge lines and historical price snapshots, reasoned charge voiding before invoicing, one immutable invoice snapshot per encounter, and an attributed partial/full payment receipt ledger for counter or insurer settlement. Online payment processing, tax calculation, credit notes/refunds and accounting reconciliation are not implemented.
- Versioned, staff-permission-protected REST endpoints for patients, appointments, admissions, vital signs, departments, doctors, wards, beds, read-only invoices, clinic queue, clinical encounters and read/create-only nursing observations, and referral coordination with attributed status transitions. Billing and laboratory workflows remain staff-interface workflows; their external provider APIs are not connected.
- Inpatient admission, bed transfer and discharge pages and API actions. The shared service layer applies database transactions, prevents duplicate active admissions/bed assignments, updates bed occupancy and retains transfer/discharge history. A data migration converts legacy active patient bed assignments to admissions.
- Nursing station for active admissions with staff-entered, timestamped observation records (temperature, pulse, respiratory rate, blood pressure, oxygen saturation, pain score and notes). Records are attributed to the staff member, application-immutable, read-only in Django Admin and available through create/list REST endpoints. No interpretation, thresholds, clinical alerts, medication administration or treatment recommendations.
- Daily outpatient queue with per-doctor token numbers, walk-in and scheduled-appointment check-in, guarded call/start/cancel/no-show transitions, and queue audit events.
- Staff-verified patient portal accounts: one non-staff login is linked by staff to exactly one active patient after recording identity verification and consent. The portal exposes only that patient's appointment list and self-service appointment requests; no self-registration or clinical chart access is included.
- Clinician-authored referral coordination: draft referrals linked to patient records and optional signed encounters, destination specialty/facility, referring/referred clinicians, reason and summary, transactional sent/accepted/completed/cancelled transitions, required cancellation explanations, and immutable attributed hand-off history. This does not select destinations, determine urgency or transmit referrals to external providers.
- Clinician-authored outpatient encounter notes with draft/sign workflow, assessment and plan required for signing, signed-record read-only behavior, follow-up fields, queue completion after signature, and separate attributed append-only addenda that never overwrite the signed note.
- General non-drug supplies inventory with a catalogue, batch/lot and expiry tracking, low-stock indicators, receive/issue/adjustment ledger service, non-negative stock guard and a dedicated HIMS Stores role. This is not a pharmacy or medication-management system.
- Manual laboratory workflow with an active test catalogue, patient/encounter-linked orders, accession numbers, specimen collection, processing, staff-entered results and independent second-person verification. No analyzer integration, automated interpretation or critical-result alerting is included.
- Repeatable synthetic demo-data command (`python manage.py load_hims_demo_data`) and Windows PowerShell setup, run and test scripts for local device testing.
- Application-level access/change events for selected patient, appointment, vital-sign, invoice and stock movement writes, plus protected-page/API reads. Audit events and stock movement history are read-only through Django Admin.
- Public liveness/readiness endpoints, SQLite and PostgreSQL database configuration, CI tests and local Docker development configuration.
- Explicit provider Protocols for future registry, laboratory, imaging, messaging, pharmacy-stock, operating-room resource, ambulance, staff-roster and insurance/claims adapters. No external providers are connected.

## Important access-control boundary

Patient and appointment pages require authentication **and** the appropriate Django model permission. The API uses the same explicit model-permission approach. Seven optional groups are created by the role setup command:

| Group | Intended scope |
|---|---|
| HIMS Administrators | Administrative access to the application models and audit-event viewing |
| HIMS Front Desk | Patient registration/deactivation, appointments, admission/transfer/discharge, referral visibility and basic reference records |
| HIMS Clinicians | Patient and admission read access, vital-sign entry, appointment read access, clinical encounters and referral coordination |
| HIMS Billing | Patient read access, encounter charges, invoices and counter/insurer receipts |
| HIMS Laboratory | Patient read access, laboratory order visibility, sample/result workflow and independent verification |
| HIMS Nursing | Patient and admission read access, plus recording and viewing inpatient nursing observations |
| HIMS Stores | General supply catalogue, batch and stock movement operations |

The command creates/updates groups but does **not** create users, set users as staff, or assign groups. An administrator must assign groups deliberately. `HIMS Stores` is intended for general supply catalogue, batch and stock movement operations. `HIMS Nursing` is restricted to observation recording and viewing for active admissions. These are model-level permissions, not row-level access rules: department, branch, organization and individual-patient scoping are not implemented.

## Not implemented / intentionally disabled

- No automated diagnosis, treatment recommendation, triage scoring, prescribing, medication interaction decisions or clinical decision support. The outpatient encounter form only stores clinician-entered documentation; it does not generate clinical advice. Signed-note addenda are separately attributed and append-only in the application, but do not replace formal clinical governance or tamper-proof audit storage.
- No real patient processing or approved clinical workflow.
- No national registry connector, live laboratory analyzer, PACS/DICOM, telemedicine, messaging, HL7 or FHIR provider integration.
- No electronic medication administration record, e-prescribing, medication catalogue, pharmacy dispensing/FEFO, fluid-balance charts, nursing task assignment, ICU flowsheets, OT, emergency triage or blood-bank system. The inventory module handles general non-drug supplies only. The ADT workflow is an administrative prototype and is not clinically validated.
- No patient mobile application, patient-facing API, reminder delivery, family portal or online payments. A limited web portal prototype only displays the linked patient's appointments and permits staff-reviewed appointment requests.
- No online card, wallet, UPI, EMI or gateway processing. Only staff-recorded settlement after in-person cash, card-terminal or cheque transactions, or insurer settlement. Never enter card numbers, CVV values, PINs or wallet credentials.
- Scan uploads are disabled in the web form and Django Admin. A legacy model field remains for compatibility but is not a safe upload/download workflow.
- The old empty WebGL and discharge-template placeholders and unused Channels wiring have been removed.
- Audit events are application-level records, not cryptographically immutable or tamper-proof. Not every read path or background process is audited.
- No encryption-at-rest implementation, enterprise identity provider, MFA, tenant isolation, centralized secrets manager, tested recovery objectives, formal threat model approval or regulatory certification.
- SQLite is for local development only. PostgreSQL configuration is supported for staging/deployment, but the application has not been production-certified.

**Do not enter real patient information. Do not use this software for care delivery or clinical decisions.**

## Quick start (Windows, macOS or Linux)

Requirements: Python 3.12+ and pip.

### Fast local setup on Windows

After downloading the repository ZIP or cloning it, open PowerShell in the repository folder and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup_windows.ps1
```

The script creates a local `.venv`, installs packages, creates `.env` only when it is missing, runs migrations, provisions standard roles, loads fictional demo records, checks migrations and runs the test suite. It then offers to create a local administrator account. Existing `.env` files are preserved.

Start the application:

```powershell
.\scripts\run_windows.ps1
```

Open <http://127.0.0.1:8000/>. Stop the server with Ctrl+C. Run the local verification suite later with `.\scripts\test_windows.ps1`. The development server binds to this computer only; it is not intended for LAN or Internet access.

### Manual setup

Clone the repository and create a virtual environment:

```bash
git clone https://github.com/xai-bjr/Hospital-Managemnt-System.git
cd Hospital-Managemnt-System
python -m venv .venv
```

Activate it:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

Install dependencies and create a local environment file:

```bash
python -m pip install -r requirements.txt

# Windows PowerShell
Copy-Item .env.example .env

# macOS / Linux
cp .env.example .env
```

Generate a fresh secret:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Edit the root `.env` file. Set `DJANGO_SECRET_KEY` to the generated value. Keep `DJANGO_DEBUG=True` for local HTTP development only. Never commit `.env`.

Initialize the application from `him-lan/`:

```bash
cd him-lan
python manage.py migrate
python manage.py setup_hims_roles
python manage.py load_hims_demo_data
python manage.py createsuperuser
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --check
python manage.py test
python ../scripts/test_backup_restore.py
python manage.py runserver
```

Open:

- <http://127.0.0.1:8000/accounts/login/> — staff sign-in
- <http://127.0.0.1:8000/> — protected dashboard
- <http://127.0.0.1:8000/patients/> — protected patient directory
- <http://127.0.0.1:8000/appointments/> — protected appointment schedule
- <http://127.0.0.1:8000/api/v1/> — session-authenticated API root
- <http://127.0.0.1:8000/admin/> — Django Admin
- <http://127.0.0.1:8000/about/> — public project boundary statement

Create the initial administrator with `createsuperuser`. In Django Admin, create staff users, set **Staff status**, and assign only the required HIMS group(s). A non-superuser staff account without the model permission will receive HTTP 403 on protected application pages.

## REST API

The API is versioned under `/api/v1/`. It supports patient and appointment list/create/retrieve/update operations. List endpoints support `search`, `ordering` and `page`; the page size is 25. DELETE is intentionally disabled. All endpoints require an authenticated session and the model permission appropriate to the HTTP method. Browser writes must include CSRF protection.

See [patients/api_docs.md](him-lan/patients/api_docs.md) for request shapes and exact permission requirements. There is no OpenAPI schema endpoint yet.

## Configuration

The root `.env.example` lists the supported variables:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Required unique Django secret |
| `DJANGO_DEBUG` | Debug mode; local development only |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames |
| `DJANGO_TIME_ZONE` | Defaults to `Asia/Karachi`; datetimes remain timezone-aware |
| `DJANGO_DB_ENGINE` | `sqlite` (default) or `postgresql` |
| `DJANGO_DB_NAME` | SQLite file path or PostgreSQL database name |
| `DJANGO_DB_USER` / `DJANGO_DB_PASSWORD` | PostgreSQL credentials; supply secrets outside Git |
| `DJANGO_DB_HOST` / `DJANGO_DB_PORT` | PostgreSQL host and port |
| `DJANGO_DB_CONN_MAX_AGE` | PostgreSQL persistent-connection lifetime in seconds |
| `DJANGO_DB_SSLMODE` | PostgreSQL TLS mode; use provider-appropriate certificate validation in deployment |
| `DJANGO_MEDIA_ROOT` | Optional local media root |
| `DJANGO_STATIC_ROOT` | Optional static collection root |
| `DJANGO_SECURE_SSL_REDIRECT` | HTTPS redirect; configure only after TLS is available |
| `DJANGO_SECURE_HSTS_SECONDS` | HSTS duration; enable only after HTTPS validation |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated trusted HTTPS origins |
| `DJANGO_TRUST_PROXY_SSL_HEADER` | Enable only behind a trusted proxy that overwrites the forwarded-proto header |

The default database is `him-lan/db.sqlite3`, ignored by Git. For PostgreSQL, set `DJANGO_DB_ENGINE=postgresql` and configure the database name, user, password, host, port and TLS mode in the protected environment. The psycopg driver is included. Start either database with `python manage.py migrate`. The tracked database and Python bytecode have been removed from the repository; do not add local database files or real records to Git.

## Docker development

Docker Compose is configured for a **local development environment only**. It uses Django's development server and a named local data volume:

```bash
cp .env.example .env
# Set a unique DJANGO_SECRET_KEY in .env
docker compose up --build
```

Open <http://127.0.0.1:8000/>. The Compose service runs migrations on startup. Stop it with `docker compose down`; the named volume remains. To remove local data as well, use `docker compose down -v`.

The Dockerfile uses Gunicorn, but the supplied Compose configuration is not a production deployment. See [DEPLOYMENT.md](DEPLOYMENT.md) before exposing the app beyond localhost.

## Backup and restore

The scripts in `scripts/` create a consistent SQLite snapshot using SQLite's online backup API and can restore a database after explicit confirmation. Example commands from the repository root:

```bash
python scripts/backup_sqlite.py --database him-lan/db.sqlite3 --media-root him-lan/media
python scripts/restore_sqlite.py --archive backups/<backup-file>.zip --database him-lan/db.sqlite3 --confirm
```

Backups may contain sensitive data. The scripts do not encrypt archives. Keep them outside Git, restrict access, encrypt them using an approved key-management process before transfer, and test restoration. See [BACKUP_RESTORE.md](BACKUP_RESTORE.md).

## Testing and engineering checks

From `him-lan/`:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --check
python manage.py test
python -m compileall -q .
python ../scripts/test_backup_restore.py
```

GitHub Actions runs the checks against both SQLite and PostgreSQL, performs a Django deployment-settings check, runs a dependency vulnerability audit with `pip-audit`, verifies migration rollback/re-application, provisions role groups and smoke-tests SQLite backup/restore. CI tests use synthetic records only; they are not clinical validation, penetration testing or production certification.

## Security and production readiness

**Status: development prototype. Not approved for production or clinical use.** The code includes basic session authentication, model permissions, CSRF protection, conservative deletion behavior, limited application-level audit events, secure-by-default settings when `DEBUG=False`, and operational documentation. Those measures are not sufficient for healthcare production.

Before any real deployment, a qualified team must select and secure a production database, add row/tenant-level authorization, MFA/SSO, key management, encryption at rest and in transit, tamper-resistant audit storage, retention/deletion policies, monitoring, incident response, tested encrypted backups, disaster recovery, penetration testing, privacy/legal review and clinical safety validation. The prototype has not been certified against any health or security regulation.

## Repository structure

```text
.
├── .env.example
├── .github/workflows/django-ci.yml
├── README.md
├── FEATURES.md
├── SECURITY.md
├── DEPLOYMENT.md
├── BACKUP_RESTORE.md
├── Dockerfile
├── docker-compose.yml
├── index.html
├── requirements.txt
├── requirements-dev.txt
├── scripts/
│   ├── setup_windows.ps1
│   ├── run_windows.ps1
│   └── test_windows.ps1
└── him-lan/
    ├── manage.py
    ├── hims_project/
    ├── patients/
    │   ├── integrations/
    │   ├── management/commands/
    │   ├── migrations/
    │   ├── templates/patients/
    │   └── tests.py
    └── templates/registration/
```

## Contributing

Work on focused branches, add tests and update the feature-status catalogue whenever behavior changes. Do not include real patient information, credentials, environment files, database files, backups or sensitive logs in commits.

## License

See [LICENSE](LICENSE).


## Pharmacy workflow status

A separate prototype pharmacy workflow is available on the development branch. It supports a medicine catalogue, expiry-dated batches, auditable stock receipts/adjustments, clinician-authored prescription drafts, recorded allergy-review attestation, signed prescriptions, FEFO dispensing, and append-only administration events. It does **not** provide clinical decision support, allergy/interaction checking, dose validation, controlled-drug controls, barcode verification, or a validated eMAR. See [PHARMACY_WORKFLOW_GUIDE.md](PHARMACY_WORKFLOW_GUIDE.md). Use synthetic records only.


## Manual radiology workflow status

The development branch includes manual imaging orders, local accession tracking, scheduling/start/performed transitions, report drafts, submission and independent second-person verification. This is not PACS or DICOM integration: no image files, modality worklist, image transfer, viewer, voice dictation or external imaging provider is connected. See [RADIOLOGY_WORKFLOW_GUIDE.md](RADIOLOGY_WORKFLOW_GUIDE.md). Use synthetic records only.
