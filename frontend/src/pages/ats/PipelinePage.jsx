import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { applicationsApi, KEYS } from '../../api/recruitment';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import { APPLICATION_STATUS_OPTIONS } from '../../features/recruitment/constants';
import { useJobOptions } from '../../features/recruitment/lookups';
import { formatDate } from '../../lib/format';

export default function PipelinePage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [job, setJob] = useState(searchParams.get('job') ?? '');
  const [status, setStatus] = useState('');
  const jobs = useJobOptions();

  return (
    <>
      <PageHeader
        title="Pipeline"
        description="Applications to your jobs. Open one to screen, score, interview or make an offer."
        breadcrumbs={[{ label: 'ATS' }, { label: 'Pipeline' }]}
      />
      <DataTable
        caption="Applications"
        queryKey={[KEYS.applications, 'list']}
        fetchPage={applicationsApi.list}
        params={{ job, status }}
        searchPlaceholder="Search candidate name or email…"
        filters={
          <>
            <FilterSelect
              label="Job"
              value={job}
              onChange={setJob}
              options={(jobs.data?.results ?? []).map((j) => ({ value: String(j.id), label: j.title }))}
            />
            <FilterSelect label="Status" value={status} onChange={setStatus} options={APPLICATION_STATUS_OPTIONS} />
          </>
        }
        onRowClick={(row) => navigate(`/ats/pipeline/${row.id}`)}
        emptyTitle="No applications yet"
        emptyDescription="Applications arrive from the public Careers site once a job is open."
        columns={[
          {
            key: 'candidate',
            header: 'Candidate',
            render: (row) => (
              <div className="min-w-0">
                <Link
                  to={`/ats/pipeline/${row.id}`}
                  onClick={(event) => event.stopPropagation()}
                  className="font-medium text-ink hover:text-primary hover:underline"
                >
                  {row.candidate.full_name}
                </Link>
                <p className="truncate text-xs text-muted">{row.candidate.email}</p>
              </div>
            ),
          },
          { key: 'job', header: 'Job', className: 'hidden md:table-cell', render: (row) => row.job.title },
          { key: 'status', header: 'Status', render: (row) => <StatusBadge status={row.status} /> },
          {
            key: 'average_score',
            header: 'Avg score',
            className: 'hidden sm:table-cell text-right',
            render: (row) => (row.average_score == null ? '—' : Number(row.average_score).toFixed(2)),
          },
          {
            key: 'created_at',
            header: 'Applied',
            className: 'hidden lg:table-cell whitespace-nowrap',
            render: (row) => formatDate(row.created_at),
          },
        ]}
      />
    </>
  );
}
