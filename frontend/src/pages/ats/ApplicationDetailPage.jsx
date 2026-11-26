import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { applicationsApi, KEYS } from '../../api/recruitment';
import { useAuth } from '../../auth/AuthProvider';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Card, { DetailList } from '../../components/ui/Card';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import FormField from '../../components/ui/FormField';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import { useToast } from '../../components/ui/Toast';
import { cx } from '../../lib/cx';
import { ACTIVE_STAGES, modeLabel, OPEN_STAGES, PIPELINE_STAGES } from '../../features/recruitment/constants';
import { showFormError } from '../../features/recruitment/formErrors';
import { errorMessage } from '../../features/recruitment/messages';
import OfferFormModal from '../../features/recruitment/OfferFormModal';
import ReasonModal from '../../features/recruitment/ReasonModal';
import ScheduleInterviewModal from '../../features/recruitment/ScheduleInterviewModal';
import { useApiAction } from '../../hooks/useApiAction';
import { formatDate, formatDateTime, formatMoney, humanize } from '../../lib/format';

/* ---------- status timeline (derived: there is no history endpoint) ---------- */

function StageStepper({ status }) {
  const exited = status === 'rejected' || status === 'withdrawn';
  const current = PIPELINE_STAGES.indexOf(status);
  return (
    <ol className="flex flex-wrap items-center gap-x-2 gap-y-2" aria-label="Application stage">
      {PIPELINE_STAGES.map((stage, index) => {
        const done = !exited && index < current;
        const active = !exited && index === current;
        return (
          <li key={stage} className="flex items-center gap-2">
            <span
              aria-current={active ? 'step' : undefined}
              className={cx(
                'rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset',
                active && 'bg-primary text-white ring-primary',
                done && 'bg-primary-50 text-primary ring-primary/25',
                !active && !done && 'bg-canvas text-muted ring-line',
              )}
            >
              {humanize(stage)}
            </span>
            {index < PIPELINE_STAGES.length - 1 && <span className="h-px w-3 bg-line" aria-hidden="true" />}
          </li>
        );
      })}
      {exited && <StatusBadge status={status} className="ml-1" />}
    </ol>
  );
}

const STATUS_EVENTS = {
  screening: 'Moved to screening',
  rejected: 'Rejected',
  withdrawn: 'Withdrawn',
  hired: 'Hired',
};

function statusEventLabel({ to_status: to, reason, actor_name: actor }) {
  let label = STATUS_EVENTS[to];
  if (to === 'rejected') label += `: ${humanize(reason || 'no reason given')}`;
  return actor ? `${label} by ${actor}` : label;
}

const CHANGED_FIELD_LABELS = { interviewer: 'interviewer', duration_min: 'duration', mode: 'mode', location: 'location' };

/** "Interview rescheduled from 1 Dec 2026, 10:00 to 2 Dec 2026, 14:00 by Amina" (D-57). */
function interviewChangeLabel({ scheduled_at: moved, changed = [], actor_name: actor }) {
  const others = changed.filter((field) => field !== 'scheduled_at').map((field) => CHANGED_FIELD_LABELS[field] ?? humanize(field));
  let label = moved
    ? `Interview rescheduled from ${formatDateTime(moved[0])} to ${formatDateTime(moved[1])}`
    : `Interview updated: ${others.join(', ') || 'details'} changed`;
  if (moved && others.length) label += ` (${others.join(', ')} changed)`;
  return actor ? `${label} by ${actor}` : label;
}

function timelineEvents(app) {
  const events = [{ at: app.created_at, label: `Applied via ${humanize(app.source)}` }];
  for (const interview of app.interviews ?? []) {
    events.push({
      at: interview.scheduled_at,
      label: `Interview with ${interview.interviewer_name} (${modeLabel(interview.mode)})`,
      status: interview.status,
    });
  }
  // Reschedules / edits of those interviews from the audit log (D-57).
  for (const change of app.interview_history ?? []) {
    events.push({ at: change.at, label: interviewChangeLabel(change) });
  }
  const offer = app.offer;
  if (offer) {
    events.push({ at: offer.created_at, label: `Offer drafted (${formatMoney(offer.salary)} / month)` });
    if (offer.approved_at) events.push({ at: offer.approved_at, label: 'Offer approved' });
    if (offer.sent_at) events.push({ at: offer.sent_at, label: `Offer sent — expires ${formatDateTime(offer.expires_at)}` });
    if (offer.responded_at) events.push({ at: offer.responded_at, label: `Offer ${offer.status}`, status: offer.status });
  }
  // Status changes from the audit log (D-25). Moves to interview / offered are already shown
  // as the interview and offer events above.
  const history = (app.status_history ?? []).filter((change) => STATUS_EVENTS[change.to_status]);
  for (const change of history) {
    events.push({ at: change.at, label: statusEventLabel(change), status: change.to_status });
  }
  // Fallback for a final status without an audit entry (e.g. data created outside the services).
  if (STATUS_EVENTS[app.status] && app.status !== 'screening' && !history.some((c) => c.to_status === app.status)) {
    events.push({ at: app.updated_at, label: statusEventLabel({ to_status: app.status, reason: app.rejected_reason }), status: app.status });
  }
  events.sort((a, b) => new Date(a.at) - new Date(b.at));
  return events;
}

