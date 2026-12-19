# Deployment architecture: LAN and remote access

## Target topology

The same HIMS application can serve both private LAN users and approved remote users. It must not expose Django's development server directly to either network.

LAN clients use HTTPS to a private reverse proxy, which forwards requests to Django/Gunicorn. Django connects to PostgreSQL and private media storage. Remote users preferably connect through the organization's VPN and then use the same private HIMS hostname.

## Deployment profiles

### Profile A: Private LAN
- Give the server a DHCP reservation or static private address.
- Use a private DNS name and TLS certificate trusted by managed devices.
- Bind Gunicorn to loopback or a private container network; expose only the reverse proxy.
- Permit inbound HTTPS only from trusted LAN subnets.
- Keep PostgreSQL, Redis (if later introduced), media and backups off public interfaces.
- Use firewall rules to deny direct database access from ordinary client networks.

### Profile B: Remote access
Preferred: require users to connect to the home/organization VPN first, then use the same private HIMS hostname. This avoids making the application directly reachable from the public internet.

If a public HTTPS gateway is required, it must be separately threat-modelled and operated by a competent administrator. Require TLS, MFA, strict host validation, secure cookies, CSRF trusted origins, rate limiting, request-size limits, security monitoring, timely patching and tested incident response. Never forward the Django development server or PostgreSQL port to the internet.

## Application configuration

- DJANGO_DEBUG=False.
- A unique, high-entropy DJANGO_SECRET_KEY supplied by a protected secret store or environment.
- DJANGO_ALLOWED_HOSTS contains only the exact private and approved public hostnames.
- DJANGO_DB_ENGINE=postgresql; PostgreSQL credentials are not committed to Git.
- Configure database TLS according to the database topology and certificate authority.
- DJANGO_SECURE_SSL_REDIRECT=True only after HTTPS is correctly terminated and proxy headers are configured.
- Set DJANGO_TRUST_PROXY_SSL_HEADER=True only when the trusted reverse proxy overwrites the forwarded-proto header.
- Set DJANGO_CSRF_TRUSTED_ORIGINS to exact HTTPS origins.
- Enable secure session and CSRF cookies in production settings.
- Run collectstatic; serve static files from the reverse proxy or a dedicated static server.
- Keep uploaded media private. Do not serve clinical files from a public static directory.

## Service lifecycle

Production deployment should use a supported process supervisor or container orchestrator to run Gunicorn, PostgreSQL and the reverse proxy. Run migrations as a controlled release step, not concurrently from every application worker. Configure health probes, restart policy, log rotation, metrics and alerting.

## Backups and recovery

Back up PostgreSQL using a supported consistent backup method, encrypt backups before they leave the host, restrict restore privileges, retain off-device copies and test restoration on a schedule. Media and database backups must be coordinated. A successful backup command is not proof of recoverability.

## Current repository status

The repository currently has local-development scripts and PostgreSQL configuration, but does not yet provide a production-ready reverse-proxy, VPN, TLS, monitoring or encrypted PostgreSQL backup deployment. This document specifies the target architecture; it does not claim those services are installed or operational.

## Safety

Do not deploy with real patient data until a qualified team completes privacy, legal, security and clinical safety reviews and validates the environment. Keep the current development system on synthetic data.