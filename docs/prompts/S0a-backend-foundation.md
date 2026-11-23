# Slice S0-a — Backend foundation

Read `CLAUDE.md` and these parts of `docs/SPEC.md` first: §1 (scope, assumptions), §3 BR-33/BR-34/BR-36,
§5 (User and AuditLog rows, the state-machine rule), §7 (RBAC + security checklist), §8 (API conventions),
§9 (test plan T-32…T-35, T-37).

Build ONLY the backend foundation. Do not create any HR models yet (no Job, Employee, Leave…).

## Scope

1. `docker-compose.yml` with PostgreSQL 16 only (db `omnihr`, user `omnihr`, password from `.env`), port 5432.
2. `backend/` Django 5.2 project `config` with `settings/base.py`, `dev.py`, `prod.py`, read from `.env`
   via django-environ. Create `.env.example`. `TIME_ZONE = "Africa/Nairobi"`, `USE_TZ = True`.
   Argon2 as first password hasher. `prod.py`: DEBUG False, secure cookies, HSTS, SSL redirect,
   `SECURE_PROXY_SSL_HEADER`, ALLOWED_HOSTS / CSRF_TRUSTED_ORIGINS from env.
3. `apps/core`: base `TimeStampedModel`; `BusinessRuleError`; custom DRF exception handler producing the single
   error format from SPEC §8 (validation errors → `fields`); default pagination (`page`, `page_size`, max 100);
   `transitions.transition(obj, to, actor, allowed_map)` helper that validates, saves and audits atomically;
   `GET /health/` returning `{"status":"ok","db":"ok"}` with a real DB ping.
4. `apps/accounts`: custom `User` (email login, `full_name`, `role` choices HR_ADMIN / HIRING_MANAGER /
   EMPLOYEE / PAYROLL_OFFICER, `must_change_password`). Role permission classes (`IsHRAdmin`, `HasRole(...)`).
   Endpoints under `/api/v1/`:
   - `POST auth/login/` → returns access token in body, sets refresh token as httpOnly cookie
     (Secure in prod, SameSite=Strict, path `/api/v1/auth/`), plus CSRF cookie.
   - `POST auth/refresh/` → reads refresh from cookie, requires `X-CSRFToken`, rotates + blacklists.
   - `POST auth/logout/` → blacklists refresh, clears cookie, requires `X-CSRFToken`.
   - `POST auth/change-password/` → clears `must_change_password`.
   - `GET me/` → id, email, full_name, role, must_change_password.
   - Login throttle 5/min per IP. While `must_change_password` is true, every endpoint except me,
     change-password and logout returns 403 `password_change_required`.
5. `apps/audit`: `AuditLog` model (actor, action, entity, entity_id, changes JSON, ip, created_at), append-only
   (no update/delete), and `GET audit-logs/` for HR Admin only (filter by entity, actor, date).
6. drf-spectacular: `/api/v1/schema/` and Swagger at `/api/v1/docs/`.
7. `manage.py seed_demo` (idempotent): 4 users, one per role, fictional names, password `Demo@12345`,
   `must_change_password=False`. Print the credentials table at the end.
8. Tests (pytest-django on PostgreSQL): T-32 login throttle, T-33 refresh after logout → 401,
   T-34 old refresh after rotation → 401, error format for a validation error, `/me` per role,
   `password_change_required` gate, audit-log access HR-only (others 403), health endpoint.

## Done when

- `docker compose up -d`, `migrate`, `seed_demo`, `runserver` work from a clean clone using only the README steps
  you add to `backend/README.md`.
- `pytest` is green and you show me the output.
- Swagger opens and lists the auth endpoints.

Stop after this slice, summarise what you built and what I should verify by hand. Do not start S0-b.
