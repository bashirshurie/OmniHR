import { humanize } from '../../lib/format';

// Mirror backend apps.employees.models choices.
export const EMPLOYEE_STATUSES = ['onboarding', 'active', 'offboarding', 'terminated'];
export const EMPLOYEE_STATUS_OPTIONS = EMPLOYEE_STATUSES.map((value) => ({ value, label: humanize(value) }));

/** Checklist groups, in display order (OnboardingTask.owner_role). */
export const OWNER_GROUPS = [
  { role: 'HR_ADMIN', label: 'HR' },
  { role: 'HIRING_MANAGER', label: 'Manager' },
  { role: 'EMPLOYEE', label: 'Employee' },
];

/** Editable sets (D-29 for HR, D-32 for self). employee_no and status are never editable. */
export const HR_EDITABLE = ['job_title', 'department', 'manager', 'base_salary', 'hire_date', 'phone', 'address'];
export const SELF_EDITABLE = ['phone', 'address'];
