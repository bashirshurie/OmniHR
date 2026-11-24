import { api } from './client';

const data = (response) => response.data;

export const AUDIT_KEYS = { audit: 'audit-logs' };

/** Audit trail (X03, BR-36): HR Admin only, read-only. */
export const auditApi = {
  list: (params) => api.get('audit-logs/', { params }).then(data),
};
