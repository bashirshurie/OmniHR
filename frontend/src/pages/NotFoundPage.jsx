import { Link } from 'react-router-dom';
import EmptyState from '../components/ui/EmptyState';
import { SearchIcon } from '../components/ui/icons';

export default function NotFoundPage() {
  return (
    <div className="rounded-omni-lg border border-line bg-surface">
      <EmptyState
        icon={SearchIcon}
        title="Page not found"
        description="The page you are looking for does not exist or has moved."
        action={
          <Link
            to="/"
            className="inline-flex h-10 items-center rounded-omni bg-primary px-4 text-sm font-medium text-white hover:bg-primary-hover"
          >
            Go to dashboard
          </Link>
        }
      />
    </div>
  );
}
