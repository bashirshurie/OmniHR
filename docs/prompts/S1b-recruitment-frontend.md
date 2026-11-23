# Slice S1-b — Recruitment frontend (Careers, ATS, Interview board)

Read `CLAUDE.md`, `docs/SPEC.md` §2 rows F01–F05, §4 rows F01–F05 (both success and failure columns),
§7 RBAC rows for recruitment, and the S1-a API in Swagger (`/api/v1/docs/`). Reuse the S0-b shell and
shared components (`DataTable`, `StatusBadge`, `ConfirmDialog`, `FormField`, `PageHeader`, `Toast`,
`EmptyState`, `StatCard`). No backend changes unless a real bug blocks you — then stop and tell me.

## Scope

1. **Careers (public, `/careers/:slug`, `/careers` redirects to `/careers/omniteckno`, outside the app layout;
   uses `public/companies/{slug}/…`):** OmniTeckno-branded header with
   `logo-on-light.png`; list of open jobs (search, department filter, empty state); job detail page; apply
   form (full name, email, phone, cover letter, CV PDF ≤ 5 MB checked client-side too) with field errors from
   the API, clear messages for `duplicate_application`, `job_not_open`, `invalid_file`, `throttled`; success
   screen. Mobile-first.
2. **ATS › Requisitions:** DataTable (search, status + department filters, pagination, status badges,
   applications count). Create/edit form (HM, draft only) with Zod validation mirroring BR-03. Detail page:
   job info, pipeline counts per stage, and role/status-aware actions — Submit (HM), Approve / Reject with
   reason dialog (HR), Close with ConfirmDialog (HR).
3. **ATS › Pipeline:** applications table (search candidate, filters job + status). Application detail:
   candidate info, CV download, status timeline, actions (move to screening, reject with reason, withdraw),
   score form (3 criteria 1–5 + comment, shows my score and the average), interviews list, offer panel.
4. **Interview board:** upcoming interviews grouped by day (filters: date range, interviewer, status);
   schedule form (application, interviewer, date-time, duration, mode, location/link) showing
   `interviewer_conflict` clearly; complete (feedback + rating), cancel / no-show with ConfirmDialog.
5. **ATS › Offers:** list (status filter) and detail; create from an application (salary field shows the job's
   range); actions submit / approve / send / accept / decline with confirm dialogs; `offer_expired` and
   `offer_not_allowed` shown clearly. Offer letter print view (`/offers/:id/letter`): OmniTeckno logo, candidate,
   role, salary, start date, expiry — printable with `window.print()` and a print stylesheet.
6. **Dashboards (HR, HM):** replace placeholder cards with live numbers from the API — open jobs, jobs
   pending approval, new applications (last 7 days), upcoming interviews. After any action, invalidate the
   affected queries so counts, badges and lists update without a page reload.
7. **Permissions in UI:** hide actions the role or status does not allow, but always handle a 403/404/409
   from the server with a toast or the permission-denied page — the server stays the authority.

## Done when

- `npm run build` passes.
- Manual run of the whole recruitment workflow in the browser as hr / manager / manager2, including each
  failure case in §4 F01–F05. Isolation: manager2 cannot open manager's job by URL (ownership) and
  hr@horizon.demo cannot open any OmniTeckno record by URL (tenant) — both show the not-found page.
- The top bar shows the user's company name.
- Works at 1440 / 768 / 390 px.
- Do not commit. Stop and give me a manual checklist. Do not start S2.
