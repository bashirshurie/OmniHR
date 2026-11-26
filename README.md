# OmniHR

OmniHR is a multi-tenant HR system that covers the whole employee lifecycle: job requisitions and a public
careers site, applicant tracking, scoring, interviews and offers, onboarding, employee profiles, leave and
attendance, payroll, performance reviews, offboarding, reports and a full audit trail. It is a React single-page
app on a Django REST API and PostgreSQL, deployed on one Linux server behind Nginx with HTTPS.

**Live:** <https://omnihr.me> · **API docs (Swagger):** <https://omnihr.me/api/v1/docs/>

> **Try it.** Password for every demo account: `Demo@12345`
>
> | Role | Email |
> |---|---|
> | HR Admin | `hr@omnihr.demo` |
> | Hiring Manager | `manager@omnihr.demo` |
> | Payroll Officer | `payroll@omnihr.demo` |
> | Employee | `employee@omnihr.demo` |
>
> Public careers site (no login): <https://omnihr.me/careers/omniteckno>

## Screenshots

| | | |
|---|---|---|
| ![Careers](docs/screenshots/01-careers.png) | ![ATS pipeline](docs/screenshots/03-ats-pipeline.png) | ![Interview board](docs/screenshots/05-interview-board.png) |
| ![HR dashboard](docs/screenshots/08-hr-dashboard.png) | ![Payroll period](docs/screenshots/11-payroll-period.png) | ![Reports](docs/screenshots/13-reports.png) |

The full set (15 screens) is listed in [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md).

## Features

| ID | Feature | What it does | Main screen | Role(s) |
|---|---|---|---|---|
| F01 | Job requisitions | Hiring Manager drafts and submits a job; HR Admin approves or rejects (with a reason); approved jobs open on the careers site and close automatically when headcount is filled | ATS › Requisitions | HM creates, HR approves |
| F02 | Career applications | Public careers site per company; candidates apply with a PDF CV (checked by content, ≤ 5 MB, stored privately) | Careers, ATS › Pipeline | Public, HR, HM |
| F03 | Candidate scoring | Each scorer rates skills, experience and culture 1–5; the candidate average updates | ATS › Candidate | HR, HM |
| F04 | Interview scheduling | Schedule, reschedule, complete (with feedback and rating), mark no-show or cancel; interviewer double-booking is refused | Interview board | HR, HM |
| F05 | Offer letters | Offer draft → HR approval → send → accept / decline; printable offer letter; accepting creates the employee | ATS › Offers | HR (HM read) |
| F06 | Onboarding checklist | Six tasks per new hire, owned by HR, the manager or the employee; employee becomes `active` when all required tasks are done; HR can reopen a task | HR admin › Onboarding, Self-service | HR, HM, Employee |
| F07 | Employee profiles | Searchable employee directory; HR edits job data and salary; employees edit their own phone and address | HR admin › Employees, Self-service | HR, HM (team), Employee (self) |
| F08 | Leave requests | Working-day count (weekends and public holidays excluded), per-year balances with a ledger, approval by manager or HR, cancellation | Self-service › Leave, HR admin › Approvals | Employee, HM, HR |
| F09 | Attendance & timesheets | Clock in / out, monthly timesheet, HR corrections with a reason | Self-service › Attendance, HR admin › Timesheets | Employee, HM, HR |
| F10 | Payroll | Generate a month, edit draft inputs, submit, HR approve or return; approved periods are locked; payslips and CSV export | Payroll periods, Self-service › Payslips | Payroll Officer, HR |
| F11 | Performance reviews | Manager or HR writes a review (four 1–5 ratings), submits it; the employee acknowledges with a comment | HR admin › Reviews, Self-service | HM, HR, Employee |
| F12 | Offboarding | Initiate with a last day, work through a checklist, complete → employee terminated and locked out; records are kept | HR admin › Offboarding | HR, HM |

Cross-cutting: authentication, RBAC and tenant isolation (X01), live reports (X02), audit log (X03).

## Roles

