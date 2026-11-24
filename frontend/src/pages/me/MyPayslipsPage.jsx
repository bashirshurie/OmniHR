import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { payslipsApi, PAYROLL_KEYS } from '../../api/payroll';
import { useAuth } from '../../auth/AuthProvider';
import DataTable from '../../components/ui/DataTable';
import EmptyState from '../../components/ui/EmptyState';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import { formatMonth } from '../../features/payroll/constants';
import { currentYear } from '../../features/leave/lookups';
import { formatDate, formatMoney } from '../../lib/format';

const num = 'text-right tabular-nums whitespace-nowrap';

/**
 * Self-service › Payslips: my payslips of approved periods (D-45). HR and Payroll can read
 * everyone's, so the list always asks for my own employee id.
 */
export default function MyPayslipsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [year, setYear] = useState('');
  const thisYear = currentYear();
  const yearOptions = [thisYear, thisYear - 1, thisYear - 2].map((value) => ({ value: String(value), label: String(value) }));

  const header = (
    <PageHeader
      title="My payslips"
      description="One payslip per approved payroll month. Open one to print it or save it as a PDF."
      breadcrumbs={[{ label: 'Self-service' }, { label: 'Payslips' }]}
    />
  );

  if (user.employee_id == null) {
    return (
      <>
        {header}
        <div className="rounded-omni-lg border border-line bg-surface">
          <EmptyState title="No employee record" description="Payslips are linked to an employee record, and you have none." />
        </div>
      </>
    );
  }

  return (
    <>
      {header}
      <DataTable
        caption="My payslips"
        queryKey={[PAYROLL_KEYS.payslips, 'mine']}
        fetchPage={payslipsApi.list}
        params={{ employee: user.employee_id, year }}
        searchable={false}
        filters={<FilterSelect label="Year" value={year} onChange={setYear} options={yearOptions} />}
        onRowClick={(row) => navigate(`/payslips/${row.id}`)}
        emptyTitle="No payslips yet"
        emptyDescription="Your payslip appears here once HR approves that month’s payroll."
        columns={[
          {
            key: 'period',
            header: 'Month',
            render: (row) => (
              <Link
                to={`/payslips/${row.id}`}
                className="font-medium text-ink hover:text-primary hover:underline"
                onClick={(event) => event.stopPropagation()}
              >
                {formatMonth(row.period_month)}
              </Link>
            ),
          },
          {
            key: 'approved_at',
            header: 'Approved',
            className: 'hidden sm:table-cell',
            render: (row) => formatDate(row.approved_at),
          },
          { key: 'gross', header: 'Gross', className: `${num} hidden sm:table-cell`, render: (row) => formatMoney(row.gross) },
          {
            key: 'net',
            header: 'Net pay',
            className: num,
            render: (row) => <span className="font-semibold">{formatMoney(row.net)}</span>,
          },
          {
            key: 'open',
            header: <span className="sr-only">Open</span>,
            className: 'text-right',
            render: () => <span className="text-sm font-medium text-primary">View</span>,
          },
        ]}
      />
    </>
  );
}
