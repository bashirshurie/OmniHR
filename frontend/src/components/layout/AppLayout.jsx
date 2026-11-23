import { useEffect, useRef, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { useFocusTrap } from '../../hooks/useFocusTrap';
import Sidebar from './Sidebar';
import Topbar from './Topbar';

const DESKTOP_QUERY = '(min-width: 1024px)';

/** Sidebar (fixed ≥ 1024px, drawer below), top bar, content on --omni-bg. */
export default function AppLayout() {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawerRef = useRef(null);
  const location = useLocation();

  // Close the drawer on navigation and when the window grows to desktop width.
  useEffect(() => setDrawerOpen(false), [location.pathname]);
  useEffect(() => {
    const media = window.matchMedia(DESKTOP_QUERY);
    const onChange = (event) => event.matches && setDrawerOpen(false);
    media.addEventListener('change', onChange);
    return () => media.removeEventListener('change', onChange);
  }, []);

  useFocusTrap(drawerRef, drawerOpen, { onEscape: () => setDrawerOpen(false) });

  return (
    <div className="min-h-full lg:pl-64">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[70] focus:rounded-omni focus:bg-surface focus:px-4 focus:py-2 focus:text-sm focus:text-primary"
      >
        Skip to content
      </a>

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block">
        <Sidebar />
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-navy-950/60" aria-hidden="true" onClick={() => setDrawerOpen(false)} />
          <div
            id="mobile-drawer"
            ref={drawerRef}
            role="dialog"
            aria-modal="true"
            aria-label="Main menu"
            tabIndex={-1}
            className="absolute inset-y-0 left-0 w-72 max-w-[85vw] shadow-xl"
          >
            <Sidebar onClose={() => setDrawerOpen(false)} />
          </div>
        </div>
      )}

      <div className="flex min-h-full flex-col">
        <Topbar onOpenMenu={() => setDrawerOpen(true)} menuOpen={drawerOpen} />
        <main id="main" tabIndex={-1} className="flex-1 p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
