import { useState } from 'react';
import { LEAVE_KEYS, leaveRequestsApi } from '../../api/leave';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import { useManagerOptions } from '../../features/employees/lookups';
import DateFilter from '../../features/leave/DateFilter';
import DecisionModal from '../../features/leave/DecisionModal';
import { plural, useLeaveTypes } from '../../features/leave/lookups';
import RequestBalance from '../../features/leave/RequestBalance';
import { formatDate, formatDateTime } from '../../lib/format';

/**
 * HR admin › Approvals: pending leave requests. HR sees everyone, HM their team (server scope).
 * The viewer's own requests are left out by the server (`exclude_self`, D-39: they are in My leave
 * and nobody approves their own, BR-20); `can_decide` from the server decides which buttons show.
 */
export default function ApprovalsPage() {
  const { user } = useAuth();
  const isHM = user.role === 'HIRING_MANAGER';
  const myId = user.employee_id ?? null;
  const [employee, setEmployee] = useState('');
  const [leaveType, setLeaveType] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [deciding, setDeciding] = useState(null);
  const types = useLeaveTypes();
  const people = useManagerOptions();

  const employeeOptions = (people.data ?? []).filter((option) => option.value !== String(myId));
  const typeOptions = (types.data ?? []).map((t) => ({ value: String(t.id), label: t.name }));

  return (
    <>
      <PageHeader
        title="Leave approvals"
        description={
          isHM
            ? 'Pending leave requests from the people who report to you.'
            : 'Pending leave requests across the company. Your own requests are in My leave.'
        }
        breadcrumbs={[{ label: 'HR admin' }, { label: 'Approvals' }]}
      />
      <DataTable
        caption="Pending leave requests"
        queryKey={[LEAVE_KEYS.requests, 'approvals']}
        fetchPage={leaveRequestsApi.list}
        params={{
          status: 'pending',
          exclude_self: true,
          ordering: 'start_date',
          employee,
          leave_type: leaveType,
          date_from: dateFrom,
          date_to: dateTo,
        }}
        searchPlaceholder="Search name, employee no or reason…"
        filters={
          <>
            <FilterSelect label="Employee" value={employee} onChange={setEmployee} options={employeeOptions} />
            <FilterSelect label="Type" value={leaveType} onChange={setLeaveType} options={typeOptions} />
            <DateFilter label="From" value={dateFrom} onChange={setDateFrom} max={dateTo || undefined} />
            <DateFilter label="To" value={dateTo} onChange={setDateTo} min={dateFrom || undefined} />
          </>
        }
        emptyTitle="Nothing waiting for you"
        emptyDescription={isHM ? 'No pending leave requests from your team.' : 'No pending leave requests.'}
        columns={[
          {
            key: 'employee_name',
            header: 'Employee',
            render: (row) => (
              <div className="min-w-0">
                <p className="font-medium text-ink">{row.employee_name}</p>
                <p className="font-mono text-xs text-muted">{row.employee_no}</p>
              </div>
            ),
          },
          {
            key: 'leave',
            header: 'Leave',
            render: (row) => (
              <div className="min-w-0">
                <p className="text-ink">
                  {row.leave_type_name} · {plural(row.days)}
                </p>
                <p className="whitespace-nowrap text-xs text-muted">
                  {formatDate(row.start_date)} → {formatDate(row.end_date)}
                </p>
              </div>
            ),
          },
          {
            key: 'balance',
            header: 'Available',
            className: 'whitespace-nowrap',
            render: (row) => <RequestBalance request={row} />,
          },
          {
            key: 'reason',
            header: 'Reason',
            className: 'hidden lg:table-cell',
            render: (row) => <p className="max-w-xs truncate">{row.reason || <span className="text-muted">—</span>}</p>,
          },
          {
            key: 'created_at',
            header: 'Requested',
            className: 'hidden xl:table-cell whitespace-nowrap text-muted',
            render: (row) => formatDateTime(row.created_at),
          },
          {
            key: 'actions',
            header: <span className="sr-only">Actions</span>,
            className: 'text-right',
            render: (row) =>
              row.can_decide ? (
                <div className="flex justify-end gap-2">
                  <Button size="sm" onClick={() => setDeciding({ request: row, decision: 'approve' })}>
                    Approve
                  </Button>
                  <Button variant="secondary" size="sm" onClick={() => setDeciding({ request: row, decision: 'reject' })}>
                    Reject
                  </Button>
                </div>
              ) : (
                <span className="text-xs text-muted">Not yours to decide</span>
              ),
          },
        ]}
      />
      {deciding && (
        <DecisionModal request={deciding.request} decision={deciding.decision} onClose={() => setDeciding(null)} />
      )}
    </>
  );
}
