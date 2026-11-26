# OmniHR — Architecture

How OmniHR is deployed, how a request is authenticated, how the backend and frontend are organised, and how
the system is secured. Business rules and the data model are in [SPEC.md](SPEC.md); the ERD is in
[ERD.md](ERD.md).

## 1. Deployment

One DigitalOcean droplet (Frankfurt, Ubuntu 24.04, 1 vCPU / 1 GB RAM + 2 GB swap) serves
`https://omnihr.me` and `https://www.omnihr.me`.

```mermaid
flowchart LR
    B["Browser"] -->|"HTTPS 443 (HTTP 80 redirects)"| N["Nginx<br/>TLS: Let's Encrypt"]

    subgraph Droplet["Ubuntu 24.04 droplet"]
        N -->|"/ , /assets/"| SPA["SPA static files<br/>frontend/dist (index.html fallback)"]
        N -->|"/static/"| ST["collectstatic<br/>/srv/omnihr/static"]
        N -->|"/api/ , /health/ , Django admin path*"| G["Gunicorn<br/>systemd unit omnihr, 2 workers<br/>unix socket"]
        G --> D["Django + DRF<br/>config.settings.prod"]
        D -->|"localhost:5432"| P[("PostgreSQL 16<br/>role omnihr, not superuser")]
        D -.->|"X-Accel-Redirect"| PM["/protected-media/ (internal)<br/>/srv/omnihr/media (CVs)"]
        PM -.-> N
    end
```

\* The Django admin is not at `/admin/` — that prefix belongs to the SPA (`/admin/employees`, …). It is served
at a non-guessable path set by `DJANGO_ADMIN_URL` in the server `.env`; Nginx gets the matching `location` from a
snippet rendered from the same value (`deploy/admin-nginx.sh`).

| Path | Served by | Notes |
|---|---|---|
| `/`, client routes | Nginx → `frontend/dist/index.html` | `Cache-Control: no-cache`; security headers + CSP |
| `/assets/` | Nginx | Vite hashed bundles, cached 1 year, immutable |
| `/static/` | Nginx | Django collectstatic (admin, Swagger UI assets) |
| `/api/`, `/health/`, admin path | Nginx → Gunicorn → Django | `client_max_body_size 6M` (CVs ≤ 5 MB) |
| `/protected-media/` | Nginx, `internal` only | reachable only through Django's `X-Accel-Redirect` after an authorised CV download |
| dotfiles (`/.git`, `/.env`, …) | Nginx | denied (404) |

Same origin for SPA and API, so CORS is disabled in production and cookies are first-party. Operations:
[DEPLOYMENT.md](DEPLOYMENT.md) and [../deploy/README.md](../deploy/README.md).

## 2. Authentication

- **Access token** (JWT, 15 minutes) is returned in the login response body and kept **in memory only** (never
  localStorage). Every API call sends `Authorization: Bearer <access>`.
- **Refresh token** (1 day) is set by the server as a cookie: `HttpOnly; Secure; SameSite=Strict;
  Path=/api/v1/auth/`. JavaScript cannot read it and the browser sends it only to the auth endpoints.
- **CSRF:** refresh and logout are authenticated by the cookie, so they require the `X-CSRFToken` header to
  match the `csrftoken` cookie (double submit). Other endpoints use the Bearer token and need no CSRF token.
- **Rotation + blacklist:** every refresh returns a new refresh token and blacklists the old one; logout
  blacklists the current one; completing an offboarding blacklists all of that user's tokens.
- **Throttling:** login is limited per client IP (`LOGIN_THROTTLE_RATE`, 5/min in production) → 429.
- **Forced password change:** a user created from an accepted offer gets a temporary password and
  `must_change_password`; until it is changed every endpoint except `me/`, `auth/change-password/` and
  `auth/logout/` returns 403 `password_change_required`.

