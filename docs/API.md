# OmniHR — REST API

The complete, always-current contract is the OpenAPI schema generated from the code:

- **Swagger UI:** <https://omnihr.me/api/v1/docs/> (enabled in production; locally
  <http://localhost:8000/api/v1/docs/>)
- **OpenAPI schema:** <https://omnihr.me/api/v1/schema/>

To call protected endpoints from Swagger: run `POST /api/v1/auth/login/`, copy `access`, click **Authorize**
and paste the token. This page summarises conventions and gives worked examples; the JSON below was captured
from the real API with the demo data.

## Conventions

| Item | Convention |
|---|---|
| Base URL | `https://omnihr.me/api/v1/` (local: `http://localhost:8000/api/v1/`) |
| Format | JSON, `snake_case`; dates `YYYY-MM-DD`, timestamps ISO 8601 with offset (Africa/Nairobi, `+03:00`); money as decimal strings (`"1300.00"`) |
| Auth | `Authorization: Bearer <access>` on every endpoint except login / refresh / logout / csrf, the public careers endpoints and `/health/` |
| Status changes | `POST /<resource>/<id>/<action>/` (e.g. `jobs/12/approve/`); `status` is never writable via PATCH |
| Pagination | `?page=1&page_size=20` (max 100) → `{"count", "next", "previous", "results"}` |
| Search | `?search=` (e.g. job title, employee name / number, candidate name) |
| Filters | field filters such as `?status=open&department=3`; date ranges on some lists (e.g. `applications/?created_from=2026-11-01`); see each endpoint in Swagger |
| Ordering | `?ordering=-created_at` (allowed fields per endpoint) |
| Tenancy | Everything is scoped to the caller's company; `company` is never accepted from the request body |

