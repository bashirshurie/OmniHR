# Slice S0-c — Multi-tenancy foundation (do this before any HR model)

Context: the assessment PDF's acceptance scenario says "a user without permission cannot access a protected
action **or another tenant's data**". We are replacing assumption A-01 (single tenant) with **row-level
multi-tenancy**. Only User and AuditLog exist so far, so this is the cheapest moment.

Read `CLAUDE.md`, `docs/SPEC.md` §1 (A-01), §3 BR-33, §5, §7, §9, and the S0-a code.

## Scope

1. **Company** model in `apps/organization` (name, slug unique, is_active). Department will live here later.
2. **User.company** FK (PROTECT, required for every non-superuser). Email stays globally unique (simpler login).
   `me/` returns `company: {id, name, slug}`.
3. **`TenantModel`** abstract base in `apps/core` (`TimeStampedModel` + `company` FK, indexed). Every business
   model from S1 onward inherits it. Rule: uniqueness that is per-organisation must include `company`
   (e.g. `UniqueConstraint(company, employee_no)`).
4. **Scoping** in `apps/core/tenancy.py`:
   - `TenantScopedViewSetMixin`: `get_queryset()` always filters `company=request.user.company` BEFORE any
     role/ownership filter; `perform_create()` sets `company` from the user (never from the request body).
   - `TenantPrimaryKeyRelatedField` (or equivalent): any FK id sent by a client must belong to the same
     company, else a 400 field error — this blocks cross-tenant references by id.
   - Records of another company → **404** (never 403, never leak existence).
5. **AuditLog** gets `company`; `audit-logs/` is scoped to the HR admin's company.
6. **Public careers contract** (implemented in S1): `GET public/companies/{slug}/jobs/`,
   `public/companies/{slug}/jobs/{id}/`, `POST public/companies/{slug}/applications/`.
7. **Seed:** two fictional companies — `OmniTeckno` (slug `omniteckno`, all current demo users) and
   `Horizon Logistics` (slug `horizon`) with `hr@horizon.demo` (HR Admin, `Demo@12345`). Idempotent.
8. **Guard test:** a test that walks every registered API ViewSet and fails if a non-public one does not use
   `TenantScopedViewSetMixin` (same idea as the password-gate test).
9. **Tests:** Horizon HR cannot see OmniTeckno audit logs (only own company's); `me/` returns company;
   cross-tenant FK id rejected (use the test app); perform_create ignores a `company` field in the body.
10. **Update `docs/SPEC.md`:**
    - A-01 → "Multi-tenant (row-level): every business record belongs to one Company; users only see their
      own company's data. OmniTeckno is the main demo company; Horizon Logistics exists to demonstrate isolation."
    - Add **BR-37**: "Every query is scoped to the user's company; another company's record → 404; FK ids
      from another company → 400; `company` is never taken from the request body." Error code `not_found`.
    - §5: add Company to the entity table; note that all business tables carry `company` and per-company
      unique constraints.
    - §9: add **T-39** (tenant isolation across endpoints) and **T-40** (cross-tenant FK rejected).
    - Decision log: **D-14** "Row-level multi-tenancy (Company FK + scoped querysets), replaces single-tenant
      A-01" — Approved; and note under BR-33 that manager vs manager2 tests **ownership** isolation while
      Horizon vs OmniTeckno tests **tenant** isolation.

## Done when

- `pytest` green (all S0-a tests still pass), migrations clean.
- Output a short table: BR-33 / BR-34 / BR-36 / BR-37 → test names that cover them.
- Do not commit. Stop and give me a short manual check. Do not start S1.
