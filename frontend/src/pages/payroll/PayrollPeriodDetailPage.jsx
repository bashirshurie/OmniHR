import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { periodsApi, PAYROLL_KEYS } from '../../api/payroll';
import { useAuth } from '../../auth/AuthProvider';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import { DetailList } from '../../components/ui/Card';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import { LockIcon } from '../../components/ui/icons';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import { useToast } from '../../components/ui/Toast';
import { formatMonth } from '../../features/payroll/constants';
import InputsTable from '../../features/payroll/InputsTable';
import PeriodStatusBar from '../../features/payroll/PeriodStatusBar';
import ReasonModal from '../../features/recruitment/ReasonModal';
import { errorMessage } from '../../features/recruitment/messages';
import { useApiAction } from '../../hooks/useApiAction';
import { formatDateTime, formatMoney } from '../../lib/format';

/** Message for a failed period action; BR-30 (preparer approving) keeps the server's wording. */
function actionMessage(error) {
  if (error?.code === 'forbidden' && error.message) return error.message;
  if (error?.code === 'negative_net') {
    const nos = error.fields?.employee_no;
    return Array.isArray(nos) && nos.length
      ? `Net pay would be below zero for ${nos.join(', ')}. Nothing was changed — lower their other deductions first.`
      : error.message;
  }
  return errorMessage(error);
}