Paginated list example (`GET jobs/?status=open&page_size=1`, shortened):

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "title": "Backend Engineer (Django)",
      "department": 1,
      "department_name": "Engineering",
      "hiring_manager": 2,
      "hiring_manager_name": "Daniel Otieno",
      "headcount": 2,
      "salary_min": "1800.00",
      "salary_max": "2600.00",
      "closes_on": "2026-12-24",
      "status": "open",
      "applications_count": 14,
      "pipeline": { "applied": 5, "screening": 4, "interview": 3, "offered": 0, "hired": 0, "rejected": 2, "withdrawn": 0 }
    }
  ]
}
```

## Authentication

Access token (15 min) in the response body, kept in memory by the SPA. Refresh token (1 day) in an
`HttpOnly; Secure; SameSite=Strict` cookie with `Path=/api/v1/auth/`. Refresh and logout use that cookie and
need the `X-CSRFToken` header (value of the `csrftoken` cookie). Over HTTPS Django also checks the request's
`Origin` (or `Referer`), so command-line clients must send `Origin: https://omnihr.me`. Details:
[ARCHITECTURE.md](ARCHITECTURE.md#2-authentication).

```bash
BASE=https://omnihr.me/api/v1

# 1. Login — stores the refresh + csrftoken cookies in jar.txt; access token is in the body
curl -s -c jar.txt -X POST $BASE/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"hr@omnihr.demo","password":"Demo@12345"}'
```

```json
{
  "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9…",
  "user": {
    "id": 1,
    "email": "hr@omnihr.demo",
    "full_name": "Amina Warsame",
    "role": "HR_ADMIN",
    "must_change_password": false,
    "company": { "id": 1, "name": "OmniTeckno", "slug": "omniteckno" },
    "employee_id": 1
  }
}
```

```bash
# 2. Call the API with the access token
ACCESS=<access from step 1>
curl -s "$BASE/employees/?search=faith" -H "Authorization: Bearer $ACCESS"

# 3. Refresh — cookie + X-CSRFToken + Origin; returns a new access token and rotates the refresh cookie
CSRF=$(awk '$6=="csrftoken"{print $7}' jar.txt)
curl -s -b jar.txt -c jar.txt -X POST $BASE/auth/refresh/ \
  -H "X-CSRFToken: $CSRF" -H "Origin: https://omnihr.me"

# 4. Logout — blacklists the refresh token, clears the cookie (204)
curl -s -b jar.txt -c jar.txt -X POST $BASE/auth/logout/ \
  -H "X-CSRFToken: $CSRF" -H "Origin: https://omnihr.me"
```

Without the CSRF header or the `Origin` the refresh is refused:

```json
{ "error": { "code": "csrf_failed", "message": "CSRF check failed: Referer checking failed - no Referer.", "fields": {} } }
```

Login is throttled to 5 attempts per minute per IP (429 `throttled`). A refresh token that was rotated or
logged out answers 401. While `must_change_password` is set (new hires), every endpoint except `me/`,
`auth/change-password/` and `auth/logout/` answers 403 `password_change_required`.

## Errors

Every error has the same shape:

```json
{ "error": { "code": "…", "message": "Human-readable text.", "fields": { "field_name": ["…"] } } }
```

| HTTP | Meaning |
|---|---|
| 400 | Validation: `validation_error` with per-field messages; also `invalid_file`, `negative_net` |
| 401 | Not authenticated, or token invalid / expired / blacklisted |
| 403 | Role not allowed for this action (`forbidden`), `password_change_required`, `csrf_failed` |
| 404 | Does not exist, **or** outside the caller's scope (another employee's record, another manager's job, another company) — existence is never revealed |
| 409 | Business rule violated (codes below) |
| 429 | Throttled (login 5/min, public applications 10/hour per IP) |

### Error codes

| Code | HTTP | Raised when |
|---|---|---|
| `validation_error` | 400 | Field validation failed (incl. cross-tenant FK ids, BR-37) |
| `invalid_file` | 400 | CV is not a real PDF or is over 5 MB (BR-06) |
| `negative_net` | 400 | Payroll recalculation would give a net below zero |
| `not_authenticated`, `token_not_valid`, `invalid_credentials` | 401 | Missing / bad token, wrong login |
| `forbidden` | 403 | Role or actor not allowed (e.g. HM approves a job, payroll preparer approves, self-approval of leave) |
| `password_change_required` | 403 | Temporary password not yet changed |
| `csrf_failed` | 403 | Refresh / logout without a valid `X-CSRFToken` (and Origin / Referer over HTTPS) |
| `not_found` | 404 | Missing or out of scope |
| `job_not_open` | 409 | Applying to a job that is not open or past its closing date (BR-01, BR-05) |
| `job_not_editable` | 409 | Editing / deleting a job that is not a draft |
| `department_in_use` | 409 | Deleting a department used by jobs or employees |
| `duplicate_application` | 409 | Same email applies twice to one job (BR-04) |
| `invalid_stage` | 409 | Scoring or scheduling outside screening / interview |
| `interviewer_conflict` | 409 | Interviewer already busy at that time (BR-08) |
| `interview_not_started` | 409 | Completing / no-show before the scheduled time |
| `interview_not_editable` | 409 | Rescheduling or deleting an interview that is not `scheduled` |
| `offer_not_allowed` | 409 | Offer without a completed interview, or a second active offer (BR-09) |
| `offer_expired` | 409 | Accepting after `expires_at` (BR-10) |
| `email_in_use` | 409 | Accepted offer's email already belongs to an employee (BR-14; everything rolls back) |
| `task_not_completed` | 409 | Reopening an onboarding task that is still open |
| `employee_not_eligible` | 409 | Leave / clock-in for an employee who is not onboarding, active or serving notice |
| `leave_overlap` | 409 | Request overlaps a pending or approved one (BR-18) |
| `insufficient_balance` | 409 | Request exceeds the available balance of a year (BR-19) |
| `in_use` | 409 | Deleting a leave type or public holiday that is in use |
| `already_clocked_in`, `not_clocked_in`, `already_clocked_out` | 409 | Clock-in / out rules (BR-23) |
| `on_leave` | 409 | Clock-in on an approved leave day (BR-25) |
| `period_exists` | 409 | Generating a payroll month twice (BR-26) |
| `payroll_locked` | 409 | Any change to an approved payroll period or its inputs (BR-29) |
| `company_mismatch` | 409 | Payroll records of two companies combined (database trigger) |
| `checklist_incomplete` | 409 | Completing an offboarding with open checklist items |
| `invalid_transition` | 409 | Action not allowed from the current status |
| `throttled` | 429 | Rate limit hit |

## Endpoint index

Generated from the URL configuration (`config/urls.py` and each app's router). Paths are relative to
`/api/v1/`. **Roles:** HR = HR Admin, HM = Hiring Manager, PO = Payroll Officer, EMP = Employee; "all" = any
signed-in user. Rows are always limited to the caller's company and then to their scope (own / team / own
jobs, SPEC §7); out of scope → 404.

### Auth & users (accounts)

| Method | Path | Roles | Purpose |
|---|---|---|---|
| GET | `auth/csrf/` | public | Set the `csrftoken` cookie |
| POST | `auth/login/` | public | Email + password → access token + refresh cookie (throttled) |
| POST | `auth/refresh/` | cookie | Rotate refresh, new access token (`X-CSRFToken`) |
| POST | `auth/logout/` | cookie | Blacklist refresh, clear cookie (`X-CSRFToken`) |
| POST | `auth/change-password/` | all | Change password, clears `must_change_password`, logs out other sessions |
| GET | `me/` | all | Current user and company |
| GET | `users/`, `users/{id}/` | HR, HM | Active users of the company for pickers (`?role=`, `?search=`) |

### Organisation & audit

| Method | Path | Roles | Purpose |
|---|---|---|---|
| GET | `departments/`, `departments/{id}/` | all | List / read departments |
| POST, PUT, PATCH, DELETE | `departments/`, `departments/{id}/` | HR | Manage departments (delete refused while in use) |
| GET | `audit-logs/`, `audit-logs/{id}/` | HR | Audit trail (`?entity=`, `?entity_id=`, `?action=`, `?actor=`, `?date_from=`, `?date_to=`) |

### Recruitment

| Method | Path | Roles | Purpose |
|---|---|---|---|
| GET | `public/companies/{slug}/jobs/` | public | Open jobs of a company (careers site) |
| GET | `public/companies/{slug}/jobs/{id}/` | public | One open job |
| POST | `public/companies/{slug}/applications/` | public | Apply with a PDF CV (multipart; 10/hour per IP) |
| GET | `jobs/`, `jobs/{id}/` | HR, HM (own jobs) | List / read requisitions |
| POST | `jobs/` | HM | Create a draft job |
| PUT, PATCH, DELETE | `jobs/{id}/` | HM (own, draft only) | Edit / delete a draft |
| POST | `jobs/{id}/submit/`, `jobs/{id}/revise/` | HM | Submit for approval; rejected → draft |
| POST | `jobs/{id}/approve/`, `jobs/{id}/reject/`, `jobs/{id}/close/` | HR | Approve (→ open), reject with reason, close |
| GET | `applications/`, `applications/{id}/` | HR, HM (own jobs) | Pipeline and application detail (scores, interviews, status and interview history) |
| GET | `applications/{id}/cv/` | HR, HM (own jobs) | Download the CV (served via X-Accel-Redirect) |
| GET, POST | `applications/{id}/scores/` | HR, HM (own jobs) | List scores / add or update own score |
| POST | `applications/{id}/transition/` | HR, HM (own jobs) | Move to another stage (`{"to": "screening"}`; reject / withdraw with reason) |
| GET, POST | `interviews/` | HR, HM | Interview board; schedule an interview |
| GET, PUT, PATCH, DELETE | `interviews/{id}/` | HR, HM | Read; PATCH = edit / reschedule while `scheduled`; delete while `scheduled` |
| POST | `interviews/{id}/complete/`, `interviews/{id}/no_show/`, `interviews/{id}/cancel/` | HR, HM | Complete with feedback and rating, mark no-show (both only after start time), cancel |
| GET | `offers/`, `offers/{id}/`, `offers/{id}/letter/` | HR, HM (own jobs, read) | Offers and the printable letter |
| POST, PUT, PATCH | `offers/`, `offers/{id}/` | HR | Create / edit a draft offer |
| POST | `offers/{id}/submit/`, `approve/`, `send/`, `accept/`, `decline/` | HR | Offer lifecycle; `accept` is idempotent and creates the employee |

### Employees & onboarding

| Method | Path | Roles | Purpose |
|---|---|---|---|
| GET | `employees/`, `employees/{id}/` | HR, PO (all), HM (team + self), EMP (self) | Employee directory / profile |
| POST | `employees/` | HR | Create an employee (temporary password shown once) |
| PATCH | `employees/{id}/` | HR (job fields, salary); anyone on own record (phone, address) | Update profile (no PUT, no DELETE: employees leave only through offboarding) |
| GET | `me/employee/` | all | Own employee record |
| GET | `onboarding-tasks/`, `onboarding-tasks/{id}/` | HR (all), HM (team + self), others (self) | Onboarding checklist |
| POST | `onboarding-tasks/{id}/complete/` | HR (any task); the employee (own `EMPLOYEE` tasks); their manager (`HIRING_MANAGER` tasks) | Complete a task; last required task activates the employee |
| POST | `onboarding-tasks/{id}/reopen/` | HR | Reopen a completed task with a reason |

### Leave

| Method | Path | Roles | Purpose |
|---|---|---|---|
| GET | `calendar/` | all | Work week, weekend, hours per day, timezone |
| GET | `leave-types/`, `public-holidays/` (+ `{id}/`) | all | Read settings |
| POST, PATCH, DELETE | `leave-types/`, `public-holidays/` (+ `{id}/`) | HR | Manage settings (delete refused while in use) |
| GET | `leave-balances/`, `leave-ledger/` (+ `{id}/`) | HR, PO (all), HM (team + self), EMP (self) | Balances per year and ledger entries |
| GET | `leave-requests/`, `leave-requests/{id}/` | HR, PO (all), HM (team + self), EMP (self) | Requests (`?exclude_self=true` for approval queues) |
| GET | `leave-requests/preview/` | all | Working days and available balance per year for a date range |
| POST | `leave-requests/` | all (for themself) | Submit a request (reserves the days) |
| POST | `leave-requests/{id}/approve/`, `reject/` | HR, employee's manager (never own) | Decide a pending request |
| POST | `leave-requests/{id}/cancel/` | owner, HR | Cancel pending, or approved before it starts (days restored) |

### Attendance

| Method | Path | Roles | Purpose |
|---|---|---|---|
| POST | `attendance/clock-in/`, `attendance/clock-out/` | all (for themself) | Clock in / out today |
| GET | `attendance/`, `attendance/{id}/` | HR, PO (all), HM (team + self), EMP (self) | Attendance records |
| POST | `attendance/{id}/correct/` | HR | Correct times with a reason |
| GET | `timesheets/?employee=&month=YYYY-MM` | same scope as attendance | Day-by-day timesheet with totals |

### Payroll

| Method | Path | Roles | Purpose |
|---|---|---|---|
| GET | `payroll-periods/`, `payroll-periods/{id}/` | HR, PO | Periods with totals and `tax_rate` |
| POST | `payroll-periods/` | PO | Generate a month (`{"month": "2026-12"}`) |
| POST | `payroll-periods/{id}/recalculate/`, `submit/` | PO | Recalculate a draft; submit for review |
| POST | `payroll-periods/{id}/approve/`, `return/` | HR | Approve (locks) or return to draft with a note |
| GET | `payroll-periods/{id}/export/` | HR, PO | CSV export (UTF-8 with BOM) |
| GET | `payroll-inputs/`, `payroll-inputs/{id}/` | HR, PO | Per-employee figures (`?period=`, `?department_name=`) |
| PATCH | `payroll-inputs/{id}/` | PO | Edit allowances, other deductions, note (draft only) |
| GET | `payslips/`, `payslips/{id}/` | all (own); HR, PO (everyone) | Payslips of approved periods only |

### Performance & offboarding

| Method | Path | Roles | Purpose |
|---|---|---|---|
| GET | `reviews/`, `reviews/{id}/` | HR (all), HM (team + own), EMP (own, not drafts) | Reviews |
| POST, PATCH | `reviews/`, `reviews/{id}/` | HR, HM (never own review) | Create / edit a draft |
| POST | `reviews/{id}/submit/` | HR, HM | Submit (all four ratings required) |
| POST | `reviews/{id}/acknowledge/` | reviewed employee | Acknowledge with a comment |
| GET | `offboardings/`, `offboardings/{id}/` | HR, PO (all), HM (team + own), EMP (own) | Offboardings |
| POST | `offboardings/` | HR, HM (team, never self) | Initiate (employee → offboarding) |
| POST | `offboardings/{id}/checklist/{key}/complete/` | HR (any item), HM (`handover`, `equipment`) | Tick a checklist item |
| POST | `offboardings/{id}/complete/`, `cancel/` | HR | Complete on / after last day (→ terminated) or cancel |

### Reports and system

| Method | Path | Roles | Purpose |
|---|---|---|---|
| GET | `reports/summary/` | HR, HM, PO | Role-specific dashboard numbers |
| GET | `reports/recruitment/` | HR (all jobs), HM (own jobs) | Funnel per job, conversion, time to hire |
| GET | `reports/headcount/`, `reports/leave/`, `reports/attendance/` | HR (all), HM (team) | Headcount, leave taken / pending, hours and absences |
| GET | `reports/payroll/` | HR, PO | Approved payroll per month and year to date |
| GET | `schema/`, `docs/` | public | OpenAPI schema, Swagger UI |
| GET | `/health/` (outside `/api/v1/`) | public | `{"status": "ok", "db": "ok"}` |

Every report takes `?year=` (default: current year, Africa/Nairobi) and is computed live from the database.
Employees get 403 on every report.

## Worked examples

### 1. Apply on the careers site (multipart, no auth)

```bash
curl -s -X POST https://omnihr.me/api/v1/public/companies/omniteckno/applications/ \
  -F job=1 -F full_name="Neema Wanjiru" -F email=neema@example.com -F phone="+254700000000" \
  -F cover_letter="I would like to join the team." -F cv=@cv.pdf
```

`201 Created`

```json
{ "id": 34, "job": 1, "status": "applied" }
```

Same email again for the same job → `409`:

```json
{ "error": { "code": "duplicate_application", "message": "You have already applied for this job with this email.", "fields": {} } }
```

A file that is not really a PDF (checked by content, not by name) → `400`:

```json
{ "error": { "code": "invalid_file", "message": "The CV must be a PDF file.", "fields": { "cv": ["Only PDF files are accepted."] } } }
```

### 2. Schedule and reschedule an interview

`POST interviews/` as the job's Hiring Manager:

```json
{
  "application": 12,
  "interviewer": 2,
  "scheduled_at": "2026-11-29T08:00:00+03:00",
  "duration_min": 45,
  "mode": "video",
  "location": "Meet link"
}
```

`201 Created` (the application moves to `interview` if it was in screening):

```json
{
  "id": 7,
  "application": 12,
  "candidate_name": "Leila Abdullahi",
  "job": 1,
  "job_title": "Backend Engineer (Django)",
  "interviewer": 2,
  "interviewer_name": "Daniel Otieno",
  "scheduled_at": "2026-11-29T08:00:00+03:00",
  "duration_min": 45,
  "mode": "video",
  "location": "Meet link",
  "status": "scheduled",
  "feedback": "",
  "rating": null,
  "created_by": 2,
  "created_at": "2026-11-26T08:45:54.693736+03:00",
  "updated_at": "2026-11-26T08:45:54.693736+03:00"
}
```

Reschedule = `PATCH interviews/7/` with the changed fields only:

```json
{ "scheduled_at": "2026-11-30T08:00:00+03:00" }
```

`200 OK` with the updated interview (`"scheduled_at": "2026-11-30T08:00:00+03:00"`). The change is audited and
shown on the application timeline. The same checks as scheduling apply: future time, no overlap for the
interviewer (409 `interviewer_conflict`, field `scheduled_at`). An interview that is no longer scheduled → `409`:

```json
{ "error": { "code": "interview_not_editable", "message": "Only scheduled interviews can be changed; this one is 'completed'.", "fields": {} } }
```

### 3. Submit leave (with a 409 insufficient balance)

Preview first — `GET leave-requests/preview/?leave_type=1&start_date=2026-12-29&end_date=2027-01-04` (a request
crossing the year end is split per year):

```json
{
  "working_days": 6,
  "available": "39.0",
  "enough": true,
  "years": [
    { "year": 2026, "working_days": 3, "available": "18.0", "enough": true },
    { "year": 2027, "working_days": 3, "available": "21.0", "enough": true }
  ]
}
```

`POST leave-requests/` as `employee@omnihr.demo`:

```json
{ "leave_type": 1, "start_date": "2026-12-07", "end_date": "2026-12-08", "reason": "Family visit" }
```

`201 Created` — `days` is computed by the server (working days only):

```json
{
  "id": 19,
  "employee": 5,
  "employee_name": "Faith Njeri",
  "employee_no": "OMN-0005",
  "leave_type": 1,
  "leave_type_name": "Annual",
  "is_paid": true,
  "start_date": "2026-12-07",
  "end_date": "2026-12-08",
  "days": "2.0",
  "reason": "Family visit",
  "status": "pending",
  "decision_note": "",
  "decided_by": null,
  "decided_by_name": null,
  "can_decide": false,
  "can_cancel": true,
  "created_at": "2026-11-26T08:45:54.834115+03:00",
  "updated_at": "2026-11-26T08:45:54.834115+03:00"
}
```

A request larger than the available balance (`"start_date": "2027-01-02", "end_date": "2027-03-31"`) → `409`:

```json
{
  "error": {
    "code": "insufficient_balance",
    "message": "Requested 77 days from the 2027 balance but only 21 are available.",
    "fields": { "end_date": ["Exceeds the available 2027 balance."] }
  }
}
```

The manager (or HR) then calls `POST leave-requests/19/approve/`; the balance is checked again under a row lock.
Approving one's own request → 403 `forbidden`.

### 4. Approve payroll (with the locked 409)

Payroll Officer generates and submits: `POST payroll-periods/` `{"month": "2026-12"}` → `201`, then
`POST payroll-periods/4/submit/` → `200` with `"status": "in_review"`.

The preparer tries to approve — `POST payroll-periods/4/approve/` as `payroll@omnihr.demo` → `403`:

```json
{ "error": { "code": "forbidden", "message": "You do not have permission to perform this action.", "fields": {} } }
```

HR Admin approves — `POST payroll-periods/4/approve/` as `hr@omnihr.demo` → `200`:

```json
{
  "id": 4,
  "month": "2026-12-01",
  "label": "2026-12",
  "status": "approved",
  "is_locked": true,
  "prepared_by": 4,
  "prepared_by_name": "Hassan Abdi",
  "approved_by": 1,
  "approved_by_name": "Amina Warsame",
  "submitted_at": "2026-11-26T08:46:14.426039+03:00",
  "approved_at": "2026-11-26T08:46:14.447041+03:00",
  "return_note": "",
  "input_count": 11,
  "total_gross": "15970.00",
  "total_net": "15171.50",
  "tax_rate": "0.05",
  "created_at": "2026-11-26T08:46:14.132492+03:00",
  "updated_at": "2026-11-26T08:46:14.450039+03:00"
}
```

Any later change — e.g. `PATCH payroll-inputs/{id}/` `{"allowances": "50.00"}`, or approving again → `409`:

```json
{ "error": { "code": "payroll_locked", "message": "This payroll period is approved and locked; it cannot be changed.", "fields": {} } }
```

Generating the same month again → `409 period_exists` (`fields.month`).

### 5. Reports

`GET reports/summary/` as HR Admin:

```json
{
  "role": "HR_ADMIN",
  "year": 2026,
  "employees": { "onboarding": 1, "active": 9, "offboarding": 1, "terminated": 1, "headcount": 11 },
  "recruitment": { "open_jobs": 1, "pending_job_approvals": 0, "applications": 32, "hired": 2 },
  "leave": { "pending_requests": 2, "days_taken": "17.0", "on_leave_today": 0 },
  "offboarding": { "in_progress": 1 },
  "reviews": { "draft": 0, "awaiting_acknowledgement": 1, "acknowledged": 3 },
  "payroll": { "latest_approved_month": "2026-11", "latest_approved_net": "14706.85" }
}
```

`GET reports/recruitment/?year=2026` as a Hiring Manager (own jobs only; shortened):

```json
{
  "year": 2026,
  "stages": ["applied", "screening", "interview", "offered", "hired", "rejected", "withdrawn"],
  "totals": {
    "applied": 5, "screening": 4, "interview": 3, "offered": 0, "hired": 1, "rejected": 2, "withdrawn": 0,
    "total": 15, "conversion_rate": 6.7, "time_to_hire_days": 0.0
  },
  "jobs": [
    {
      "job": 1, "title": "Backend Engineer (Django)", "department": "Engineering", "status": "open", "headcount": 2,
      "applied": 5, "screening": 4, "interview": 3, "offered": 0, "hired": 0, "rejected": 2, "withdrawn": 0,
      "total": 14, "conversion_rate": 0.0, "time_to_hire_days": null
    }
  ]
}
```

As an Employee → `403 forbidden`. Numbers change immediately after any approval (no cache, BR-35).

### 6. Isolation answers

| Request | Answer |
|---|---|
| `GET jobs/1/` as `hr@horizon.demo` (OmniTeckno job) | `404 not_found` |
| `GET jobs/` without a token | `401 not_authenticated` |
| `POST jobs/1/approve/` as a Hiring Manager | `403 forbidden` |
