import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { periodsApi, PAYROLL_KEYS } from '../../api/payroll';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import { LockIcon } from '../../components/ui/icons';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import { formatMonth, PERIOD_STATUS_OPTIONS } from '../../features/payroll/constants';
import NewPeriodModal from '../../features/payroll/NewPeriodModal';
import { currentYear } from '../../features/leave/lookups';
import { formatDate, formatMoney } from '../../lib/format';

const num = 'text-right tabular-nums whitespace-nowrap';

/** Payroll › Periods (F10): Payroll Officer prepares, HR Admin approves; both read every period. */
export default function PayrollPeriodsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isPayroll = user.role === 'PAYROLL_OFFICER';
  const [status, setStatus] = useState('');
  const [year, setYear] = useState('');
  const [creating, setCreating] = useState(false);

  const thisYear = currentYear();
  const yearOptions = [thisYear + 1, thisYear, thisYear - 1, thisYear - 2].map((value) => ({
    value: String(value),
    label: String(value),
  }));

  const newButton = isPayroll && <Button onClick={() => setCreating(true)}>New period</Button>;

  return (
    <>
      <PageHeader
        title="Payroll periods"
        description={
          isPayroll
            ? 'Generate a month, adjust allowances and deductions, then submit it to HR for approval.'
            : 'Review submitted payroll and approve or return it. Approved payroll is locked.'
        }
        breadcrumbs={[{ label: 'Payroll' }, { label: 'Periods' }]}
        actions={newButton}
      />
      <DataTable
        caption="Payroll periods"
        queryKey={[PAYROLL_KEYS.periods, 'list']}
        fetchPage={periodsApi.list}
        params={{ status, year }}
        searchable={false}
        filters={
          <>
            <FilterSelect label="Status" value={status} onChange={setStatus} options={PERIOD_STATUS_OPTIONS} />
            <FilterSelect label="Year" value={year} onChange={setYear} options={yearOptions} />
          </>
        }
        onRowClick={(row) => navigate(`/payroll/${row.id}`)}
        emptyTitle="No payroll periods yet"
        emptyDescription={isPayroll ? 'Generate the first month to start.' : 'The Payroll Officer has not generated any month yet.'}
        emptyAction={newButton || undefined}
        columns={[
          {
            key: 'month',
            header: 'Month',
            render: (row) => (
              <Link
                to={`/payroll/${row.id}`}
                className="font-medium text-ink hover:text-primary hover:underline"
                onClick={(event) => event.stopPropagation()}
              >
                {formatMonth(row.month)}
              </Link>
            ),
          },
          {
            key: 'status',
            header: 'Status',
            render: (row) => (
              <span className="inline-flex items-center gap-1.5">
                <StatusBadge status={row.status} />
                {row.is_locked && <LockIcon className="h-4 w-4 text-muted" />}
                {row.is_locked && <span className="sr-only">Locked</span>}
              </span>
            ),
          },
          { key: 'input_count', header: 'Employees', className: num, render: (row) => row.input_count },
          { key: 'total_net', header: 'Total net', className: num, render: (row) => formatMoney(row.total_net) },
          {
            key: 'people',
            header: 'Prepared / approved by',
            render: (row) => (
              <>
                <span className="block">{row.prepared_by_name}</span>
                <span className="block text-xs text-muted">
                  {row.approved_by_name
                    ? `Approved by ${row.approved_by_name} · ${formatDate(row.approved_at)}`
                    : row.submitted_at
                      ? `Submitted ${formatDate(row.submitted_at)}`
                      : 'Not submitted'}
                </span>
              </>
            ),
          },
        ]}
      />
      <NewPeriodModal open={creating} onClose={() => setCreating(false)} />
    </>
  );
}
