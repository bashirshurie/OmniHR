# Slice S3-b — Leave & attendance frontend

Read `CLAUDE.md`, `docs/SPEC.md` §2 rows F08–F09, §4 rows F08–F09, §7 RBAC rows Leave / Attendance, and the
S3-a API in Swagger. Reuse the shell and shared components. No backend changes unless a real bug blocks you —
then stop and tell me.

## Scope

1. **Self-service › Leave:** balance cards per type (entitled / used / pending / available); "Request leave"
   form (type, start, end, reason) with a live working-day count and "enough balance" hint from the preview
   endpoint before submitting; clear messages for `insufficient_balance`, `leave_overlap`; my requests list
   with status badges and Cancel (ConfirmDialog; explains that approved future leave is restored).
2. **Approvals (HR admin › Approvals; HM sees team only):** pending queue (filters employee, type, dates);
   approve / reject with a decision note in a Modal; show the employee's available balance next to each
   request; the queue and balances update without reload; self-requests have no approve button (server stays
   the authority).
3. **Self-service › Attendance:** today card with Clock in / Clock out (state-aware, `already_clocked_in` and
   `on_leave` shown clearly), and my timesheet for a chosen month: calendar or table with day status colours
   (present / incomplete / on leave / holiday / weekend / absent), hours, overtime, monthly totals.
4. **Team timesheets (HR all, HM team, Payroll read):** employee + month picker, same timesheet view; HR can
   correct a day (Modal with times + required reason).
5. **HR settings:** small pages for Leave types and Public holidays (list + create/edit; delete per S3-a rule).
6. **Dashboards:** employee tiles "Annual leave available" and "Hours this month" go live, plus a Clock in/out
   button on the dashboard; HR "Pending leave approvals" and HM "Team leave" tiles go live.

## Done when

- `npm run build` passes.
- Browser run: employee@ requests 3 days (preview shows 3, holiday/weekend excluded) → manager approves →
  balance updates; a request over the balance is refused with a clear message; employee clocks in and out →
  timesheet shows hours; clock-in on an approved leave day is refused; manager cannot see another team's
  requests; hr@horizon sees nothing from OmniTeckno. Works at 1440 / 768 / 390 px.
- Do not commit. Stop with a manual checklist. Do not start S4.
