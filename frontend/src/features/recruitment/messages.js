/**
 * Clear wording for the recruitment error codes (SPEC §4 F01–F05 failure column).
 * Codes whose server message carries the specifics (salary range, expiry time, file problem)
 * keep the server message.
 */
const FRIENDLY = {
  job_not_open: 'This job is no longer accepting applications.',
  duplicate_application: 'You have already applied for this job with this email address.',
  invalid_stage: 'This is only possible while the application is in screening or interview.',
  interviewer_conflict:
    'The interviewer already has another interview at that time. Choose a different time or interviewer.',
  job_not_editable: 'Only draft requisitions can be edited or deleted.',
  department_in_use: 'This department is still used by jobs or employees and cannot be deleted.',
  invalid_transition: 'This action is not possible in the current status. The page has been refreshed.',
  not_found: 'This record no longer exists or you do not have access to it.',
  forbidden: 'You do not have permission to do this.',
};

// interview_not_started (D-26): the server message names the start time; email_in_use names the email.
const SERVER_FIRST = new Set(['email_in_use', 'offer_not_allowed', 'offer_expired', 'invalid_file', 'interview_not_started']);

export function throttleMessage(error) {
  const seconds = error?.retryAfter;
  if (Number.isFinite(seconds)) {
    const minutes = Math.ceil(seconds / 60);
    return seconds >= 120
      ? `Too many attempts. Please try again in about ${minutes} minutes.`
      : `Too many attempts. Please try again in ${seconds} seconds.`;
  }
  return 'Too many attempts. Please wait a while and try again.';
}

export function errorMessage(error) {
  if (!error) return 'Something went wrong. Please try again.';
  if (error.status === 429 || error.code === 'throttled') return throttleMessage(error);
  if (error.code === 'offer_expired') {
    return `${error.message} The application has been rejected (offer expired).`;
  }
  if (SERVER_FIRST.has(error.code) && error.message) return error.message;
  if (FRIENDLY[error.code]) return FRIENDLY[error.code];
  if (error.status === 404) return FRIENDLY.not_found;
  if (error.status === 403) return FRIENDLY.forbidden;
  return error.message || 'Something went wrong. Please try again.';
}
