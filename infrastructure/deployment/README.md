# infrastructure/deployment

Docker Compose stack for the shared server. Copy `.env.example` to `.env` on the server, fill in secrets, `chmod 600 .env`, then `docker compose up -d --build`. PostgreSQL is reachable only on the `fixwithclicks_internal` network; the API is bound to `127.0.0.1:${FWC_API_PORT}` for the reverse proxy. `backup.sh` writes custom-format dumps to `backups/` and keeps 14. Full procedure: `docs/DEPLOYMENT.md`.
