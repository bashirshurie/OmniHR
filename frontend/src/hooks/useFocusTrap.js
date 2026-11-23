import { useEffect, useRef } from 'react';

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * Modal behaviour for dialogs and the mobile drawer: focus moves in, Tab cycles inside,
 * Esc calls onEscape, body scroll is locked, focus returns to the opener on close.
 */
export function useFocusTrap(ref, active, { onEscape, initialFocus } = {}) {
  const onEscapeRef = useRef(onEscape);
  onEscapeRef.current = onEscape;

  useEffect(() => {
    const node = ref.current;
    if (!active || !node) return undefined;

    const opener = document.activeElement;
    const focusables = () => Array.from(node.querySelectorAll(FOCUSABLE));
    (initialFocus?.current || focusables()[0] || node).focus();

    function onKeyDown(event) {
      if (event.key === 'Escape') {
        event.stopPropagation();
        onEscapeRef.current?.();
        return;
      }
      if (event.key !== 'Tab') return;
      const items = focusables();
      if (items.length === 0) {
        event.preventDefault();
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = previousOverflow;
      if (opener && typeof opener.focus === 'function') opener.focus();
    };
    // Only (de)activation matters; ref and initialFocus are stable refs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);
}
