# Slice S2-b — Employees & onboarding frontend

Read `CLAUDE.md`, `docs/SPEC.md` §2 rows F06–F07, §4 rows F06–F07, §7 RBAC rows Employees / Onboarding tasks,
and the S2-a API in Swagger. Reuse the shell and shared components (DataTable, StatusBadge, Modal,
ConfirmDialog, FormField, PageHeader, QueryState, useApiAction, Toast). No backend changes unless a real bug
blocks you — then stop and tell me.

## Scope

1. **Offer accept → hire handoff:** after a successful first accept, show a modal: "Hodan Ahmed is now
   employee OMN-0011", the temporary password with a copy button and the warning "shown once — give it to the
   employee securely", and a link to the employee profile. An idempotent repeat shows no password.
2. **HR admin › Employees:** DataTable (search name/email/employee no; filters department, status, manager;
   status badges; onboarding progress for onboarding employees). HR "Add employee" form (name, email, role,
   department, manager picker, job title, hire date, monthly salary) → same temp-password modal. Field errors,
   `email_in_use` shown clearly.
3. **Employee detail:** profile card (employee no, job, department, manager, hire date, status, monthly salary
   for HR / Payroll / self only), onboarding checklist with progress bar, and "Hired from offer #N" link for
   HR/HM. HR can edit allowed fields; nobody can edit employee no or status.
4. **HR admin › Onboarding:** list of employees in `onboarding` with progress; open one → checklist grouped by
   owner (HR / Manager / Employee) with due dates, overdue highlight, and a Complete button only where the
   current user is allowed (server stays the authority; 403 → toast).
5. **Self-service › My profile:** own profile; edit phone and address only.
   **Self-service › Onboarding:** my tasks, complete my EMPLOYEE tasks; a banner "Welcome! Finish your
   onboarding" on the employee dashboard while status is `onboarding`; when the last required task is done the
   status badge changes to Active without reload.
6. **HM:** Employees menu shows "My team" (team only); team members' onboarding visible; manager tasks
   completable.
7. **Dashboards:** HR "Active employees" and "Onboarding in progress" tiles become live; employee dashboard
   shows onboarding progress or profile summary.

## Done when

- `npm run build` passes.
- Browser run: hr accepts an offer → copies the temp password → new employee logs in → forced password change
  → completes own 2 tasks → manager completes the buddy task → hr completes the HR tasks → status Active,
  dashboard counts update. employee@ cannot open another employee's profile URL (not found); manager sees only
  the team; hr@horizon sees no OmniTeckno employees. Works at 1440 / 768 / 390 px.
- Do not commit. Stop with a manual checklist. Do not start S3.