function PeriodDetail({ period, periodFetching }) {
  const { user } = useAuth();
  const toast = useToast();
  const isPayroll = user.role === 'PAYROLL_OFFICER';
  const isHR = user.role === 'HR_ADMIN';
  const [confirm, setConfirm] = useState(null); // 'submit' | 'approve'
  const [returning, setReturning] = useState(false);
  const [actionError, setActionError] = useState(null);

  const month = formatMonth(period.month);
  const locked = period.is_locked || period.status === 'approved';
  const draft = period.status === 'draft';
  const inReview = period.status === 'in_review';

  const showError = (error) => {
    setActionError(actionMessage(error));
    toast.error(actionMessage(error));
    return true;
  };
  const done = (message) => ({
    success: message,
    onSuccess: () => {
      setActionError(null);
      setConfirm(null);
    },
    onError: (error) => {
      setConfirm(null);
      return showError(error);
    },
  });

  const recalculate = useApiAction(
    () => periodsApi.recalculate(period.id),
    done((result) => `Recalculated ${formatMonth(result.month)}: ${result.input_count} employees.`),
  );
  const submit = useApiAction(() => periodsApi.submit(period.id), done(`${month} submitted to HR for approval.`));
  const approve = useApiAction(() => periodsApi.approve(period.id), done(`${month} approved and locked.`));
  const exportCsv = useMutation({
    mutationFn: () => periodsApi.exportCsv(period),
    onSuccess: () => toast.success(`Payroll ${period.label} exported as CSV.`),
    onError: (error) => toast.error(errorMessage(error)),
  });

  const busy = recalculate.isPending || submit.isPending || approve.isPending;

  const actions = (
    <>
      {isPayroll && draft && (
        <>
          <Button variant="secondary" onClick={() => recalculate.mutate()} loading={recalculate.isPending} disabled={busy}>
            Recalculate
          </Button>
          <Button onClick={() => setConfirm('submit')} disabled={busy || period.input_count === 0}>
            Submit for approval
          </Button>
        </>
      )}
      {isHR && inReview && (
        <>
          <Button variant="secondary" onClick={() => setReturning(true)} disabled={busy}>
            Return
          </Button>
          <Button onClick={() => setConfirm('approve')} disabled={busy}>
            Approve
          </Button>
        </>
      )}
      <Button variant="secondary" onClick={() => exportCsv.mutate()} loading={exportCsv.isPending}>
        Export CSV
      </Button>
      <Link
        to={`/payroll/${period.id}/report`}
        className="inline-flex h-10 items-center rounded-omni border border-line bg-surface px-4 text-sm font-medium text-ink hover:bg-canvas"
      >
        Print report
      </Link>
    </>
  );

  return (
    <>
      <PageHeader
        title={`Payroll ${month}`}
        breadcrumbs={[{ label: 'Payroll' }, { label: 'Periods', to: '/payroll' }, { label: month }]}
        actions={actions}
      />

      <section aria-label="Period summary" className="mb-6 rounded-omni-lg border border-line bg-surface p-5">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <PeriodStatusBar status={period.status} />
          <StatusBadge status={period.status} />
        </div>
        <DetailList
          className="lg:grid-cols-4"
          items={[
            { label: 'Employees', value: period.input_count },
            { label: 'Total gross', value: formatMoney(period.total_gross) },
            { label: 'Total net', value: <span className="font-semibold">{formatMoney(period.total_net)}</span> },
            { label: 'Prepared by', value: period.prepared_by_name },
            { label: 'Submitted', value: formatDateTime(period.submitted_at) },
            { label: 'Approved by', value: period.approved_by_name ?? '—' },
            { label: 'Approved', value: formatDateTime(period.approved_at) },
          ]}
        />
      </section>

      <div className="mb-4 space-y-3">
        {locked && (
          <div
            role="status"
            className="flex items-start gap-3 rounded-omni-lg border border-success/30 bg-success/10 px-4 py-3 text-success"
          >
            <LockIcon className="mt-0.5 h-5 w-5 shrink-0" />
            <div className="text-sm">
              <p className="font-semibold">Approved and locked</p>
              <p>
                Approved by {period.approved_by_name ?? 'HR'} on {formatDateTime(period.approved_at)}. This payroll can
                no longer be changed; payslips are available to employees.
              </p>
            </div>
          </div>
        )}
        {draft && period.return_note && (
          <Alert tone="warning" title="Returned by HR">
            <p className="whitespace-pre-line">{period.return_note}</p>
            {isPayroll && <p className="mt-1">Fix the inputs, then submit again.</p>}
          </Alert>
        )}
        {inReview && (
          <Alert tone="info" title={isHR ? 'Waiting for your decision' : 'Submitted to HR'}>
            {isHR
              ? 'Check the figures, then approve (locks the payroll permanently) or return it with a note.'
              : 'Inputs are read-only while HR reviews them. HR may return the period to draft with a note.'}
          </Alert>
        )}
        {actionError && (
          <Alert tone="danger" title="The action did not go through">
            {actionError}
          </Alert>
        )}
      </div>

      <InputsTable period={period} periodFetching={periodFetching} canEdit={isPayroll && draft} locked={locked} />

      <ConfirmDialog
        open={confirm === 'submit'}
        title={`Submit ${month} for approval?`}
        description={`${period.input_count} employees, total net ${formatMoney(period.total_net)}. The inputs become read-only until HR approves or returns the period.`}
        confirmLabel="Submit for approval"
        variant="primary"
        loading={submit.isPending}
        onConfirm={() => submit.mutate()}
        onCancel={() => setConfirm(null)}
      />
      <ConfirmDialog
        open={confirm === 'approve'}
        title={`Approve payroll ${month}?`}
        description={`This locks the payroll permanently. Total net ${formatMoney(period.total_net)} for ${period.input_count} employees; nobody can change it afterwards.`}
        confirmLabel="Approve and lock"
        variant="primary"
        loading={approve.isPending}
        onConfirm={() => approve.mutate()}
        onCancel={() => setConfirm(null)}
      />
      <ReasonModal
        open={returning}
        onClose={() => setReturning(false)}
        title={`Return ${month} to draft`}
        description="The Payroll Officer sees this note on the period and can edit the inputs again."
        label="Return note"
        confirmLabel="Return to draft"
        success={`${month} returned to the Payroll Officer.`}
        action={(note) => periodsApi.returnToDraft(period.id, note)}
      />
    </>
  );
}

/** Payroll period detail (F10). HR Admin and Payroll Officer only (route guard + server 403). */
export default function PayrollPeriodDetailPage() {
  const { id } = useParams();
  const query = useQuery({ queryKey: [PAYROLL_KEYS.periods, 'detail', id], queryFn: () => periodsApi.get(id) });
  return (
    <QueryState query={query}>
      {(period) => <PeriodDetail period={period} periodFetching={query.isFetching} />}
    </QueryState>
  );
}
