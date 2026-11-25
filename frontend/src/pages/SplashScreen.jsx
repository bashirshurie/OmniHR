import mark from '../assets/brand/omniteckno-mark.png';
import Button from '../components/ui/Button';
import { Spinner } from '../components/ui/icons';

/**
 * Shown while the session bootstrap runs. With `error` (server unreachable / unavailable) it explains
 * why it is still waiting; the bootstrap keeps retrying on its own and `onRetry` retries right away.
 */
export default function SplashScreen({ error = null, onRetry }) {
  return (
    <div className="flex min-h-full flex-col items-center justify-center gap-4 bg-canvas px-6 text-center" role="status">
      <img src={mark} alt="" className="h-12 w-12" />
      {error ? (
        <>
          <p className="max-w-sm text-sm text-ink">{error.message}</p>
          <div className="flex items-center gap-2 text-xs text-muted">
            <Spinner />
            <span>Retrying automatically…</span>
          </div>
          {onRetry && (
            <Button variant="secondary" size="sm" onClick={onRetry}>
              Try again now
            </Button>
          )}
        </>
      ) : (
        <div className="flex items-center gap-2 text-sm text-muted">
          <Spinner />
          <span>Loading OmniHR…</span>
        </div>
      )}
    </div>
  );
}
