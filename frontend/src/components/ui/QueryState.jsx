import ForbiddenPage from '../../pages/ForbiddenPage';
import NotFoundPage from '../../pages/NotFoundPage';
import Button from './Button';
import EmptyState from './EmptyState';
import { AlertIcon } from './icons';

/** The standard page loading skeleton (also the Suspense fallback of lazy routes). */
export function PageSkeleton() {
  return (
    <div className="space-y-4" role="status" aria-label="Loading">
      <div className="h-8 w-64 animate-pulse rounded-omni bg-surface" />
      <div className="h-40 animate-pulse rounded-omni-lg bg-surface" />
      <div className="h-64 animate-pulse rounded-omni-lg bg-surface" />
    </div>
  );
}

/**
 * Loading / error handling for a detail query: 404 (out of scope, other company) → not-found page,
 * 403 → permission-denied page, other errors → retry. Renders children(data) on success.
 */
export default function QueryState({ query, children }) {
  if (query.isLoading) return <PageSkeleton />;
  if (query.isError) {
    if (query.error?.status === 404) return <NotFoundPage />;
    if (query.error?.status === 403) return <ForbiddenPage />;
    return (
      <div className="rounded-omni-lg border border-line bg-surface">
        <EmptyState
          icon={AlertIcon}
          title="Could not load this page"
          description={query.error?.message}
          action={
            <Button variant="secondary" onClick={() => query.refetch()}>
              Try again
            </Button>
          }
        />
      </div>
    );
  }
  return children(query.data);
}
