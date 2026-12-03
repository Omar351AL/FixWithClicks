#!/usr/bin/env sh
# Back up the FixWithClicks database to ./backups (keeps the 14 most recent dumps).
# Run from infrastructure/deployment on the server, e.g. daily from cron:
#   15 3 * * * cd /opt/fixwithclicks/infrastructure/deployment && ./backup.sh >> backups/backup.log 2>&1
set -eu
mkdir -p backups
stamp=$(date -u +%Y%m%dT%H%M%SZ)
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' > "backups/fixwithclicks-$stamp.dump"
chmod 600 "backups/fixwithclicks-$stamp.dump"
ls -1t backups/fixwithclicks-*.dump | tail -n +15 | xargs -r rm --
echo "backup written: backups/fixwithclicks-$stamp.dump"
