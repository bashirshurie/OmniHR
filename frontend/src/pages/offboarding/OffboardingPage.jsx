import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { OFFBOARDING_KEYS, offboardingsApi } from '../../api/offboarding';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import { OFFBOARDING_STATUS_OPTIONS, reasonLabel, statusLabel } from '../../features/offboarding/constants';
import StartOffboardingModal from '../../features/offboarding/StartOffboardingModal';
import { formatDate } from '../../lib/format';

const STARTERS = ['HR_ADMIN', 'HIRING_MANAGER'];

/**
 * HR admin › Offboarding (F12). HR all; HM team (∪ self); Payroll Officer read-only, all (D-48).
 * Default filter: in progress.
 */
export default function OffboardingPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [status, setStatus] = useState('initiated');
  const [starting, setStarting] = useState(false);
  const canStart = STARTERS.includes(user.role);
  const startButton = canStart && <Button onClick={() => setStarting(true)}>Start offboarding</Button>;

  return (
    <>
      <PageHeader
        title="Offboarding"
        description={
          user.role === 'PAYROLL_OFFICER'
            ? 'Employees leaving the company and their last working days (read-only).'
            : 'Employees leaving the company: checklist until the last day, then HR completes the offboarding.'
        }
        breadcrumbs={[{ label: 'HR admin' }, { label: 'Offboarding' }]}
        actions={startButton}
      />
      <DataTable
        caption="Offboardings"
        queryKey={[OFFBOARDING_KEYS.offboardings, 'list']}
        fetchPage={offboardingsApi.list}
        params={{ status }}
        searchPlaceholder="Search name or employee no…"
        filters={
          <FilterSelect label="Status" value={status} onChange={setStatus} options={OFFBOARDING_STATUS_OPTIONS} />
        }
        onRowClick={(row) => navigate(`/admin/offboarding/${row.id}`)}
        emptyTitle={status === 'initiated' ? 'Nobody is being offboarded' : 'No offboardings'}
        emptyDescription="Offboardings started from an employee profile or here appear in this list."
        emptyAction={startButton || undefined}
        columns={[
          {
            key: 'employee_name',
            header: 'Employee',
            render: (row) => (
              <div className="min-w-0">
                <Link
                  to={`/admin/offboarding/${row.id}`}
                  onClick={(event) => event.stopPropagation()}
                  className="font-medium text-ink hover:text-primary hover:underline"
                >
                  {row.employee_name}
                </Link>
                <p className="text-xs text-muted">
                  <span className="font-mono">{row.employee_no}</span> · {row.job_title}
                </p>
              </div>
            ),
          },
          { key: 'department_name', header: 'Department', className: 'hidden md:table-cell' },
          {
            key: 'last_day',
            header: 'Last day',
            className: 'whitespace-nowrap',
            render: (row) => formatDate(row.last_day),
          },
          { key: 'reason', header: 'Reason', className: 'hidden lg:table-cell', render: (row) => reasonLabel(row.reason) },
          {
            key: 'checklist',
            header: 'Checklist',
            className: 'hidden sm:table-cell whitespace-nowrap',
            render: (row) => `${row.checklist.length - row.open_items.length}/${row.checklist.length}`,
          },
          {
            key: 'status',
            header: 'Status',
            render: (row) => <StatusBadge status={row.status} label={statusLabel(row.status)} />,
          },
        ]}
      />
      {starting && <StartOffboardingModal open onClose={() => setStarting(false)} />}
    </>
  );
}
