# S6 — Production deploy to DigitalOcean (omnihr.me)

> Run in Claude Code (Plan mode first). Read `CLAUDE.md` and `docs/SPEC.md` before starting.
> **Do not commit or push.** The user commits. Stop at every ⛔ STOP and wait for the user.

## Target

| Item | Value |
|---|---|
| Server | DigitalOcean droplet `omnihr`, FRA1, Ubuntu 24.04, 1 GB RAM, IP `161.35.30.219` |
| Access | `ssh root@161.35.30.219` (SSH key already works from this Windows machine) |
| Domains | `omnihr.me` and `www.omnihr.me` (A/CNAME already point to the IP — verified) |
| Certbot email | `bashirom2021@gmail.com` |
| Public URL | `https://omnihr.me` |

Your shell is **Windows PowerShell**. Run remote commands as `ssh root@161.35.30.219 "<cmd>"` (or `ssh deploy@…` later). Avoid complex quoting over SSH: put logic in bash scripts inside `deploy/`, push them via git, and run the script on the server.

## Architecture (single droplet)

```
Internet → Nginx :80/:443 (TLS, Let's Encrypt)
            ├── /                → /srv/omnihr/app/frontend/dist  (SPA, try_files → /index.html)
            ├── /static/         → /srv/omnihr/static             (collectstatic)
            ├── /protected-media/ internal → /srv/omnihr/media    (X-Accel-Redirect, USE_X_ACCEL=True)
            └── /api/, /admin/, /health/ → unix:/run/omnihr/gunicorn.sock
Gunicorn (2 workers, systemd unit `omnihr`) → Django (config.settings.prod)
PostgreSQL 16 on localhost only, DB `omnihr`, role `omnihr` (NOT superuser)
```

Paths: code `/srv/omnihr/app` (git clone), venv `/srv/omnihr/venv`, env file `/srv/omnihr/.env` (chmod 600, owner deploy), backups `/srv/omnihr/backups`, logs via journald.

---

## Phase A — Local repo changes (no server access yet)

1. **Inspect first**: `backend/config/settings/`, existing `.env.example`, how `USE_X_ACCEL`, `NUM_PROXIES`, `LOGIN_THROTTLE_RATE`, `WORK_WEEK`, `PAYROLL_TAX_RATE`, media serving, refresh-cookie settings and `/health/` are wired; how the frontend picks its API base URL (must be same-origin `/api/v1` in prod). Report anything missing.
2. **`config/settings/prod.py`** (create or complete), everything from env:
   - `DEBUG=False`, `SECRET_KEY` required (fail loudly if missing), `ALLOWED_HOSTS=omnihr.me,www.omnihr.me`, `CSRF_TRUSTED_ORIGINS=https://omnihr.me,https://www.omnihr.me`.
   - `SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO','https')`, `SECURE_SSL_REDIRECT=True` (exempt `/health/` if needed), `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, refresh-token cookie `Secure=True`, `SameSite=Lax`, `SECURE_HSTS_SECONDS=31536000` **without** preload/subdomains, `SECURE_CONTENT_TYPE_NOSNIFF`, `X_FRAME_OPTIONS='DENY'`, `SECURE_REFERRER_POLICY='same-origin'`.
   - `STATIC_ROOT=/srv/omnihr/static`, `MEDIA_ROOT=/srv/omnihr/media`, `USE_X_ACCEL=True`, `NUM_PROXIES=1`, `LOGIN_THROTTLE_RATE=5/min`.
   - Logging to stdout (journald), level INFO; errors include traceback. Keep the startup line `Effective WORK_WEEK`.
   - Email stays simulated (same backend as now) — do not configure SMTP.
   - Existing dev/test settings must keep working; full test suite must still pass.
3. **`deploy/` folder** (all scripts `set -euo pipefail`, idempotent, safe to re-run):
   - `deploy/README.md` — short runbook (first install, update, backup/restore, logs, rollback).
   - `deploy/env.prod.example` — every prod variable with placeholders, no real secrets.
   - `deploy/bootstrap.sh` — run once as root: apt update/upgrade; packages (`nginx postgresql postgresql-contrib python3-venv python3-dev build-essential libpq-dev git ufw fail2ban certbot python3-certbot-nginx unattended-upgrades`); Node 20 LTS (NodeSource) for the frontend build; 2 GB swapfile (skip if present, `vm.swappiness=10`); UFW allow OpenSSH, 80, 443 then enable; create user `deploy` (sudo, copy root's `authorized_keys`); create dirs with correct owners; create PostgreSQL role/DB with a **generated** password (`openssl rand`) only if absent; generate `/srv/omnihr/.env` from the example with generated `SECRET_KEY` and DB password **only if the file does not exist** (never overwrite, never print secrets).
   - `deploy/nginx/omnihr.conf` — server block for both domains as above; `client_max_body_size 6M`; gzip for js/css/json/svg; long cache for `/assets/` (hashed), `no-cache` for `index.html`; `/protected-media/` `internal;`; proxy headers (`Host`, `X-Forwarded-For`, `X-Forwarded-Proto`, `X-Real-IP`); deny dotfiles.
   - `deploy/systemd/omnihr.service` — Gunicorn as user `deploy`, `EnvironmentFile=/srv/omnihr/.env`, `DJANGO_SETTINGS_MODULE=config.settings.prod`, 2 workers, `--timeout 60`, `RuntimeDirectory=omnihr`, socket `/run/omnihr/gunicorn.sock`, `Restart=always`, basic hardening (`NoNewPrivileges`, `PrivateTmp`, `ProtectSystem=full`).
   - `deploy/update.sh` — run as `deploy`: `git pull --ff-only`; pip install `-r requirements` in venv; `manage.py check --deploy` (fail → stop); **backup DB first** (call backup.sh; if backup fails → stop before migrate); `migrate --noinput`; `collectstatic --noinput`; frontend: `npm ci && npm run build` into a **temporary out dir**, then swap it into place atomically (`mv`) only if the build succeeded, so a failed build never leaves the live site half-built; `sudo systemctl restart omnihr`; curl `https://omnihr.me/health/` and fail loudly if not 200, printing the rollback hint (previous commit hash + latest backup file). Any failure before the restart leaves the running Gunicorn and the live `dist/` untouched. Never runs `seed_demo`, `flush` or any destructive command.
   - `deploy/backup.sh` — `pg_dump -Fc` to `/srv/omnihr/backups/omnihr-YYYYmmdd-HHMM.dump` (dir `chmod 700`, outside the git repo), keep newest 14. Plus a cron entry (daily 02:30 EAT) installed by bootstrap.
   - `deploy/restore.sh <dumpfile> [target_db]` — `pg_restore --clean --if-exists --no-owner` into `target_db` (default: a scratch DB `omnihr_restore_test`, **never** the live DB unless the user passes `omnihr` explicitly and confirms the prompt). Stops Gunicorn only when restoring into the live DB.
