# Deployment

The server hosts only the backend API (and its database). There is no public website: the desktop app talks to `https://<fixwithclicks hostname>/api/v1`.

## Target

- Server: the host reached by the owner's `ems` PowerShell alias (confirmed by the owner on 2026-11-27). The original specification listed a different IP; the `ems` host was chosen.
- DNS: an `A` record with label `fixwithclicks` and TTL 14400 is intended. **The full domain name has not been provided**, so HTTPS cannot be configured yet.
- The server is shared with other production projects. Everything FixWithClicks creates is prefixed `fixwithclicks` and isolated (own directory, Compose project, network, volume, database credentials).

## Server inspection (read-only, 2026-11-28)

Ubuntu 24.04.3, 4 CPUs, 7.8 GiB RAM, 130 GB free disk. **Docker is not installed.** Existing projects run as systemd services (e.g. `ems-backend`, `generatormonitor`, `omarhub`, pm2-managed Node apps) behind **nginx** (ports 80/443, about ten sites in `sites-enabled`) with a shared **PostgreSQL 16.15** on 127.0.0.1:5432. Python 3.12.3 and certbot 2.9.0 are present. Port 8077 on 127.0.0.1 was free.

Because of this, the **native deployment** ([infrastructure/deployment/native](../infrastructure/deployment/native/README.md)) is the recommended option for this server: it follows the existing conventions and needs no new system daemon. The Docker Compose stack remains available for hosts with Docker (installing Docker on the shared server would itself need approval).

## Artefacts

| File | Purpose |
|---|---|
| `infrastructure/deployment/native/` | systemd unit and step-by-step native installation (own user, venv, database role and database, nginx site) |
| `infrastructure/docker/backend.Dockerfile` | API image (Python 3.12 slim, non-root, healthcheck, runs migrations on start) |
| `infrastructure/deployment/docker-compose.yml` | `fixwithclicks-db` (PostgreSQL 16, private network only) + `fixwithclicks-api` (published on 127.0.0.1 only) |
| `infrastructure/deployment/.env.example` | Server environment template (secrets filled in on the server only) |
| `infrastructure/reverse-proxy/` | nginx and Caddy site templates (TLS, WebSocket upgrade, only `/api/` proxied) |
| `infrastructure/deployment/backup.sh` | `pg_dump` with 14-dump retention |

## Procedure (Docker Compose variant; for the native variant follow its README)

1. **Inspect (read-only)**: OS, CPU/RAM/disk, Docker and Compose versions, running containers, which reverse proxy owns ports 80/443, free local ports, existing `/opt` layout.
2. **Confirm** the full hostname and that its `A` record resolves to the server.
3. **Install**: `mkdir /opt/fixwithclicks`, copy the repository (git clone of the pushed `main`), `cd infrastructure/deployment && cp .env.example .env`, fill secrets (`docker compose run --rm api fwc-admin generate-secrets`, random hex DB password), `chmod 600 .env`.
4. **Start**: `docker compose up -d --build`; check `docker compose ps` and `curl http://127.0.0.1:8077/api/v1/health/ready`.
5. **Bootstrap**: `docker compose exec api fwc-admin create-admin --username <name>`.
6. **Expose**: add the reverse-proxy site for the hostname (reviewed change to the shared proxy, approved by the owner), obtain the certificate, verify `https://<host>/api/v1/health`.
7. **Backups**: schedule `backup.sh` daily (cron); copy dumps off the server.

## Operations

| Task | Command (in `infrastructure/deployment`) |
|---|---|
| Status | `docker compose ps`; `docker compose logs -f api` |
| Stop / start | `docker compose stop` / `docker compose start` |
| Update | `git pull && docker compose up -d --build` (migrations run automatically) |
| Rollback | `git checkout <previous tag> && docker compose up -d --build`; if a migration must be reverted: `docker compose exec api alembic downgrade <revision>` before switching code; restore from dump if needed |
| Backup | `./backup.sh` |
| Restore | `docker compose exec -T db pg_restore -U fixwithclicks -d fixwithclicks --clean < backups/<file>.dump` |
| Rotate encryption key | Prepend a new Fernet key to `FWC_CREDENTIAL_ENCRYPTION_KEYS`, restart, re-save provider keys, then remove the old key |

## Status

Not deployed. Waiting for (1) the full hostname for the `fixwithclicks` record and (2) the owner's approval to create the user, database, service and nginx site on the shared server. Docker is not installed on the development machine either, so the image has not been built locally; CI tests the Python package.
