# S6b — Polish fixes: interview reschedule, onboarding reopen, chart colours, Vitest, Known limitations

> Run in Claude Code (Plan mode first). Read `CLAUDE.md` and `docs/SPEC.md` first.
> **Do not commit or push.** The user commits. Keep all existing conventions: business logic in `services.py`, status changes via `transition(...)` (atomic + audited), unified error format, tenant scoping (404 out of scope, 403 wrong role), brand tokens only, RHF + Zod on forms, TanStack Query invalidation.
> Inspect the current code before planning each part and report what already exists — do not duplicate an existing endpoint, service or component.

---

## Part 1 — Interview reschedule / edit (F-recruitment, Interview board)

Today a scheduled interview cannot be changed from the UI.

**Backend**
- Inspect the Interview model, services, serializers, permissions and existing endpoints. If an update endpoint already exists, reuse it and add only what is missing.
- Service `reschedule_interview(interview_id, actor, data)`:
  - Allowed only while the interview is **scheduled** (not started, completed, cancelled, or no-show — use the existing status names). Otherwise 409 with a clear code (e.g. `interview_not_editable`).
  - Editable fields: date/time (start + duration or end), type/mode, location or meeting link, interviewers, notes — whatever the create form already supports. Same validation as create (future start, end > start, interviewers active and in the same tenant, any existing overlap rule).
  - Same RBAC as scheduling (HR Admin; Hiring Manager only for their own jobs if that is the current rule).
  - Record history: audit entry + an application timeline/status_history event such as "Interview rescheduled from X to Y" (D-25 style). Re-send the simulated invitation the same way scheduling does, if scheduling sends one.
  - Concurrency: `select_for_update` on the interview.
- Tests: reschedule happy path; each non-editable status → 409; wrong role → 403; other tenant → 404; validation errors (past date, end ≤ start, foreign-tenant interviewer); timeline/audit entry written.

**Frontend**
- On the Interview board card/detail (and the application detail interview section, if it lists interviews): a **Reschedule** action for scheduled interviews only, opening a modal prefilled with current values (reuse the schedule form component/schema if possible). Success toast, invalidate the board + application queries. Server errors mapped to fields.

## Part 2 — Reopen a completed onboarding task (HR)

Today a completed onboarding task cannot be reopened, so an HR mistake cannot be corrected.

- Inspect the onboarding task/checklist model and how overall onboarding completion is derived or stored.
- Service `reopen_onboarding_task(task_id, actor, reason)`:
  - **HR Admin only.** Task must be completed; otherwise 409 (`task_not_completed`).
  - `reason` required (min 5 chars), stored in the audit entry.
  - Task goes back to its open status; clear completed_by/completed_at (keep history in audit).
  - If the employee's onboarding is marked complete (stored or derived), it returns to in-progress consistently. Do **not** change employee status, user account or leave/payroll data.
  - Via `transition(...)`, tenant-scoped, `select_for_update`.
- Frontend: on the HR onboarding view, a **Reopen** action on completed tasks with a small confirm modal asking for the reason. Employees do not see it.
- Tests: happy path (task + overall progress), non-HR → 403, not completed → 409, missing/short reason → 400, other tenant → 404, audit entry contains reason.

## Part 3 — Chart colours (Reports screen)

Charts currently use only two colours, so multi-series/multi-category charts are hard to read.

- Add a categorical chart palette as brand tokens in `frontend/src/styles/brand.css` (e.g. `--omni-chart-1` … `--omni-chart-8`), starting with OmniTeckno blue and navy-friendly hues, distinguishable from each other and readable on white (check contrast of adjacent colours; avoid relying on red/green alone).
- One small helper (e.g. `chartColors.js`) used by every Recharts chart: stable colour per category/series across charts (same department = same colour everywhere), legends/tooltips consistent.
- Status-meaning colours (approved/rejected/etc.) keep the existing status tokens.
- Keep Recharts lazy-loaded; no new dependencies.

## Part 4 — Frontend tests with Vitest

- Add dev dependencies: `vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `@testing-library/user-event`, `jsdom`. Add scripts `"test": "vitest run"` and `"test:watch": "vitest"`. Config in `vite.config.js` (or `vitest.config.js`): `environment: 'jsdom'`, setup file for jest-dom. No network calls in tests (mock fetch/axios).
- Tests (aim ~25–40, fast):
  - `api/errors.js`: turn the earlier 16 throwaway cases into real tests (network error, HTML 502/503/504, 500 with stack trace, 429 with/without Retry-After, our `{"error":…}` body with field errors, login 401 message, outage detection).
  - Auth guards / role routing: unauthenticated → login; wrong role → 403 page; allowed role renders.
  - Zod schemas of key forms: leave request (end ≥ start, max next-year limit), add employee (required fields, salary > 0), interview schedule/reschedule (end > start, future date).
  - `config/navigation.js`: every item has a label, path, roles and icon; no duplicate paths; HR Admin menu contains Employees/Payroll/Reports, Employee menu does not.
  - One component test: the Reschedule modal prefill + validation error rendering (mock the API).
- Make sure `npm run build` does not include test files and that `deploy/update.sh` (which runs `npm ci && npm run build`) still works.

## Part 5 — SPEC + Known limitations

- `docs/SPEC.md`: add decision-log entries (next free numbers, e.g. D-57…) for interview reschedule, onboarding reopen, chart palette, Vitest. Update §9 test list if it lists test IDs.
- Replace the **Known limitations** section in SPEC with exactly this list (keep wording; adjust only if code reality differs, and tell me):

**Payroll**
1. Income tax is a single flat rate (configurable via `PAYROLL_TAX_RATE`, default 5%); progressive tax brackets are not supported.
2. Tax withheld is not tracked through to remittance to the tax authority.
3. Overtime on rest days and public holidays uses the same 1.5× rate as weekday overtime.
4. Payslips and reports are saved as PDF through the browser's print dialog; there is no server-generated PDF download.

**HR workflow**
5. Performance reviews have no formal appeal or employee comment step.
6. When a company has a single HR Admin, that person's own leave cannot be approved by anyone else (a second HR Admin is needed).
7. Offers have no maker-checker step: the same HR Admin can prepare and approve an offer.
8. There is no self-service "forgot password" / OTP flow; HR issues a temporary password that must be changed at first login.
9. There are no in-app notifications; emails are simulated (written to the outbox/console, not sent).

**Deployment & operations**
10. Single server (1 vCPU / 1 GB DigitalOcean droplet); no high availability or load balancing.
11. Nightly database backups are stored on the same server; there is no off-site copy.
12. Demo accounts share a published password and the live demo data is not reset automatically.
13. Frontend tests cover helpers, guards and form validation only; there are no end-to-end browser tests (backend: full pytest suite with high coverage).

## Verification & report

- Full backend test suite (report count + coverage), `npm test`, `npm run build`.
- Report: files changed per part, new endpoints, new decision numbers, anything you could not do, and a short manual browser test list for me (reschedule an interview on the board; reopen an onboarding task; view Reports charts).
- Remind me of the deploy step afterwards: commit + push, then `ssh deploy@161.35.30.219 "/srv/omnihr/app/deploy/update.sh"`.