4. Add `.env`, `*.dump`, `frontend/dist/` to `.gitignore` if not already. Confirm `backend/.env` is not tracked.
5. Run the full backend test suite and `npm run build`. Report results.

⛔ **STOP** — show the file list and a short diff summary. User reviews, commits and pushes. Ask the user: **is the GitHub repo public or private?**

---

## Phase B — Server bootstrap

1. If the repo is **private**: on the server generate a read-only deploy key for user `deploy` (`ssh-keygen -t ed25519 -N ""`), print the **public** key only, and ⛔ **STOP** — the user adds it in GitHub → repo → Settings → Deploy keys (read-only). Then clone with the SSH URL. If public, clone over HTTPS.
2. Clone to `/srv/omnihr/app` (bootstrap needs the scripts, so: install git, clone, then run `deploy/bootstrap.sh`).
3. Create venv, install requirements, run `migrate`, `collectstatic`, build frontend, install systemd unit + nginx site (remove `default` site), `nginx -t`, start/enable services.
4. Verify over **HTTP** first: `curl -I http://omnihr.me/health/` → 200 (or a redirect you understand), `http://omnihr.me/` serves the SPA.
5. **HTTPS**: `certbot --nginx -d omnihr.me -d www.omnihr.me --redirect --agree-tos -m bashirom2021@gmail.com -n`. Confirm `certbot renew --dry-run` succeeds.
6. **Seed once**: `python manage.py seed_demo` (both tenants, demo users). Confirm it is idempotent or guarded; never part of update.sh.
6b. **Backup/restore drill**: run `backup.sh`, then `restore.sh <that dump>` into the scratch DB `omnihr_restore_test`; compare row counts of a few tables (companies, users, employees, leave requests, payroll runs) between live and scratch; drop the scratch DB. Report the counts.
7. Verify: `https://omnihr.me/health/` 200; login works; refresh cookie is `Secure; HttpOnly; Path=/api/v1/auth/`; a protected file download works through X-Accel; `http://` redirects to `https://`; `www` works; port 5432 is not reachable from outside (`Test-NetConnection 161.35.30.219 -Port 5432` from Windows must fail); `sudo ufw status`.

⛔ **STOP** — report results and ask the user to test in the browser.

---

## Phase C — SSH hardening (only after the user confirms)

1. Ask the user to open a **second** PowerShell window and confirm `ssh deploy@161.35.30.219` works and `sudo -v` works.
2. ⛔ **STOP** until the user says it works.
3. Then set in `/etc/ssh/sshd_config.d/99-omnihr.conf`: `PermitRootLogin no`, `PasswordAuthentication no`, `KbdInteractiveAuthentication no`; `sshd -t`; `systemctl reload ssh`. Keep the current session open and re-test `ssh deploy@…` before closing anything.
4. Enable fail2ban (sshd jail default) and unattended-upgrades (security only).

---

## Rules

- Never print, log, commit or paste secrets (`SECRET_KEY`, DB password, `.env` contents). Show `.env` keys only, not values.
- Never run destructive commands (`DROP`, `rm -rf` on data, `flush`) without explicit user approval.
- Do not change business logic, API shape or tests' expectations. Production-only config changes only.
- If something fails twice, stop and report rather than improvising.
- Update `docs/SPEC.md` decision log with **D-55** (deploy topology) and add a short "Deployment" section reference to `deploy/README.md`. Do not write the final README yet (docs slice).

## Final report

Live URL, what was installed, file list, how to update (`ssh deploy@161.35.30.219 "/srv/omnihr/app/deploy/update.sh"`), how to read logs (`journalctl -u omnihr -f`), backup location, anything skipped or risky.
