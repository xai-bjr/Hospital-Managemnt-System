# Hospital Information Management System (HIMS)

A Django-based starter application for organizing patient registration, hospital resources, appointments, basic clinical observations, and invoices. It is intended for learning, prototyping, and further development—not as a finished electronic health record or a production-ready clinical system.

**Project website:** <https://xai-bjr.github.io/Hospital-Managemnt-System/>

> **Important:** The 100-item capability catalogue in [FEATURES.md](FEATURES.md) is a product roadmap, not a claim that those integrations or workflows are implemented. The running application currently provides a small subset of hospital administration features.

## What this repository does today

- Registers, lists, edits, and deletes patient records.
- Stores departments, wards, beds, doctors, appointments, and vital signs in Django models.
- Provides a dashboard with patient, doctor, scheduled-appointment, bed-occupancy, and collected-invoice totals.
- Supports invoice line items and basic invoice tracking in Django Admin.
- Provides a patient 3D scan upload field and a discharge-summary page template.
- Uses SQLite by default for local development.

The Django Admin is the current interface for managing doctors, wards, appointments, vital signs, and invoices. Patient registration and the dashboard are available in the main web interface.

## Payments

This project does **not** implement online payments or a payment gateway. Invoice settlement is recorded by staff after an **in-person transaction**, such as cash, a card terminal at the hospital, or a cheque. Insurance claim settlement can be recorded separately. Do not collect or store card numbers, security codes, or bank credentials in this application.

## Quick start

Requirements: Python 3.12 or newer and pip.

```bash
git clone https://github.com/xai-bjr/Hospital-Managemnt-System.git
cd Hospital-Managemnt-System
python -m venv .venv
```

Activate the environment:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

Install and initialize:

```bash
python -m pip install -r requirements.txt
cd him-lan
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/> for the dashboard, <http://127.0.0.1:8000/patients/> for patient records, <http://127.0.0.1:8000/about/> for the project overview, and <http://127.0.0.1:8000/admin/> for administration. The standalone project website is in the repository-root `index.html`; GitHub Pages is configured to publish it after the changes are pushed.

The development server is not suitable for production. The project uses a local development secret and debug mode by default; configure `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, and `DJANGO_ALLOWED_HOSTS` before any non-local deployment. For example:

```bash
export DJANGO_SECRET_KEY='replace-with-a-long-random-secret'
export DJANGO_DEBUG='False'
export DJANGO_ALLOWED_HOSTS='your-domain.example'
```

Use the equivalent environment-variable syntax for your shell or hosting platform. Never commit secrets or real patient information.

## How the application works

1. Django routes browser requests through `hims_project/urls.py` to views in `patients/views.py`.
2. The views read and update Django ORM records defined in `patients/models.py`.
3. `PatientForm` validates patient data before saving it; uploaded scan files are handled through Django's file upload mechanism.
4. Django templates render the dashboard, patient directory, forms, and project overview.
5. Staff use Django Admin for other model records and for entering invoice items and recording whether an in-person invoice has been paid.
6. SQLite is the development database. The committed development database, if present, should not be used for real patient data.

## Repository layout

```text
.
├── README.md
├── FEATURES.md                 # 100-item capability catalogue and implementation status
├── index.html                  # Standalone GitHub Pages project website
├── favicon.svg
├── requirements.txt
└── him-lan/
    ├── manage.py
    ├── hims_project/           # Django configuration and root routes
    ├── patients/               # Models, forms, views, admin, migrations, tests
    └── templates/patients/     # Shared discharge and 3D viewer templates
```

The patient-facing templates are under `him-lan/patients/templates/patients/`.
GitHub Pages is configured to publish from the root of `main`; updating the live site requires committing and pushing `index.html` and `favicon.svg` to that branch.

## Checks and tests

Run these commands from `him-lan/`:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

## About

This repository is a hospital-management software project maintained by its repository owner. A personal author biography or preferred name was not provided, so this page does not invent one. Add your name and a short biography here when you are ready to publish them.

## Safety, privacy, and project status

**Status: development / educational prototype.** This project has not been validated for clinical use, privacy-law compliance, or production security. It lacks production-grade authentication and authorization for patient records, comprehensive audit logging, hardened deployment settings, and clinical safety validation. Do not use it to make diagnoses or treatment decisions, and do not enter identifiable patient data into a public or unsecured deployment.

Before any real-world healthcare use, engage qualified clinical, security, privacy, and legal reviewers; implement and validate appropriate access controls, audit trails, encryption, backups, incident response, and applicable regulatory requirements. See [FEATURES.md](FEATURES.md) for the full roadmap and clear implementation-status notes.

## Contributing

Contributions are welcome. Open an issue to discuss substantial changes, create a focused branch, add or update tests, and submit a pull request describing the behavior changed. Do not include real patient information, credentials, or other sensitive data in issues, tests, or commits.

## License

See [LICENSE](LICENSE).