| Role | Can do |
|---|---|
| **HR Admin** | Everything in their company: approve / reject / close jobs; all applications, interviews and offers (create, approve, send, record accept / decline); create and edit employees; all onboarding tasks; approve leave; correct attendance; approve or return payroll; all reviews; complete or cancel offboarding; all reports; the audit log; settings (departments, leave types, public holidays). |
| **Hiring Manager** | Own jobs only: create, edit while draft, submit, revise after rejection. Applications and scores of own jobs; interviews of own jobs or where they are the interviewer; read offers of own jobs. Their team: read profiles, onboarding, timesheets; approve / reject team leave; create and submit team reviews; initiate team offboarding. Summary and team reports. |
| **Payroll Officer** | Generate payroll, edit draft inputs, recalculate, submit (cannot approve — separation of duties). Read employees (payroll fields), leave, attendance and offboarding. Summary and payroll reports. |
| **Employee** | Self-service: own profile (edit phone / address), own onboarding tasks, leave requests and cancellations, clock in / out, own payslips (approved periods only), acknowledge own reviews. No reports. |

Every role is also an employee and has the self-service menu. Out-of-scope records answer **404**; actions the
role may not perform answer **403**. Full matrix: [docs/SPEC.md](docs/SPEC.md) §7.

## The 7-step workflow

