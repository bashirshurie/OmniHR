import { ALL_ROLES, ROLES } from './roles';

const { HR_ADMIN: HR, HIRING_MANAGER: HM, PAYROLL_OFFICER: PAY } = ROLES;

/**
 * Sidebar menu and route guards come from this one list (SPEC §7 RBAC, D-12).
 * `slice` = the slice that builds the real page; until then the route shows a placeholder.
 * `labels` = a per-role menu label (e.g. HM sees Employees as "My team").
 */
export const NAV_GROUPS = [
  {
    label: 'Overview',
    items: [{ label: 'Dashboard', to: '/', roles: ALL_ROLES }],
  },
  {
    label: 'Careers',
    items: [{ label: 'Careers site', to: '/careers', roles: ALL_ROLES, external: true }],
  },
  {
    label: 'ATS',
    items: [
      { label: 'Requisitions', to: '/ats/requisitions', roles: [HR, HM] },
      { label: 'Pipeline', to: '/ats/pipeline', roles: [HR, HM] },
      { label: 'Offers', to: '/ats/offers', roles: [HR, HM] },
    ],
  },
  {
    label: 'Interview board',
    items: [{ label: 'Interview board', to: '/interviews', roles: [HR, HM] }],
  },
  {
    label: 'Self-service',
    items: [
      { label: 'My profile', to: '/me/profile', roles: ALL_ROLES },
      { label: 'Onboarding', to: '/me/onboarding', roles: ALL_ROLES },
      { label: 'Leave', to: '/me/leave', roles: ALL_ROLES },
      { label: 'Attendance', to: '/me/attendance', roles: ALL_ROLES },
      { label: 'Payslips', to: '/me/payslips', roles: ALL_ROLES, slice: 'S4' },
    ],
  },
  {
    label: 'HR admin',
    items: [
      { label: 'Employees', to: '/admin/employees', roles: [HR, HM, PAY], labels: { [HM]: 'My team' } },
      { label: 'Onboarding', to: '/admin/onboarding', roles: [HR, HM] },
      { label: 'Approvals', to: '/admin/approvals', roles: [HR, HM] },
      { label: 'Timesheets', to: '/admin/timesheets', roles: [HR, HM, PAY], labels: { [HM]: 'Team timesheets' } },
      { label: 'Reviews', to: '/admin/reviews', roles: [HR, HM], slice: 'S5' },
      { label: 'Offboarding', to: '/admin/offboarding', roles: [HR, HM, PAY], slice: 'S5' },
      { label: 'Audit log', to: '/admin/audit', roles: [HR], slice: 'S5' },
    ],
  },
  {
    label: 'Settings',
    items: [
      { label: 'Leave types', to: '/settings/leave-types', roles: [HR] },
      { label: 'Public holidays', to: '/settings/holidays', roles: [HR] },
    ],
  },
  {
    label: 'Payroll',
    items: [{ label: 'Payroll periods', to: '/payroll', roles: [PAY, HR], slice: 'S4' }],
  },
  {
    label: 'Reports',
    items: [{ label: 'Reports', to: '/reports', roles: [HR, HM, PAY], slice: 'S5' }],
  },
];

/** Menu groups for one role; groups with no visible item are dropped. */
export function menuForRole(role) {
  return NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items
      .filter((item) => item.roles.includes(role))
      .map((item) => ({ ...item, label: item.labels?.[role] ?? item.label })),
  })).filter((group) => group.items.length > 0);
}

/** In-app module routes (everything except the dashboard and the public Careers link). */
export const MODULE_ROUTES = NAV_GROUPS.flatMap((group) =>
  group.items
    .filter((item) => !item.external && item.to !== '/')
    .map((item) => ({ ...item, group: group.label })),
);
