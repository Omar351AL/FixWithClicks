# Native deployment (systemd + existing nginx + existing PostgreSQL)

For hosts without Docker where other projects already run as systemd services behind nginx with a shared PostgreSQL cluster (this is how production runs; requirements: Python 3.12, PostgreSQL 16, nginx, certbot). FixWithClicks gets its own system user, directory, virtual environment, database role and database, and a dedicated nginx site. Nothing else on the server is changed.

**Every step below modifies the shared server and must be approved by the owner before it is run.** Steps 6-7 touch the shared nginx (reload only, after `nginx -t`) and require the confirmed hostname.

## Steps (as root)

```sh
# 1. System user and directories
useradd --system --home /opt/fixwithclicks --shell /usr/sbin/nologin fixwithclicks
mkdir -p /opt/fixwithclicks /etc/fixwithclicks
git clone https://github.com/Omar351AL/FixWithClicks.git /opt/fixwithclicks/app

# 2. Virtual environment
python3.12 -m venv /opt/fixwithclicks/venv
/opt/fixwithclicks/venv/bin/pip install /opt/fixwithclicks/app/integrations/instruments \
    /opt/fixwithclicks/app/simulator /opt/fixwithclicks/app/backend
# Code and venv stay owned by root: the service account can read but not modify them.

# 3. Dedicated database role and database in the existing PostgreSQL 16 cluster
DBPASS=$(python3 -c "import secrets; print(secrets.token_hex(24))")
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE ROLE fixwithclicks LOGIN PASSWORD '$DBPASS'"
sudo -u postgres createdb --owner fixwithclicks fixwithclicks

# 4. Environment file (secrets never leave the server)
/opt/fixwithclicks/venv/bin/fwc-admin generate-secrets > /etc/fixwithclicks/api.env
cat >> /etc/fixwithclicks/api.env <<EOF
FWC_ENVIRONMENT=production
FWC_DATABASE_URL=postgresql+asyncpg://fixwithclicks:$DBPASS@127.0.0.1:5432/fixwithclicks
FWC_CORS_ORIGINS=http://tauri.localhost,https://tauri.localhost,tauri://localhost,http://127.0.0.1:1420,http://localhost:1420
FWC_LOG_JSON=true
EOF
# The two 1420 origins let `npm run tauri:dev:prod` (development build) reach this server; drop them if unused.
chmod 600 /etc/fixwithclicks/api.env; unset DBPASS

# 5. Service (port 8077 on 127.0.0.1 was free at inspection time)
cp /opt/fixwithclicks/app/infrastructure/deployment/native/fixwithclicks-api.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now fixwithclicks-api
curl -fsS http://127.0.0.1:8077/api/v1/health/ready

# 6. nginx site for the confirmed hostname (template: infrastructure/reverse-proxy/nginx-fixwithclicks.conf)
#    install as /etc/nginx/sites-available/fixwithclicks + symlink, then: nginx -t && systemctl reload nginx
# 7. Certificate: certbot --nginx -d <hostname>

# 8. Administration wrapper: runs fwc-admin with the production environment loaded,
#    so secrets never appear on the command line or in `ps`
cat > /usr/local/sbin/fixwithclicks-admin <<'SH'
#!/bin/sh
set -a
. /etc/fixwithclicks/api.env
set +a
cd /opt/fixwithclicks/app/backend || exit 1
exec /opt/fixwithclicks/venv/bin/fwc-admin "$@"
SH
chmod 750 /usr/local/sbin/fixwithclicks-admin

# 9. First administrator (password typed at a hidden prompt)
fixwithclicks-admin create-admin --username <name>

# 10. Daily database backups (14 kept in /opt/fixwithclicks/backups, mode 600)
install -m 750 /opt/fixwithclicks/app/infrastructure/deployment/native/fixwithclicks-backup.sh     /usr/local/sbin/fixwithclicks-backup
cp /opt/fixwithclicks/app/infrastructure/deployment/native/fixwithclicks-backup.{service,timer} /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now fixwithclicks-backup.timer
```

## AI provider key (server side, never in the repository)

Provider keys can be entered by an administrator in the desktop app (Administration > AI models) or on the server. On the server the key is read from a hidden prompt (or from an environment variable named with `--api-key-env`), encrypted with the Fernet key from `api.env`, and stored in the database; only a masked hint is ever shown.

```sh
fixwithclicks-admin set-provider-key --name Gemini --provider gemini   # hidden prompt for the key
fixwithclicks-admin list-models --name Gemini                         # models this key can use
fixwithclicks-admin use-model --name Gemini --model <model id> --default
fixwithclicks-admin test-model --name Gemini --generate               # one real tool-calling request
```

Other providers: `--provider anthropic`, `--provider openai`, or `--provider openai_compatible --base-url https://<endpoint>/v1` (HTTPS public endpoints only).

## Verification

```sh
cd /opt/fixwithclicks/app
/opt/fixwithclicks/venv/bin/python scripts/verify_deployment.py     --base-url https://<hostname>/api/v1 --credentials /etc/fixwithclicks/eval-credentials.json
/opt/fixwithclicks/venv/bin/python scripts/evaluate_scenarios.py     --base-url https://<hostname>/api/v1 --credentials /etc/fixwithclicks/eval-technician.json --out /root/eval.json
```

The credential files hold dedicated evaluation accounts (`{"administrator": {"username", "password"}, "technician": {...}}` and `{"username", "password"}`), mode 600, root only.

## Operations

| Task | Command |
|---|---|
| Status / logs | `systemctl status fixwithclicks-api`; `journalctl -u fixwithclicks-api -f` |
| Update (as root) | `systemctl start fixwithclicks-backup && cd /opt/fixwithclicks/app && git pull --ff-only && /opt/fixwithclicks/venv/bin/pip install ./integrations/instruments ./simulator ./backend && systemctl restart fixwithclicks-api` (migrations run in `ExecStartPre`) |
| Rollback | `git checkout <previous tag>`, reinstall, `alembic downgrade <revision>` if needed, restart |
| Backup | Automatic daily (`systemctl list-timers fixwithclicks-backup.timer`); on demand: `systemctl start fixwithclicks-backup`; copy dumps off-host |
| Restore | `systemctl stop fixwithclicks-api; runuser -u postgres -- pg_restore --clean --if-exists -d fixwithclicks < /opt/fixwithclicks/backups/<file>.dump; systemctl start fixwithclicks-api` |
| Remove completely | `systemctl disable --now fixwithclicks-api fixwithclicks-backup.timer`, remove the units, `/usr/local/sbin/fixwithclicks-*`, nginx site and certificate, `dropdb fixwithclicks`, `dropuser fixwithclicks`, `rm -rf /opt/fixwithclicks /etc/fixwithclicks`, `userdel fixwithclicks` |
