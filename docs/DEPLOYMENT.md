# Deployment

The server hosts only the backend API (and its database). There is no public website: the desktop app talks to `https://<fixwithclicks hostname>/api/v1`.

## Target

- Production API: `https://fixwithclicks.omaralabed.com/api/v1` (backend only; there is no website).
- Host: a Linux server shared with other production services. Access details are kept privately by the owner and are deliberately not documented in this public repository.
- The host has no Docker; its services run under systemd behind nginx with a shared PostgreSQL 16 cluster. FixWithClicks therefore uses the **native deployment** ([infrastructure/deployment/native](../infrastructure/deployment/native/README.md)): its own system user, directory, virtual environment, database role and database, systemd service and nginx site. Nothing belonging to other services is modified. The Docker Compose stack remains available for hosts with Docker.

## Artefacts

| File | Purpose |
|---|---|
| `infrastructure/deployment/native/` | systemd unit and step-by-step native installation (own user, venv, database role and database, nginx site), administration wrapper, daily backup service and timer |
| `scripts/verify_deployment.py` | Post-deployment checks over HTTPS (health, readiness, no website, docs disabled, CORS, sign-in, RBAC, no keys in responses, refresh rotation and reuse) |
| `scripts/evaluate_scenarios.py` | Runs the simulator scenarios through the real API as a technician and records diagnostic metrics |
| `infrastructure/docker/backend.Dockerfile` | API image (Python 3.12 slim, non-root, healthcheck, runs migrations on start) |
| `infrastructure/deployment/docker-compose.yml` | `fixwithclicks-db` (PostgreSQL 16, private network only) + `fixwithclicks-api` (published on 127.0.0.1 only) |
| `infrastructure/deployment/.env.example` | Server environment template (secrets filled in on the server only) |
| `infrastructure/reverse-proxy/` | nginx and Caddy site templates (TLS, WebSocket upgrade, only `/api/` proxied) |
| `infrastructure/deployment/backup.sh` | `pg_dump` with 14-dump retention (Docker variant) |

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

Deployed natively on 2026-12-03 (see [PROGRESS.md](PROGRESS.md) for verification results). The Docker image has not been built (no Docker on the server or the development machine); CI tests the Python package.
