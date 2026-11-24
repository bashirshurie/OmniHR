import { Link, Outlet, useParams } from 'react-router-dom';
import logoOnLight from '../../assets/brand/omniteckno-logo-on-light.png';

/** Public Careers site shell (no login, outside the app layout). Mobile-first. */
export default function CareersLayout() {
  const { slug } = useParams();
  return (
    <div className="flex min-h-full flex-col bg-canvas">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link to={`/careers/${slug}`} aria-label="Careers home">
            <img src={logoOnLight} alt="OmniTeckno" className="h-7 w-auto sm:h-8" />
          </Link>
          <Link to="/login" className="text-sm font-medium text-primary hover:underline">
            Staff sign in
          </Link>
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-6 sm:py-10">
        <Outlet />
      </main>
      <footer className="border-t border-line bg-surface">
        <p className="mx-auto max-w-5xl px-4 py-4 text-xs text-muted sm:px-6">
          Powered by OmniHR · OmniTeckno. We use your details only to process your application.
        </p>
      </footer>
    </div>
  );
}
