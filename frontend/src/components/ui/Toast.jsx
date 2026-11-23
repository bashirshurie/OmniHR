import { createContext, useCallback, useContext, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { cx } from '../../lib/cx';
import { AlertIcon, CheckCircleIcon, CloseIcon, InfoIcon } from './icons';

const ToastContext = createContext(null);

const TONES = {
  success: { icon: CheckCircleIcon, className: 'text-success', role: 'status' },
  error: { icon: AlertIcon, className: 'text-danger', role: 'alert' },
  info: { icon: InfoIcon, className: 'text-primary', role: 'status' },
};

const MAX_VISIBLE = 4;

/** useToast().success('Saved') · .error(message) · .info(message) */
export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const nextId = useRef(0);

  const dismiss = useCallback((id) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const show = useCallback(
    (tone, message, { duration } = {}) => {
      nextId.current += 1;
      const id = nextId.current;
      setToasts((current) => [...current.slice(-(MAX_VISIBLE - 1)), { id, tone, message }]);
      const timeout = duration ?? (tone === 'error' ? 6000 : 4000);
      if (timeout > 0) window.setTimeout(() => dismiss(id), timeout);
      return id;
    },
    [dismiss],
  );

  const value = useMemo(
    () => ({
      success: (message, options) => show('success', message, options),
      error: (message, options) => show('error', message, options),
      info: (message, options) => show('info', message, options),
      dismiss,
    }),
    [show, dismiss],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      {createPortal(
        <div className="pointer-events-none fixed inset-x-4 bottom-4 z-[60] flex flex-col gap-2 sm:left-auto sm:w-96">
          {toasts.map((toast) => {
            const tone = TONES[toast.tone] ?? TONES.info;
            const Icon = tone.icon;
            return (
              <div
                key={toast.id}
                role={tone.role}
                className="pointer-events-auto flex items-start gap-3 rounded-omni-lg border border-line bg-surface p-4 shadow-lg"
              >
                <Icon className={cx('mt-0.5 h-5 w-5 shrink-0', tone.className)} />
                <p className="flex-1 text-sm text-ink">{toast.message}</p>
                <button
                  type="button"
                  onClick={() => dismiss(toast.id)}
                  className="rounded-omni p-0.5 text-muted hover:text-ink"
                  aria-label="Dismiss notification"
                >
                  <CloseIcon className="h-4 w-4" />
                </button>
              </div>
            );
          })}
        </div>,
        document.body,
      )}
    </ToastContext.Provider>
  );
}

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) throw new Error('useToast must be used inside <ToastProvider>');
  return context;
}
