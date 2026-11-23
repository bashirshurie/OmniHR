# Slice S1-a1 — Departments, jobs, public careers, applications (F01, F02)

Read `CLAUDE.md` and `docs/SPEC.md`: §2 rows F01–F02, §3 BR-01…BR-06, BR-13, BR-33, BR-37, §4 rows F01–F02,
§5 rows Company, Department, Job, Candidate, Application + state machines, §7 RBAC rows Jobs / Applications,
§9 T-01…T-06, T-39. Reuse S0 foundations: `TenantModel`, `TenantScopedViewSetMixin`, tenant FK field,
`transition()`, `BusinessRuleError`, error handler, pagination, `HasRole`, `log_action()`.

Backend only.

## Scope

1. **Department** (`apps/organization`, TenantModel; unique (company, name)) — HR CRUD, everyone reads.
2. **Job, Candidate, Application** in `apps/recruitment` (all TenantModel). Candidate unique on
   (company, lower(email)); Application unique (company, job, candidate). Fields/constraints per SPEC §5.
3. **Jobs (F01):** CRUD — HM creates/edits own jobs only while `draft`; actions `submit` (HM owner),
   `approve` / `reject` (HR, reject requires `reason`), `close` (HR). List/detail include `applications_count`
   and `pipeline` (counts per application status). Search title; filters status, department, hiring_manager.
   HM sees only jobs where `hiring_manager = me` (others → 404, BR-33).
4. **Public careers (F02)** under `public/companies/{slug}/`: `jobs/`, `jobs/{id}/` show only `open` jobs with
   future `closes_at` (BR-01). `POST applications/` (multipart, no auth, throttle 10/hour/IP): find-or-create
   Candidate by lower(email) within that company (BR-04), create Application `applied`; errors
   `job_not_open` (BR-05), `duplicate_application` (BR-04). Unknown/inactive slug → 404.
5. **CV (BR-06):** PDF by magic bytes `%PDF-`, ≤ 5 MB, saved to private `MEDIA_ROOT/cvs/<uuid>.pdf`.
   `GET applications/{id}/cv/` for authorised users only (dev FileResponse; prod `X-Accel-Redirect` when
   `USE_X_ACCEL=True`).
6. **Applications:** HR all (own company), HM own jobs. `POST applications/{id}/transition/` with
   `{to, reason?}` for applied→screening and →rejected / withdrawn (reason required for rejected).
   Search candidate name/email; filters job, status. Detail includes candidate and (later) scores, interviews,
   offer — leave those keys out for now.
7. **BR-13 helper** in services: `close_job_if_filled(job)` — used by S1-a2 when an offer is accepted.
8. **Seed (idempotent, fictional):** `manager2@omnihr.demo` (HM, OmniTeckno) for ownership isolation;
   OmniTeckno: 3 departments, 6 jobs (2 open, 1 pending_approval, 1 draft, 1 closed, 1 rejected) split between
   manager and manager2, ~20 candidates, ~30 applications across applied/screening/interview/rejected with
   small generated dummy PDFs. Horizon: 1 department, 1 open job, 2 applications (so tenant isolation is
   visible). Print the credentials table.
9. **Tests:** T-01…T-06, BR-13 helper, ownership isolation (manager2 → manager's job/application → 404),
   tenant isolation T-39 for jobs/applications/public endpoints (Horizon slug never shows OmniTeckno jobs),
   CV magic bytes + size, public endpoints never show non-open jobs, OpenAPI schema generates.

## Done when

- `pytest` green (show output + coverage). Swagger: HM creates job → submit → HR approves → public apply with a
  PDF → HR moves application to screening; job pipeline counts change.
- Output a table **BR → tests** for every BR in scope.
- Do not commit. Stop with a manual checklist. Do not start S1-a2.
