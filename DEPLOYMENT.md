# Deployment notes and supported database configuration

## Local Docker Compose (development only)

The Compose configuration binds to localhost, enables Django debug mode for HTTP development and uses a persistent named volume. It runs Django's development server. It is not a production deployment.

1. Install Docker Engine/Desktop and the Compose plugin.
2. Copy `.env.example` to `.env`.
3. Generate a fresh secret and replace the placeholder in `.env`.
4. Run:

```bash
docker compose up --build
```

The container applies migrations on startup and listens at <http://127.0.0.1:8000/>. Create the first administrator:

```bash
docker compose exec web python manage.py setup_hims_roles
docker compose exec web python manage.py createsuperuser
```

Stop without deleting the persistent local database with `docker compose down`. To intentionally reset local data, use `docker compose down -v`.

## Supported database engines

- `sqlite` is the default for single-user local development.
- `postgresql` is supported by Django settings for staging/deployment configuration. It requires a provisioned PostgreSQL service and credentials supplied outside Git.

Set the following environment variables for PostgreSQL:

```dotenv
DJANGO_DB_ENGINE=postgresql
DJANGO_DB_NAME=hims
DJANGO_DB_USER=hims_app
DJANGO_DB_PASSWORD=<secret-from-your-secret-manager>
DJANGO_DB_HOST=<private-database-host>
DJANGO_DB_PORT=5432
DJANGO_DB_CONN_MAX_AGE=60
DJANGO_DB_SSLMODE=verify-full
```

For TLS with certificate validation, supply the CA configuration required by the selected PostgreSQL hosting provider and use its supported SSL mode. Do not use `disable` or `require` as a substitute for certificate verification in a production network. The application does not provision PostgreSQL, create database users, manage encryption keys or manage database backups.

CI runs the Django checks/tests against both SQLite and PostgreSQL. Passing that matrix demonstrates database compatibility for the tested workflows only; it does not constitute capacity, failover, security or production certification.

## Image behavior

The Dockerfile uses a non-root application user and Gunicorn. Docker Compose overrides the image command to use the Django development server for local work. The image by itself does not configure TLS, a production database service, a secret manager, durable private media, monitoring or backup scheduling.

## Production deployment checklist — not yet satisfied

Do not publish the supplied Compose service as a hospital deployment. A production team must:

- Use a managed or appropriately operated PostgreSQL service, private networking, strong credentials, TLS with certificate validation and tested migration/rollback procedures.
- Terminate TLS at a trusted reverse proxy/load balancer; configure `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`, CSRF trusted origins, secure cookies, HTTPS redirect, HSTS and proxy headers deliberately.
- Supply `DJANGO_SECRET_KEY` and database credentials from a secret manager; never bake them into the image or repository.
- Configure private media storage and a separate static-file delivery path. Do not expose patient uploads through a public static server.
- Add row/tenant access controls, MFA/SSO and a complete external audit service.
- Configure encrypted backups, disaster recovery, monitoring, alerting, patching and incident response.
- Obtain legal/privacy/security review and clinical validation before any clinical or real-patient use.

## Health endpoints

- `/health/live/` indicates that Django is serving requests.
- `/health/ready/` performs a simple database connectivity check and returns 503 if it cannot query the configured database.

These checks are operational indicators only; they are not a clinical or full-system readiness assessment.
