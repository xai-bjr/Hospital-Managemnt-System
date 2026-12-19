# Linux server deployment profile (LAN + VPN remote access)

## What this deployment provides

This Compose profile runs the existing Django/Gunicorn application behind an Nginx HTTPS reverse proxy. PostgreSQL is external and must use a valid TLS certificate. The Django development server is not exposed. Nginx is the only service with a host port; the web application is reachable only on the private Compose network.

Use one private hostname for managed LAN devices and remote devices connected through your approved VPN. Do not expose the service directly to the public internet without a separate threat model and security review.

## Prerequisites

- A maintained Linux server (the intended target is the Fedora home server), Docker Engine and Docker Compose plugin.
- A PostgreSQL server reachable over a private network, configured for TLS with a certificate matching its DNS hostname.
- A DNS name for HIMS and a TLS certificate/key for that exact name.
- A trusted PostgreSQL CA certificate file and the server certificate/key files.
- Firewall rules that allow TCP 443 only from approved LAN and VPN subnets. Do not publish PostgreSQL or Django/Gunicorn ports.

## Prepare secrets and environment

From the repository root:

```bash
cp .env.production.example .env.production
mkdir -p secrets/tls
chmod 700 secrets secrets/tls
chmod 600 .env.production
# Place the trusted database CA at secrets/postgres-ca.pem
# Place the HIMS TLS certificate at secrets/tls/fullchain.pem
# Place its private key at secrets/tls/privkey.pem
# Restrict file permissions; never add these files to Git.
```

Edit `.env.production` and replace every placeholder. Generate a Django secret, for example:

```bash
python3 -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())'
```

Set `DJANGO_DB_HOST` to the actual DNS name covered by the PostgreSQL certificate. The deployment enforces `sslmode=verify-full`; do not replace it with `disable`, `require` or `prefer`. `DJANGO_ALLOWED_HOSTS` must include the HIMS server name and `localhost` for the internal health check. `DJANGO_CSRF_TRUSTED_ORIGINS` must use the exact HTTPS origin.

## First deployment / controlled release

Build and run one-off release commands before starting web traffic:

```bash
docker compose --env-file .env.production -f docker-compose.production.yml build
docker compose --env-file .env.production -f docker-compose.production.yml run --rm web python manage.py check --deploy
docker compose --env-file .env.production -f docker-compose.production.yml run --rm web python manage.py migrate --noinput
docker compose --env-file .env.production -f docker-compose.production.yml run --rm web python manage.py collectstatic --noinput
docker compose --env-file .env.production -f docker-compose.production.yml run --rm web python manage.py setup_hims_roles
docker compose --env-file .env.production -f docker-compose.production.yml run --rm web python manage.py createsuperuser
docker compose --env-file .env.production -f docker-compose.production.yml up -d
docker compose --env-file .env.production -f docker-compose.production.yml ps
```

Open `https://<HIMS_SERVER_NAME>/` on a managed LAN device. For remote use, first connect to the approved VPN and then open the same private hostname. Create staff accounts, set staff status, and assign only the required HIMS groups.

## Firewall and remote access

Bind the HTTPS port on the server and restrict it with the host firewall to the trusted LAN subnet and VPN subnet. Do not create router port-forwarding rules for PostgreSQL (5432), Django/Gunicorn (8000), Docker control sockets or the HHome Storage service. Prefer VPN-only remote access. The exact firewall commands depend on the host's active zones and subnet plan; verify the live policy before applying rules.

## Operations

- View application/proxy health: `docker compose --env-file .env.production -f docker-compose.production.yml ps` and logs with `docker compose ... logs --tail=200 web nginx`.
- Apply migrations as a controlled release step before restarting application containers.
- To reload Nginx after certificate rotation: `docker compose --env-file .env.production -f docker-compose.production.yml exec nginx nginx -s reload`.
- Back up PostgreSQL using the database operator's approved encrypted backup process. Coordinate media backups with the database. The current application does not yet implement private clinical media upload/download, automated PostgreSQL backups or a disaster-recovery service.
- Do not store production backup archives in the Git repository or expose them through Nginx.

## Rollback

Keep a verified database backup before every release. Roll back application images and code only with compatible migrations. Do not automatically reverse data migrations in production; restore or apply a reviewed forward migration after an incident assessment.

## Status and safety boundary

This profile is a deployable container/reverse-proxy foundation, not an end-to-end certified healthcare environment. It assumes an externally managed PostgreSQL server, externally provisioned TLS and a correctly configured VPN/firewall. It does not implement MFA/SSO, row-level or tenant isolation, encrypted PostgreSQL backup jobs, private clinical document delivery, monitoring/alerting or production incident response. Do not enter real patient data or use it for clinical care until all required clinical, security, privacy, legal and regulatory reviews are complete.