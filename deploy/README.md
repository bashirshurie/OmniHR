# OmniHR — deployment runbook

Single DigitalOcean droplet (FRA1, Ubuntu 24.04, 1 GB + 2 GB swap), `https://omnihr.me` (D-55).

```
Internet → Nginx :80/:443 (Let's Encrypt)
            ├── /                 → /srv/omnihr/app/frontend/dist   (SPA, falls back to index.html)
            ├── /static/          → /srv/omnihr/static              (collectstatic)
            ├── /protected-media/ → /srv/omnihr/media  internal     (X-Accel-Redirect from Django)
            └── /api/ /admin/ /health/ → unix:/run/omnihr/gunicorn.sock
Gunicorn (systemd `omnihr`, 2 workers, user deploy) → Django config.settings.prod
PostgreSQL 16, localhost only, DB/role `omnihr` (not superuser)
```

| Path | What |
|---|---|
| `/srv/omnihr/app` | git clone (owner deploy) |
| `/srv/omnihr/venv` | Python virtualenv |
| `/srv/omnihr/.env` | production environment, chmod 600 — keys in `env.prod.example`, values never printed |
| `/srv/omnihr/backups` | daily `pg_dump -Fc`, newest 14 kept, chmod 700 |
| `/srv/omnihr/static`, `/srv/omnihr/media` | static files, private uploads (CVs) |

Files here: `bootstrap.sh` (root, once), `update.sh` (deploy, every release), `backup.sh`, `restore.sh`,
`nginx/` (site + two snippets), `systemd/omnihr.service`, `env.prod.example`.
All scripts are idempotent and use `set -euo pipefail`.

## First install

```bash
ssh root@161.35.30.219
apt-get update && apt-get install -y git
git clone https://github.com/bashirshurie/OmniHR.git /srv/omnihr/app     # private repo: deploy key + SSH URL
bash /srv/omnihr/app/deploy/bootstrap.sh        # packages, Node 20, swap, UFW, user deploy, PostgreSQL, .env, systemd, nginx, cron
passwd deploy                                    # needed for general `sudo` as deploy (deploy-script commands are NOPASSWD)
su - deploy -c 'HEALTH_URL=http://omnihr.me/health/ bash /srv/omnihr/app/deploy/update.sh'
certbot --nginx -d omnihr.me -d www.omnihr.me --redirect --agree-tos -m <email> -n
certbot renew --dry-run
su - deploy -c 'cd /srv/omnihr/app/backend && set -a && . /srv/omnihr/.env && set +a && /srv/omnihr/venv/bin/python manage.py seed_demo'   # once
```

`bootstrap.sh` installs the nginx site only if `/etc/nginx/sites-available/omnihr` does not exist yet
(certbot edits it). To change it later, edit the server file by hand and keep `nginx/omnihr.conf` in step.

## Update (every release)

```powershell
ssh deploy@161.35.30.219 "bash /srv/omnihr/app/deploy/update.sh"
```

Order: `git pull --ff-only` → pip install → `check --deploy` → frontend build into `dist.new` → **DB backup** →
`migrate` → `createcachetable` → `collectstatic` → swap `dist.new` → `dist` → restart Gunicorn → `GET /health/` must be 200.
A failure before the restart leaves the running app and the live `dist/` as they were. It never runs `seed_demo` or `flush`.

## Logs

```bash
journalctl -u omnihr -f            # Django + Gunicorn (startup line: "Effective WORK_WEEK=...")
journalctl -t omnihr-backup        # nightly backups
sudo tail -f /var/log/nginx/error.log /var/log/nginx/access.log
```

## Backup / restore

```bash
bash /srv/omnihr/app/deploy/backup.sh                       # prints the dump path
bash /srv/omnihr/app/deploy/restore.sh <dump>               # into scratch DB omnihr_restore_test (safe)
bash /srv/omnihr/app/deploy/restore.sh <dump> omnihr        # LIVE DB: asks you to type "omnihr", stops/starts Gunicorn
sudo -u postgres dropdb omnihr_restore_test                 # after a drill
```

Cron (`/etc/cron.d/omnihr`) runs `backup.sh` daily at 02:30 EAT. Backups live on the droplet only — copy one off
the server (`scp deploy@161.35.30.219:/srv/omnihr/backups/<file> .`) before risky changes.

## Rollback

`update.sh` prints the previous commit and the pre-migrate backup when the health check fails.

```bash
DEPLOY_REF=<previous-commit> bash /srv/omnihr/app/deploy/update.sh   # redeploy older code (detached HEAD)
git -C /srv/omnihr/app checkout main                                  # later, to return to normal updates
```

Older code does not unapply newer migrations. If a migration damaged data, restore the backup taken just before
it into the live DB (`restore.sh <dump> omnihr`), then redeploy the matching commit.
