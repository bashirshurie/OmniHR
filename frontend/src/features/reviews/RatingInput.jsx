import { useId } from 'react';
import { cx } from '../../lib/cx';
import { RATING_LABELS } from './constants';

/**
 * One 1–5 rating as a radio group (arrow keys move between options). `value` is '' or '1'…'5';
 * used with react-hook-form through a Controller.
 */
export default function RatingInput({ label, hint, value, onChange, error, disabled }) {
  const id = useId();
  const current = value ? Number(value) : null;
  return (
    <fieldset aria-describedby={error ? `${id}-error` : `${id}-hint`} className="min-w-0">
      <legend className="text-sm font-medium text-ink">
        {label}
        <span className="text-danger" aria-hidden="true">
          {' *'}
        </span>
      </legend>
      <p id={`${id}-hint`} className="text-xs text-muted">
        {hint}
      </p>
      <div className="mt-2 grid grid-cols-5 gap-1.5">
        {[1, 2, 3, 4, 5].map((n) => (
          <label
            key={n}
            title={RATING_LABELS[n]}
            className={cx(
              'flex h-10 cursor-pointer items-center justify-center rounded-omni border text-sm font-semibold',
              'has-[:focus-visible]:shadow-focus',
              current === n
                ? 'border-primary bg-primary text-white'
                : 'border-line bg-surface text-ink hover:border-primary',
              error && current !== n && 'border-danger',
              disabled && 'cursor-not-allowed opacity-60',
            )}
          >
            <input
              type="radio"
              name={id}
              value={n}
              checked={current === n}
              onChange={() => onChange(String(n))}
              disabled={disabled}
              className="sr-only"
            />
            {n}
            <span className="sr-only"> — {RATING_LABELS[n]}</span>
          </label>
        ))}
      </div>
      <p className="mt-1 min-h-4 text-xs text-muted" aria-live="polite">
        {current ? RATING_LABELS[current] : 'Not rated yet'}
      </p>
      {error && (
        <p id={`${id}-error`} className="text-xs font-medium text-danger">
          {error}
        </p>
      )}
    </fieldset>
  );
}
