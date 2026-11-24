import { useState } from 'react';
import { LEAVE_KEYS, leaveRequestsApi } from '../../api/leave';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import BalanceCards from '../../features/leave/BalanceCards';
import { LEAVE_STATUS_OPTIONS } from '../../features/leave/constants';
import { currentYear, plural, useBalances, useCalendar, useLeaveTypes } from '../../features/leave/lookups';
import RequestLeaveModal from '../../features/leave/RequestLeaveModal';
import { useApiAction } from '../../hooks/useApiAction';
import { businessDate, formatDate } from '../../lib/format';
import { NoEmployeeRecord } from './MyProfilePage';

function cancelText(request) {
  if (request.status === 'approved') {
    return `This approved leave has not started yet. Cancelling it restores ${plural(request.days)} to your ${request.leave_type_name} balance.`;
  }
  return `The ${plural(request.days)} reserved for this request go back to your ${request.leave_type_name} balance.`;
}

/** Self-service › Leave: my balances, Request leave (live preview) and my requests (BR-17…BR-21). */
export default function MyLeavePage() {
  const { user } = useAuth();
  const myId = user.employee_id;
  const year = currentYear();
  const [requesting, setRequesting] = useState(false);
  const [cancelling, setCancelling] = useState(null);
  const [status, setStatus] = useState('');
  const [leaveType, setLeaveType] = useState('');
  const types = useLeaveTypes();
  const balances = useBalances({ employee: myId, year });
  const calendar = useCalendar();

  const cancel = useApiAction((request) => leaveRequestsApi.cancel(request.id), {
    success: (leave) =>
      leave.status === 'cancelled' ? 'Leave cancelled. The days are back in your balance.' : 'Leave updated.',
    onSuccess: () => setCancelling(null),
    onError: () => setCancelling(null),
  });

  if (myId == null) {
    return (
      <>
        <PageHeader title="My leave" breadcrumbs={[{ label: 'Self-service' }, { label: 'Leave' }]} />
        <NoEmployeeRecord />
      </>
    );
  }

  const typeOptions = (types.data ?? []).map((t) => ({ value: String(t.id), label: t.name }));

  return (
    <>
      <PageHeader
        title="My leave"
        description={
          calendar.data
            ? `Working days only (${calendar.data.workWeekText}): the weekend (${calendar.data.weekendText}) and public holidays are not counted.`
            : 'Working days only: the weekend and public holidays are not counted.'
        }
        breadcrumbs={[{ label: 'Self-service' }, { label: 'Leave' }]}
        actions={<Button onClick={() => setRequesting(true)}>Request leave</Button>}
      />

      <section aria-label={`Leave balances ${year}`} className="mb-6">
        <h2 className="mb-3 text-base font-semibold text-ink">Balances {year}</h2>
        <BalanceCards query={balances} year={year} />
      </section>

      <h2 className="mb-3 text-base font-semibold text-ink">My requests</h2>
      <DataTable
        caption="My leave requests"
        queryKey={[LEAVE_KEYS.requests, 'mine']}
        fetchPage={leaveRequestsApi.list}
        params={{ employee: myId, status, leave_type: leaveType }}
        searchPlaceholder="Search reason…"
        filters={
          <>
            <FilterSelect label="Status" value={status} onChange={setStatus} options={LEAVE_STATUS_OPTIONS} />
            <FilterSelect label="Type" value={leaveType} onChange={setLeaveType} options={typeOptions} />
          </>
        }
        emptyTitle="No leave requests yet"
        emptyDescription="Request leave and your manager or HR will approve it."
        emptyAction={<Button onClick={() => setRequesting(true)}>Request leave</Button>}
        columns={[
          {
            key: 'leave_type_name',
            header: 'Type',
            render: (row) => (
              <div>
                <p className="font-medium text-ink">{row.leave_type_name}</p>
                {!row.is_paid && <p className="text-xs text-muted">Unpaid</p>}
              </div>
            ),
          },
          {
            key: 'dates',
            header: 'Dates',
            className: 'whitespace-nowrap',
            render: (row) =>
              row.start_date === row.end_date
                ? formatDate(row.start_date)
                : `${formatDate(row.start_date)} → ${formatDate(row.end_date)}`,
          },
          { key: 'days', header: 'Days', render: (row) => plural(row.days) },
          { key: 'status', header: 'Status', render: (row) => <StatusBadge status={row.status} /> },
          {
            key: 'decision',
            header: 'Decision',
            className: 'hidden md:table-cell',
            render: (row) =>
              row.decided_by_name ? (
                <div className="max-w-xs">
                  <p className="text-xs text-muted">by {row.decided_by_name}</p>
                  {row.decision_note && <p className="truncate text-sm">{row.decision_note}</p>}
                </div>
              ) : (
                <span className="text-muted">—</span>
              ),
          },
          {
            key: 'actions',
            header: <span className="sr-only">Actions</span>,
            className: 'text-right',
            render: (row) =>
              row.can_cancel ? (
                <Button variant="secondary" size="sm" onClick={() => setCancelling(row)}>
                  Cancel
                </Button>
              ) : row.status === 'approved' && row.start_date <= businessDate() ? (
                <span className="text-xs text-muted">Started</span>
              ) : null,
          },
        ]}
      />

      <RequestLeaveModal open={requesting} onClose={() => setRequesting(false)} types={types.data ?? []} />
      <ConfirmDialog
        open={Boolean(cancelling)}
        title="Cancel this leave?"
        description={cancelling ? cancelText(cancelling) : ''}
        confirmLabel="Cancel leave"
        cancelLabel="Keep it"
        loading={cancel.isPending}
        onConfirm={() => cancel.mutate(cancelling)}
        onCancel={() => setCancelling(null)}
      />
    </>
  );
}
