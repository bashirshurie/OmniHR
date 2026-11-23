import { Link } from 'react-router-dom';

/** Page title with optional breadcrumbs ([{label, to?}]), description and action buttons. */
export default function PageHeader({ title, description, breadcrumbs = [], actions }) {
  const last = breadcrumbs.length - 1;
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {breadcrumbs.length > 0 && (
          <nav aria-label="Breadcrumb" className="mb-1">
            <ol className="flex flex-wrap items-center gap-1 text-sm text-muted">
              {breadcrumbs.map((crumb, index) => (
                <li key={`${crumb.label}-${index}`} className="flex items-center gap-1">
                  {index > 0 && <span aria-hidden="true">/</span>}
                  {crumb.to && index < last ? (
                    <Link to={crumb.to} className="hover:text-primary hover:underline">
                      {crumb.label}
                    </Link>
                  ) : (
                    <span aria-current={index === last ? 'page' : undefined}>{crumb.label}</span>
                  )}
                </li>
              ))}
            </ol>
          </nav>
        )}
        <h1 className="break-words text-2xl font-semibold text-ink">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}