```mermaid
sequenceDiagram
    autonumber
    participant U as Browser (SPA)
    participant A as Django /api/v1

    U->>A: POST auth/login/ {email, password}
    A-->>U: 200 {access, user}<br/>Set-Cookie: refresh (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/auth/)<br/>Set-Cookie: csrftoken
    Note over U: access kept in memory only

    U->>A: GET employees/ — Authorization: Bearer access
    A-->>U: 200 {count, next, previous, results}

    Note over U,A: access expires (15 min) or page reload
    U->>A: GET employees/ — Bearer (expired)
    A-->>U: 401
    U->>A: POST auth/refresh/ — cookie refresh + X-CSRFToken
    A->>A: rotate: issue new refresh, blacklist old
    A-->>U: 200 {access, user} + Set-Cookie: new refresh
    U->>A: retry GET employees/ with new Bearer
    A-->>U: 200

    U->>A: POST auth/logout/ — cookie refresh + X-CSRFToken
    A->>A: blacklist refresh
    A-->>U: 204 + cookie cleared
    U->>A: POST auth/refresh/ (old cookie)
    A-->>U: 401 (blacklisted)
```

On a full page reload the SPA has no access token, so it calls `auth/refresh/` once to restore the session.
Concurrent 401s share a single refresh request (the refresh token rotates, so parallel refreshes would race).

## 3. Backend

### Apps

| App | Responsibility |
|---|---|
| `core` | Base models (`TimeStampedModel`, `TenantModel`), `transition()`, tenancy mixins, error handler, pagination, permissions, health check |
| `organization` | `Company` (the tenant) and `Department` |
| `accounts` | Custom `User` (email login, one role), JWT login / refresh / logout, change password, `me/`, user lookup, `seed_demo` |
| `audit` | Append-only `AuditLog` and the HR-only audit API |
| `recruitment` | Jobs, candidates, applications (CV upload), scores, interviews, offers, public careers API |
| `employees` | Employee records, onboarding tasks, `me/employee/` |
| `leave` | Leave types, public holidays, balances, ledger, requests, preview, work calendar |
| `attendance` | Clock in / out, corrections, timesheets |
| `payroll` | Periods, inputs, pure calculation functions, payslips, CSV export, lock triggers |
| `performance` | Reviews |
| `offboarding` | Offboarding with checklist; completion terminates the employee |
| `reports` | Live aggregations: summary, recruitment, headcount, leave, attendance, payroll |

### Layering

```
HTTP → ViewSet (thin: permissions, scoping, serializer) → services.py (business rules, transactions, row locks)
     → models (constraints) → PostgreSQL (check constraints, unique constraints, triggers)
```

- **Views are thin.** They pick the permission class for the action, scope the queryset and call a service.
  Business rules live in `apps/<app>/services.py`; money and day calculations are pure functions in
  `calculations.py` (`Decimal`, `ROUND_HALF_UP`) with unit tests.
- **Status changes** are `POST /api/v1/<resource>/<id>/<action>/` and always go through
  `core.transitions.transition(obj, to_status, actor)`: it checks the model's allowed-transition map, runs in
  `transaction.atomic`, saves, and writes an `AuditLog` entry — if the audit write fails, the status change is
  rolled back. `status` is read-only in every serializer.
- **Concurrency:** services that check and change a balance or a period lock the rows first
  (`select_for_update`), e.g. leave approval locks the balance rows, payroll actions lock the period row.

### Error format

One format for every error, produced by `apps.core.exceptions.exception_handler`:

```json
{
  "error": {
    "code": "insufficient_balance",
    "message": "Requested 77 days from the 2027 balance but only 21 are available.",
    "fields": { "end_date": ["Exceeds the available 2027 balance."] }
  }
}
```

