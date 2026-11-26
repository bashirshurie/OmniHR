import { describe, expect, it, vi } from 'vitest';
import {
  ApiError,
  applyFieldErrors,
  firstMessage,
  isTransientError,
  MESSAGES,
  normalizeError,
  parseRetryAfter,
  throttleMessage,
} from './errors';

/** An axios-like error with a response (no network involved). */
const axiosError = (status, data = '', headers = {}) => ({ isAxiosError: true, response: { status, data, headers } });

describe('normalizeError', () => {
  it('no response at all → network_error with the unreachable message', () => {
    const error = normalizeError({ isAxiosError: true, message: 'Network Error' });
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 0, code: 'network_error', message: MESSAGES.unreachable });
    expect(isTransientError(error)).toBe(true);
  });

  it.each([502, 503, 504])('HTML %i from the gateway → service_unavailable, never the page body', (status) => {
    const error = normalizeError(axiosError(status, '<html><body><h1>502 Bad Gateway</h1>nginx</body></html>'));
    expect(error).toMatchObject({ status, code: 'service_unavailable', message: MESSAGES.unavailable });
    expect(error.message).not.toMatch(/nginx|html/i);
  });

  it('500 with a stack trace → generic server_error, the trace is not shown', () => {
    const trace = 'Traceback (most recent call last):\n  File "/srv/omnihr/app/views.py", line 12\nKeyError: secret';
    const error = normalizeError(axiosError(500, trace));
    expect(error).toMatchObject({ status: 500, code: 'server_error', message: MESSAGES.serverError });
    expect(error.message).not.toContain('Traceback');
  });

  it('500 even with our envelope shows the fixed message', () => {
    const error = normalizeError(axiosError(500, { error: { code: 'boom', message: 'internal detail' } }));
    expect(error.message).toBe(MESSAGES.serverError);
  });

  it('429 with Retry-After seconds → throttled, wait time in the message', () => {
    const error = normalizeError(axiosError(429, { detail: 'x' }, { 'retry-after': '30' }));
    expect(error).toMatchObject({ status: 429, code: 'throttled', retryAfter: 30 });
    expect(error.message).toBe('Too many attempts. Please wait 30 seconds and try again.');
    expect(isTransientError(error)).toBe(true);
  });

  it('429 without Retry-After → "wait a minute"', () => {
    const error = normalizeError(axiosError(429));
    expect(error.retryAfter).toBeNull();
    expect(error.message).toBe('Too many attempts. Please wait a minute and try again.');
  });

  it('our {"error": …} body keeps code, message and field errors', () => {
    const body = {
      error: { code: 'validation_error', message: 'Some fields are invalid.', fields: { end_date: ['End before start.'] } },
    };
    const error = normalizeError(axiosError(400, body));
    expect(error).toMatchObject({ status: 400, code: 'validation_error', fields: { end_date: ['End before start.'] } });
    expect(isTransientError(error)).toBe(false);
  });

  it('a 409 business rule keeps the server message', () => {
    const body = { error: { code: 'insufficient_balance', message: 'Requested 3 days but only 2 are available.' } };
    expect(normalizeError(axiosError(409, body))).toMatchObject({
      code: 'insufficient_balance',
      message: 'Requested 3 days but only 2 are available.',
    });
  });

  it('login 401 invalid_credentials keeps its code (the login form words it) and is not an outage', () => {
    const body = { error: { code: 'invalid_credentials', message: 'Invalid email or password.' } };
    const error = normalizeError(axiosError(401, body));
    expect(error).toMatchObject({ status: 401, code: 'invalid_credentials', message: 'Invalid email or password.' });
    expect(isTransientError(error)).toBe(false);
  });

  it('401 without a body → the session-expired default message', () => {
    expect(normalizeError(axiosError(401, '')).message).toBe('Your session has expired. Please sign in again.');
  });

  it('an envelope without a message falls back to the status default', () => {
    expect(normalizeError(axiosError(403, { error: { code: 'forbidden' } })).message).toBe(
      'You do not have permission to do this.',
    );
  });

  it('unknown HTML on a 4xx → fixed message, never the raw body', () => {
    expect(normalizeError(axiosError(404, '<html>Not Found</html>'))).toMatchObject({ code: 'error', message: 'Not found.' });
  });

  it('an ApiError passes through unchanged', () => {
    const original = new ApiError({ status: 409, code: 'x', message: 'y' });
    expect(normalizeError(original)).toBe(original);
  });
});

describe('outage detection (isTransientError)', () => {
  it.each([
    [0, true],
    [429, true],
    [500, true],
    [503, true],
    [400, false],
    [401, false],
    [403, false],
    [409, false],
  ])('status %i transient → %s', (status, expected) => {
    expect(isTransientError({ status })).toBe(expected);
  });
});

describe('Retry-After and throttle wording', () => {
  it('parses delta-seconds and HTTP dates', () => {
    const now = Date.parse('2026-11-26T10:00:00Z');
    expect(parseRetryAfter('12', now)).toBe(12);
    expect(parseRetryAfter('Thu, 26 Nov 2026 10:01:30 GMT', now)).toBe(90);
    expect(parseRetryAfter('Thu, 26 Nov 2026 09:00:00 GMT', now)).toBe(0);
    expect(parseRetryAfter('soon', now)).toBeNull();
    expect(parseRetryAfter(undefined, now)).toBeNull();
  });

  it('words one second, seconds and minutes', () => {
    expect(throttleMessage(1)).toBe('Too many attempts. Please wait 1 second and try again.');
    expect(throttleMessage(150)).toBe('Too many attempts. Please wait about 3 minutes and try again.');
  });
});

describe('field errors', () => {
  it('firstMessage digs into lists and nested objects', () => {
    expect(firstMessage(['a', 'b'])).toBe('a');
    expect(firstMessage({ 0: ['nested'] })).toBe('nested');
    expect(firstMessage(null)).toBe('');
  });

  it('applyFieldErrors sets known fields and returns the rest as text', () => {
    const setError = vi.fn();
    const error = { message: 'Some fields are invalid.', fields: { scheduled_at: ['In the past.'], other: ['Elsewhere.'] } };
    expect(applyFieldErrors(error, setError, ['scheduled_at'])).toBe('Elsewhere.');
    expect(setError).toHaveBeenCalledWith('scheduled_at', { type: 'server', message: 'In the past.' });
  });

  it('applyFieldErrors returns the message without fields, null when all were placed', () => {
    expect(applyFieldErrors({ message: 'Conflict.', fields: {} }, vi.fn(), [])).toBe('Conflict.');
    expect(applyFieldErrors({ fields: { a: ['x'] } }, vi.fn(), ['a'])).toBeNull();
  });
});
