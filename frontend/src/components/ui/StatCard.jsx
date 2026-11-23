import { cx } from '../../lib/cx';

const ACCENTS = {
  primary: 'bg-accent',
  success: 'bg-success',
  warning: 'bg-warning',
  danger: 'bg-danger',
};

export default function StatCard({ label, value, hint, tone = 'primary', loading = false }) {
  return (
    <div className="relative overflow-hidden rounded-omni-lg border border-line bg-surface p-5">
      <span className={cx('absolute inset-y-0 left-0 w-1', ACCENTS[tone])} aria-hidden="true" />
      <p className="text-sm font-medium text-muted">{label}</p>
      {loading ? (
        <div className="mt-3 h-8 w-20 animate-pulse rounded-omni bg-canvas" role="status" aria-label="Loading" />
      ) : (
        <p className="mt-2 text-3xl font-semibold text-ink">{value}</p>
      )}
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </div>
  );
}
