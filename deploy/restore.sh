#!/usr/bin/env bash
# Restore a pg_dump -Fc archive. Run as deploy:
#   deploy/restore.sh /srv/omnihr/backups/omnihr-20261126-0230.dump              # → scratch DB omnihr_restore_test
#   deploy/restore.sh /srv/omnihr/backups/omnihr-20261126-0230.dump omnihr       # → LIVE DB (asks to confirm)
# Restoring into the live DB stops Gunicorn for the duration and starts it again afterwards.
set -euo pipefail

ENV_FILE=${ENV_FILE:-/srv/omnihr/.env}
DUMP=${1:?usage: restore.sh <dumpfile> [target_db]}
TARGET=${2:-omnihr_restore_test}

[[ -f $DUMP ]] || { echo "No such file: $DUMP" >&2; exit 1; }
[[ $TARGET =~ ^[a-z_][a-z0-9_]*$ ]] || { echo "Invalid database name: $TARGET" >&2; exit 1; }

set -a; . "$ENV_FILE"; set +a
export PGPASSWORD=$POSTGRES_PASSWORD
LIVE_DB=$POSTGRES_DB

pg_restore --list "$DUMP" >/dev/null   # refuse unreadable archives before touching anything

stopped=0
if [[ $TARGET == "$LIVE_DB" ]]; then
  echo "WARNING: this replaces the LIVE database '$LIVE_DB' with $DUMP."
  read -r -p "Type the database name ($LIVE_DB) to continue: " answer
  [[ $answer == "$LIVE_DB" ]] || { echo "Aborted."; exit 1; }
  sudo systemctl stop omnihr
  stopped=1
  trap '[[ $stopped == 1 ]] && sudo systemctl start omnihr' EXIT
else
  exists=$(psql -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" -U "$POSTGRES_USER" -d "$LIVE_DB" -tAc \
    "SELECT 1 FROM pg_database WHERE datname = '$TARGET'")
  if [[ -z $exists ]]; then
    sudo -u postgres createdb -O "$POSTGRES_USER" "$TARGET"
  fi
fi

pg_restore --clean --if-exists --no-owner --exit-on-error \
  -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" -U "$POSTGRES_USER" -d "$TARGET" "$DUMP"

echo "Restored $DUMP into $TARGET."
if [[ $TARGET != "$LIVE_DB" ]]; then
  echo "Scratch database kept. Drop it when done: sudo -u postgres dropdb $TARGET"
fi
