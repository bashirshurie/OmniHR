#!/usr/bin/env bash
# Deploy the latest main. Run as deploy:  /srv/omnihr/app/deploy/update.sh
# Before certbot:  HEALTH_URL=http://omnihr.me/health/ /srv/omnihr/app/deploy/update.sh
# Any failure before the restart leaves the running Gunicorn and the live frontend/dist untouched.
# Never runs seed_demo, flush or any other destructive command.
# Roll back the code to an earlier commit:  DEPLOY_REF=<commit> /srv/omnihr/app/deploy/update.sh
# (back to normal later: git -C /srv/omnihr/app checkout main, then update.sh)
set -euo pipefail

# Whole script in a function: bash parses it fully before `git pull` can rewrite this file.
main() {
BASE=/srv/omnihr
APP_DIR=$BASE/app
VENV=$BASE/venv
ENV_FILE=$BASE/.env
DEPLOY_DIR=$APP_DIR/deploy
HEALTH_URL=${HEALTH_URL:-https://omnihr.me/health/}

log() { printf '\n==> %s\n' "$*"; }

[[ $(id -un) == deploy ]] || { echo "Run as deploy." >&2; exit 1; }
cd "$APP_DIR"

PREV=$(git rev-parse --short HEAD)
if [[ -n ${DEPLOY_REF:-} ]]; then
  log "git checkout $DEPLOY_REF (was $PREV)"
  git fetch --quiet origin
  git checkout --quiet --detach "$DEPLOY_REF"
else
  log "git pull (was $PREV)"
  git pull --ff-only
fi
NOW=$(git rev-parse --short HEAD)
echo "now at $NOW"

log "Python dependencies"
[[ -x $VENV/bin/python ]] || python3 -m venv "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet -r backend/requirements.txt

# Same environment Gunicorn gets from systemd
set -a; . "$ENV_FILE"; set +a
export DJANGO_SETTINGS_MODULE=config.settings.prod
manage() { (cd "$APP_DIR/backend" && "$VENV/bin/python" manage.py "$@"); }

log "manage.py check --deploy"
manage check --deploy

# D-56: Nginx proxies only DJANGO_ADMIN_URL to Django; /admin/ is an SPA route. The site file includes
# a snippet rendered from .env. sudo (deploy's password) is asked only when that snippet changes.
log "Nginx admin location (DJANGO_ADMIN_URL)"
SITE=/etc/nginx/sites-available/omnihr
ADMIN_SNIPPET=/etc/nginx/snippets/omnihr-admin.conf
if ! grep -q 'include /etc/nginx/snippets/omnihr-admin.conf;' "$SITE" || grep -qE '^\s*location /admin/' "$SITE"; then
  echo "$SITE still proxies /admin/ or lacks the omnihr-admin.conf include — see deploy/README.md (D-56)." >&2
  exit 1
fi
want=$(bash "$DEPLOY_DIR/admin-nginx.sh" "$ENV_FILE")
if [[ -f $ADMIN_SNIPPET && "$(cat "$ADMIN_SNIPPET")" == "$want" ]]; then
  echo "unchanged"
else
  echo "changed: installing $ADMIN_SNIPPET (sudo asks for deploy's password)"
  new=$(mktemp); old=$(mktemp)
  printf '%s\n' "$want" > "$new"
  had_old=false
  if [[ -f $ADMIN_SNIPPET ]]; then cp "$ADMIN_SNIPPET" "$old"; had_old=true; fi
  sudo install -m 644 "$new" "$ADMIN_SNIPPET"
  if ! sudo nginx -t; then
    if $had_old; then sudo install -m 644 "$old" "$ADMIN_SNIPPET"; else sudo rm -f "$ADMIN_SNIPPET"; fi
    rm -f "$new" "$old"
    echo "nginx -t failed: previous admin snippet restored, nginx not reloaded, nothing deployed." >&2
    exit 1
  fi
  sudo systemctl reload nginx
  rm -f "$new" "$old"
fi

log "Frontend build (into dist.new; the live dist/ is not touched)"
cd "$APP_DIR/frontend"
rm -rf dist.new dist.old
npm ci --no-audit --no-fund
npm run build -- --outDir dist.new --emptyOutDir
[[ -f dist.new/index.html ]] || { echo "Build produced no index.html; live site untouched." >&2; exit 1; }
cd "$APP_DIR"

log "Backup before migrate"
BACKUP=$(bash "$DEPLOY_DIR/backup.sh")
echo "backup: $BACKUP"

log "migrate / cache table / collectstatic"
manage migrate --noinput
manage createcachetable
manage collectstatic --noinput --verbosity 0

log "Swap in the new frontend"
cd "$APP_DIR/frontend"
if [[ -d dist ]]; then mv dist dist.old; fi
mv dist.new dist
rm -rf dist.old
cd "$APP_DIR"

log "Restart Gunicorn"
sudo systemctl restart omnihr

log "Health check $HEALTH_URL"
code=000
for _ in $(seq 1 10); do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$HEALTH_URL" || true)
  [[ $code == 200 ]] && break
  sleep 2
done
if [[ $code != 200 ]]; then
  cat >&2 <<EOF

!!! HEALTH CHECK FAILED (HTTP $code) at $HEALTH_URL
    Logs:      journalctl -u omnihr -n 100 --no-pager
    Rollback:  DEPLOY_REF=$PREV $DEPLOY_DIR/update.sh      (previous commit $PREV)
    Database:  backup taken before migrate: $BACKUP
               restore only if a migration broke data: $DEPLOY_DIR/restore.sh $BACKUP omnihr
EOF
  exit 1
fi

log "Deployed $PREV → $NOW. Health 200."
}

main "$@"
