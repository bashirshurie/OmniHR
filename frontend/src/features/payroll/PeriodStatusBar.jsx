import { cx } from '../../lib/cx';
import { CheckCircleIcon, LockIcon } from '../../components/ui/icons';
import { PERIOD_STEPS } from './constants';

/** Draft → In review → Approved 🔒, the current step highlighted (SPEC §5). */
export default function PeriodStatusBar({ status }) {
  const current = PERIOD_STEPS.findIndex((step) => step.status === status);
  return (
    <ol aria-label="Payroll status" className="flex flex-wrap items-center gap-2 sm:gap-3">
      {PERIOD_STEPS.map((step, index) => {
        const done = index < current || status === 'approved';
        const active = index === current;
        const last = index === PERIOD_STEPS.length - 1;
        return (
          <li key={step.status} className="flex items-center gap-2 sm:gap-3">
            <span
              aria-current={active ? 'step' : undefined}
              className={cx(
                'inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium ring-1 ring-inset',
                active && status !== 'approved' && 'bg-primary text-white ring-primary',
                done && 'bg-success/10 text-success ring-success/25',
                !active && !done && 'bg-canvas text-muted ring-line',
              )}
            >
              {done && !last && <CheckCircleIcon className="h-4 w-4" />}
              {last && <LockIcon className="h-4 w-4" />}
              {step.label}
            </span>
            {!last && <span aria-hidden="true" className="h-px w-4 bg-line sm:w-8" />}
          </li>
        );
      })}
    </ol>
  );
}
