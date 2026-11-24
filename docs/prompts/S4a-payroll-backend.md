# Slice S4-a — Payroll backend (F10, workflow step 7)

Read `CLAUDE.md` and `docs/SPEC.md`: §1 (A-04 simulated payroll), §2 row F10, §3 BR-26…BR-30, BR-33, BR-36,
BR-37, §4 row F10, §5 rows PayrollPeriod, PayrollInput + state machine, §6 Payroll formulas and the T-24 example
(Sat–Thu, net 1,196.63), §7 RBAC row Payroll, §9 T-24…T-28, T-31, decisions D-06, D-07, D-08, D-24. Reuse the
S3 helpers `working_days`, `overtime_hours(employee, month)`, `unpaid_leave_days(employee, month)` and all
S0–S3 foundations.

Backend only.

## Scope

1. **App `apps/payroll`:** `PayrollPeriod` and `PayrollInput` (TenantModel) as SPEC §5. Period `month` stored as
   the first day of the month, unique per company. Money `Decimal(12,2)`. `PAYROLL_TAX_RATE` setting (default
   `0.05`, env-configurable, simulated).
2. **Pure calculation** `apps/payroll/calculations.py`:
   `calculate(base_salary, working_days, days_worked, overtime_hours, unpaid_days, allowances,
   other_deductions, tax_rate) -> dict` exactly per SPEC §6: component-level rounding ROUND_HALF_UP to 2 dp,
   net must be ≥ 0. Unit test T-24 with the exact SPEC numbers (26 working days → net 1,196.63) plus a mid-month
   joiner proration case.
3. **Generate (BR-26):** Payroll Officer `POST payroll-periods/` with `{month: "YYYY-MM"}` → creates the period in
   `draft` and one input per employee employed in that month (hire_date ≤ month end; status onboarding / active /
   offboarding; employment end date via a helper `employment_end_date(employee)` that returns None for now —
   S5 offboarding will fill it). Auto fields from S3 helpers and the employee's monthly base salary.
   Duplicate month → `period_exists` (409). `POST {id}/recalculate/` (draft only) refreshes auto fields and keeps
   manual `allowances`, `other_deductions`, `note`.
4. **Edit (BR-28):** `PATCH payroll-inputs/{id}/` only while the period is `draft`, only `allowances`,
   `other_deductions`, `note`; totals recomputed server-side; net < 0 → 400 field error. Auto fields are read-only.
5. **Transitions:** `submit` (Payroll Officer: draft → in_review, read-only), `approve` (HR only, and never the
   user who prepared or submitted it — BR-30 → 403), `return` (HR, required `return_note`: in_review → draft).
   All via `transition()` and audited (amounts changed, never anything sensitive).
6. **Lock (BR-29) — every path, defence in depth:**
   - service/serializer: any write to an approved period or its inputs → 409 `payroll_locked`;
   - model `save()`/`delete()` guard and a custom QuerySet whose `update()`/`delete()` refuse rows of approved
     periods;
   - **PostgreSQL trigger** (migration `RunSQL`, with reverse SQL) that raises on UPDATE/DELETE of
     `payroll_input` rows whose period is approved, and on UPDATE/DELETE of an approved `payroll_period`
     (except nothing — approved is final). Map the DB error to 409 `payroll_locked` if it ever reaches the API.
7. **Payslips:** `GET payslips/` and `payslips/{id}/` — an employee sees only their OWN inputs from APPROVED
   periods (draft/in-review → 404). HR and Payroll Officer see all. Payslip data includes company name,
   employee no, name, department, job title, period, and the full breakdown for the print view.
8. **Export:** `GET payroll-periods/{id}/export/` → CSV of the period's inputs (HR, Payroll), audited.
9. **RBAC & scope:** Payroll Officer: generate, recalculate, edit draft, submit, read all. HR: read all, approve,
   return. Hiring Manager and Employee: no access to periods/inputs (403); payslips for self only. Tenant
   isolation everywhere (404). Filters: periods by status/year; inputs by period, employee, department; search
   employee name/number.
10. **Dashboards:** counts usable as tiles (`payroll-periods/?status=in_review`, latest own payslip).
11. **Seed (idempotent):** OmniTeckno October 2026 period **approved** (locked) with inputs for everyone employed
    then; November 2026 period **draft** generated from the seeded attendance and unpaid leave, with one
    allowance edited. Horizon: one draft period. Never modify an approved period in the seed.
12. **Tests:** T-24 (calc + one generated input matching hand-computed values from seeded overtime/unpaid),
    T-25 duplicate month, T-26 API edit after approve → 409, T-27 `QuerySet.update()`, `.delete()` and raw SQL
    UPDATE on an approved input are all refused (trigger test with `connection.cursor()`), T-28 Payroll Officer
    approve → 403 and preparer-as-HR cannot approve, return-with-note flow, recalculate keeps manual fields,
    net < 0 → 400, proration for a mid-month hire, employee sees only own approved payslips (draft → 404,
    other's → 404), HM 403, tenant isolation T-39/T-40, guard tests green.

## Done when

- `pytest` green (show output + coverage), migrations clean, schema validates.
- Swagger: payroll@ generates November → edits an allowance → submits; hr@ approves → any edit is 409
  `payroll_locked`; employee@ sees the November payslip only after approval.
- Output a BR → tests table for BR-26…BR-30 (+ BR-33/BR-37 rows).
- Do not commit. Stop with a manual checklist. Do not start S4-b.
