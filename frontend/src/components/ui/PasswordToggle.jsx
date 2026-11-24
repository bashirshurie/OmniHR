import { cx } from '../../lib/cx';
import { EyeIcon, EyeOffIcon } from './icons';

/**
 * Eye button that shows / hides a password input. A native <button>, so Tab, Enter and Space
 * work; the label says what a press will do, and aria-pressed tells screen readers the state.
 * Place it inside a `relative` wrapper; the input needs right padding (pr-10).
 */
export default function PasswordToggle({ visible, onToggle, controls, disabled = false, className }) {
  const Icon = visible ? EyeOffIcon : EyeIcon;
  return (
    <button
      type="button"
      onClick={onToggle}
      disabled={disabled}
      aria-label={visible ? 'Hide password' : 'Show password'}
      aria-pressed={visible}
      aria-controls={controls}
      className={cx(
        'absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-r-omni text-muted',
        'hover:text-ink disabled:cursor-not-allowed disabled:opacity-60',
        className,
      )}
    >
      <Icon className="h-5 w-5" />
    </button>
  );
}
