import { forwardRef, useId, useState } from 'react';
import { cx } from '../../lib/cx';
import PasswordToggle from './PasswordToggle';

/**
 * Label + control + hint/error, wired for screen readers.
 * Works with react-hook-form: <FormField label="Email" error={errors.email?.message} {...register('email')} />
 * `as` = 'input' | 'select' | 'textarea'. type="password" gets a show/hide eye button.
 */
const FormField = forwardRef(function FormField(
  { label, error, hint, as: Control = 'input', required = false, className, children, type, ...controlProps },
  ref,
) {
  const id = useId();
  const isPassword = Control === 'input' && type === 'password';
  const [revealed, setRevealed] = useState(false);
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const describedBy = [hint && hintId, error && errorId].filter(Boolean).join(' ') || undefined;

  const control = (
    <Control
      ref={ref}
      id={id}
      type={isPassword && revealed ? 'text' : type}
      aria-invalid={error ? true : undefined}
      aria-required={required || undefined}
      aria-describedby={describedBy}
      className={cx(
        'block w-full rounded-omni border bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted',
        'disabled:cursor-not-allowed disabled:bg-canvas',
        Control === 'textarea' ? 'min-h-24' : 'h-10',
        isPassword && 'pr-10',
        error ? 'border-danger' : 'border-line hover:border-muted',
      )}
      {...controlProps}
    >
      {children}
    </Control>
  );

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
      {isPassword ? (
        <div className="relative">
          {control}
          <PasswordToggle
            visible={revealed}
            onToggle={() => setRevealed((v) => !v)}
            controls={id}
            disabled={controlProps.disabled}
          />
        </div>
      ) : (
        control
      )}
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
