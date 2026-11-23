// Mirrors backend apps.accounts.models.Role.
export const ROLES = Object.freeze({
  HR_ADMIN: 'HR_ADMIN',
  HIRING_MANAGER: 'HIRING_MANAGER',
  EMPLOYEE: 'EMPLOYEE',
  PAYROLL_OFFICER: 'PAYROLL_OFFICER',
});

export const ALL_ROLES = Object.values(ROLES);

export const ROLE_LABELS = Object.freeze({
  HR_ADMIN: 'HR Admin',
  HIRING_MANAGER: 'Hiring Manager',
  EMPLOYEE: 'Employee',
  PAYROLL_OFFICER: 'Payroll Officer',
});

export function roleLabel(role) {
  return ROLE_LABELS[role] ?? role;
}
