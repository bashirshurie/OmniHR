import axios from 'axios';

/** User-facing wording for failures that carry no message of ours (network, gateway, plain 5xx). */
export const MESSAGES = {
  unreachable: "Can't reach OmniHR right now. Check your internet connection and try again.",
  unavailable: 'OmniHR is temporarily unavailable. Please try again in a minute.',
  serverError: 'Something went wrong on our side. Please try again.',
  generic: 'Something went wrong. Please try again.',
};

const DEFAULT_MESSAGES = {
  400: 'Some fields are invalid.',
  401: 'Your session has expired. Please sign in again.',
  403: 'You do not have permission to do this.',
  404: 'Not found.',
  409: 'This action conflicts with the current state.',
};

const GATEWAY_STATUSES = new Set([502, 503, 504]);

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

/** Retry-After as whole seconds: either delta-seconds or an HTTP date (RFC 9110 §10.2.3). */
export function parseRetryAfter(value, now = Date.now()) {
  if (value == null || value === '') return null;
  const text = String(value).trim();
  if (/^\d+$/.test(text)) return Number.parseInt(text, 10);
  const date = Date.parse(text);
  return Number.isFinite(date) ? Math.max(0, Math.ceil((date - now) / 1000)) : null;
}

export function throttleMessage(retryAfter) {
  if (!Number.isFinite(retryAfter) || retryAfter <= 0) {
    return 'Too many attempts. Please wait a minute and try again.';
  }
  if (retryAfter >= 120) {
    return `Too many attempts. Please wait about ${Math.ceil(retryAfter / 60)} minutes and try again.`;
  }
  return `Too many attempts. Please wait ${retryAfter} ${retryAfter === 1 ? 'second' : 'seconds'} and try again.`;
}

/**
 * True when the failure says nothing about the request itself: the server could not be reached,
 * is overloaded / restarting, or asked us to slow down. Such errors must never end a session.
 */
export function isTransientError(error) {
  const status = error?.status;
  return status === 0 || status === 429 || status >= 500;
}

export function normalizeError(error) {
  if (error instanceof ApiError || axios.isCancel(error)) return error;

  const response = error?.response;
  // No response at all: backend down without a proxy, offline, DNS, CORS, timeout.
  if (!response) {
    return new ApiError({ status: 0, code: 'network_error', message: MESSAGES.unreachable });
  }

  const { status, data, headers } = response;
  const retryAfter = parseRetryAfter(headers?.['retry-after']);

  // Server-side failures: never show the body (it may be an Nginx HTML page or a debug stack trace).
  if (GATEWAY_STATUSES.has(status)) {
    return new ApiError({ status, code: 'service_unavailable', message: MESSAGES.unavailable, retryAfter });
  }
  if (status >= 500) {
    return new ApiError({ status, code: 'server_error', message: MESSAGES.serverError });
  }
  if (status === 429) {
    return new ApiError({ status, code: 'throttled', message: throttleMessage(retryAfter), retryAfter });
  }

  // Our own error envelope: {"error": {"code", "message", "fields"}} — shown as the server wrote it.
  const body = data && typeof data === 'object' ? data.error : null;
  if (body && typeof body === 'object') {
    return new ApiError({
      status,
      code: typeof body.code === 'string' ? body.code : 'error',
      message:
        typeof body.message === 'string' && body.message ? body.message : DEFAULT_MESSAGES[status] || MESSAGES.generic,
      fields: body.fields && typeof body.fields === 'object' ? body.fields : {},
      retryAfter,
    });
  }

  // Anything else (HTML error page, empty body, unknown JSON): a fixed message, never the raw body.
  return new ApiError({ status, code: 'error', message: DEFAULT_MESSAGES[status] || MESSAGES.generic, retryAfter });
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
  return error?.message || MESSAGES.generic;
}
