# infrastructure

| Path | Contents |
|---|---|
| `docker/backend.Dockerfile` | API image (Python 3.12 slim, non-root, healthcheck, migrations on start) |
| `deployment/native/` | systemd unit and native installation steps (recommended for the `ems` server, which has no Docker) |
| `deployment/docker-compose.yml` | Isolated stack: `fixwithclicks-db` (private) and `fixwithclicks-api` (127.0.0.1 only) |
| `deployment/.env.example` | Server environment template |
| `deployment/backup.sh` | Database dumps with retention |
| `reverse-proxy/` | nginx and Caddy templates (TLS, WebSocket, only `/api/` proxied) |

Procedure and operations: [docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md). Status: not deployed; hostname and approval pending.
