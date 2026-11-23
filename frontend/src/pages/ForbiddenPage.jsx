import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import { roleLabel } from '../config/roles';
import EmptyState from '../components/ui/EmptyState';
import { LockIcon } from '../components/ui/icons';

/** 403 — shown in place when a role may not open a page (or an API call returns 403). */
export default function ForbiddenPage() {
  const { user } = useAuth();
  return (
    <div className="rounded-omni-lg border border-line bg-surface">
      <EmptyState
        icon={LockIcon}
        title="Permission denied"
        description={
          user
            ? `Your role (${roleLabel(user.role)}) does not have access to this page. If you need it, ask an HR Admin.`
            : 'You do not have access to this page.'
        }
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
