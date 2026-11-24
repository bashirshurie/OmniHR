import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { OFFBOARDING_KEYS, offboardingsApi } from '../../api/offboarding';
import { useAuth } from '../../auth/AuthProvider';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Card, { DetailList } from '../../components/ui/Card';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import { reasonLabel, statusLabel } from '../../features/offboarding/constants';
import OffboardingChecklist from '../../features/offboarding/OffboardingChecklist';
import { errorMessage } from '../../features/recruitment/messages';
import { useApiAction } from '../../hooks/useApiAction';
import { businessDate, formatDate, formatDateTime } from '../../lib/format';

/** Why "Complete offboarding" is not possible yet (BR-32, D-50), or null. */
function blockers(offboarding, today) {
  const reasons = [];
  if (offboarding.last_day > today) {
    reasons.push(`The last day (${formatDate(offboarding.last_day)}) has not been reached yet.`);
  }
  const open = offboarding.checklist.filter((item) => !item.done);
  if (open.length) {
    reasons.push(`${open.length} checklist item(s) still open: ${open.map((item) => item.title).join(', ')}.`);
  }
  return reasons;
}

/** Server refusal → clear text; checklist_incomplete lists the open items by title (D-50). */
function completeError(error, offboarding) {
  if (error.code === 'checklist_incomplete') {
    const keys = Array.isArray(error.fields?.checklist) ? error.fields.checklist : offboarding.open_items;
    const titles = keys.map((key) => offboarding.checklist.find((item) => item.key === key)?.title ?? key);
    return `Finish the checklist first. Still open: ${titles.join(', ')}.`;
  }
  if (error.code === 'invalid_transition' && error.message) return error.message;
  return errorMessage(error);
}

/**
 * Offboarding detail (F12): employee card, checklist, Complete / Cancel (HR). Completing
 * terminates the employee, deactivates the account and cancels future leave (D-51).
 */
export default function OffboardingDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const isHR = user.role === 'HR_ADMIN';
  const [confirm, setConfirm] = useState(null); // 'complete' | 'cancel' | null
  const [banner, setBanner] = useState(null);
  const query = useQuery({
    queryKey: [OFFBOARDING_KEYS.offboardings, id],
    queryFn: () => offboardingsApi.get(id),
  });

  const complete = useApiAction(() => offboardingsApi.complete(id), {
    success: (record) => `Offboarding completed. ${record.employee_name} is terminated and can no longer sign in.`,
    onSuccess: () => {
      setConfirm(null);
      setBanner(null);
    },
    onError: (error) => {
      setConfirm(null);
      setBanner(completeError(error, query.data));
      return true;
    },
  });
  const cancel = useApiAction(() => offboardingsApi.cancel(id), {
    success: (record) => `Offboarding cancelled. ${record.employee_name} stays employed.`,
    onSuccess: () => {
      setConfirm(null);
      setBanner(null);
    },
    onError: () => {
      setConfirm(null);
    },
  });

  return (
    <QueryState query={query}>
      {(offboarding) => {
        const initiated = offboarding.status === 'initiated';
        const notYet = blockers(offboarding, businessDate());
        return (
          <>
            <PageHeader
              title={`Offboarding: ${offboarding.employee_name}`}
              description={`${offboarding.employee_no} · ${offboarding.job_title} · ${offboarding.department_name}`}
              breadcrumbs={[
                { label: 'HR admin' },
                { label: 'Offboarding', to: '/admin/offboarding' },
                { label: offboarding.employee_name },
              ]}
              actions={
                <>
                  <StatusBadge status={offboarding.status} label={statusLabel(offboarding.status)} className="self-center" />
                  {isHR && initiated && (
                    <>
                      <Button variant="secondary" onClick={() => setConfirm('cancel')}>
                        Cancel offboarding
                      </Button>
                      <Button variant="danger" onClick={() => setConfirm('complete')} disabled={notYet.length > 0}>
                        Complete offboarding
                      </Button>
                    </>
                  )}
                </>
              }
            />

            {banner && (
              <Alert tone="danger" className="mb-6" title="Could not complete the offboarding">
                {banner}
              </Alert>
            )}
            {isHR && initiated && notYet.length > 0 && (
              <Alert tone="warning" className="mb-6" title="Not ready to complete">
                <ul className="list-disc pl-4">
                  {notYet.map((reason) => (
                    <li key={reason}>{reason}</li>
                  ))}
                </ul>
              </Alert>
            )}
            {offboarding.status === 'completed' && (
              <Alert tone="info" className="mb-6" title="Offboarding completed">
                Completed by {offboarding.completed_by_name ?? '—'} on {formatDateTime(offboarding.completed_at)}. The
                employee is terminated and their account is deactivated; their records stay available.
              </Alert>
            )}
            {offboarding.status === 'cancelled' && (
              <Alert tone="info" className="mb-6">
                This offboarding was cancelled; the employee stays employed.
              </Alert>
            )}

            <div className="space-y-6">
              <Card
                title="Employee"
                actions={
                  <Link to={`/admin/employees/${offboarding.employee}`} className="text-sm font-medium text-primary hover:underline">
                    View profile
                  </Link>
                }
              >
                <DetailList
                  className="lg:grid-cols-3"
                  items={[
                    { label: 'Name', value: offboarding.employee_name },
                    { label: 'Employee no', value: <span className="font-mono">{offboarding.employee_no}</span> },
                    { label: 'Employee status', value: <StatusBadge status={offboarding.employee_status} /> },
                    { label: 'Job title', value: offboarding.job_title },
                    { label: 'Department', value: offboarding.department_name },
                    { label: 'Last working day', value: formatDate(offboarding.last_day) },
                    { label: 'Reason', value: reasonLabel(offboarding.reason) },
                    { label: 'Started by', value: `${offboarding.initiated_by_name} · ${formatDate(offboarding.created_at)}` },
                    { label: 'Notes', value: offboarding.notes || '—' },
                  ]}
                />
              </Card>
              <OffboardingChecklist offboarding={offboarding} />
            </div>

            <ConfirmDialog
              open={confirm === 'complete'}
              title={`Complete offboarding for ${offboarding.employee_name}?`}
              description="This terminates the employee, deactivates their account (they can no longer sign in) and cancels their future leave. Records are kept. This cannot be undone."
              confirmLabel="Complete offboarding"
              loading={complete.isPending}
              onCancel={() => setConfirm(null)}
              onConfirm={() => complete.mutate()}
            />
            <ConfirmDialog
              open={confirm === 'cancel'}
              title="Cancel this offboarding?"
              description={`${offboarding.employee_name} returns to Active and stays employed. The offboarding can be started again later.`}
              confirmLabel="Cancel offboarding"
              cancelLabel="Keep it"
              loading={cancel.isPending}
              onCancel={() => setConfirm(null)}
              onConfirm={() => cancel.mutate()}
            />
          </>
        );
      }}
    </QueryState>
  );
}