Validation errors are 400 `validation_error` with per-field messages; business rules raise
`BusinessRuleError(code, message, fields, status=409)`; errors raised by the payroll triggers
(`payroll_locked: …`, `company_mismatch: …`) are mapped to 409 with the same codes. Full list of codes:
[API.md](API.md#error-codes).

### Multi-tenancy

Row-level tenancy (BR-37). `Company` is the tenant.

- Every business model extends **`TenantModel`**: a required, indexed `company` FK (`PROTECT`) plus
  timestamps. Per-company uniqueness includes `company` (e.g. `unique(company, employee_no)`).
- Every API view uses **`TenantScopedViewSetMixin`** (or `TenantScopedAPIViewMixin` for reports): the queryset
  is filtered to the user's company **first**, then role / ownership filters are layered on. Another company's
  record is simply not found → **404** (its existence is never revealed).
- `company` is set by the server on create and is read-only in serializers; FK ids sent by a client go through
  **`TenantPrimaryKeyRelatedField`**, so another company's id is a **400** field error.
- **Guard test** (`tests/test_tenancy.py`): walks every URL and fails if a view neither uses a tenant mixin nor
  declares `tenant_exempt = "<reason>"` on the class itself. Exempt views are the auth endpoints, `me/`, health,
  `calendar/` (returns only the server's work-week settings) and the public careers endpoints (scoped by
  company slug instead).
- Exceptions: `User.email` is globally unique (simple login); `AuditLog.company` is nullable (e.g. a failed
  login for an unknown email).

### Audit log

`AuditLog` records actor, action, entity, entity id, changed fields (`before` / `after`), client IP and time.
It is append-only: model `save()` on an existing row, `delete()` and QuerySet `update()` / `delete()` all raise.
Values of keys such as passwords, tokens and secrets are never stored, nor file contents (BR-36). HR Admin reads
it at HR admin › Audit log; application and interview timelines are built from it.

## 4. Frontend

- **Routing:** React Router with one route table. Every page is loaded with `React.lazy` (code splitting per
  page; Recharts loads only with the Reports page). Route guards read the same navigation config that builds
  the sidebar, so a role never sees a menu item it cannot open; a forbidden route shows the permission-denied
  page.
- **Server state:** TanStack Query. Queries retry only network / 5xx errors (twice); 4xx answers are final;
  mutations never retry.
- **Forms:** React Hook Form + Zod schemas (kept in their own modules and unit-tested). Server `error.fields`
  are mapped onto the matching form fields; `error.message` becomes a toast.
- **Auth client:** an axios instance adds the Bearer token, refreshes once on 401 and retries; if the refresh
  is refused the user returns to login. `403 password_change_required` sends the user to the change-password
  page.
- **Outage behaviour:** network errors, 5xx and 429 are treated as transient. During a brief outage (e.g. a
  server restart) the session is kept and a clear "server unreachable / unavailable" or "too many attempts,
  retry in N s" message is shown instead of logging the user out.
- **Brand:** colours come only from tokens in `src/styles/brand.css`, mapped into the Tailwind theme (no hex
  in components); chart colours come from a validated categorical palette in the same file. The light logo is
  used on light surfaces, the dark-surface logo on the navy sidebar and login.
- **Lists and states:** every list has search, filters, pagination and an empty state; destructive actions
  ask for confirmation; the layout is responsive (the sidebar becomes a drawer on small screens).

## 5. Security summary

| Area | Protection |
|---|---|
| Passwords | Argon2 hashing + Django password validators; temporary passwords must be changed at first login |
| Tokens | Access token in memory (15 min); refresh token in an `HttpOnly; Secure; SameSite=Strict` cookie scoped to `/api/v1/auth/` (1 day); rotation + blacklist; logout and offboarding revoke |
| CSRF | Double-submit `X-CSRFToken` on the cookie-authenticated refresh / logout; all other endpoints use Bearer tokens |
| Brute force | Login throttle per IP (5/min) and public applications throttle (10/hour per IP) → 429 |
| Authorisation | Three layers: tenant (company first) → role (DRF permission class per action → **403**) → object scope (`get_queryset` own / team / own jobs → **404**) |
| Tenant isolation | `TenantModel`, scoped viewsets, tenant-checked FK fields, guard test, Horizon vs OmniTeckno tests |
| Input | Serializers + model and database constraints; ORM only (raw SQL only in the payroll trigger migration); React escapes output (no `dangerouslySetInnerHTML`) |
| File uploads | CV must be a real PDF (magic bytes), ≤ 5 MB, saved under a random UUID name in a private `MEDIA_ROOT`; downloads go through an authorised view that answers with `X-Accel-Redirect` to an `internal` Nginx location |
| Transport and headers | HTTPS only (HTTP → HTTPS redirect), HSTS 1 year (without `includeSubDomains` / `preload`), secure cookies, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, a basic Content-Security-Policy on SPA and static responses (Nginx) |
| Production settings | `DEBUG=False`, explicit `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`, CORS off (same origin), `manage.py check --deploy` on every deploy, secrets only in `/srv/omnihr/.env` (chmod 600) |
| Audit | Every transition and important change is audited; no passwords, tokens or file contents |
| Server | SSH key-only login, root login disabled, UFW allows only 22 / 80 / 443, fail2ban (sshd jail), unattended security upgrades, PostgreSQL listens on localhost only with a non-superuser role, Gunicorn runs as an unprivileged user with systemd hardening (`NoNewPrivileges`, `PrivateTmp`, `ProtectSystem=full`), passwordless sudo limited to `systemctl restart omnihr` |
