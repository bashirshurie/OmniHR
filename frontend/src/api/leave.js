import { api } from './client';

const data = (response) => response.data;

/** Query-key roots for leave and attendance data (S3). */
export const LEAVE_KEYS = {
  leaveTypes: 'leave-types',
  holidays: 'public-holidays',
  balances: 'leave-balances',
  requests: 'leave-requests',
  preview: 'leave-preview',
  attendance: 'attendance',
  timesheets: 'timesheets',
  calendar: 'calendar',
};

/** After any leave / attendance action: balances, queues, timesheets and dashboard tiles refetch. */
export function invalidateLeave(queryClient) {
  const keys = [
    LEAVE_KEYS.leaveTypes,
    LEAVE_KEYS.holidays,
    LEAVE_KEYS.balances,
    LEAVE_KEYS.requests,
    LEAVE_KEYS.attendance,
    LEAVE_KEYS.timesheets,
    'dashboard',
  ];
  return Promise.all(keys.map((key) => queryClient.invalidateQueries({ queryKey: [key] })));
}

export const leaveTypesApi = {
  list: (params) => api.get('leave-types/', { params }).then(data),
  create: (body) => api.post('leave-types/', body).then(data),
  update: (id, body) => api.patch(`leave-types/${id}/`, body).then(data),
  remove: (id) => api.delete(`leave-types/${id}/`),
};

export const holidaysApi = {
  list: (params) => api.get('public-holidays/', { params }).then(data),
  create: (body) => api.post('public-holidays/', body).then(data),
  update: (id, body) => api.patch(`public-holidays/${id}/`, body).then(data),
  remove: (id) => api.delete(`public-holidays/${id}/`),
};

export const balancesApi = {
  list: (params) => api.get('leave-balances/', { params }).then(data),
};

export const leaveRequestsApi = {
  /** `exclude_self: true` leaves out my own requests (approvals queue, D-39). */
  list: (params) => api.get('leave-requests/', { params }).then(data),
  create: (body) => api.post('leave-requests/', body).then(data),
  /** {working_days, available (null = no balance needed), enough} — no writes. */
  preview: (params) => api.get('leave-requests/preview/', { params }).then(data),
  approve: (id, decisionNote) => api.post(`leave-requests/${id}/approve/`, { decision_note: decisionNote }).then(data),
  reject: (id, decisionNote) => api.post(`leave-requests/${id}/reject/`, { decision_note: decisionNote }).then(data),
  cancel: (id) => api.post(`leave-requests/${id}/cancel/`).then(data),
};

export const attendanceApi = {
  list: (params) => api.get('attendance/', { params }).then(data),
  clockIn: () => api.post('attendance/clock-in/').then(data),
  clockOut: () => api.post('attendance/clock-out/').then(data),
  correct: (id, body) => api.post(`attendance/${id}/correct/`, body).then(data),
};

export const timesheetsApi = {
  /** month = 'YYYY-MM'; employee omitted = myself. */
  get: ({ month, employee }) =>
    api.get('timesheets/', { params: { month, ...(employee ? { employee } : {}) } }).then(data),
};

/** {work_week: ['SAT', …], weekend: ['FRI'], work_day_hours: 8, timezone} — the server's effective calendar. */
export const calendarApi = {
  get: () => api.get('calendar/').then(data),
};
