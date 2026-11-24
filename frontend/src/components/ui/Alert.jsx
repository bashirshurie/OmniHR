import { cx } from '../../lib/cx';
import { AlertIcon, CheckCircleIcon, InfoIcon } from './icons';

const TONES = {
  danger: { icon: AlertIcon, className: 'border-danger/30 bg-danger/10 text-danger' },
  warning: { icon: AlertIcon, className: 'border-warning/30 bg-warning/10 text-warning' },
  success: { icon: CheckCircleIcon, className: 'border-success/30 bg-success/10 text-success' },
  info: { icon: InfoIcon, className: 'border-primary/25 bg-primary-50 text-primary' },
};

/** Inline message box. Danger/warning are announced (role="alert"). */
export default function Alert({ tone = 'info', title, children, className }) {
  const { icon: Icon, className: toneClass } = TONES[tone] ?? TONES.info;
  return (
    <div
      role={tone === 'danger' || tone === 'warning' ? 'alert' : 'status'}
      className={cx('flex items-start gap-2 rounded-omni border px-3 py-2.5 text-sm', toneClass, className)}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cx(title && 'mt-0.5')}>{children}</div>}
      </div>
    </div>
  );
}
