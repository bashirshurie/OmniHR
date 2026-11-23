# Slice S0-b — Frontend foundation

Read `CLAUDE.md`, `frontend/src/styles/brand.css`, and `docs/SPEC.md` §1, §4 (X01 row), §7 (RBAC table),
§8 (error format, frontend handling). The backend from S0-a is running on :8000.

Build ONLY the frontend shell. No HR module pages yet — placeholders only.

## Scope

1. Vite + React 18 app in `frontend/` (use the existing `src/styles/brand.css`, `src/assets/brand/*`,
   `public/favicon.png`; do not change the brand colors). Tailwind with the brand tokens mapped into the theme.
   Vite dev proxy `/api` → `http://localhost:8000`.
2. API client (axios): access token in memory; on 401 call `auth/refresh/` once (with `X-CSRFToken` from the
   cookie), retry, otherwise go to login. Normalise errors to the SPEC §8 format.
3. Auth: `AuthProvider` + `useAuth()`, bootstraps by calling refresh then `me/` so a browser refresh keeps the
   session. Login page (navy gradient left panel with `logo-on-dark.png`, white form on the right, field errors,
   throttle message). Forced change-password page when `must_change_password`.
4. App layout: navy sidebar (logo, role-based menu from the RBAC table), top bar (user name, role badge,
   logout), content area on `--omni-bg`. Sidebar becomes a drawer below 1024px. Menu groups:
   Careers (public link), ATS, Interview board, Self-service, HR admin, Payroll, Reports — each shown only to
   the roles that may use it.
5. Routing with guards: `RequireAuth`, `RequireRole([...])`; 403 page ("permission denied"), 404 page.
   Public route `/careers` placeholder outside the layout.
6. Shared components (accessible, keyboard-friendly, brand tokens only): `Button` (primary/secondary/danger),
   `FormField` (label, input, error text), `DataTable` (server-side search, filters slot, pagination, loading,
   empty state), `StatusBadge` (status → colour map), `ConfirmDialog`, `Toast` provider, `PageHeader`
   (title, breadcrumbs, actions), `EmptyState`, `StatCard`.
7. A placeholder dashboard per role that shows the user's name and role, built with `PageHeader` + `StatCard`.

## Done when

- Each of the 4 seeded users can log in and sees only their menu; refreshing the browser keeps them logged in;
  logout works; a wrong password shows a field error; 6 quick wrong logins show the throttle message.
- Layout looks right at 1440px, 768px and 390px widths.
- `npm run build` succeeds with no errors.

Stop after this slice and tell me exactly what to check by hand. Do not start S1.
