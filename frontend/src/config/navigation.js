import { ALL_ROLES, ROLES } from './roles';

const { HR_ADMIN: HR, HIRING_MANAGER: HM, PAYROLL_OFFICER: PAY } = ROLES;

/**
 * Sidebar menu and route guards come from this one list (SPEC §7 RBAC, D-12).
 * `icon` = key in NAV_ICONS (components/ui/icons.jsx).
 * `labels` = a per-role menu label (e.g. HM sees Employees as "My team").
 */
export const NAV_GROUPS = [
  {
    label: 'Overview',
    items: [{ icon: 'dashboard', label: 'Dashboard', to: '/', roles: ALL_ROLES }],
  },
  {
    label: 'Careers',
    items: [{ icon: 'globe', label: 'Careers site', to: '/careers', roles: ALL_ROLES, external: true }],
  },
  {
    label: 'ATS',
    items: [
      { icon: 'briefcase', label: 'Requisitions', to: '/ats/requisitions', roles: [HR, HM] },
      { icon: 'pipeline', label: 'Pipeline', to: '/ats/pipeline', roles: [HR, HM] },
      { icon: 'offer', label: 'Offers', to: '/ats/offers', roles: [HR, HM] },
    ],
  },
  {
    label: 'Interview board',
    items: [{ icon: 'calendar', label: 'Interview board', to: '/interviews', roles: [HR, HM] }],
  },
  {
    label: 'Self-service',
    items: [
      { icon: 'user', label: 'My profile', to: '/me/profile', roles: ALL_ROLES },
      { icon: 'checklist', label: 'Onboarding', to: '/me/onboarding', roles: ALL_ROLES },
      { icon: 'leave', label: 'Leave', to: '/me/leave', roles: ALL_ROLES },
      { icon: 'clock', label: 'Attendance', to: '/me/attendance', roles: ALL_ROLES },
      { icon: 'payslip', label: 'Payslips', to: '/me/payslips', roles: ALL_ROLES },
      { icon: 'star', label: 'My reviews', to: '/me/reviews', roles: ALL_ROLES },
    ],
  },
  {
    label: 'HR admin',
    items: [
      { icon: 'users', label: 'Employees', to: '/admin/employees', roles: [HR, HM, PAY], labels: { [HM]: 'My team' } },
      { icon: 'checklist', label: 'Onboarding', to: '/admin/onboarding', roles: [HR, HM] },
      { icon: 'approvals', label: 'Approvals', to: '/admin/approvals', roles: [HR, HM] },
      { icon: 'timesheet', label: 'Timesheets', to: '/admin/timesheets', roles: [HR, HM, PAY], labels: { [HM]: 'Team timesheets' } },
      { icon: 'star', label: 'Reviews', to: '/admin/reviews', roles: [HR, HM] },
      { icon: 'exit', label: 'Offboarding', to: '/admin/offboarding', roles: [HR, HM, PAY] },
      { icon: 'audit', label: 'Audit log', to: '/admin/audit', roles: [HR] },
    ],
  },
  {
    label: 'Settings',
    items: [
      { icon: 'tag', label: 'Leave types', to: '/settings/leave-types', roles: [HR] },
      { icon: 'holiday', label: 'Public holidays', to: '/settings/holidays', roles: [HR] },
    ],
  },
  {
    label: 'Payroll',
    items: [{ icon: 'payroll', label: 'Payroll periods', to: '/payroll', roles: [PAY, HR] }],
  },
  {
    label: 'Reports',
    items: [{ icon: 'reports', label: 'Reports', to: '/reports', roles: [HR, HM, PAY] }],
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
