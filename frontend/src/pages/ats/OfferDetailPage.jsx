import { useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { withoutTempPassword } from '../../api/employees';
import { KEYS, offersApi } from '../../api/recruitment';
import { useAuth } from '../../auth/AuthProvider';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Card, { DetailList } from '../../components/ui/Card';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import { useToast } from '../../components/ui/Toast';
import TempPasswordModal from '../../features/employees/TempPasswordModal';
import { errorMessage } from '../../features/recruitment/messages';
import OfferFormModal from '../../features/recruitment/OfferFormModal';
import { useApiAction } from '../../hooks/useApiAction';
import { formatDate, formatDateTime, formatMoney } from '../../lib/format';

const ACTIONS = {
  submit: {
    from: 'draft',
    button: 'Submit for approval',
    title: 'Submit this offer for approval?',
    description: 'Salary and start date can no longer be changed after submitting.',
    variant: 'primary',
    success: 'Offer submitted for approval.',
  },
  approve: {
    from: 'pending_approval',
    button: 'Approve',
    title: 'Approve this offer?',
    description: 'It can then be sent to the candidate.',
    variant: 'primary',
    success: 'Offer approved.',
  },
  send: {
    from: 'approved',
    button: 'Send to candidate',
    title: 'Send this offer?',
    description: 'The candidate has 7 days to respond; the application moves to “offered”.',
    variant: 'primary',
    success: 'Offer sent — it expires in 7 days.',
  },
  decline: {
    from: 'sent',
    button: 'Record decline',
    title: 'Record that the candidate declined?',
    description: 'The application will be rejected (offer declined). The job stays open. This cannot be undone.',
    variant: 'danger',
    success: 'Offer declined — the application was rejected.',
  },
  accept: {
    from: 'sent',
    button: 'Record acceptance',
    title: 'Record that the candidate accepted?',
    description: 'The candidate is marked as hired; the job closes when its headcount is filled. This cannot be undone.',
    variant: 'primary',
    success: 'Offer accepted — the candidate is hired and onboarding has started.',
  },
};

export default function OfferDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const isHR = user.role === 'HR_ADMIN';
  const query = useQuery({ queryKey: [KEYS.offers, id], queryFn: () => offersApi.get(id) });
  const [confirm, setConfirm] = useState(null);
  const [editing, setEditing] = useState(false);
  const [problem, setProblem] = useState(null); // last offer_expired / offer_not_allowed, shown on the page

  const handoff = useRef(null);

  // Accept: the temp password goes straight to the handoff modal and is stripped from the
  // mutation result, so it is never cached (BR-36). A repeat accept returns password = null.
  function runAction(name) {
    const request = offersApi.action(id, name);
    if (name !== 'accept') return request;
    return withoutTempPassword(request, (result, password) => {
      setConfirm(null); // close the confirm dialog so the handoff dialog is the only one open
      if (result.employee) {
        handoff.current?.show({ name: result.candidate_name, employee: result.employee, password });
      }
    });
  }

  const action = useApiAction(runAction, {
    success: (_, name) => ACTIONS[name].success,
    onSuccess: () => {
      setConfirm(null);
      setProblem(null);
    },
    onError: (error) => {
      setConfirm(null);
      if (error.code === 'offer_expired' || error.code === 'offer_not_allowed') {
        setProblem({ code: error.code, message: errorMessage(error) });
      }
      toast.error(errorMessage(error));
      return true;
    },
  });

  const dialog = confirm ? ACTIONS[confirm] : null;

  return (
    <QueryState query={query}>
      {(offer) => {
        const available = isHR ? Object.entries(ACTIONS).filter(([, a]) => a.from === offer.status) : [];
        return (
          <>
            <PageHeader
              title={`Offer — ${offer.candidate_name}`}
              description={offer.job_title}
              breadcrumbs={[{ label: 'ATS' }, { label: 'Offers', to: '/ats/offers' }, { label: offer.candidate_name }]}
              actions={
                <>
                  <Link
                    to={`/offers/${offer.id}/letter`}
                    className="inline-flex h-10 items-center rounded-omni border border-line bg-surface px-4 text-sm font-medium text-ink hover:bg-canvas"
                  >
                    Offer letter
                  </Link>
                  {isHR && offer.status === 'draft' && (
                    <Button variant="secondary" onClick={() => setEditing(true)}>
                      Edit
                    </Button>
                  )}
                  {available.map(([name, a]) => (
                    <Button key={name} variant={a.variant === 'danger' ? 'secondary' : 'primary'} onClick={() => setConfirm(name)}>
                      {a.button}
                    </Button>
                  ))}
                </>
              }
            />

            <div className="space-y-6">
              {problem && (
                <Alert tone="danger" title={problem.code === 'offer_expired' ? 'Offer expired' : 'Offer not allowed'}>
                  {problem.message}
                </Alert>
              )}
              {offer.is_expired && offer.status === 'sent' && (
                <Alert tone="warning" title="This offer is past its expiry date">
                  It expired on {formatDateTime(offer.expires_at)}. It can no longer be accepted; recording a response
                  will mark it expired and reject the application (offer expired).
                </Alert>
              )}
              {offer.status === 'expired' && (
                <Alert tone="warning" title="Offer expired">
                  The candidate did not respond in time; the application was rejected (offer expired).
                </Alert>
              )}
              {offer.status === 'declined' && (
                <Alert tone="info" title="Offer declined">
                  The application was rejected (offer declined). The job stays open for other candidates.
                </Alert>
              )}
              {!isHR && (
                <Alert tone="info">Hiring managers can view offers for their jobs; HR Admins manage them.</Alert>
              )}

              <Card title="Offer details" actions={<StatusBadge status={offer.status} />}>
                <DetailList
                  className="lg:grid-cols-3"
                  items={[
                    {
                      label: 'Candidate',
                      value: (
                        <Link to={`/ats/pipeline/${offer.application}`} className="text-primary hover:underline">
                          {offer.candidate_name}
                        </Link>
                      ),
                    },
                    { label: 'Job', value: offer.job_title },
                    { label: 'Monthly salary', value: formatMoney(offer.salary) },
                    { label: 'Start date', value: formatDate(offer.start_date) },
                    { label: 'Created', value: formatDateTime(offer.created_at) },
                    { label: 'Approved', value: offer.approved_at ? formatDateTime(offer.approved_at) : '—' },
                    { label: 'Sent', value: offer.sent_at ? formatDateTime(offer.sent_at) : '—' },
                    { label: 'Expires', value: offer.expires_at ? formatDateTime(offer.expires_at) : '7 days after sending' },
                    { label: 'Responded', value: offer.responded_at ? formatDateTime(offer.responded_at) : '—' },
                  ]}
                />
              </Card>
            </div>

            <ConfirmDialog
              open={Boolean(dialog)}
              title={dialog?.title}
              description={dialog?.description}
              confirmLabel={dialog?.button}
              variant={dialog?.variant}
              loading={action.isPending}
              onConfirm={() => action.mutate(confirm)}
              onCancel={() => setConfirm(null)}
            />
            <TempPasswordModal ref={handoff} />
            {editing && (
              <OfferFormModal open onClose={() => setEditing(false)} jobId={offer.job} offer={offer} />
            )}
          </>
        );
      }}
    </QueryState>
  );
}
