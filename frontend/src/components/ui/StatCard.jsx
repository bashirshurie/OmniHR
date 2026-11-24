import { cx } from '../../lib/cx';

const ACCENTS = {
  primary: 'bg-accent',
  success: 'bg-success',
  warning: 'bg-warning',
  danger: 'bg-danger',
};

/**
 * Fills its grid cell (h-full) so every card in a row has the same height; the hint line is
 * always reserved (a blank line when there is none), so a hint never makes one card taller.
 */
export default function StatCard({ label, value, hint, tone = 'primary', loading = false }) {
  return (
    <div className="relative flex h-full flex-col overflow-hidden rounded-omni-lg border border-line bg-surface p-5">
      <span className={cx('absolute inset-y-0 left-0 w-1', ACCENTS[tone])} aria-hidden="true" />
      <p className="text-sm font-medium text-muted">{label}</p>
      {loading ? (
        <div className="mt-3 h-8 w-20 animate-pulse rounded-omni bg-canvas" role="status" aria-label="Loading" />
      ) : (
        <p className="mt-2 text-3xl font-semibold text-ink">{value}</p>
      )}
      <p className="mt-1 min-h-4 truncate text-xs text-muted" title={typeof hint === 'string' ? hint : undefined}>
        {hint || <>&nbsp;</>}
      </p>
    </div>
  );
}
