import { useQuery } from '@tanstack/react-query';
import { employeesApi, PEOPLE_KEYS } from '../../api/employees';

/**
 * Employees I may review (D-49): HR everyone current, a Hiring Manager their team. Never myself.
 * Terminated employees are left out of the picker (their past reviews stay listed).
 */
export function useReviewableEmployees(user, { enabled = true } = {}) {
  const isHM = user.role === 'HIRING_MANAGER';
  return useQuery({
    queryKey: [PEOPLE_KEYS.employees, 'reviewable', isHM ? user.employee_id : 'all'],
    queryFn: () =>
      employeesApi.list({
        status: ['onboarding', 'active', 'offboarding'],
        ordering: 'user__full_name',
        page_size: 100,
        ...(isHM ? { manager: user.employee_id ?? -1 } : {}),
      }),
    select: (page) =>
      page.results
        .filter((e) => e.user !== user.id)
        .map((e) => ({ value: String(e.id), label: `${e.full_name} (${e.employee_no})` })),
    staleTime: 60_000,
    enabled,
  });
}
