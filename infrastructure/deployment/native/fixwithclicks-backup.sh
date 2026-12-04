#!/bin/sh
# Daily dump of the FixWithClicks database only (custom format, 14 most recent kept).
# Installed as /usr/local/sbin/fixwithclicks-backup and run by fixwithclicks-backup.timer.
# Uses the postgres superuser's peer authentication; no password is stored.
set -eu
dir=/opt/fixwithclicks/backups
umask 077
mkdir -p "$dir"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
out="$dir/fixwithclicks-$stamp.dump"
runuser -u postgres -- pg_dump --format=custom --dbname=fixwithclicks > "$out.partial"
mv "$out.partial" "$out"
ls -1t "$dir"/fixwithclicks-*.dump | tail -n +15 | xargs -r rm --
echo "backup written: $out ($(stat -c %s "$out") bytes)"
