import { Link } from 'react-router-dom';
import logoOnLight from '../assets/brand/omniteckno-logo-on-light.png';
import EmptyState from '../components/ui/EmptyState';

/** Public Careers site (no login, outside the app layout). Job list and apply form come in S1. */
export default function CareersPage() {
  return (
    <div className="min-h-full bg-canvas">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-4 sm:px-6">
          <img src={logoOnLight} alt="OmniTeckno" className="h-8 w-auto" />
          <Link to="/login" className="text-sm font-medium text-primary hover:underline">
            Staff sign in
          </Link>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
        <h1 className="text-3xl font-semibold text-ink">Careers at OmniTeckno</h1>
        <p className="mt-2 text-muted">Browse open roles and apply online — no account needed.</p>
        <div className="mt-8 rounded-omni-lg border border-line bg-surface">
          <EmptyState
            title="No open positions right now"
            description="Open jobs and the application form will appear here (slice S1)."
          />
        </div>
      </main>
    </div>
  );
}
