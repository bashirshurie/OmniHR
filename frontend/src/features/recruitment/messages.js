/**
 * Clear wording for the error codes (SPEC §4 failure column: recruitment F01–F05, leave/attendance F08–F09,
 * payroll F10, reviews / offboarding F11–F12).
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
  // Leave & attendance (S3, BR-18…BR-25)
  already_clocked_in: 'You have already clocked in today. Clock out when you finish.',
  not_clocked_in: 'You have not clocked in today, so there is nothing to clock out from.',
  already_clocked_out: 'You have already clocked out today. Ask HR if your times need a correction.',
  on_leave: 'You are on approved leave today, so you cannot clock in. Enjoy your time off!',
  // Payroll (S4, BR-26…BR-30)
  payroll_locked: 'This payroll period is approved and locked. Nothing in it can be changed.',
  company_mismatch: 'These records belong to different companies and cannot be combined.',
};

/** Leave codes whose server message names the numbers or dates; a short lead-in says what happened. */
const LEAD_IN = {
  insufficient_balance: 'Not enough leave balance.',
  leave_overlap: 'These dates overlap another leave request.',
  employee_not_eligible: 'Not allowed for this employee.',
  in_use: 'Still in use.',
  period_exists: 'This month already has a payroll period.',
  negative_net: 'Net pay cannot go below zero.',
  // Offboarding (S5, D-50)
  checklist_incomplete: 'Finish the offboarding checklist first.',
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
  if (LEAD_IN[error.code]) return error.message ? `${LEAD_IN[error.code]} ${error.message}` : LEAD_IN[error.code];
  if (FRIENDLY[error.code]) return FRIENDLY[error.code];
  if (error.status === 404) return FRIENDLY.not_found;
  if (error.status === 403) return FRIENDLY.forbidden;
  return error.message || 'Something went wrong. Please try again.';
}
