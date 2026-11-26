# OmniHR backend

Django 5.2 + Django REST Framework API for OmniHR. The engineering spec is in [`../docs/SPEC.md`](../docs/SPEC.md).

## Requirements

- Python 3.12
- PostgreSQL 16, from **one** of:
  - **Option A: Docker:** `docker compose` (uses `../docker-compose.yml`)
  - **Option B: native PostgreSQL 16** installed on your machine

Tests always run against PostgreSQL, never SQLite.

## 1. Configure the environment

```powershell
cd backend
copy .env.example .env        # macOS/Linux: cp .env.example .env
```

Edit `.env`: set `SECRET_KEY` to a long random string and `POSTGRES_PASSWORD` to a password of your choice.
`.env` is gitignored. Never commit it.

## 2. Start PostgreSQL

### Option A: Docker

From the repository root (Docker reads `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` from `backend/.env`):

```powershell
docker compose up -d
docker compose ps             # wait until "db" is healthy
```

### Option B: native PostgreSQL 16

Create a non-superuser role and database that match `.env`. The role needs `CREATEDB` so the test
runner can create its `test_omnihr` database:

```sql
-- psql -U postgres
CREATE ROLE omnihr WITH LOGIN PASSWORD 'your-password-from-.env' CREATEDB;
CREATE DATABASE omnihr OWNER omnihr;
```

Leave `POSTGRES_HOST=localhost` and `POSTGRES_PORT=5432` unless your server runs elsewhere.

## 3. Install, migrate, seed, run

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate              # also creates the cache table used by throttling
python manage.py seed_demo            # idempotent; existing users keep their password
python manage.py runserver            # http://localhost:8000
```

### Demo users (fictional; password `Demo@12345`)

| Company           | Role            | Email                |
| ----------------- | --------------- | -------------------- |
| OmniTeckno        | HR Admin        | hr@omnihr.demo       |
| OmniTeckno        | Hiring Manager  | manager@omnihr.demo  |
| OmniTeckno        | Hiring Manager  | manager2@omnihr.demo |
| OmniTeckno        | Employee        | employee@omnihr.demo |
| OmniTeckno        | Payroll Officer | payroll@omnihr.demo  |
| Horizon Logistics | HR Admin        | hr@horizon.demo      |

Re-running `seed_demo` is safe: it creates missing companies/users and resets their name, role,
company and active flag, but an **existing user keeps their password** (status `exists`). To put
every demo user back to `Demo@12345`, run:

```
python manage.py seed_demo --reset-passwords   # status: "password reset"
```

Horizon Logistics exists to demonstrate tenant isolation (BR-37): its users never see
OmniTeckno data.

The seed also creates fictional recruitment data: OmniTeckno has 3 departments, 6 jobs split
between `manager` and `manager2` (so each Hiring Manager only sees their own, BR-33), 20
candidates and 30 applications with small dummy PDF CVs; Horizon has 1 open job and 2
applications. Existing records are never overwritten. CVs are stored privately under
`MEDIA_ROOT/cvs/` and are only downloadable through `GET /api/v1/applications/{id}/cv/`.

## 4. Useful URLs

| URL                                       | What                                       |
| ----------------------------------------- | ------------------------------------------ |
| http://localhost:8000/health/             | `{"status":"ok","db":"ok"}` (real DB ping) |
| http://localhost:8000/api/v1/docs/        | Swagger UI                                 |
| http://localhost:8000/api/v1/schema/      | OpenAPI schema                             |
| http://localhost:8000/django-admin/       | Django admin (needs `is_staff`; path = `DJANGO_ADMIN_URL`, D-56) |

To try authenticated endpoints in Swagger, call `POST /api/v1/auth/login/`, copy `access`, click
**Authorize** and paste the token.

## 5. Tests

```powershell
pytest                # uses config.settings.test (see pytest.ini); coverage report included
```

## Settings

| Module                 | Used by                     | Notes                                                                  |
| ---------------------- | --------------------------- | ---------------------------------------------------------------------- |
| `config.settings.dev`  | `manage.py` (default)       | DEBUG on, CORS for `http://localhost:5173` only                        |
| `config.settings.prod` | `wsgi.py` (Gunicorn)        | DEBUG off, HTTPS redirect, HSTS, secure cookies, hosts/origins from env |
| `config.settings.test` | `pytest`                    | Adds the test-only app `tests.testapp`, LocMem cache, fast hasher      |

Key environment variables are documented in `.env.example`. `NUM_PROXIES` is the number of reverse proxies
in front of Django. It defaults to `1` (Nginx), and the client IP for throttling and audit logs is then read from
`X-Forwarded-For`. If Django is ever exposed directly with no proxy, set `NUM_PROXIES=0`. Otherwise
clients could spoof their IP.

## Auth in short (D-04, BR-34)

- `POST /api/v1/auth/login/` returns `{access, user}`. The refresh token is set as an httpOnly,
  SameSite=Strict cookie on path `/api/v1/auth/`, and a `csrftoken` cookie is set as well. Limited to 5 requests/min per client IP.
- `GET /api/v1/auth/csrf/` sets the `csrftoken` cookie (readable by JavaScript).
- `POST /api/v1/auth/refresh/` and `POST /api/v1/auth/logout/` use the cookie and require the
  `X-CSRFToken` header. Refresh tokens are rotated, and the old token is blacklisted.
- `POST /api/v1/auth/change-password/` clears `must_change_password`, logs out all other sessions and
  returns a new token pair.
- While `must_change_password` is true, every endpoint except `me/`, `auth/change-password/` and
  `auth/logout/` returns `403 password_change_required`.

All errors use one format: `{"error": {"code": "...", "message": "...", "fields": {...}}}`.
