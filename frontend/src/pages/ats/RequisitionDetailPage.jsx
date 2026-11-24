import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { jobsApi, KEYS } from '../../api/recruitment';
import { useAuth } from '../../auth/AuthProvider';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Card, { DetailList } from '../../components/ui/Card';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import { PIPELINE_STAGES } from '../../features/recruitment/constants';
import ReasonModal from '../../features/recruitment/ReasonModal';
import { useApiAction } from '../../hooks/useApiAction';
import { formatDate, formatDateTime, formatMoney, humanize } from '../../lib/format';

/** Confirm-dialog actions (everything except reject, which needs a reason). */
const CONFIRMS = {
  submit: {
    title: 'Submit for approval?',
    description: 'HR will review the requisition. You cannot edit it while it is pending approval.',
    label: 'Submit',
    variant: 'primary',
    success: 'Requisition submitted for approval.',
  },
  approve: {
    title: 'Approve and open this job?',
    description: 'The job will be published on the Careers site and start accepting applications.',
    label: 'Approve',
    variant: 'primary',
    success: 'Requisition approved — the job is open.',
  },
  close: {
    title: 'Close this job?',
    description: 'It will be removed from the Careers site and stop accepting applications. This cannot be undone.',
    label: 'Close job',
    variant: 'danger',
    success: 'Job closed.',
  },
  revise: {
    title: 'Revise this requisition?',
    description: 'It goes back to draft so you can edit it and submit again.',
    label: 'Revise',
    variant: 'primary',
    success: 'Requisition moved back to draft.',
  },
  delete: {
    title: 'Delete this draft?',
    description: 'The draft requisition will be permanently deleted.',
    label: 'Delete',
    variant: 'danger',
    success: 'Draft deleted.',
  },
};

function PipelineCounts({ job }) {
  const exits = ['rejected', 'withdrawn'];
  return (
    <div>
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {PIPELINE_STAGES.map((stage) => (
          <li key={stage} className="rounded-omni border border-line bg-canvas px-3 py-2">
            <p className="text-xs font-medium uppercase tracking-wide text-muted">{humanize(stage)}</p>
            <p className="mt-1 text-2xl font-semibold text-ink">{job.pipeline?.[stage] ?? 0}</p>
          </li>
        ))}
      </ol>
      <p className="mt-3 text-sm text-muted">
        {exits.map((s) => `${humanize(s)}: ${job.pipeline?.[s] ?? 0}`).join(' · ')} · Total: {job.applications_count}
      </p>
    </div>
  );
}

function Actions({ job, onConfirm, onReject }) {
  const { user } = useAuth();
  const isHR = user.role === 'HR_ADMIN';
  const isOwner = user.role === 'HIRING_MANAGER' && job.hiring_manager === user.id;
  const buttons = [];

  if (isOwner && job.status === 'draft') {
    buttons.push(
      <Link
        key="edit"
        to={`/ats/requisitions/${job.id}/edit`}
        className="inline-flex h-10 items-center rounded-omni border border-line bg-surface px-4 text-sm font-medium text-ink hover:bg-canvas"
      >
        Edit
      </Link>,
      <Button key="delete" variant="secondary" onClick={() => onConfirm('delete')}>
        Delete
      </Button>,
      <Button key="submit" onClick={() => onConfirm('submit')}>
        Submit for approval
      </Button>,
    );
  }
  if (isOwner && job.status === 'rejected') {
    buttons.push(
      <Button key="revise" onClick={() => onConfirm('revise')}>
        Revise
      </Button>,
    );
  }
  if (isHR && job.status === 'pending_approval') {
    buttons.push(
      <Button key="reject" variant="secondary" onClick={onReject}>
        Reject
      </Button>,
      <Button key="approve" onClick={() => onConfirm('approve')}>
        Approve
      </Button>,
    );
  }
  if (isHR && job.status === 'open') {
    buttons.push(
      <Button key="close" variant="danger" onClick={() => onConfirm('close')}>
        Close job
      </Button>,
    );
  }
  return buttons.length ? buttons : null;
}

export default function RequisitionDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const query = useQuery({ queryKey: [KEYS.jobs, id], queryFn: () => jobsApi.get(id) });
  const [confirm, setConfirm] = useState(null);
  const [rejecting, setRejecting] = useState(false);

  const action = useApiAction(
    (name) => (name === 'delete' ? jobsApi.remove(id) : jobsApi.action(id, name)),
    {
      success: (_, name) => CONFIRMS[name].success,
      onSuccess: (_, name) => {
        setConfirm(null);
        if (name === 'delete') navigate('/ats/requisitions', { replace: true });
      },
      onError: () => {
        setConfirm(null);
      },
    },
  );

  const dialog = confirm ? CONFIRMS[confirm] : null;

  return (
    <QueryState query={query}>
      {(job) => (
        <>
          <PageHeader
            title={job.title}
            breadcrumbs={[{ label: 'ATS' }, { label: 'Requisitions', to: '/ats/requisitions' }, { label: job.title }]}
            actions={<Actions job={job} onConfirm={setConfirm} onReject={() => setRejecting(true)} />}
          />

          <div className="space-y-6">
            {job.status === 'rejected' && (
              <Alert tone="danger" title="Rejected by HR">
                {job.reject_reason || 'No reason given.'}
              </Alert>
            )}

            <Card title="Details" actions={<StatusBadge status={job.status} />}>
              <DetailList
                className="lg:grid-cols-3"
                items={[
                  { label: 'Department', value: job.department_name },
                  { label: 'Hiring manager', value: job.hiring_manager_name },
                  { label: 'Headcount', value: job.headcount },
                  { label: 'Monthly salary range', value: `${formatMoney(job.salary_min)} – ${formatMoney(job.salary_max)}` },
                  { label: 'Applications close', value: formatDate(job.closes_on) },
                  { label: 'Approved', value: job.approved_at ? formatDateTime(job.approved_at) : '—' },
                ]}
              />
              <h3 className="mt-6 text-xs font-medium uppercase tracking-wide text-muted">Description</h3>
              <p className="mt-1 whitespace-pre-line text-sm text-text">{job.description}</p>
            </Card>

            <Card
              title="Pipeline"
              actions={
                job.applications_count > 0 && (
                  <Link to={`/ats/pipeline?job=${job.id}`} className="text-sm font-medium text-primary hover:underline">
                    View applications
                  </Link>
                )
              }
            >
              <PipelineCounts job={job} />
            </Card>
          </div>

          <ConfirmDialog
            open={Boolean(dialog)}
            title={dialog?.title}
            description={dialog?.description}
            confirmLabel={dialog?.label}
            variant={dialog?.variant}
            loading={action.isPending}
            onConfirm={() => action.mutate(confirm)}
            onCancel={() => setConfirm(null)}
          />
          <ReasonModal
            open={rejecting}
            onClose={() => setRejecting(false)}
            title="Reject requisition"
            description="The hiring manager will see this reason and can revise the requisition."
            confirmLabel="Reject"
            success="Requisition rejected."
            action={(reason) => jobsApi.action(id, 'reject', { reason })}
          />
        </>
      )}
    </QueryState>
  );
}
