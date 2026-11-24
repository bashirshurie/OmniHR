import { api } from './client';

const data = (response) => response.data;

/** Query-key root for reviews (S5). Dashboard tiles use 'dashboard'. */
export const REVIEW_KEYS = { reviews: 'reviews' };

export function invalidateReviews(queryClient) {
  return Promise.all(
    [REVIEW_KEYS.reviews, 'dashboard', 'reports'].map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
  );
}

/** Performance reviews (F11, BR-31, D-49). Drafts are never visible to the reviewed employee (404). */
export const reviewsApi = {
  list: (params) => api.get('reviews/', { params }).then(data),
  get: (id) => api.get(`reviews/${id}/`).then(data),
  create: (body) => api.post('reviews/', body).then(data),
  /** Draft only: period, the four ratings and the texts. */
  update: (id, body) => api.patch(`reviews/${id}/`, body).then(data),
  submit: (id) => api.post(`reviews/${id}/submit/`).then(data),
  acknowledge: (id, comment) => api.post(`reviews/${id}/acknowledge/`, { comment }).then(data),
};
