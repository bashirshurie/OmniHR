import { useId, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { cx } from '../../lib/cx';
import Button from './Button';
import EmptyState from './EmptyState';
import { AlertIcon, ChevronLeftIcon, ChevronRightIcon, SearchIcon } from './icons';

/**
 * Server-side list (SPEC §8): ?page, ?page_size, ?search + filter params → {count, next, previous, results}.
 *
 * <DataTable
 *   caption="Job requisitions"
 *   queryKey={['jobs']}
 *   fetchPage={(params) => api.get('jobs/', { params }).then((r) => r.data)}
 *   params={{ status }}                       // current filter values (page resets when they change)
 *   filters={<select …/>}                     // filter controls, rendered next to the search box
 *   columns={[{ key: 'title', header: 'Title', render: (row) => row.title }]}
 * />
 */
export default function DataTable({
  caption,
  queryKey,
  fetchPage,
  columns,
  params = {},
  filters,
  pageSize = 20,
  searchable = true,
  searchPlaceholder = 'Search…',
  rowKey = 'id',
  onRowClick,
  emptyTitle = 'Nothing here yet',
  emptyDescription,
  emptyAction,
}) {
  const searchId = useId();
  const [search, setSearch] = useState('');
  const debouncedSearch = useDebouncedValue(search.trim());

  // Page number belongs to one search + filter combination; a new combination starts at page 1.
  const filterKey = JSON.stringify([debouncedSearch, params]);
  const [pageState, setPageState] = useState({ key: filterKey, page: 1 });
  const page = pageState.key === filterKey ? pageState.page : 1;
  const setPage = (next) => setPageState({ key: filterKey, page: next });

  const requestParams = {
    page,
    page_size: pageSize,
    ...(debouncedSearch ? { search: debouncedSearch } : {}),
    ...Object.fromEntries(Object.entries(params).filter(([, value]) => value !== '' && value != null)),
  };

  const query = useQuery({
    queryKey: [...queryKey, requestParams],
    queryFn: () => fetchPage(requestParams),
    placeholderData: keepPreviousData,
  });

  const rows = query.data?.results ?? [];
  const count = query.data?.count ?? 0;
  const totalPages = Math.max(1, Math.ceil(count / pageSize));
  const firstRow = count === 0 ? 0 : (page - 1) * pageSize + 1;
  const lastRow = Math.min(page * pageSize, count);
  const hasQuery = Boolean(debouncedSearch) || Object.values(params).some((v) => v !== '' && v != null);

  return (
    <div className="rounded-omni-lg border border-line bg-surface">
      {(searchable || filters) && (
        <div className="flex flex-col gap-3 border-b border-line p-4 sm:flex-row sm:items-center">
          {searchable && (
            <div className="relative w-full sm:max-w-xs">
              <label htmlFor={searchId} className="sr-only">
                Search
              </label>
              <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
              <input
                id={searchId}
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder={searchPlaceholder}
                className="h-10 w-full rounded-omni border border-line bg-surface pl-9 pr-3 text-sm text-ink placeholder:text-muted hover:border-muted"
              />
            </div>
          )}
          {filters && <div className="flex flex-wrap items-center gap-2">{filters}</div>}
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm" aria-busy={query.isFetching || undefined}>
          {caption && <caption className="sr-only">{caption}</caption>}
          <thead className="bg-canvas text-xs font-semibold uppercase tracking-wide text-muted">
            <tr>
              {columns.map((column) => (
                <th key={column.key} scope="col" className={cx('px-4 py-3', column.className)}>
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className={cx('divide-y divide-line', query.isFetching && !query.isLoading && 'opacity-60')}>
            {query.isLoading &&
              Array.from({ length: 5 }, (_, i) => (
                <tr key={`skeleton-${i}`}>
                  {columns.map((column) => (
                    <td key={column.key} className="px-4 py-3">
                      <div className="h-4 w-3/4 animate-pulse rounded bg-canvas" />
                    </td>
                  ))}
                </tr>
              ))}

            {query.isError && !query.isLoading && (
              <tr>
                <td colSpan={columns.length}>
                  <EmptyState
                    icon={AlertIcon}
                    title="Could not load this list"
                    description={query.error?.message}
                    action={
                      <Button variant="secondary" size="sm" onClick={() => query.refetch()}>
                        Try again
                      </Button>
                    }
                  />
                </td>
              </tr>
            )}

            {query.isSuccess && rows.length === 0 && (
              <tr>
                <td colSpan={columns.length}>
                  <EmptyState
                    title={hasQuery ? 'No results match your search' : emptyTitle}
                    description={hasQuery ? 'Try a different search term or clear the filters.' : emptyDescription}
                    action={hasQuery ? undefined : emptyAction}
                  />
                </td>
              </tr>
            )}

            {query.isSuccess &&
              rows.map((row) => (
                <tr
                  key={row[rowKey]}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  className={cx(onRowClick && 'cursor-pointer hover:bg-primary-50')}
                >
                  {columns.map((column) => (
                    <td key={column.key} className={cx('px-4 py-3 text-ink', column.className)}>
                      {column.render ? column.render(row) : row[column.key]}
                    </td>
                  ))}
                </tr>
              ))}
          </tbody>
        </table>
      </div>

      {count > 0 && (
        <nav
          aria-label="Pagination"
          className="flex flex-col gap-3 border-t border-line px-4 py-3 text-sm text-muted sm:flex-row sm:items-center sm:justify-between"
        >
          <p aria-live="polite">
            Showing <span className="font-medium text-ink">{firstRow}</span>–
            <span className="font-medium text-ink">{lastRow}</span> of{' '}
            <span className="font-medium text-ink">{count}</span>
          </p>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setPage(page - 1)}
              disabled={page <= 1 || query.isFetching}
              aria-label="Previous page"
            >
              <ChevronLeftIcon className="h-4 w-4" />
            </Button>
            <span>
              Page {page} of {totalPages}
            </span>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setPage(page + 1)}
              disabled={page >= totalPages || query.isFetching}
              aria-label="Next page"
            >
              <ChevronRightIcon className="h-4 w-4" />
            </Button>
          </div>
        </nav>
      )}
    </div>
  );
}