This is the path the demo video follows. Accounts are from [Test credentials](#test-credentials).

| # | Step | Screen | Role / account |
|---|---|---|---|
| 1 | **Job requisition.** Create a job, submit it for approval; HR approves → `open` | ATS › Requisitions | Hiring Manager `manager@omnihr.demo` creates and submits; HR Admin `hr@omnihr.demo` approves |
| 2 | **Apply.** Open the careers site, pick the job, apply with a PDF CV → application `applied` | Careers (public, no login) | Candidate (anonymous) |
| 3 | **Screen, score, interview.** Move the application to screening, score it, schedule (or reschedule) an interview, complete it with feedback | ATS › Pipeline › candidate, Interview board | Hiring Manager or HR Admin |
| 4 | **Offer.** Create the offer, submit, approve, send, record the candidate's acceptance → application `hired`, employee created with a temporary password | ATS › Offers | HR Admin |
| 5 | **Onboarding.** New employee signs in, must change the password; tasks are completed → employee `active` | Self-service › Onboarding, HR admin › Onboarding | New employee, HR Admin, Hiring Manager |
| 6 | **Leave & attendance.** Request leave (balance checked, working days counted), manager approves; clock in / out | Self-service › Leave / Attendance, HR admin › Approvals | Employee, Hiring Manager |
| 7 | **Payroll.** Generate the month, review inputs, submit; HR approves → locked; employee opens the payslip | Payroll periods, Self-service › Payslips | Payroll Officer `payroll@omnihr.demo`, HR Admin, Employee |

The integration test **T-38** runs exactly these seven steps through the API (then a review, reports and
offboarding on the same data). A step-by-step manual script for the live site is in
[docs/TESTING.md](docs/TESTING.md#manual-test-script-live-site).

## Key business rules

The three rules set by the challenge, and every layer that enforces them:

| Rule | How it is enforced | Tests |
|---|---|---|
| **Hiring requires approval (BR-01, BR-02).** A job appears on the careers site and accepts applications only when HR Admin has approved it (`open`) and today (Africa/Nairobi) is on or before its closing date. | **Permission:** `approve` / `reject` / `close` are HR Admin only → 403. **State machine:** `draft → pending_approval → open` goes through `core.transitions.transition()` (allowed map, transaction, audit entry); status is never writable by PATCH. **Service:** the public job list and `apply_to_job` accept only `open` jobs within the closing date → 409 `job_not_open`. | T-01, T-02, T-38 |
| **Leave balance never goes below zero (BR-19).** Available = entitled − used − pending, per calendar year. | **Service:** checked at submit and again at approve, with the balance row locked (`SELECT … FOR UPDATE`) → 409 `insufficient_balance`; a request that crosses 31 Dec is split and checked per year. **Database:** check constraints `leavebalance_non_negative` and `leavebalance_within_entitled` (used ≤ entitled − pending). **Ledger:** every balance change writes a `LeaveLedger` entry. | T-19, T-20 (concurrent approvals and submits: exactly one succeeds) |
| **Payroll is locked after approval (BR-29).** An approved period and its inputs cannot be changed or deleted by any path. | **Service:** edits allowed only in `draft` → 409 `payroll_locked` on approved periods. **Model / QuerySet:** `save()`, `delete()`, bulk `update()` and `delete()` refuse approved rows. **Admin:** read-only, no delete. **Database:** PostgreSQL triggers on `payroll_payrollperiod` and `payroll_payrollinput` reject UPDATE / DELETE (and INSERT into an approved period), so even raw SQL fails. The API maps the trigger error to 409 `payroll_locked`. Separation of duties: the preparer cannot approve (BR-30, 403). | T-26, T-27, T-28 |

All 39 business rules (BR-01…BR-39) with their error codes are listed in [docs/SPEC.md](docs/SPEC.md) §3.

## Test credentials

Password for every account: **`Demo@12345`** (fictional people and data).

| Email | Name | Role | Company |
|---|---|---|---|
| `hr@omnihr.demo` | Amina Warsame | HR Admin | OmniTeckno |
| `manager@omnihr.demo` | Daniel Otieno | Hiring Manager (Engineering) | OmniTeckno |
| `manager2@omnihr.demo` | Mercy Achieng | Hiring Manager (Operations) | OmniTeckno |
| `payroll@omnihr.demo` | Hassan Abdi | Payroll Officer | OmniTeckno |
| `employee@omnihr.demo` | Faith Njeri | Employee (reports to Daniel) | OmniTeckno |
| `lucy@omnihr.demo` | Lucy Chebet | Employee (Finance) | OmniTeckno |
| `amani@omnihr.demo` | Amani Juma | Employee (Operations) | OmniTeckno |
| `brian@omnihr.demo` | Brian Kiprop | Employee (Engineering) | OmniTeckno |
| `peter@omnihr.demo` | Peter Wekesa | Employee, serving notice (last day 15 Dec 2026) | OmniTeckno |
| `zainab@omnihr.demo` | Zainab Hussein | Employee, still onboarding | OmniTeckno |
| `hr@horizon.demo` | Grace Mutua | HR Admin | Horizon Logistics |
| `employee@horizon.demo` | Juma Omondi | Employee | Horizon Logistics |

`samuel.former@omnihr.demo` (Samuel Mwangi) is a former employee whose offboarding is complete. The account is
inactive and **cannot log in, by design** (BR-32); his records remain visible to HR.

**Two tenants.** OmniTeckno is the main demo company. Horizon Logistics exists to prove tenant isolation: every
record belongs to one company and users only ever see their own company's data. **Isolation check:** log in as
`hr@horizon.demo` — the dashboard, employees, jobs, payroll and audit log show only Horizon data, and opening an
OmniTeckno URL (for example an OmniTeckno employee's page) returns "not found".

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 6, React Router 7, TanStack Query 5, React Hook Form + Zod, Tailwind CSS 4, Recharts, axios |
| Backend | Python 3.12, Django 5.2 LTS, Django REST Framework, simplejwt (rotation + blacklist), django-filter, drf-spectacular (OpenAPI), argon2 |
| Database | PostgreSQL 16 (constraints, row locks, payroll lock triggers) |
| Server | Ubuntu 24.04 on a DigitalOcean droplet (Frankfurt, 1 vCPU / 1 GB + 2 GB swap), Nginx, Gunicorn (systemd), Let's Encrypt |
| Tests | pytest, pytest-django, pytest-cov, factory_boy (always on PostgreSQL); Vitest + Testing Library |

## Architecture

One server: Nginx terminates TLS, serves the built SPA and proxies `/api/` to Gunicorn over a unix socket;
Django talks to PostgreSQL on localhost. Same origin, so CORS is off in production. The access token lives in
memory, the refresh token in an HttpOnly cookie. Business logic lives in per-app service modules; every status
change goes through one `transition()` function that checks the allowed map and writes an audit entry; every
query is scoped to the user's company.

Diagrams and details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · data model: [docs/ERD.md](docs/ERD.md).

## Run locally

**Prerequisites:** Python 3.12, Node.js 20 LTS (the server builds with 20; newer versions also work), PostgreSQL
16 — either Docker (`docker compose`, uses `docker-compose.yml`) or a native install.

### Windows (PowerShell)

```powershell
git clone https://github.com/bashirshurie/OmniHR.git
cd OmniHR\backend
copy .env.example .env          # then set SECRET_KEY and POSTGRES_PASSWORD in .env
cd ..; docker compose up -d     # PostgreSQL 16 on localhost:5432 (or create the DB natively, see below)
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver      # http://localhost:8000
```

In a second terminal:

```powershell
cd OmniHR\frontend
npm ci
npm run dev                     # http://localhost:5173 (proxies /api to :8000)
```

### Linux / macOS

```bash
git clone https://github.com/bashirshurie/OmniHR.git
cd OmniHR/backend
cp .env.example .env            # then set SECRET_KEY and POSTGRES_PASSWORD in .env
(cd .. && docker compose up -d) # or create the DB natively, see below
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver      # http://localhost:8000

# second terminal
cd OmniHR/frontend
npm ci
npm run dev                     # http://localhost:5173
```

**Native PostgreSQL instead of Docker** — create a non-superuser role and database matching `.env` (the role
needs `CREATEDB` so the test runner can create `test_omnihr`):

```sql
-- psql -U postgres
CREATE ROLE omnihr WITH LOGIN PASSWORD 'your-password-from-.env' CREATEDB;
CREATE DATABASE omnihr OWNER omnihr;
```

`seed_demo` is idempotent. Local URLs: Swagger <http://localhost:8000/api/v1/docs/>, health
<http://localhost:8000/health/>, Django admin <http://localhost:8000/django-admin/>. More in
[backend/README.md](backend/README.md).

## Tests

| Suite | Command | Result (26 Nov 2026) |
|---|---|---|
| Backend | `cd backend; pytest` (coverage is on by default via `pytest.ini`; `pytest --cov` is equivalent) | **673 passed**, **99 %** line coverage of `apps/` and `config/` |
| Frontend | `cd frontend; npm test` (Vitest) | **60 passed** in 6 files |

Backend tests always run on PostgreSQL (constraints, row locks and triggers do not exist in SQLite). They
cover each business rule with an error code, role × action permissions (403) and object / tenant isolation
(404), concurrency (two approvals racing for the same balance), and the payroll triggers via raw SQL.
**T-38** is one long integration test of the 7-step workflow — job → application → interview → offer →
employee and onboarding → leave and attendance → payroll — followed by a review, reports and offboarding on
the same data. Frontend tests cover the API error helpers, route guards, navigation, form schemas, chart
colours and the reschedule dialog.

Test-ID map and manual script: [docs/TESTING.md](docs/TESTING.md).

## Project structure

```
OmniHR/
├── backend/            Django project
│   ├── config/         settings (base, dev, prod, test), urls, wsgi
│   ├── apps/           core, organization, accounts, audit, recruitment, employees, leave,
│   │                   attendance, payroll, performance, offboarding, reports
│   └── tests/          pytest suite (one file per area + T-38 integration)
├── frontend/           React app (Vite)
│   └── src/            api, auth, components, config, features, hooks, pages, styles
├── deploy/             bootstrap.sh, update.sh, backup.sh, restore.sh, nginx/, systemd/
├── docs/               SPEC.md and the documents below
└── docker-compose.yml  local PostgreSQL only
```

## Documentation

| Document | Contents |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | Engineering spec: scope, requirements matrix, business rules, data model, formulas, RBAC, API conventions, test plan, decision log |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Deployment and auth diagrams, backend layering, frontend, security |
| [docs/ERD.md](docs/ERD.md) | Entity-relationship diagrams and constraints per app |
| [docs/API.md](docs/API.md) | Auth flow, conventions, error codes, endpoint index, worked examples |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Reproducing the production server |
| [deploy/README.md](deploy/README.md) | Short operations runbook (update, logs, backup, rollback) |
| [docs/TESTING.md](docs/TESTING.md) | Running tests, T-01…T-42 map, manual test script |
| [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md) | Screenshot list |
| [backend/README.md](backend/README.md) | Backend setup details |

## Known limitations

*Payroll*
1. Income tax is a single flat rate (configurable via `PAYROLL_TAX_RATE`, default 5%); progressive tax brackets are not supported.
2. Tax withheld is not tracked through to remittance to the tax authority.
3. Overtime on rest days and public holidays uses the same 1.5× rate as weekday overtime.
4. Payslips and reports are saved as PDF through the browser's print dialog; there is no server-generated PDF download.

*HR workflow*
5. Performance reviews have no formal appeal: employees can add a comment when acknowledging, but cannot contest the rating.
6. When a company has a single HR Admin, that person's own leave cannot be approved by anyone else (a second HR Admin is needed).
7. Offers have no maker-checker step: the same HR Admin can prepare and approve an offer.
8. There is no self-service "forgot password" / OTP flow; HR issues a temporary password that must be changed at first login.
9. There are no in-app notifications; emails are simulated (written to the outbox/console, not sent).

*Deployment & operations*
10. Single server (1 vCPU / 1 GB DigitalOcean droplet); no high availability or load balancing.
11. Nightly database backups are stored on the same server; there is no off-site copy.
12. Demo accounts share a published password and the live demo data is not reset automatically.
13. Frontend tests cover helpers, guards and form validation only; there are no end-to-end browser tests (backend: full pytest suite with high coverage).

---

Bashir — built for OmniTeckno Challenge 12.
