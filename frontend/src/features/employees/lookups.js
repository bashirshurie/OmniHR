import { useQuery } from '@tanstack/react-query';
import { employeesApi, PEOPLE_KEYS } from '../../api/employees';

/** Employees I can see who can be a manager (active or onboarding), for pickers and filters. */
export function useManagerOptions({ enabled = true } = {}) {
  return useQuery({
    queryKey: [PEOPLE_KEYS.employees, 'manager-options'],
    queryFn: () =>
      employeesApi.list({ status: ['active', 'onboarding'], ordering: 'user__full_name', page_size: 100 }),
    select: (page) =>
      page.results.map((e) => ({ value: String(e.id), label: `${e.full_name} (${e.employee_no})` })),
    staleTime: 60_000,
    enabled,
  });
}

/** My own Employee record (me/employee/); `data` is null when I have none (404). */
export function useMyEmployee() {
  return useQuery({
    queryKey: [PEOPLE_KEYS.myEmployee],
    queryFn: () =>
      employeesApi.me().catch((error) => {
        if (error?.status === 404) return null;
        throw error;
      }),
  });
}
