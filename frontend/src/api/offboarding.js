import { api } from './client';

const data = (response) => response.data;

/** Query-key root for offboardings (S5). */
export const OFFBOARDING_KEYS = { offboardings: 'offboardings' };

export function invalidateOffboarding(queryClient) {
  return Promise.all(
    [OFFBOARDING_KEYS.offboardings, 'dashboard', 'reports'].map((key) =>
      queryClient.invalidateQueries({ queryKey: [key] }),
    ),
  );
}

/** Offboarding (F12, BR-32, D-48…D-52). Never deleted. */
export const offboardingsApi = {
  list: (params) => api.get('offboardings/', { params }).then(data),
  get: (id) => api.get(`offboardings/${id}/`).then(data),
  /** { employee, last_day, reason, notes } */
  create: (body) => api.post('offboardings/', body).then(data),
  completeItem: (id, key) => api.post(`offboardings/${id}/checklist/${key}/complete/`).then(data),
  /** 409 invalid_transition before last_day; 409 checklist_incomplete with fields.checklist (D-50). */
  complete: (id) => api.post(`offboardings/${id}/complete/`).then(data),
  cancel: (id) => api.post(`offboardings/${id}/cancel/`).then(data),
  /** The offboarding of one employee, or null (1:1). */
  forEmployee: (employeeId) =>
    api
      .get('offboardings/', { params: { employee: employeeId, page_size: 1 } })
      .then((response) => response.data.results[0] ?? null),
};
