#!/usr/bin/env bash
# Dump the live database to /srv/omnihr/backups/omnihr-YYYYmmdd-HHMM.dump (custom format), keep newest 14.
# Run as deploy (cron daily 02:30 EAT, and update.sh before every migrate). Prints the dump path on success.
set -euo pipefail

ENV_FILE=${ENV_FILE:-/srv/omnihr/.env}
BACKUP_DIR=${BACKUP_DIR:-/srv/omnihr/backups}
KEEP=14

set -a; . "$ENV_FILE"; set +a
export PGPASSWORD=$POSTGRES_PASSWORD

umask 077
install -d -m 700 "$BACKUP_DIR"

stamp=$(TZ=Africa/Nairobi date +%Y%m%d-%H%M)
target="$BACKUP_DIR/omnihr-$stamp.dump"
tmp="$target.partial"
trap 'rm -f "$tmp"' EXIT

pg_dump -Fc -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$tmp"
pg_restore --list "$tmp" >/dev/null   # readable archive, or fail
mv -f "$tmp" "$target"
trap - EXIT

# Retention: newest $KEEP dumps stay
ls -1t "$BACKUP_DIR"/omnihr-*.dump 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm -f --

echo "$target"
