import { api } from './client';

const data = (response) => response.data;

/** Query-key roots; every recruitment query starts with one of these so invalidation is simple. */
export const KEYS = {
  jobs: 'jobs',
  applications: 'applications',
  interviews: 'interviews',
  offers: 'offers',
  dashboard: 'dashboard',
  departments: 'departments',
  users: 'users',
  publicJobs: 'public-jobs',
};

/** After any recruitment action: lists, details, badges and dashboard counts refetch. */
export function invalidateRecruitment(queryClient) {
  return Promise.all(
    [KEYS.jobs, KEYS.applications, KEYS.interviews, KEYS.offers, KEYS.dashboard].map((key) =>
      queryClient.invalidateQueries({ queryKey: [key] }),
    ),
  );
}

export const jobsApi = {
  list: (params) => api.get('jobs/', { params }).then(data),
  get: (id) => api.get(`jobs/${id}/`).then(data),
  create: (body) => api.post('jobs/', body).then(data),
  update: (id, body) => api.patch(`jobs/${id}/`, body).then(data),
  remove: (id) => api.delete(`jobs/${id}/`),
  /** submit | approve | reject {reason} | revise | close */
  action: (id, action, body = {}) => api.post(`jobs/${id}/${action}/`, body).then(data),
};

export const applicationsApi = {
  list: (params) => api.get('applications/', { params }).then(data),
  get: (id) => api.get(`applications/${id}/`).then(data),
  /** to: screening | rejected (reason required) | withdrawn */
  transition: (id, body) => api.post(`applications/${id}/transition/`, body).then(data),
  saveScore: (id, body) => api.post(`applications/${id}/scores/`, body).then(data),
  cv: (id) => api.get(`applications/${id}/cv/`, { responseType: 'blob' }).then(data),
};

export const interviewsApi = {
  list: (params) => api.get('interviews/', { params }).then(data),
  create: (body) => api.post('interviews/', body).then(data),
  /** Reschedule / edit a scheduled interview (D-57): only the changed fields. */
  update: (id, body) => api.patch(`interviews/${id}/`, body).then(data),
  /** complete {feedback, rating} | cancel | no_show */
  action: (id, action, body = {}) => api.post(`interviews/${id}/${action}/`, body).then(data),
};

export const offersApi = {
  list: (params) => api.get('offers/', { params }).then(data),
  get: (id) => api.get(`offers/${id}/`).then(data),
  create: (body) => api.post('offers/', body).then(data),
  update: (id, body) => api.patch(`offers/${id}/`, body).then(data),
  /** submit | approve | send | accept | decline */
  action: (id, action) => api.post(`offers/${id}/${action}/`).then(data),
  letter: (id) => api.get(`offers/${id}/letter/`).then(data),
};

export const lookupsApi = {
  departments: () => api.get('departments/', { params: { page_size: 100, ordering: 'name' } }).then(data),
  /** D-23: active users of my company, e.g. { role: ['HR_ADMIN', 'HIRING_MANAGER'] } */
  users: (params) => api.get('users/', { params: { page_size: 100, ...params } }).then(data),
};

export const publicApi = {
  jobs: (slug) => api.get(`public/companies/${slug}/jobs/`, { params: { page_size: 100 } }).then(data),
  job: (slug, id) => api.get(`public/companies/${slug}/jobs/${id}/`).then(data),
  apply: (slug, formData) => api.post(`public/companies/${slug}/applications/`, formData).then(data),
};
