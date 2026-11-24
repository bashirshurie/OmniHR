import { useId, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { KEYS, publicApi } from '../../api/recruitment';
import Button from '../../components/ui/Button';
import EmptyState from '../../components/ui/EmptyState';
import { AlertIcon, ChevronRightIcon, SearchIcon } from '../../components/ui/icons';
import { formatDate } from '../../lib/format';

/**
 * Open jobs of one company (BR-01). The public API filters departments by id but only returns
 * the department name, so all open jobs (≤ 100) are loaded once and search + department
 * filtering happen here.
 */
export default function CareersJobsPage() {
  const { slug } = useParams();
  const searchId = useId();
  const departmentId = useId();
  const [search, setSearch] = useState('');
  const [department, setDepartment] = useState('');

  const query = useQuery({ queryKey: [KEYS.publicJobs, slug], queryFn: () => publicApi.jobs(slug) });
  const jobs = useMemo(() => query.data?.results ?? [], [query.data]);
  const departments = useMemo(() => [...new Set(jobs.map((job) => job.department))].sort(), [jobs]);

  const term = search.trim().toLowerCase();
  const visible = jobs.filter(
    (job) =>
      (!department || job.department === department) &&
      (!term || job.title.toLowerCase().includes(term) || job.department.toLowerCase().includes(term)),
  );

  if (query.isError && query.error?.status === 404) {
    return (
      <div className="rounded-omni-lg border border-line bg-surface">
        <EmptyState
          icon={SearchIcon}
          title="Careers page not found"
          description="This company does not exist or is not hiring through OmniHR."
        />
      </div>
    );
  }

  return (
    <>
      <h1 className="text-2xl font-semibold text-ink sm:text-3xl">Open positions</h1>
      <p className="mt-2 text-muted">Browse our open roles and apply online — no account needed.</p>

      <div className="mt-6 flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <label htmlFor={searchId} className="sr-only">
            Search jobs
          </label>
          <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
          <input
            id={searchId}
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search by job title"
            className="h-11 w-full rounded-omni border border-line bg-surface pl-9 pr-3 text-sm text-ink placeholder:text-muted hover:border-muted"
          />
        </div>
        <label htmlFor={departmentId} className="sr-only">
          Department
        </label>
        <select
          id={departmentId}
          value={department}
          onChange={(event) => setDepartment(event.target.value)}
          className="h-11 rounded-omni border border-line bg-surface px-3 text-sm text-ink hover:border-muted sm:w-56"
        >
          <option value="">All departments</option>
          {departments.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </div>

      <div className="mt-6" aria-live="polite" aria-busy={query.isLoading || undefined}>
        {query.isLoading && (
          <ul className="space-y-3">
            {[1, 2, 3].map((i) => (
              <li key={i} className="h-24 animate-pulse rounded-omni-lg border border-line bg-surface" />
            ))}
          </ul>
        )}

        {query.isError && query.error?.status !== 404 && (
          <div className="rounded-omni-lg border border-line bg-surface">
            <EmptyState
              icon={AlertIcon}
              title="Could not load the jobs"
              description={query.error?.message}
              action={
                <Button variant="secondary" onClick={() => query.refetch()}>
                  Try again
                </Button>
              }
            />
          </div>
        )}

        {query.isSuccess && visible.length === 0 && (
          <div className="rounded-omni-lg border border-line bg-surface">
            <EmptyState
              title={jobs.length === 0 ? 'No open positions right now' : 'No jobs match your search'}
              description={
                jobs.length === 0
                  ? 'Please check back soon — new roles are posted here first.'
                  : 'Try another search term or department.'
              }
            />
          </div>
        )}

        {query.isSuccess && visible.length > 0 && (
          <>
            <p className="mb-3 text-sm text-muted">
              {visible.length} open position{visible.length === 1 ? '' : 's'}
            </p>
            <ul className="space-y-3">
              {visible.map((job) => (
                <li key={job.id}>
                  <Link
                    to={`/careers/${slug}/jobs/${job.id}`}
                    className="group flex items-center justify-between gap-4 rounded-omni-lg border border-line bg-surface p-4 hover:border-primary sm:p-5"
                  >
                    <div className="min-w-0">
                      <h2 className="text-base font-semibold text-ink group-hover:text-primary">{job.title}</h2>
                      <p className="mt-1 text-sm text-muted">
                        {job.department} · {job.headcount} opening{job.headcount === 1 ? '' : 's'} · Apply by{' '}
                        {formatDate(job.closes_on)}
                      </p>
                    </div>
                    <ChevronRightIcon className="h-5 w-5 shrink-0 text-muted group-hover:text-primary" />
                  </Link>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </>
  );
}
