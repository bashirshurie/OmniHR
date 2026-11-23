import { forwardRef, useId } from 'react';
import { cx } from '../../lib/cx';

/**
 * Label + control + hint/error, wired for screen readers.
 * Works with react-hook-form: <FormField label="Email" error={errors.email?.message} {...register('email')} />
 * `as` = 'input' | 'select' | 'textarea'.
 */
const FormField = forwardRef(function FormField(
  { label, error, hint, as: Control = 'input', required = false, className, children, ...controlProps },
  ref,
) {
  const id = useId();
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const describedBy = [hint && hintId, error && errorId].filter(Boolean).join(' ') || undefined;

  return (
    <div className={cx('space-y-1.5', className)}>
      <label htmlFor={id} className="block text-sm font-medium text-ink">
        {label}
        {required && (
          <span className="text-danger" aria-hidden="true">
            {' *'}
          </span>
        )}
      </label>
      <Control
        ref={ref}
        id={id}
        aria-invalid={error ? true : undefined}
        aria-required={required || undefined}
        aria-describedby={describedBy}
        className={cx(
          'block w-full rounded-omni border bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted',
          'disabled:cursor-not-allowed disabled:bg-canvas',
          Control === 'textarea' ? 'min-h-24' : 'h-10',
          error ? 'border-danger' : 'border-line hover:border-muted',
        )}
        {...controlProps}
      >
        {children}
      </Control>
      {hint && (
        <p id={hintId} className="text-xs text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="text-xs font-medium text-danger">
          {error}
        </p>
      )}
    </div>
  );
});

export default FormField;
