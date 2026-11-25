#!/usr/bin/env bash
# One-time server setup for OmniHR (Ubuntu 24.04). Run as root from the clone:
#   sudo /srv/omnihr/app/deploy/bootstrap.sh
# Idempotent: safe to re-run. Never prints or overwrites secrets.
set -euo pipefail

APP_USER=deploy
BASE=/srv/omnihr
APP_DIR=$BASE/app
ENV_FILE=$BASE/.env
DB_NAME=omnihr
DB_USER=omnihr
DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

log() { printf '\n==> %s\n' "$*"; }

[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }

log "Packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get upgrade -y
apt-get install -y nginx postgresql postgresql-contrib python3-venv python3-dev build-essential \
  libpq-dev git ufw fail2ban certbot python3-certbot-nginx unattended-upgrades curl openssl

log "Node.js 20 LTS"
if ! command -v node >/dev/null || [[ "$(node -v)" != v20.* ]]; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
  apt-get install -y nodejs
fi
node -v

log "Swap (2 GB)"
if ! swapon --show=NAME --noheadings | grep -q .; then
  [[ -f /swapfile ]] || fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
fi
grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
echo 'vm.swappiness=10' > /etc/sysctl.d/99-omnihr-swap.conf
sysctl -q -p /etc/sysctl.d/99-omnihr-swap.conf

log "Firewall"
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

log "User $APP_USER"
if ! id "$APP_USER" >/dev/null 2>&1; then
  adduser --disabled-password --gecos "" "$APP_USER"
fi
usermod -aG sudo "$APP_USER"
install -d -m 700 -o "$APP_USER" -g "$APP_USER" "/home/$APP_USER/.ssh"
if [[ -f /root/.ssh/authorized_keys ]]; then
  install -m 600 -o "$APP_USER" -g "$APP_USER" /root/.ssh/authorized_keys "/home/$APP_USER/.ssh/authorized_keys"
fi
# Only update.sh's restart runs without a password; everything else (restore.sh's stop/start and
# createdb, any dropdb) asks for deploy's password (`passwd deploy`).
cat > /etc/sudoers.d/omnihr <<EOF
$APP_USER ALL=(root) NOPASSWD: /usr/bin/systemctl restart omnihr
EOF
chmod 440 /etc/sudoers.d/omnihr
visudo -cf /etc/sudoers.d/omnihr >/dev/null

log "Directories"
install -d -m 755 -o "$APP_USER" -g "$APP_USER" "$BASE" "$BASE/static"
install -d -m 2750 -o "$APP_USER" -g www-data "$BASE/media"   # nginx reads CVs via X-Accel only
install -d -m 700 -o "$APP_USER" -g "$APP_USER" "$BASE/backups"
[[ -d $APP_DIR ]] && chown -R "$APP_USER:$APP_USER" "$APP_DIR"

log "PostgreSQL role and database"
systemctl enable --now postgresql
role_exists=$(sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER'")
db_exists=$(sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'")

set_role_password() {  # password via stdin, never on the command line or screen
  sudo -u postgres psql -q -v ON_ERROR_STOP=1 <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '$DB_USER') THEN
    CREATE ROLE $DB_USER LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$1';
  ELSE
    ALTER ROLE $DB_USER WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$1';
  END IF;
END \$\$;
SQL
}

if [[ ! -f $ENV_FILE ]]; then
  log "Generating $ENV_FILE (values not shown)"
  db_password=$(openssl rand -hex 24)
  secret_key=$(openssl rand -base64 64 | tr -dc 'A-Za-z0-9' | head -c 64)
  admin_url="ops-$(openssl rand -hex 8)/"
  umask 077
  # Anchored to the value lines only: a comment must never receive a secret.
  sed -e "s/^SECRET_KEY=__SECRET_KEY__\$/SECRET_KEY=$secret_key/" \
      -e "s/^POSTGRES_PASSWORD=__DB_PASSWORD__\$/POSTGRES_PASSWORD=$db_password/" \
      -e "s|^DJANGO_ADMIN_URL=__ADMIN_URL__\$|DJANGO_ADMIN_URL=$admin_url|" \
    "$DEPLOY_DIR/env.prod.example" > "$ENV_FILE"
  umask 022
  chown "$APP_USER:$APP_USER" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  set_role_password "$db_password"   # a new .env always gets a matching role password
  unset db_password secret_key admin_url
elif [[ -z $role_exists ]]; then
  db_password=$(grep -E '^POSTGRES_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)
  set_role_password "$db_password"
  unset db_password
else
  echo "$ENV_FILE and role $DB_USER exist — left unchanged."
fi
if [[ -z $db_exists ]]; then
  sudo -u postgres createdb -O "$DB_USER" "$DB_NAME"
fi
sudo -u postgres psql -q -c "REVOKE ALL ON DATABASE $DB_NAME FROM PUBLIC;"

log "Gunicorn systemd unit"
install -m 644 "$DEPLOY_DIR/systemd/omnihr.service" /etc/systemd/system/omnihr.service
systemctl daemon-reload
systemctl enable omnihr   # started by update.sh once the venv and migrations exist

log "Nginx site"
# Installed only once: certbot edits this file afterwards; re-running must not undo TLS.
if [[ ! -f /etc/nginx/sites-available/omnihr ]]; then
  install -m 644 "$DEPLOY_DIR/nginx/omnihr.conf" /etc/nginx/sites-available/omnihr
else
  echo "/etc/nginx/sites-available/omnihr exists — not overwritten (diff it against deploy/nginx/omnihr.conf)."
fi
install -d /etc/nginx/snippets
install -m 644 "$DEPLOY_DIR/nginx/omnihr-security-headers.conf" /etc/nginx/snippets/omnihr-security-headers.conf
install -m 644 "$DEPLOY_DIR/nginx/omnihr-proxy.conf" /etc/nginx/snippets/omnihr-proxy.conf
# D-56: admin location from DJANGO_ADMIN_URL in .env (update.sh keeps it in step afterwards).
bash "$DEPLOY_DIR/admin-nginx.sh" "$ENV_FILE" > /etc/nginx/snippets/omnihr-admin.conf
chmod 644 /etc/nginx/snippets/omnihr-admin.conf
ln -sf /etc/nginx/sites-available/omnihr /etc/nginx/sites-enabled/omnihr
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable nginx
systemctl reload nginx || systemctl start nginx

log "Daily backup cron (02:30 EAT)"
tz=$(timedatectl show -p Timezone --value 2>/dev/null || echo UTC)
case $tz in
  Africa/Nairobi) when="30 2" ;;
  UTC|Etc/UTC)    when="30 23" ;;
  *) echo "WARNING: server timezone is $tz; cron assumes UTC (23:30 = 02:30 EAT)." >&2; when="30 23" ;;
esac
cat > /etc/cron.d/omnihr <<EOF
# OmniHR daily database backup at 02:30 Africa/Nairobi (server timezone: $tz). Managed by bootstrap.sh.
SHELL=/bin/bash
$when * * * $APP_USER /bin/bash $APP_DIR/deploy/backup.sh 2>&1 | logger -t omnihr-backup
EOF
chmod 644 /etc/cron.d/omnihr

log "Done. Next: as $APP_USER run $APP_DIR/deploy/update.sh (HEALTH_URL=http://omnihr.me/health/ before certbot)."
