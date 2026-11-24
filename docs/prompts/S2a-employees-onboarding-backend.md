# Slice S2-a — Employees & onboarding backend (F06, F07, workflow step 5)

Read `CLAUDE.md` and `docs/SPEC.md`: §1 (A-05 temp password), §2 rows F06–F07, §3 BR-14, BR-15, BR-16,
BR-33, BR-36, BR-37, §4 rows F06–F07, §5 rows Employee, OnboardingTask + Employee state machine + the
`accept_offer` / `on_offer_accepted` contract paragraph, §6 note on monthly salary (D-24), §7 RBAC rows
Employees / Onboarding tasks, §9 T-11, T-13…T-16, decisions D-12, D-24. Reuse S0/S1 foundations
(TenantModel, scoped mixins, tenant FK field, `transition()`, `BusinessRuleError`, `log_action()`).

Backend only.

## Scope

1. **App `apps/employees`:** `Employee` and `OnboardingTask` (TenantModel) exactly as SPEC §5.
   - `Employee.user` 1:1, `manager` FK to Employee (same company), `department`, `job_title`, `hire_date`,
     `base_salary` (monthly, D-24), `status` (onboarding → active → offboarding → terminated), `phone`,
     `address`, `offer` 1:1 nullable (hiring traceability).
   - `employee_no`: generated, unique per company, immutable (BR-16). Format `<PREFIX>-0001` where PREFIX is the
     first 3 letters of the company slug upper-cased (OMN, HOR). Generate under a row lock on the Company so
     two hires cannot get the same number.
   - `OnboardingTask`: title, owner_role (HR_ADMIN / HIRING_MANAGER / EMPLOYEE), required, due_date,
     completed_at, completed_by.
2. **One service for creating employees** — `create_employee(company, *, full_name, email, role, department,
   job_title, manager, hire_date, base_salary, offer=None, actor) -> (Employee, temp_password)`:
   - If a User with that email exists **in the same company without an Employee** → link it; if it exists in
     another company or already has an Employee → `BusinessRuleError("email_in_use", 409)`.
   - New User: given role, `must_change_password=True`, random temporary password (12+ chars). The temp
     password is returned **once** and never stored in plain text, logged, or audited (BR-36). Simulated email:
     log "welcome email sent to <email>" without the password (A-05).
   - Creates the onboarding checklist from a template (6 tasks, due dates relative to `hire_date`):
     HR: "Sign employment contract", "Create system accounts", "Set up payroll details";
     HM: "Team introduction and buddy assigned";
     EMPLOYEE: "Read the employee handbook", "Complete my profile (phone and address)".
   - Calls `on_employee_created(employee, actor)` — an extension point S3 will use to create leave balances
     (no-op in S2, audit only). Same transaction.
3. **Wire workflow step 5 (BR-14):** implement `recruitment.services.on_offer_accepted(offer, actor)` by calling
   `create_employee` with: candidate name/email, role EMPLOYEE, job.department, job.title, the hiring
   manager's Employee record as `manager` (None if they have none), `hire_date = offer.start_date`,
   `base_salary = offer.salary`, `offer=offer`. Return the employee and temp password through `AcceptResult`
   (`employee`, plus a new `temp_password` that is present only on the FIRST successful accept; an idempotent
   repeat returns the same employee and `temp_password=None`).
   **Do not wrap `accept_offer` in an outer transaction** — the expired-status commit depends on it (S1-a2 note).
   The accept API response includes `employee: {id, employee_no}` and `temp_password` (first time only).
4. **BR-15:** completing the last required task moves the employee `onboarding → active` via `transition()`.
   Re-opening a task is not supported (keep it simple; document in Known limitations).
5. **API:**
   - `employees/`: list/detail/create/update. HR: whole company, full CRUD (create uses `create_employee` and
     returns the temp password once). HM: their team = employees whose `manager` is the HM's own Employee
     (read only); others → 404. Payroll Officer: read all, including `base_salary`. Employee: only their own
     record via `employees/{own id}/` and `GET me/employee/`; others → 404.
     Employee may PATCH only `phone` and `address` on their own record; any other field from an employee →
     ignored or 400 (T-16). HR cannot change `employee_no` (BR-16) or `status` via PATCH.
     Search: name, email, employee_no; filters: department, status, manager.
     Detail includes onboarding progress `{done, total, required_done, required_total}` and, for HR/HM,
     a link to the originating offer/application (traceability).
   - `onboarding-tasks/`: list (filters employee, status open/done, owner_role) + `POST {id}/complete/`.
     Who may complete: EMPLOYEE tasks → the employee themself or HR; HIRING_MANAGER tasks → the employee's
     manager or HR; HR_ADMIN tasks → HR. Otherwise 403. Scope like employees (HM: team, Employee: own).
   - `me/` adds `employee_id` (null if none).
6. **Seed (idempotent, fictional, D-12):** every demo user gets an Employee record:
   Amina (HR, Management), Daniel (manager, Engineering), manager2 (Operations), employee@ (Engineering,
   manager = Daniel), payroll@ (Finance), plus 5 extra EMPLOYEE users (`<name>@omnihr.demo`, `Demo@12345`)
   spread over departments with managers, realistic monthly salaries (500–2,500). One extra employee is in
   `onboarding` with 2 of 6 tasks done; the rest are `active` with all tasks done. Horizon: HR + 1 employee.
   Print the updated credentials table.
7. **Tests:** T-11 full (accept twice → one User, one Employee; second response has no temp password);
   T-13 (email of an existing user with an Employee → 409 and nothing created — offer/application/job unchanged);
   T-14 (last required task → active); T-15 (employee A → employee B → 404); T-16 (employee cannot change
   salary/department/manager); BR-16 (employee_no unique per company, immutable, concurrent generation);
   temp password never in AuditLog or logs; new user has `must_change_password=True`; task completion
   permissions by owner_role; HM team scoping (ownership, 404 outside team); Payroll read-only;
   tenant isolation T-39 and cross-tenant manager/department ids T-40; guard test stays green.

## Done when

- `pytest` green (show output + coverage), migrations clean, schema validates.
- Swagger: accept a sent offer → response shows employee_no + temp password → log in as the new employee →
  forced password change → `me/employee` shows onboarding → complete the 2 EMPLOYEE tasks; HR completes the
  rest → employee `active`.
- Output a BR → tests table for BR-11, BR-14, BR-15, BR-16, BR-33, BR-36, BR-37 in this slice.
- Do not commit. Stop with a manual checklist. Do not start S2-b.
