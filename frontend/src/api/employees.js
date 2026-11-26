import { api } from './client';

const data = (response) => response.data;

/** Query-key roots for people data (S2). Dashboard tiles use KEYS.dashboard from recruitment.js. */
export const PEOPLE_KEYS = {
  employees: 'employees',
  onboardingTasks: 'onboarding-tasks',
  myEmployee: 'me-employee',
};

/** After any people action: lists, details, my record and dashboard counts refetch. */
export function invalidatePeople(queryClient) {
  return Promise.all(
    [PEOPLE_KEYS.employees, PEOPLE_KEYS.onboardingTasks, PEOPLE_KEYS.myEmployee, 'dashboard'].map((key) =>
      queryClient.invalidateQueries({ queryKey: [key] }),
    ),
  );
}

/**
 * Split the one-time temporary password off a create / accept response (A-05, BR-36).
 * `receive(secret)` hands it straight to the TempPasswordModal; the value that is returned —
 * and therefore kept by TanStack Query as mutation data — never contains it.
 */
export async function withoutTempPassword(request, receive) {
  const { temp_password: secret, ...rest } = await request;
  receive(rest, secret ?? null);
  return rest;
}

export const employeesApi = {
  list: (params) => api.get('employees/', { params }).then(data),
  get: (id) => api.get(`employees/${id}/`).then(data),
  /** Response carries temp_password — always wrap in withoutTempPassword(). */
  create: (body) => api.post('employees/', body).then(data),
  update: (id, body) => api.patch(`employees/${id}/`, body).then(data),
  /** GET me/employee/ — own record (any role, D-32); 404 when the user has none. */
  me: () => api.get('me/employee/').then(data),
};

export const onboardingApi = {
  list: (params) => api.get('onboarding-tasks/', { params }).then(data),
  complete: (id) => api.post(`onboarding-tasks/${id}/complete/`).then(data),
  /** HR only (D-58): re-open a completed task; reason ≥ 5 characters. */
  reopen: (id, reason) => api.post(`onboarding-tasks/${id}/reopen/`, { reason }).then(data),
};