function Timeline({ app }) {
  return (
    <div className="space-y-5">
      <StageStepper status={app.status} />
      <ol className="relative space-y-4 border-l border-line pl-5">
        {timelineEvents(app).map((event, index) => (
          <li key={`${event.at}-${index}`} className="relative">
            <span className="absolute -left-[1.6rem] top-1.5 h-2.5 w-2.5 rounded-full bg-accent ring-4 ring-surface" aria-hidden="true" />
            <p className="text-sm text-ink">
              {event.label} {event.status && <StatusBadge status={event.status} className="ml-1" />}
            </p>
            <p className="text-xs text-muted">{formatDateTime(event.at)}</p>
          </li>
        ))}
      </ol>
      <p className="text-xs text-muted">Last change: {formatDateTime(app.updated_at)}</p>
    </div>
  );
}

/* ---------- scoring (F03, BR-07) ---------- */

const criterion = z.string().min(1, 'Choose 1–5.');
const scoreSchema = z.object({
  skills: criterion,
  experience: criterion,
  culture: criterion,
  comment: z.string().trim().max(2000, 'At most 2000 characters.'),
});
const CRITERIA = [
  { name: 'skills', label: 'Skills' },
  { name: 'experience', label: 'Experience' },
  { name: 'culture', label: 'Culture fit' },
];

