import { api } from './client';

const data = (response) => response.data;

/** Query-key roots for payroll data (S4). Dashboard tiles use KEYS.dashboard ('dashboard'). */
export const PAYROLL_KEYS = {
  periods: 'payroll-periods',
  inputs: 'payroll-inputs',
  payslips: 'payslips',
};

/** After any payroll action: periods, inputs, payslips and dashboard tiles refetch. */
export function invalidatePayroll(queryClient) {
  return Promise.all(
    [PAYROLL_KEYS.periods, PAYROLL_KEYS.inputs, PAYROLL_KEYS.payslips, 'dashboard'].map((key) =>
      queryClient.invalidateQueries({ queryKey: [key] }),
    ),
  );
}

/** Save a Blob as a file through a temporary <a download>. */
function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function filenameFrom(disposition, fallback) {
  const match = /filename="?([^";]+)"?/i.exec(disposition || '');
  return match ? match[1] : fallback;
}

export const periodsApi = {
  list: (params) => api.get('payroll-periods/', { params }).then(data),
  get: (id) => api.get(`payroll-periods/${id}/`).then(data),
  /** month = 'YYYY-MM' (BR-26: one period per month → 409 period_exists). */
  create: (month) => api.post('payroll-periods/', { month }).then(data),
  recalculate: (id) => api.post(`payroll-periods/${id}/recalculate/`).then(data),
  submit: (id) => api.post(`payroll-periods/${id}/submit/`).then(data),
  approve: (id) => api.post(`payroll-periods/${id}/approve/`).then(data),
  returnToDraft: (id, returnNote) => api.post(`payroll-periods/${id}/return/`, { return_note: returnNote }).then(data),
  /** CSV through axios (the Bearer token is in memory, so a plain link would be unauthenticated). */
  exportCsv: async (period) => {
    const response = await api.get(`payroll-periods/${period.id}/export/`, { responseType: 'blob' });
    saveBlob(response.data, filenameFrom(response.headers?.['content-disposition'], `payroll-${period.label}.csv`));
  },
};

export const inputsApi = {
  list: (params) => api.get('payroll-inputs/', { params }).then(data),
  /**
   * Every input matching `params`, page by page (S4-b decision 1): one company's payroll is
   * small, and totals must add up everything shown, not one page of it.
   */
  listAll: async (params) => {
    const rows = [];
    for (let page = 1; ; page += 1) {
      const result = await api.get('payroll-inputs/', { params: { ...params, page, page_size: 100 } }).then(data);
      rows.push(...result.results);
      if (!result.next) return rows;
    }
  },
  /** Only allowances, other_deductions, note (BR-28); totals come back recomputed. */
  update: (id, body) => api.patch(`payroll-inputs/${id}/`, body).then(data),
};

/** Payslips = inputs of approved periods only; own for every role, everyone's for HR / Payroll (D-45). */
export const payslipsApi = {
  list: (params) => api.get('payslips/', { params }).then(data),
  get: (id) => api.get(`payslips/${id}/`).then(data),
};
