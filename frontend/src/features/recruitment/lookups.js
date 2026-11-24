import { useQuery } from '@tanstack/react-query';
import { jobsApi, KEYS, lookupsApi } from '../../api/recruitment';

const FIVE_MINUTES = 5 * 60_000;

export function useDepartments() {
  return useQuery({ queryKey: [KEYS.departments], queryFn: lookupsApi.departments, staleTime: FIVE_MINUTES });
}

/** Active HR Admins and Hiring Managers of my company (D-18, D-23). */
export function useInterviewers() {
  return useQuery({
    queryKey: [KEYS.users, 'interviewers'],
    queryFn: () => lookupsApi.users({ role: ['HR_ADMIN', 'HIRING_MANAGER'] }),
    staleTime: FIVE_MINUTES,
  });
}

/** Jobs I can see (HR: all; HM: own) — for filter dropdowns and ownership checks. */
export function useJobOptions() {
  return useQuery({
    queryKey: [KEYS.jobs, 'options'],
    queryFn: () => jobsApi.list({ page_size: 100, ordering: 'title' }),
    staleTime: 60_000,
  });
}
