import { cx } from '../../lib/cx';

const TONES = {
  success: 'bg-success/10 text-success ring-success/25',
  warning: 'bg-warning/10 text-warning ring-warning/25',
  danger: 'bg-danger/10 text-danger ring-danger/25',
  info: 'bg-primary-50 text-primary ring-primary/25',
  neutral: 'bg-canvas text-muted ring-line',
};

// Statuses from the SPEC §5 state machines.
const STATUS_TONES = {
  draft: 'neutral',
  pending: 'warning',
  pending_approval: 'warning',
  in_review: 'warning',
  open: 'success',
  approved: 'success',
  rejected: 'danger',
  closed: 'neutral',
  applied: 'info',
  screening: 'info',
  interview: 'info',
  offered: 'info',
  hired: 'success',
  withdrawn: 'neutral',
  scheduled: 'info',
  completed: 'success',
  cancelled: 'neutral',
  no_show: 'danger',
  sent: 'info',
  accepted: 'success',
  declined: 'danger',
  expired: 'neutral',
  onboarding: 'info',
  active: 'success',
  offboarding: 'warning',
  terminated: 'neutral',
  complete: 'success',
  incomplete: 'warning',
  corrected: 'info',
  submitted: 'warning',
  acknowledged: 'success',
  initiated: 'warning',
  // Timesheet day statuses (D-37)
  present: 'success',
  on_leave: 'info',
  holiday: 'info',
  weekend: 'neutral',
  absent: 'danger',
};

function humanize(status = '') {
  const text = String(status).replace(/_/g, ' ');
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Coloured pill for a status value; `tone` overrides the map, `label` overrides the text. */
export default function StatusBadge({ status, label, tone, className }) {
  const resolved = tone || STATUS_TONES[status] || 'neutral';
  return (
    <span
      className={cx(
        'inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset',
        TONES[resolved],
        className,
      )}
    >
      {label ?? humanize(status)}
    </span>
  );
}
