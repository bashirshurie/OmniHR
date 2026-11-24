# Slice S3-a — Leave & attendance backend (F08, F09, workflow step 6)

Read `CLAUDE.md` and `docs/SPEC.md`: §1 (A-02 time zone, A-03 work week), §2 rows F08–F09, §3 BR-17…BR-25,
BR-33, BR-36, BR-37, §4 rows F08–F09, §5 rows PublicHoliday, LeaveType, LeaveBalance, LeaveLedger,
LeaveRequest, Attendance + their state machines, §6 Leave and Attendance formulas, §7 RBAC rows Leave /
Attendance, §9 T-17…T-23, decisions D-08, D-12, D-32. Reuse S0–S2 foundations (TenantModel, scoped mixins,
tenant FK field, `transition()`, `BusinessRuleError`, `log_action()`, `create_employee` and its
`on_employee_created` hook).

Backend only.

## Scope

1. **Apps `apps/leave` and `apps/attendance`** with the models exactly as SPEC §5 (all TenantModel,
   per-company unique constraints). `PublicHoliday` is per company. `LeaveType.requires_balance=False` for
   Unpaid. DB check on LeaveBalance: `used + pending <= entitled` and all ≥ 0 (BR-19 last line of defence).
2. **Calculations (pure functions, `apps/leave/calculations.py`, unit-tested):**
   `working_days(company, start, end)` — weekdays from settings `WORK_WEEK` (default Sat–Thu, Friday weekend — D-08) minus that
   company's PublicHoliday rows (BR-17). `prorated_entitlement(annual_days, hire_date, year)` rounded to 0.5
   (SPEC §6). Attendance: `hours(clock_in, clock_out)` capped at 16, `overtime(hours)` = max(0, hours − 8).
3. **Balances via the S2 hook:** implement `on_employee_created` (or register a handler it calls) so every new
   employee gets a LeaveBalance per balance-requiring LeaveType for the hire year, prorated, with a `grant`
   ledger entry. Also `manage.py grant_leave_year <year>` (idempotent) for the next year.
4. **Leave requests (BR-17…BR-22), all in services with row locks on the balance:**
   - Create (own; HR may create for any employee in the company and may backdate — BR-18): end ≥ start,
     ≥ 1 working day, start ≥ today unless HR, no overlap with own pending/approved (`leave_overlap`),
     employee status `onboarding` or `active` only. Days computed server-side (never trusted from the client).
     If the type requires balance: available = entitled − used − pending; days > available →
     `insufficient_balance` (409) with a message naming both numbers; else pending += days, ledger `reserve`.
   - `approve` / `reject` (with `decision_note`): approver = the employee's manager (via Employee.manager) or HR;
     never the requester themself (`forbidden`, BR-20). Approve re-checks the balance under `select_for_update`
     (T-20 concurrency), then pending −= days, used += days, ledger `release` + `deduct`.
   - `cancel`: owner or HR. Pending → release. Approved and start in the future → used −= days, ledger
     `restore` (BR-21); approved and already started → `invalid_transition`.
   - `GET leave-requests/preview/?leave_type&start_date&end_date[&employee]` returns
     `{working_days, available, enough: bool}` so the UI can show the count before submitting.
   - Every change audited (BR-36); the ledger is append-only.
5. **Attendance (BR-23…BR-25):**
   - `POST attendance/clock-in/`, `clock-out/` for the caller (date = today in Africa/Nairobi). One record per
     employee per date (`already_clocked_in`); clock-out needs an open record and must be after clock-in;
     clock-in on a day covered by the employee's approved leave → `on_leave` (409). Only onboarding/active
     employees.
   - `manage.py close_open_attendance` marks open records from previous days as `incomplete` (cron); the list
     endpoint also shows past open records as incomplete.
   - HR `POST attendance/{id}/correct/` with clock times + required `reason` → `corrected`, audited (BR-24).
   - `GET timesheets/?employee=&month=YYYY-MM`: one row per calendar day — status
     (present / incomplete / on_leave / holiday / weekend / absent), clock times, hours, overtime — plus totals
     (hours, overtime hours, leave days by type, absent days).
6. **Payroll helpers for S4** (in services, tested): `overtime_hours(employee, month)` and
   `unpaid_leave_days(employee, month)` (approved leave of non-paid types, working days inside the month only).
7. **Scope & RBAC (SPEC §7, D-32):** self for everyone; HM = team (manager = my Employee) ∪ self; HR = company;
   Payroll = read all leave and attendance. Out of scope → 404. Leave types and holidays: HR CRUD, everyone
   reads; deleting a type or holiday in use → `in_use` 409 (or block delete entirely — your call, document it).
   List filters: leave-requests status, employee, leave_type, date range; attendance employee, date range,
   status. Counts usable for dashboards (`?status=pending` for "pending leave approvals").
8. **Seed (idempotent, fictional):** leave types Annual 21 (paid), Sick 10 (paid), Unpaid (no balance);
   a few public holidays per company in Nov 2026 – Jan 2027; 2026 balances for every employee (prorated by hire
   date); leave requests: 2 pending (one for Daniel's team, one for Mercy's), 2 approved (one in the past, one
   upcoming), 1 rejected, 1 approved unpaid in November (for S4 payroll); attendance for the last 10 working days
   for 4–5 employees including some overtime days and 1 incomplete day. Seed must not create leave or
   attendance that breaks BR-19 or BR-23.
9. **Tests:** T-17 (weekend + holiday excluded), T-18 (overlap), T-19 (insufficient → 409, balance never < 0),
   T-20 (two concurrent approvals of requests that together exceed the balance → exactly one succeeds,
   `transaction=True` with threads), T-21 (self-approve 403; cancel approved → restore + ledger), T-22, T-23,
   unpaid type skips balance, HR backdating, preview endpoint, timesheet statuses and totals, correction audit,
   payroll helpers, new hire gets prorated balances via the hook, ownership (HM team only, employee self only),
   tenant isolation T-39/T-40, guard tests green.

## Done when

- `pytest` green (show output + coverage), migrations clean, schema validates.
- Swagger: employee previews and requests 3 days → manager approves → balance −3 with ledger entries; a request
  over the balance → 409; clock-in / clock-out → timesheet shows the hours.
- Output a BR → tests table for BR-17…BR-25 (+ BR-33/BR-37 rows for this slice).
- Do not commit. Stop with a manual checklist. Do not start S3-b.
