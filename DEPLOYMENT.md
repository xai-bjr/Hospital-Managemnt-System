# Deployment guide and environment contract

## Supported operating modes

### Local development

The root `docker-compose.yml` is intentionally development-only. It binds to localhost, enables Django debug mode for local HTTP development and runs Django's development server with a persistent SQLite volume.

1. Copy `.env.example` to `.env`.
2. Generate a unique secret key and replace the placeholder.
3. Run `docker compose up --build`.
4. In a second terminal, create the role groups and administrator:

```bash
docker compose exec web python manage.py setup_hims_roles
docker compose exec web python manage.py createsuperuser
```

Open <http://127.0.0.1:8000/>. Do not expose this Compose service to the public Internet. Use fictional records only.

### Windows local device test

For a Windows 10/11 development machine with Python 3.12 or newer:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup_windows.ps1
.\scripts\run_windows.ps1
```

The setup script creates an isolated `.venv`, installs dependencies, creates a random local Django secret only when `.env` does not exist, applies migrations, provisions permission groups, adds clearly labelled synthetic demo records, and runs Django/migration/test checks. It then offers to create a local administrator. Existing `.env` files are never overwritten.

The run script binds the development server to `127.0.0.1:8000`. Use `.\scripts\test_windows.ps1` to repeat the automated checks later. These scripts are for local software testing only; do not change the bind address to expose the Django development server to a LAN or the Internet. Use only synthetic records.

## PostgreSQL-backed staging/production configuration

The settings file supports both SQLite and PostgreSQL. PostgreSQL configuration is selected by `DJANGO_DB_ENGINE=postgresql`; it is not inferred from the presence of credentials.

Required environment variables:

```dotenv
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=<unique-secret-from-secret-manager>
DJANGO_ALLOWED_HOSTS=hims.example.org
DJANGO_CSRF_TRUSTED_ORIGINS=https://hims.example.org
DJANGO_DB_ENGINE=postgresql
DJANGO_DB_NAME=hims
DJANGO_DB_USER=hims_app
DJANGO_DB_PASSWORD=<database-secret>
DJANGO_DB_HOST=<private-database-host>
DJANGO_DB_PORT=5432
DJANGO_DB_CONN_MAX_AGE=60
DJANGO_DB_SSLMODE=verify-full
DJANGO_DB_SSLROOTCERT=<optional-path-to-provider-ca-certificate>
DJANGO_REQUIRE_POSTGRESQL=True
DJANGO_SECURE_SSL_REDIRECT=True
DJANGO_SECURE_HSTS_SECONDS=31536000
DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS=False
DJANGO_SECURE_HSTS_PRELOAD=False
DJANGO_TRUST_PROXY_SSL_HEADER=False
```

In production mode, the default is to require PostgreSQL and `sslmode=verify-full`. Settings fail at startup when production mode is configured to use SQLite or a weaker PostgreSQL SSL mode. Supply the CA certificate required by your database provider and validate hostnames/certificates before launch. Never put credentials or certificates in Git.

Create the database and a least-privilege database user through your PostgreSQL operations process. Then run the application migration and role setup commands:

```bash
python him-lan/manage.py migrate --noinput
python him-lan/manage.py setup_hims_roles
python him-lan/manage.py createsuperuser
```

Serve the WSGI application with Gunicorn (the supplied Dockerfile installs Gunicorn and runs as a non-root user). Terminate HTTPS at a carefully configured reverse proxy/load balancer. The repository does not provision that proxy, PostgreSQL, DNS, certificates, secrets, object storage or a managed cache.

## Before exposing the service

This is a deployment configuration foundation, not a certified hospital deployment. Before any real use, a qualified engineering/security/privacy/clinical team must:

- Implement and test row-, department-, facility- and tenant-level authorization.
- Add MFA/SSO, account lifecycle and privileged-access review.
- Configure a shared production cache/session strategy and operational rate limits.
- Terminate TLS correctly, set trusted proxy headers only behind a proxy that overwrites them, and verify HSTS behavior on the real domain.
- Configure private media storage, malware/file validation and authorization for all file downloads. Do not use the legacy scan upload field.
- Configure encrypted, off-site, immutable backups and test recovery against approved RPO/RTO targets.
- Add centralized monitoring, alerting, log protection, incident response and patch/change control.
- Complete threat modeling, penetration testing, legal/privacy review, and clinical workflow validation.
- Connect external integrations only after the vendor protocol, credentials, data-sharing agreement and security assessment have been approved.

## Production LAN and VPN Compose profile

A separate production Compose profile now exists at `docker-compose.production.yml`, with Gunicorn, Nginx TLS termination, a private application network and an externally managed PostgreSQL database using `sslmode=verify-full`. Follow [deploy/LINUX_SERVER_DEPLOYMENT.md](deploy/LINUX_SERVER_DEPLOYMENT.md) for certificate preparation, environment configuration, controlled migrations, firewall restrictions and LAN/VPN access. The profile does not publish Django or PostgreSQL ports. Production secrets and TLS files are excluded from Docker build context and Git.

## Health endpoints

- `/health/live/` checks that Django can answer a request.
- `/health/ready/` checks whether the configured database can answer a simple query and returns HTTP 503 when the database is unavailable.

These endpoints do not assess clinical or full-system readiness.

## CI verification

GitHub Actions runs linting, dependency audit, Python compilation, Django checks, migrations, role provisioning, automated tests and SQLite backup/restore smoke tests. The test matrix runs against SQLite and PostgreSQL. A separate production-settings check loads PostgreSQL/HTTPS-oriented configuration. Passing CI demonstrates only the tested behavior; it is not a penetration test, load test, failover test, certification or production approval.
