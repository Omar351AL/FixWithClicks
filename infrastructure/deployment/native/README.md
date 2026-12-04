# Native deployment (systemd + existing nginx + existing PostgreSQL)

For hosts without Docker where other projects already run as systemd services behind nginx with a shared PostgreSQL cluster (this is how production runs; requirements: Python 3.12, PostgreSQL 16, nginx, certbot). FixWithClicks gets its own system user, directory, virtual environment, database role and database, and a dedicated nginx site. Nothing else on the server is changed.

**Every step below modifies the shared server and must be approved by the owner before it is run.** Steps 6-7 touch the shared nginx and require the confirmed hostname.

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
chown -R fixwithclicks:fixwithclicks /opt/fixwithclicks

# 3. Dedicated database role and database in the existing PostgreSQL 16 cluster
DBPASS=$(python3 -c "import secrets; print(secrets.token_hex(24))")
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE ROLE fixwithclicks LOGIN PASSWORD '$DBPASS'"
sudo -u postgres createdb --owner fixwithclicks fixwithclicks

# 4. Environment file (secrets never leave the server)
/opt/fixwithclicks/venv/bin/fwc-admin generate-secrets > /etc/fixwithclicks/api.env
cat >> /etc/fixwithclicks/api.env <<EOF
FWC_ENVIRONMENT=production
FWC_DATABASE_URL=postgresql+asyncpg://fixwithclicks:$DBPASS@127.0.0.1:5432/fixwithclicks
FWC_CORS_ORIGINS=http://tauri.localhost,https://tauri.localhost,tauri://localhost
FWC_LOG_JSON=true
EOF
chmod 600 /etc/fixwithclicks/api.env; unset DBPASS

# 5. Service (port 8077 on 127.0.0.1 was free at inspection time)
cp /opt/fixwithclicks/app/infrastructure/deployment/native/fixwithclicks-api.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now fixwithclicks-api
curl -fsS http://127.0.0.1:8077/api/v1/health/ready

# 6. nginx site for the confirmed hostname (template: infrastructure/reverse-proxy/nginx-fixwithclicks.conf)
#    install as /etc/nginx/sites-available/fixwithclicks + symlink, then: nginx -t && systemctl reload nginx
# 7. Certificate: certbot --nginx -d <hostname>

# 8. First administrator (loads the environment in the shell, so secrets never appear in `ps`)
( set -a; . /etc/fixwithclicks/api.env; set +a; cd /opt/fixwithclicks/app/backend && \
  /opt/fixwithclicks/venv/bin/fwc-admin create-admin --username <name> )
```

## Operations

| Task | Command |
|---|---|
| Status / logs | `systemctl status fixwithclicks-api`; `journalctl -u fixwithclicks-api -f` |
| Update | `cd /opt/fixwithclicks/app && sudo -u fixwithclicks git pull && /opt/fixwithclicks/venv/bin/pip install ./integrations/instruments ./simulator ./backend && systemctl restart fixwithclicks-api` (migrations run in `ExecStartPre`) |
| Rollback | `git checkout <previous tag>`, reinstall, `alembic downgrade <revision>` if needed, restart |
| Backup | `sudo -u postgres pg_dump --format=custom fixwithclicks > /opt/fixwithclicks/backups/<date>.dump` (schedule daily, copy off-host) |
| Remove completely | `systemctl disable --now fixwithclicks-api`, remove the unit, nginx site and certificate, `dropdb fixwithclicks`, `dropuser fixwithclicks`, `rm -rf /opt/fixwithclicks /etc/fixwithclicks`, `userdel fixwithclicks` |
