import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../auth/AuthProvider';
import { roleLabel } from '../../config/roles';
import { useToast } from '../ui/Toast';
import { LogoutIcon, MenuIcon, Spinner } from '../ui/icons';

export default function Topbar({ onOpenMenu, menuOpen }) {
  const { user, logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [signingOut, setSigningOut] = useState(false);

  async function handleLogout() {
    setSigningOut(true);
    await logout();
    navigate('/login', { replace: true });
    toast.success('You have been signed out.');
  }

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center gap-3 border-b border-line bg-surface px-4 sm:px-6">
      <button
        type="button"
        onClick={onOpenMenu}
        className="-ml-1 rounded-omni p-2 text-ink hover:bg-canvas lg:hidden"
        aria-label="Open menu"
        aria-expanded={menuOpen}
        aria-controls="mobile-drawer"
      >
        <MenuIcon />
      </button>

      {user.company?.name && (
        <p className="min-w-0 truncate text-sm font-semibold text-ink sm:text-base" title={user.company.name}>
          {user.company.name}
        </p>
      )}

      <div className="ml-auto flex min-w-0 items-center gap-2 sm:gap-3">
        <div className="min-w-0 text-right">
          <p className="max-w-[7rem] truncate text-sm font-medium text-ink sm:max-w-xs" title={user.full_name}>
            {user.full_name}
          </p>
          <p className="hidden truncate text-xs text-muted sm:block">{user.email}</p>
        </div>
        <span className="whitespace-nowrap rounded-full bg-primary-50 px-2.5 py-0.5 text-xs font-medium text-primary ring-1 ring-inset ring-primary/25">
          {roleLabel(user.role)}
        </span>
        <button
          type="button"
          onClick={handleLogout}
          disabled={signingOut}
          className="inline-flex h-9 items-center gap-2 rounded-omni border border-line px-2.5 text-sm font-medium text-ink hover:bg-canvas disabled:opacity-60 sm:px-3"
        >
          {signingOut ? <Spinner /> : <LogoutIcon className="h-4 w-4" />}
          <span className="sr-only sm:not-sr-only">Log out</span>
        </button>
      </div>
    </header>
  );
}
