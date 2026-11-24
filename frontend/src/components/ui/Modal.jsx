import { useId, useRef } from 'react';
import { createPortal } from 'react-dom';
import { useFocusTrap } from '../../hooks/useFocusTrap';
import { cx } from '../../lib/cx';
import { CloseIcon } from './icons';

/** Dialog with arbitrary content (forms). Esc / backdrop / × close unless `busy`. */
export default function Modal({ open, title, description, onClose, busy = false, size = 'md', children }) {
  const panelRef = useRef(null);
  const titleId = useId();
  const close = busy ? undefined : onClose;

  useFocusTrap(panelRef, open, { onEscape: close });

  if (!open) return null;

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-4">
      <div className="absolute inset-0 bg-navy-950/60" aria-hidden="true" onClick={close} />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={cx(
          'relative max-h-[92vh] w-full overflow-y-auto rounded-t-omni-lg bg-surface p-5 shadow-xl sm:rounded-omni-lg sm:p-6',
          size === 'lg' ? 'sm:max-w-2xl' : 'sm:max-w-lg',
        )}
      >
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <h2 id={titleId} className="text-lg font-semibold text-ink">
              {title}
            </h2>
            {description && <p className="mt-1 text-sm text-muted">{description}</p>}
          </div>
          <button
            type="button"
            onClick={close}
            disabled={busy}
            className="-mr-1 rounded-omni p-1 text-muted hover:bg-canvas hover:text-ink disabled:opacity-50"
            aria-label="Close dialog"
          >
            <CloseIcon className="h-5 w-5" />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}

/** Button row at the bottom of a modal form. */
export function ModalActions({ children }) {
  return <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">{children}</div>;
}
