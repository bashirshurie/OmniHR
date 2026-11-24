import { api } from './client';

const data = (response) => response.data;

/** Reports (X02, D-47): computed live on every request; `reports` keys refetch after any action. */
export const REPORT_KEYS = { reports: 'reports' };

const get = (name) => (params) => api.get(`reports/${name}/`, { params }).then(data);

export const reportsApi = {
  summary: get('summary'),
  recruitment: get('recruitment'),
  headcount: get('headcount'),
  leave: get('leave'),
  attendance: get('attendance'),
  payroll: get('payroll'),
};
