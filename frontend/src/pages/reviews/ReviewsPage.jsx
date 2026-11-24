import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { REVIEW_KEYS, reviewsApi } from '../../api/performance';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import { formatOverall, formatPeriod, periodOptions, REVIEW_STATUS_OPTIONS } from '../../features/reviews/constants';
import { useReviewableEmployees } from '../../features/reviews/lookups';
import { formatDate } from '../../lib/format';

/**
 * HR admin › Reviews (F11). HR: every review; HM: reviews they wrote or of their team (server
 * scope, D-49). The user's own reviews are under Self-service › My reviews (mine=false here).
 */
export default function ReviewsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isHM = user.role === 'HIRING_MANAGER';
  const [period, setPeriod] = useState('');
  const [status, setStatus] = useState('');
  const [employee, setEmployee] = useState('');
  const employees = useReviewableEmployees(user);

  return (
    <>
      <PageHeader
        title="Performance reviews"
        description={
          isHM
            ? 'Half-year reviews of your team. Save a draft, then submit; the employee acknowledges it.'
            : 'Half-year reviews across the organisation: one per employee per period.'
        }
        breadcrumbs={[{ label: 'HR admin' }, { label: 'Reviews' }]}
        actions={<Button onClick={() => navigate('/admin/reviews/new')}>New review</Button>}
      />
      <DataTable
        caption="Performance reviews"
        queryKey={[REVIEW_KEYS.reviews, 'list']}
        fetchPage={reviewsApi.list}
        params={{ period, status, employee, mine: false }}
        searchPlaceholder="Search name, employee no or period…"
        filters={
          <>
            <FilterSelect label="Period" value={period} onChange={setPeriod} options={periodOptions()} />
            <FilterSelect label="Status" value={status} onChange={setStatus} options={REVIEW_STATUS_OPTIONS} />
            <FilterSelect label="Employee" value={employee} onChange={setEmployee} options={employees.data ?? []} />
          </>
        }
        onRowClick={(row) => navigate(`/reviews/${row.id}`)}
        emptyTitle="No reviews yet"
        emptyDescription="Start a review for an employee for this half-year."
        emptyAction={<Button onClick={() => navigate('/admin/reviews/new')}>New review</Button>}
        columns={[
          {
            key: 'employee_name',
            header: 'Employee',
            render: (row) => (
              <div className="min-w-0">
                <Link
                  to={`/reviews/${row.id}`}
                  onClick={(event) => event.stopPropagation()}
                  className="font-medium text-ink hover:text-primary hover:underline"
                >
                  {row.employee_name}
                </Link>
                <p className="text-xs text-muted">
                  <span className="font-mono">{row.employee_no}</span> · {row.department_name}
                </p>
              </div>
            ),
          },
          { key: 'period', header: 'Period', className: 'whitespace-nowrap', render: (row) => formatPeriod(row.period) },
          { key: 'reviewer_name', header: 'Reviewer', className: 'hidden lg:table-cell' },
          {
            key: 'overall',
            header: 'Overall',
            className: 'hidden sm:table-cell whitespace-nowrap',
            render: (row) => formatOverall(row.overall),
          },
          { key: 'status', header: 'Status', render: (row) => <StatusBadge status={row.status} /> },
          {
            key: 'updated_at',
            header: 'Updated',
            className: 'hidden md:table-cell whitespace-nowrap',
            render: (row) => formatDate(row.updated_at),
          },
        ]}
      />
    </>
  );
}
