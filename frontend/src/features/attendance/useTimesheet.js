import { useQuery } from '@tanstack/react-query';
import { LEAVE_KEYS, timesheetsApi } from '../../api/leave';

/** Timesheet of one month; `employee` omitted = mine. Key under LEAVE_KEYS.timesheets (refreshed by actions). */
export function useTimesheet({ month, employee, enabled = true }) {
  return useQuery({
    queryKey: [LEAVE_KEYS.timesheets, employee ?? 'me', month],
    queryFn: () => timesheetsApi.get({ month, employee }),
    enabled: enabled && Boolean(month),
  });
}
