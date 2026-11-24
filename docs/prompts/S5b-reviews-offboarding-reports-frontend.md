# Slice S5-b — Reviews, offboarding, reports & audit log frontend

Read `CLAUDE.md`, `docs/SPEC.md` §2 rows F11, F12, X02, X03, §4 rows F11, F12, X02, §7 RBAC rows, and the S5-a
API in Swagger. Reuse the shell and shared components; use Recharts for charts with brand tokens only. No
backend changes unless a real bug blocks you — then stop and tell me.

## Scope

1. **Reviews:** HR/HM list (filters period, status, employee) and a review form (4 ratings 1–5 with labels,
   live overall, goals, strengths, improvements) with Save draft and Submit (ConfirmDialog: read-only after
   submit). Employee: Self-service › My reviews, review detail, Acknowledge with optional comment.
   Employee profile shows the latest review summary.
2. **Offboarding:** HR admin › Offboarding list (status filter); "Start offboarding" (from the employee
   profile and the list) — Modal with last day, reason, notes; detail page with employee card, checklist with
   per-item Complete where allowed, and "Complete offboarding" (HR, ConfirmDialog: "deactivates the account and
   cancels future leave") — clear messages when last day is not reached or items are open; Cancel offboarding.
   Employee profile shows an offboarding banner with the last day; terminated employees show a Terminated badge
   and stay viewable.
3. **Reports screen** (`/reports`, tabs, year filter, department filter where relevant):
   Overview (stat tiles) · Recruitment (funnel chart + conversion %, time-to-hire, per-job table) ·
   Headcount (by department bar chart; hires vs exits per month) · Leave (days by type and month) ·
   Attendance (hours / overtime / absences per month) · Payroll (HR/Payroll only: monthly gross, tax withheld
   and net chart; YTD totals; per-employee YTD gross / tax / net table). Each tab: loading, empty state and a
   short "what this shows" line; "Export CSV" per table (client-side) where useful. HM sees only the tabs and
   data they may see; Employee has no Reports menu.
4. **Audit log page** (HR admin › Audit log) if not built yet: table with filters entity, action, actor, date
   range; row detail showing the changes JSON (never secrets).
5. **Clean-up:** remove every remaining "Available in S…" placeholder and slice marker from navigation and
   dashboards; all dashboard tiles live.

## Done when

- `npm run build` passes.
- Browser run: manager writes and submits a review → employee acknowledges with a comment; HR starts
  offboarding for an employee with a past last day → completes the checklist → completes offboarding → that
  employee can no longer sign in; Reports tabs show the seeded numbers (payroll tab shows tax withheld for
  October/November if approved) and update after an action; manager sees team/own-job data only; employee has no
  Reports; hr@horizon sees only Horizon data. 1440 / 768 / 390 px.
- Do not commit. Stop with a manual checklist.
