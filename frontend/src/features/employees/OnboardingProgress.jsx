import { cx } from '../../lib/cx';

/**
 * Progress bar from the API's `onboarding` block ({done, total, required_done, required_total}).
 * BR-15 counts required tasks, so the bar shows required progress; `compact` is for table rows.
 */
export default function OnboardingProgress({ progress, compact = false, className }) {
  if (!progress || !progress.total) return <span className="text-sm text-muted">—</span>;
  const total = progress.required_total || progress.total;
  const done = progress.required_total ? progress.required_done : progress.done;
  const percent = Math.round((done / total) * 100);

  return (
    <div className={cx(compact ? 'min-w-[7rem]' : 'w-full', className)}>
      {!compact && (
        <div className="mb-1.5 flex items-center justify-between text-sm">
          <span className="font-medium text-ink">Onboarding progress</span>
          <span className="text-muted">
            {done} of {total} required tasks
          </span>
        </div>
      )}
      <div
        role="progressbar"
        aria-label="Onboarding progress"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        aria-valuetext={`${done} of ${total} required tasks done`}
        className={cx('overflow-hidden rounded-full bg-canvas', compact ? 'h-1.5' : 'h-2.5')}
      >
        <div
          className={cx('h-full rounded-full transition-all', percent === 100 ? 'bg-success' : 'bg-primary')}
          style={{ width: `${percent}%` }}
        />
      </div>
      {compact && (
        <p className="mt-1 text-xs text-muted">
          {done}/{total} done
        </p>
      )}
    </div>
  );
}
