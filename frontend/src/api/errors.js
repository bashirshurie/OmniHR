import axios from 'axios';

const DEFAULT_MESSAGES = {
  0: 'Cannot reach the server. Check your connection and try again.',
  400: 'Some fields are invalid.',
  401: 'Your session has expired. Please sign in again.',
  403: 'You do not have permission to do this.',
  404: 'Not found.',
  409: 'This action conflicts with the current state.',
  429: 'Too many requests. Please wait and try again.',
};

/** Every API failure in the app is an ApiError shaped like SPEC §8: {status, code, message, fields}. */
export class ApiError extends Error {
  constructor({ status, code, message, fields = {}, retryAfter = null }) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.retryAfter = retryAfter;
  }
}

export function normalizeError(error) {
  if (error instanceof ApiError || axios.isCancel(error)) return error;

  const response = error?.response;
  if (!response) {
    return new ApiError({ status: 0, code: 'network_error', message: DEFAULT_MESSAGES[0] });
  }

  const { status, data, headers } = response;
  const retryAfterHeader = Number.parseInt(headers?.['retry-after'], 10);
  const retryAfter = Number.isFinite(retryAfterHeader) ? retryAfterHeader : null;
  const body = data?.error;

  if (body && typeof body === 'object') {
    return new ApiError({
      status,
      code: body.code || 'error',
      message: body.message || DEFAULT_MESSAGES[status] || 'Something went wrong.',
      fields: body.fields && typeof body.fields === 'object' ? body.fields : {},
      retryAfter,
    });
  }

  return new ApiError({
    status,
    code: status >= 500 ? 'server_error' : 'error',
    message: DEFAULT_MESSAGES[status] || 'Something went wrong. Please try again.',
    retryAfter,
  });
}

/** First message of a field error value (DRF sends lists, sometimes nested). */
export function firstMessage(value) {
  if (Array.isArray(value)) return firstMessage(value[0]);
  if (value && typeof value === 'object') return firstMessage(Object.values(value)[0]);
  return value == null ? '' : String(value);
}

/**
 * Put server `fields` errors onto react-hook-form fields.
 * Returns a message for anything that could not be shown under a field (or null).
 */
export function applyFieldErrors(error, setError, knownFields) {
  const leftovers = [];
  for (const [name, value] of Object.entries(error?.fields ?? {})) {
    if (knownFields.includes(name)) {
      setError(name, { type: 'server', message: firstMessage(value) });
    } else {
      leftovers.push(firstMessage(value));
    }
  }
  if (leftovers.length) return leftovers.join(' ');
  if (Object.keys(error?.fields ?? {}).length) return null;
  return error?.message || 'Something went wrong. Please try again.';
}