function ScorePanel({ app }) {
  const { user } = useAuth();
  const mine = app.scores?.find((score) => score.scorer === user.id);
  const canScore = ACTIVE_STAGES.includes(app.status);
  const [banner, setBanner] = useState(null);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(scoreSchema),
    defaultValues: {
      skills: mine ? String(mine.skills) : '',
      experience: mine ? String(mine.experience) : '',
      culture: mine ? String(mine.culture) : '',
      comment: mine?.comment ?? '',
    },
  });

  const mutation = useApiAction(
    (values) =>
      applicationsApi.saveScore(app.id, {
        skills: Number(values.skills),
        experience: Number(values.experience),
        culture: Number(values.culture),
        comment: values.comment,
      }),
    {
      success: mine ? 'Your score was updated.' : 'Your score was saved.',
      onError: (error) => showFormError(error, setError, ['skills', 'experience', 'culture', 'comment'], setBanner),
    },
  );

  return (
    <Card
      title="Scores"
      actions={
        <span className="text-sm text-muted">
          Average:{' '}
          <strong className="text-ink">{app.average_score == null ? '—' : Number(app.average_score).toFixed(2)}</strong>
          {app.scores?.length ? ` (${app.scores.length} scorer${app.scores.length === 1 ? '' : 's'})` : ''}
        </span>
      }
    >
      {app.scores?.length > 0 && (
        <ul className="mb-5 divide-y divide-line rounded-omni border border-line">
          {app.scores.map((score) => (
            <li key={score.id} className="flex flex-wrap items-baseline justify-between gap-2 px-3 py-2 text-sm">
              <span className="font-medium text-ink">
                {score.scorer_name}
                {score.scorer === user.id && <span className="ml-1 text-xs font-normal text-muted">(you)</span>}
              </span>
              <span className="text-muted">
                Skills {score.skills} · Experience {score.experience} · Culture {score.culture} ·{' '}
                <strong className="text-ink">{Number(score.average).toFixed(2)}</strong>
              </span>
              {score.comment && <p className="w-full text-xs text-muted">“{score.comment}”</p>}
            </li>
          ))}
        </ul>
      )}

      {canScore ? (
        <form
          noValidate
          onSubmit={handleSubmit((values) => {
            setBanner(null);
            mutation.mutate(values);
          })}
          className="space-y-4"
        >
          <h3 className="text-sm font-semibold text-ink">{mine ? 'Your score' : 'Add your score'}</h3>
          {banner && <Alert tone="danger">{banner}</Alert>}
          <div className="grid gap-4 sm:grid-cols-3">
            {CRITERIA.map((c) => (
              <FormField key={c.name} as="select" label={c.label} required error={errors[c.name]?.message} {...register(c.name)}>
                <option value="">1–5</option>
                {[1, 2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </FormField>
            ))}
          </div>
          <FormField as="textarea" label="Comment" error={errors.comment?.message} {...register('comment')} />
          <Button type="submit" loading={mutation.isPending}>
            {mine ? 'Update my score' : 'Save score'}
          </Button>
        </form>
      ) : (
        <p className="text-sm text-muted">Scoring is open while the application is in screening or interview.</p>
      )}
    </Card>
  );
}

/* ---------- interviews ---------- */

function InterviewsPanel({ app }) {
  const [scheduling, setScheduling] = useState(false);
  const [rescheduling, setRescheduling] = useState(null);
  const canSchedule = ACTIVE_STAGES.includes(app.status);
  return (
    <Card
      title="Interviews"
      actions={
        canSchedule && (
          <Button size="sm" onClick={() => setScheduling(true)}>
            Schedule interview
          </Button>
        )
      }
    >
      {app.interviews?.length ? (
        <ul className="divide-y divide-line">
          {app.interviews.map((interview) => (
            <li key={interview.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm first:pt-0 last:pb-0">
              <div>
                <p className="font-medium text-ink">{formatDateTime(interview.scheduled_at)}</p>
                <p className="text-muted">
                  {interview.interviewer_name} · {modeLabel(interview.mode)} · {interview.duration_min} min
                  {interview.rating ? ` · Rating ${interview.rating}/5` : ''}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge status={interview.status} />
                {interview.status === 'scheduled' && canSchedule && (
                  <Button size="sm" variant="secondary" onClick={() => setRescheduling(interview)}>
                    Reschedule
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">
          No interviews yet.{' '}
          {canSchedule ? 'Schedule one to move the candidate to the interview stage.' : 'Move the application to screening first.'}
        </p>
      )}
      <p className="mt-3 text-xs">
        <Link to="/interviews" className="font-medium text-primary hover:underline">
          Open the interview board
        </Link>
      </p>
      <ScheduleInterviewModal open={scheduling} onClose={() => setScheduling(false)} applicationId={app.id} />
      <ScheduleInterviewModal
        key={rescheduling?.id ?? 'none'}
        open={Boolean(rescheduling)}
        interview={rescheduling && { ...rescheduling, application: app.id, candidate_name: app.candidate?.full_name }}
        onClose={() => setRescheduling(null)}
      />
    </Card>
  );
}

/* ---------- offer ---------- */

function OfferPanel({ app }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [creating, setCreating] = useState(false);
  const offer = app.offer;
  const isHR = user.role === 'HR_ADMIN';

  return (
    <Card title="Offer">
      {offer ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={offer.status} />
            {offer.is_expired && <StatusBadge status="expired" label="Past expiry" tone="danger" />}
          </div>
          <DetailList
            items={[
              { label: 'Monthly salary', value: formatMoney(offer.salary) },
              { label: 'Start date', value: formatDate(offer.start_date) },
              { label: 'Expires', value: offer.expires_at ? formatDateTime(offer.expires_at) : 'When sent (7 days)' },
            ]}
          />
          <Link to={`/ats/offers/${offer.id}`} className="inline-block text-sm font-medium text-primary hover:underline">
            Open offer
          </Link>
        </div>
      ) : app.status === 'interview' && isHR ? (
        <div className="space-y-3">
          <p className="text-sm text-muted">
            An offer needs at least one completed interview. The salary must be within the job’s range.
          </p>
          <Button onClick={() => setCreating(true)}>Create offer</Button>
        </div>
      ) : (
        <p className="text-sm text-muted">
          {app.status === 'interview'
            ? 'HR creates the offer once interviews are complete.'
            : 'Offers are made at the interview stage.'}
        </p>
      )}
      {creating && (
        <OfferFormModal
          open
          onClose={() => setCreating(false)}
          jobId={app.job.id}
          applicationId={app.id}
          onSaved={(saved) => navigate(`/ats/offers/${saved.id}`)}
        />
      )}
    </Card>
  );
}

/* ---------- page ---------- */

const MOVES = {
  screening: {
    title: 'Move to screening?',
    description: 'The candidate can then be scored and invited to interviews.',
    label: 'Move to screening',
    variant: 'primary',
    success: 'Moved to screening.',
  },
  withdrawn: {
    title: 'Mark as withdrawn?',
    description: 'Use this when the candidate withdraws. The application leaves the pipeline; this cannot be undone.',
    label: 'Mark withdrawn',
    variant: 'danger',
    success: 'Application marked as withdrawn.',
  },
};

export default function ApplicationDetailPage() {
  const { id } = useParams();
  const toast = useToast();
  const query = useQuery({ queryKey: [KEYS.applications, id], queryFn: () => applicationsApi.get(id) });
  const [move, setMove] = useState(null);
  const [rejecting, setRejecting] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const transition = useApiAction((to) => applicationsApi.transition(id, { to }), {
    success: (_, to) => MOVES[to].success,
    onSuccess: () => setMove(null),
    onError: () => {
      setMove(null);
    },
  });

  async function downloadCv(app) {
    setDownloading(true);
    try {
      const blob = await applicationsApi.cv(app.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `CV-${app.candidate.full_name.replace(/[^\w-]+/g, '_')}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      toast.error(error.status === 404 ? 'The CV file could not be found.' : errorMessage(error));
    } finally {
      setDownloading(false);
    }
  }

  const dialog = move ? MOVES[move] : null;

  return (
    <QueryState query={query}>
      {(app) => {
        const open = OPEN_STAGES.includes(app.status);
        return (
          <>
            <PageHeader
              title={app.candidate.full_name}
              description={`${app.job.title} · ${app.job.department_name}`}
              breadcrumbs={[{ label: 'ATS' }, { label: 'Pipeline', to: '/ats/pipeline' }, { label: app.candidate.full_name }]}
              actions={
                <>
                  {app.status === 'applied' && <Button onClick={() => setMove('screening')}>Move to screening</Button>}
                  {open && (
                    <Button variant="secondary" onClick={() => setRejecting(true)}>
                      Reject
                    </Button>
                  )}
                  {open && (
                    <Button variant="secondary" onClick={() => setMove('withdrawn')}>
                      Withdraw
                    </Button>
                  )}
                </>
              }
            />

            {app.status === 'rejected' && (
              <Alert tone="danger" title="Application rejected" className="mb-6">
                Reason: {humanize(app.rejected_reason || 'not given')}
              </Alert>
            )}

            <div className="grid gap-6 xl:grid-cols-3">
              <div className="space-y-6 xl:col-span-2">
                <Card
                  title="Candidate"
                  actions={
                    <>
                      <StatusBadge status={app.status} />
                      {app.has_cv && (
                        <Button size="sm" variant="secondary" loading={downloading} onClick={() => downloadCv(app)}>
                          Download CV
                        </Button>
                      )}
                    </>
                  }
                >
                  <DetailList
                    items={[
                      { label: 'Email', value: <a className="text-primary hover:underline" href={`mailto:${app.candidate.email}`}>{app.candidate.email}</a> },
                      { label: 'Phone', value: app.candidate.phone || '—' },
                      {
                        label: 'Job',
                        value: (
                          <Link to={`/ats/requisitions/${app.job.id}`} className="text-primary hover:underline">
                            {app.job.title}
                          </Link>
                        ),
                      },
                      { label: 'Applied', value: formatDateTime(app.created_at) },
                    ]}
                  />
                  {app.cover_letter && (
                    <>
                      <h3 className="mt-6 text-xs font-medium uppercase tracking-wide text-muted">Cover letter</h3>
                      <p className="mt-1 whitespace-pre-line text-sm text-text">{app.cover_letter}</p>
                    </>
                  )}
                </Card>
                <ScorePanel key={`score-${app.id}-${app.scores?.length}`} app={app} />
                <InterviewsPanel app={app} />
              </div>
              <div className="space-y-6">
                <Card title="Timeline">
                  <Timeline app={app} />
                </Card>
                <OfferPanel app={app} />
              </div>
            </div>

            <ConfirmDialog
              open={Boolean(dialog)}
              title={dialog?.title}
              description={dialog?.description}
              confirmLabel={dialog?.label}
              variant={dialog?.variant}
              loading={transition.isPending}
              onConfirm={() => transition.mutate(move)}
              onCancel={() => setMove(null)}
            />
            <ReasonModal
              open={rejecting}
              onClose={() => setRejecting(false)}
              title="Reject application"
              description={`${app.candidate.full_name} — ${app.job.title}`}
              confirmLabel="Reject application"
              success="Application rejected."
              action={(reason) => applicationsApi.transition(id, { to: 'rejected', reason })}
            />
          </>
        );
      }}
    </QueryState>
  );
}
