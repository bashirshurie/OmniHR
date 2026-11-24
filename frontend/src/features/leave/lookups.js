import { useQuery } from '@tanstack/react-query';
import { balancesApi, calendarApi, LEAVE_KEYS, leaveTypesApi } from '../../api/leave';
import { businessDate } from '../../lib/format';

export const currentYear = () => Number(businessDate().slice(0, 4));

/** Every leave type of the company (every role may read them). */
export function useLeaveTypes() {
  return useQuery({
    queryKey: [LEAVE_KEYS.leaveTypes, 'all'],
    queryFn: () => leaveTypesApi.list({ page_size: 100 }),
    select: (page) => page.results,
    staleTime: 60_000,
  });
}

/** Balances of one employee for one year (default: me, this year). */
export function useBalances({ employee, year = currentYear(), enabled = true } = {}) {
  return useQuery({
    queryKey: [LEAVE_KEYS.balances, { employee, year }],
    queryFn: () => balancesApi.list({ employee, year, page_size: 100 }),
    select: (page) => page.results,
    enabled: enabled && employee != null,
  });
}

/**
 * The "annual leave" balance without trusting names: among balances whose type is paid and
 * requires a balance, the one whose type has the largest annual_days (Annual 21 > Sick 10).
 * null when there is none.
 */
export function pickAnnualBalance(balances = [], types = []) {
  const byId = new Map(types.map((type) => [type.id, type]));
  let best = null;
  for (const balance of balances) {
    const type = byId.get(balance.leave_type);
    if (!type || !type.is_paid || !type.requires_balance) continue;
    if (!best || Number(type.annual_days) > Number(byId.get(best.leave_type).annual_days)) best = balance;
  }
  return best;
}

/** '12.0' → '12', '2.5' → '2.5'. */
export function formatDays(value) {
  if (value === null || value === undefined || value === '') return '—';
  return String(Number(value));
}

export function plural(value, word = 'day') {
  return `${formatDays(value)} ${word}${Number(value) === 1 ? '' : 's'}`;
}

/** 'YYYY-MM' of today in Nairobi. */
export const currentMonth = () => businessDate().slice(0, 7);

const DAY_NAMES = {
  MON: 'Monday',
  TUE: 'Tuesday',
  WED: 'Wednesday',
  THU: 'Thursday',
  FRI: 'Friday',
  SAT: 'Saturday',
  SUN: 'Sunday',
};

/** ['SAT','SUN','MON','TUE','WED','THU'] → 'Saturday–Thursday' (a run) or 'Saturday and Sunday' (not a run of 3+). */
export function describeDays(codes = []) {
  if (codes.length === 0) return '';
  const order = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'];
  const consecutive = codes.every(
    (code, i) => i === 0 || order.indexOf(code) === (order.indexOf(codes[i - 1]) + 1) % 7,
  );
  if (codes.length > 2 && consecutive) return `${DAY_NAMES[codes[0]]}–${DAY_NAMES[codes[codes.length - 1]]}`;
  return codes.map((code) => DAY_NAMES[code] ?? code).join(' and ');
}

/**
 * The server's effective business calendar (calendar/, D-41). Texts and weekend hints use it
 * instead of a constant, so the UI always matches what the server counts.
 * data: {workWeek, weekend, hours, workWeekText: 'Saturday–Thursday', weekendText: 'Friday'}
 */
export function useCalendar() {
  return useQuery({
    queryKey: [LEAVE_KEYS.calendar],
    queryFn: calendarApi.get,
    staleTime: Infinity,
    select: (cal) => ({
      workWeek: cal.work_week,
      weekend: cal.weekend,
      hours: cal.work_day_hours,
      workWeekText: describeDays(cal.work_week),
      weekendText: describeDays(cal.weekend) || 'none',
    }),
  });
}
