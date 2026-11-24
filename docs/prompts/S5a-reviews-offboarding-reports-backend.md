# Slice S5-a — Reviews, offboarding & reports backend (F11, F12, X02)

Read `CLAUDE.md` and `docs/SPEC.md`: §2 rows F11, F12, X02, X03, §3 BR-31, BR-32, BR-33, BR-35, BR-36, BR-37,
§4 rows F11, F12, X02, §5 rows Review, Offboarding + state machines, §7 RBAC rows Reviews / Offboarding /
Reports / Audit log, §9 T-29…T-31, T-36, T-38, decisions D-12, D-32, D-45. Reuse all S0–S4 foundations,
including `employment_end_date(employee)` (S4 placeholder), the S3 leave cancel/restore services and the
`TenantScopedAPIViewMixin` for report views.

Backend only.

## Scope

1. **Reviews (F11, BR-31) — app `apps/performance`:** `Review` (TenantModel) per SPEC §5: employee, reviewer,
   `period` validated as `YYYY-H1`/`YYYY-H2`, ratings 1–5 for quality, delivery, teamwork, communication,
   `overall` (computed average, 2 dp), goals, strengths, improvements, status draft → submitted → acknowledged,
   `employee_comment` (set on acknowledge). Unique (company, employee, period).
   - Create/edit/submit: the employee's manager or HR; never a review of yourself (403). Submitted is read-only.
   - Acknowledge: only the reviewed employee, only when submitted, optional comment.
   - Scope: HR all; HM team (reviews they wrote or of their team) ∪ own reviews; Employee own reviews, and
     drafts are never visible to the reviewed employee (404); Payroll own only.
2. **Offboarding (F12, BR-32) — app `apps/offboarding`:** `Offboarding` (TenantModel, 1:1 employee): last_day,
   reason (resignation / termination / contract_end / other), notes, checklist items (template: return company
   equipment, revoke system access, knowledge handover, exit interview, final settlement sent to payroll —
   each with done/by/at), status initiated → completed (+ cancelled).
   - Initiate: HR or the employee's manager; employee must be onboarding/active; last_day ≥ hire_date (HR may
     set a past date, manager only today or later). Employee → `offboarding` via `transition()`.
   - Checklist items: HR completes any; manager completes handover/equipment items for their team.
   - Complete: HR only, on/after last_day, all checklist items done → employee `terminated`, user
     `is_active=False`, all their refresh tokens blacklisted, pending leave cancelled and approved leave after
     last_day cancelled with balance restored (ledger), open attendance closed. Records are kept; nothing is
     deleted. `cancel` (HR, before completion) returns the employee to `active`.
   - Payroll: implement `employment_end_date(employee)` = offboarding last_day, so the final month is prorated
     and later months exclude them (T-31).
3. **Reports (X02, BR-35) — live from the DB, no cache, `TenantScopedAPIViewMixin`:**
   - `reports/summary/` — role-aware headline numbers.
   - `reports/recruitment/` — funnel counts per stage (applied → hired + rejected/withdrawn), conversion %,
     time-to-hire (median days applied → hired), per job; filters year, department, job. HR all; HM own jobs.
   - `reports/headcount/` — active headcount by department and status; hires and exits per month for a year.
     HR all; HM own team.
   - `reports/leave/` — days taken/pending by leave type and by month; HR all; HM team.
   - `reports/attendance/` — hours, overtime hours, absent days per month (and per department); HR all; HM team.
   - `reports/payroll/` — per **approved** month: headcount, total gross, **total tax withheld**, total net;
     year-to-date totals; per-employee YTD gross / **tax** / net table. HR and Payroll Officer only.
   - Employee: 403 on all reports except none. Every report accepts `year` (default current).
4. **Seed (idempotent):** 2026-H2 reviews (2 acknowledged, 1 submitted awaiting acknowledgement, 1 draft);
   one offboarding in progress (an active employee, last_day mid-December 2026, some checklist items done);
   one completed offboarding for a former employee with last_day 2026-09-30 (create them so they appear in
   hires/exits and are NOT in the already-generated October/November payroll). Do not touch approved payroll.
5. **Tests:** T-29 (second review same period → 400), self-review 403, submitted read-only, acknowledge only by
   the employee, drafts hidden from the employee; T-30 (complete → login 401, refresh 401, records still there),
   complete before last_day or with open checklist → 409, manager cannot complete, cancel returns to active,
   leave cancelled/restored with ledger on completion; T-31 (terminated excluded from the next month's payroll,
   final month prorated by last_day); T-36 and report correctness against seeded/known data (funnel counts,
   headcount, leave days, overtime, payroll totals incl. tax = sum of approved inputs); role 403 matrix for
   reports; HM report scope; tenant isolation T-39/T-40 for reviews, offboarding and reports; T-38 integration
   test covering the full 7-step workflow end to end; guard tests green.

## Done when

- `pytest` green (show output + coverage), migrations clean, schema validates.
- Output a BR → tests table for BR-31, BR-32, BR-35 (+ BR-33/BR-37 rows) and confirm T-38 passes.
- Do not commit. Stop with a manual checklist. Do not start S5-b.
