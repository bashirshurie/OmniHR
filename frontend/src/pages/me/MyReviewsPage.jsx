import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { REVIEW_KEYS, reviewsApi } from '../../api/performance';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import { formatOverall, formatPeriod } from '../../features/reviews/constants';
import { formatDate } from '../../lib/format';

/** Reviews an employee can see of themself: submitted and acknowledged (drafts are hidden, D-49). */
const STATUS_OPTIONS = [
  { value: 'submitted', label: 'To acknowledge' },
  { value: 'acknowledged', label: 'Acknowledged' },
];

/** Self-service › My reviews (every role; mine=true). */
export default function MyReviewsPage() {
  const navigate = useNavigate();
  const [status, setStatus] = useState('');

  return (
    <>
      <PageHeader
        title="My reviews"
        description="Your half-year performance reviews. Read each one and acknowledge it."
        breadcrumbs={[{ label: 'Self-service' }, { label: 'My reviews' }]}
      />
      <DataTable
        caption="My performance reviews"
        queryKey={[REVIEW_KEYS.reviews, 'mine']}
        fetchPage={reviewsApi.list}
        params={{ mine: true, status }}
        searchable={false}
        filters={<FilterSelect label="Status" value={status} onChange={setStatus} options={STATUS_OPTIONS} />}
        onRowClick={(row) => navigate(`/reviews/${row.id}`)}
        emptyTitle="No reviews yet"
        emptyDescription="When your manager submits a review, it appears here for you to acknowledge."
        columns={[
          {
            key: 'period',
            header: 'Period',
            render: (row) => (
              <Link
                to={`/reviews/${row.id}`}
                onClick={(event) => event.stopPropagation()}
                className="font-medium text-ink hover:text-primary hover:underline"
              >
                {formatPeriod(row.period)}
              </Link>
            ),
          },
          { key: 'reviewer_name', header: 'Reviewer', className: 'hidden sm:table-cell' },
          { key: 'overall', header: 'Overall', className: 'whitespace-nowrap', render: (row) => formatOverall(row.overall) },
          {
            key: 'status',
            header: 'Status',
            render: (row) => (
              <StatusBadge status={row.status} label={row.status === 'submitted' ? 'To acknowledge' : undefined} />
            ),
          },
          {
            key: 'submitted_at',
            header: 'Submitted',
            className: 'hidden md:table-cell whitespace-nowrap',
            render: (row) => formatDate(row.submitted_at),
          },
        ]}
      />
    </>
  );
}
