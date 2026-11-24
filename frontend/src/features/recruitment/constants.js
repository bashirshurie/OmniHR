import { humanize } from '../../lib/format';

const options = (values) => values.map((value) => ({ value, label: humanize(value) }));

// Mirror backend apps.recruitment.models choices.
export const JOB_STATUSES = ['draft', 'pending_approval', 'open', 'closed', 'rejected'];
export const APPLICATION_STATUSES = ['applied', 'screening', 'interview', 'offered', 'hired', 'rejected', 'withdrawn'];
export const PIPELINE_STAGES = ['applied', 'screening', 'interview', 'offered', 'hired'];
export const INTERVIEW_STATUSES = ['scheduled', 'completed', 'cancelled', 'no_show'];
export const OFFER_STATUSES = ['draft', 'pending_approval', 'approved', 'sent', 'accepted', 'declined', 'expired'];
export const INTERVIEW_MODES = [
  { value: 'video', label: 'Video call' },
  { value: 'onsite', label: 'On site' },
  { value: 'phone', label: 'Phone' },
];

export const JOB_STATUS_OPTIONS = options(JOB_STATUSES);
export const APPLICATION_STATUS_OPTIONS = options(APPLICATION_STATUSES);
export const INTERVIEW_STATUS_OPTIONS = options(INTERVIEW_STATUSES);
export const OFFER_STATUS_OPTIONS = options(OFFER_STATUSES);

/** Stages where scoring and scheduling interviews are allowed (BR-07, BR-08). */
export const ACTIVE_STAGES = ['screening', 'interview'];
/** Stages from which an application can still be rejected or withdrawn. */
export const OPEN_STAGES = ['applied', 'screening', 'interview', 'offered'];

export function modeLabel(mode) {
  return INTERVIEW_MODES.find((m) => m.value === mode)?.label ?? humanize(mode);
}

export const CV_MAX_BYTES = 5 * 1024 * 1024;
