# OmniHR — instructions for Claude Code

OmniHR is an HR system (recruitment → onboarding → leave/attendance → payroll → reviews → offboarding)
built for the OmniTeckno full-stack assessment. Deadline: **Sat 28 Nov 2026, 16:00 EAT**.

## Source of truth

- **`docs/SPEC.md` (Engineering Spec v1.0) is the single source of truth.** Read the sections relevant to your
  task before writing code. Business rules are `BR-01…BR-36`, tests are `T-01…T-38`, features `F01…F12`.
- Do not change architecture, business rules, models or API shape on your own. If the spec is unclear or seems
  wrong, **stop and ask** — never guess. Changes go into the spec's Decision Log first.
- **D-08 (Approved):** work week Saturday–Thursday, Friday is the weekend, 8 h/day (`WORK_WEEK` default `SAT,SUN,MON,TUE,WED,THU`, configurable).

## Stack (pin exact versions in requirements.txt / package-lock.json once installed)

- Backend: Python 3.12, Django 5.2 LTS, Django REST Framework, djangorestframework-simplejwt (rotation + blacklist),
  django-filter, drf-spectacular, django-environ, argon2-cffi, psycopg 3, gunicorn.
- Tests: pytest, pytest-django, pytest-cov, factory_boy — **always against PostgreSQL, never SQLite**.
- Frontend: React 18 + Vite, React Router, TanStack Query, React Hook Form + Zod, Tailwind CSS, Recharts, axios.
- Database: PostgreSQL 16. Server: Ubuntu 24.04, Nginx, Gunicorn (systemd), certbot.

## Repository layout

```
backend/            Django project
  config/           settings/{base,dev,prod}.py, urls.py, wsgi.py
  apps/             core, organization, accounts, audit, recruitment, employees, leave, attendance, payroll,
                    performance (reviews), offboarding, reports
frontend/           React app (Vite)
  src/styles/brand.css      OmniTeckno brand tokens (already provided — do not change colors)
  src/assets/brand/         official logo files (already provided)
deploy/             nginx.conf, gunicorn.service, setup.sh
docs/               SPEC.md, prompts/, architecture, API examples
docker-compose.yml  local PostgreSQL only
```

## Backend conventions

- Business logic lives in `apps/<app>/services.py`, never in views or serializers. Views stay thin.
- Every status change goes through `core.transitions.transition(obj, to_status, actor)`: checks the allowed map,
  runs in `transaction.atomic`, writes an `AuditLog`. Status is never writable through PATCH.
- Status changes are `POST /api/v1/<resource>/<id>/<action>/`.
- Scoping: every ViewSet filters `get_queryset()` by role (own / team / own jobs). Out-of-scope object → **404**;
  role not allowed → **403** (BR-33).
- One error format everywhere (custom exception handler):
  `{"error": {"code": "...", "message": "...", "fields": {...}}}`. Business-rule errors raise a
  `BusinessRuleError(code, message, fields=None, status=409)`.
- Money: `Decimal`, `max_digits=12, decimal_places=2`, ROUND_HALF_UP. Calculations are pure functions in
  `calculations.py` with unit tests.
- Times stored in UTC; business dates in `Africa/Nairobi`.
- Every model: `created_at`, `updated_at`; `on_delete=PROTECT` for historical links.
- Never log or audit passwords, tokens or file contents (BR-36).

## Frontend conventions

- Colors only from `brand.css` tokens (map them into Tailwind theme). No hard-coded hex in components.
- Logo: `logo-on-dark.png` on navy surfaces (sidebar, login), `logo-on-light.png` on light surfaces.
- Access token in memory only; refresh token is an httpOnly cookie handled by the backend; send `X-CSRFToken`
  on refresh/logout.
- Every list: search, filters, pagination, empty state. Every form: field-level errors from `error.fields`.
  Destructive actions: confirm dialog. 403 → permission-denied page. Success → toast.
- Responsive: desktop, tablet, mobile (sidebar collapses to a drawer).

## Working rules (AI)

1. One clear task at a time (one slice step). Read the relevant spec sections and existing files first.
2. Small, reviewable changes. No unrelated refactors, no extra files "just in case".
3. Run the tests after every change and show the result. Never say "done" unless tests pass.
4. A feature is done only when it has: model + migration, service, API, permissions, validation, tests, UI,
   success/error states — and the human has verified it manually.
5. Commit messages: `feat(leave): enforce BR-19 balance check` — one purpose per commit.
6. Secrets only in `.env` (never committed); keep `.env.example` up to date.

## Commands (Windows PowerShell, local dev)

```
docker compose up -d                      # PostgreSQL on localhost:5432 (or native PostgreSQL 16)
cd backend; python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate; python manage.py seed_demo; python manage.py runserver
pytest --cov
cd frontend; npm install; npm run dev     # http://localhost:5173 (proxy /api → :8000)
```
