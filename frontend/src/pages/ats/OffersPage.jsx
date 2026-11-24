import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { KEYS, offersApi } from '../../api/recruitment';
import { useAuth } from '../../auth/AuthProvider';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import { OFFER_STATUS_OPTIONS } from '../../features/recruitment/constants';
import { formatDate, formatDateTime, formatMoney } from '../../lib/format';

export default function OffersPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [status, setStatus] = useState('');

  return (
    <>
      <PageHeader
        title="Offers"
        description={
          user.role === 'HR_ADMIN'
            ? 'Create offers from an application at the interview stage, then submit, approve and send them.'
            : 'Offers for your jobs (read-only).'
        }
        breadcrumbs={[{ label: 'ATS' }, { label: 'Offers' }]}
      />
      <DataTable
        caption="Offers"
        queryKey={[KEYS.offers, 'list']}
        fetchPage={offersApi.list}
        params={{ status }}
        searchPlaceholder="Search candidate or job…"
        filters={<FilterSelect label="Status" value={status} onChange={setStatus} options={OFFER_STATUS_OPTIONS} />}
        onRowClick={(row) => navigate(`/ats/offers/${row.id}`)}
        emptyTitle="No offers yet"
        emptyDescription="Offers are created from an application in the interview stage (Pipeline)."
        columns={[
          {
            key: 'candidate_name',
            header: 'Candidate',
            render: (row) => (
              <Link
                to={`/ats/offers/${row.id}`}
                onClick={(event) => event.stopPropagation()}
                className="font-medium text-ink hover:text-primary hover:underline"
              >
                {row.candidate_name}
              </Link>
            ),
          },
          { key: 'job_title', header: 'Job', className: 'hidden md:table-cell' },
          { key: 'salary', header: 'Monthly salary', className: 'hidden sm:table-cell text-right', render: (row) => formatMoney(row.salary) },
          {
            key: 'status',
            header: 'Status',
            render: (row) => (
              <span className="flex flex-wrap gap-1">
                <StatusBadge status={row.status} />
                {row.is_expired && <StatusBadge status="expired" label="Past expiry" tone="danger" />}
              </span>
            ),
          },
          { key: 'start_date', header: 'Start', className: 'hidden lg:table-cell whitespace-nowrap', render: (row) => formatDate(row.start_date) },
          {
            key: 'expires_at',
            header: 'Expires',
            className: 'hidden lg:table-cell whitespace-nowrap',
            render: (row) => (row.expires_at ? formatDateTime(row.expires_at) : '—'),
          },
        ]}
      />
    </>
  );
}
