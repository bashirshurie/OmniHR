import { useEffect, useId, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { interviewsApi, KEYS } from '../../api/recruitment';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import ConfirmDialog from '../../components/ui/ConfirmDialog';
import EmptyState from '../../components/ui/EmptyState';
import FilterSelect from '../../components/ui/FilterSelect';
import { AlertIcon, ChevronLeftIcon, ChevronRightIcon } from '../../components/ui/icons';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import CompleteInterviewModal from '../../features/recruitment/CompleteInterviewModal';
import { INTERVIEW_STATUS_OPTIONS, modeLabel } from '../../features/recruitment/constants';
import { useInterviewers, useJobOptions } from '../../features/recruitment/lookups';
import ScheduleInterviewModal from '../../features/recruitment/ScheduleInterviewModal';
import { useApiAction } from '../../hooks/useApiAction';
import { addDays, businessDate, formatDayHeading, formatTime } from '../../lib/format';

const PAGE_SIZE = 100;

const CONFIRMS = {
  cancel: {
    title: 'Cancel this interview?',
    description: 'The interview will be marked as cancelled. This cannot be undone.',
    label: 'Cancel interview',
    success: 'Interview cancelled.',
  },
  no_show: {
    title: 'Mark as no-show?',
    description: 'Use this when the candidate did not attend. This cannot be undone.',
    label: 'Mark no-show',
    success: 'Interview marked as no-show.',
  },
};

function DateFilter({ label, value, onChange, min }) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      <input
        id={id}
        type="date"
        value={value}
        min={min}
        onChange={(event) => onChange(event.target.value)}
        className="h-10 rounded-omni border border-line bg-surface px-2 text-sm text-ink hover:border-muted"
      />
    </div>
  );
}

/** Current time, refreshed every 30 s so Complete / No-show appear once an interview starts (D-26). */
function useNow(intervalMs = 30_000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}

function isLink(value) {
  return /^https?:\/\//i.test(value ?? '');
}

function InterviewCard({ interview, permissions, now, onComplete, onConfirm, onReschedule }) {
  const scheduled = interview.status === 'scheduled';
  // D-26: complete / no-show only once the interview has started; the server enforces it too.
  const started = now >= new Date(interview.scheduled_at).getTime();
  const canComplete = scheduled && permissions.canComplete;
  return (
    <li className="flex flex-col gap-3 rounded-omni border border-line bg-surface p-4 sm:flex-row sm:items-start sm:justify-between">
      <div className="flex min-w-0 gap-4">
        <div className="w-14 shrink-0 text-sm font-semibold text-ink">
          {formatTime(interview.scheduled_at)}
          <p className="text-xs font-normal text-muted">{interview.duration_min} min</p>
        </div>
        <div className="min-w-0">
          <Link to={`/ats/pipeline/${interview.application}`} className="font-medium text-ink hover:text-primary hover:underline">
            {interview.candidate_name}
          </Link>
          <p className="text-sm text-muted">{interview.job_title}</p>
          <p className="mt-1 text-sm text-muted">
            {interview.interviewer_name} · {modeLabel(interview.mode)}
            {interview.location && (
              <>
                {' · '}
                {isLink(interview.location) ? (
                  <a href={interview.location} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
                    Join link
                  </a>
                ) : (
                  interview.location
                )}
              </>
            )}
          </p>
          {interview.status === 'completed' && (
            <p className="mt-1 text-sm text-text">
              Rating {interview.rating}/5{interview.feedback ? ` — “${interview.feedback}”` : ''}
            </p>
          )}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 sm:justify-end">
        <StatusBadge status={interview.status} />
        {canComplete && started && (
          <Button size="sm" onClick={() => onComplete(interview)}>
            Complete
          </Button>
        )}
        {canComplete && started && (
          <Button size="sm" variant="secondary" onClick={() => onConfirm({ name: 'no_show', interview })}>
            No-show
          </Button>
        )}
        {canComplete && !started && (
          <span className="text-xs text-muted">Can be completed from {formatTime(interview.scheduled_at)}</span>
        )}
        {scheduled && permissions.canManage && (
          <Button size="sm" variant="secondary" onClick={() => onReschedule(interview)}>
            Reschedule
          </Button>
        )}
        {scheduled && permissions.canManage && (
          <Button size="sm" variant="secondary" onClick={() => onConfirm({ name: 'cancel', interview })}>
            Cancel
          </Button>
        )}
      </div>
    </li>
  );
}

export default function InterviewBoardPage() {
  const { user } = useAuth();
  const isHR = user.role === 'HR_ADMIN';
  const now = useNow();
  const today = businessDate();
  const [dateFrom, setDateFrom] = useState(today);
  const [dateTo, setDateTo] = useState(addDays(today, 14));
  const [interviewer, setInterviewer] = useState('');
  const [status, setStatus] = useState('scheduled');
  const [pageState, setPageState] = useState({ key: '', page: 1 });
  const [scheduling, setScheduling] = useState(false);
  const [completing, setCompleting] = useState(null);
  const [rescheduling, setRescheduling] = useState(null);
  const [confirm, setConfirm] = useState(null); // {name, interview}

  const interviewers = useInterviewers();
  const myJobs = useJobOptions(); // HM: own jobs only → ownership for cancel

  const filterKey = JSON.stringify([dateFrom, dateTo, interviewer, status]);
  const page = pageState.key === filterKey ? pageState.page : 1;
  const params = {
    page,
    page_size: PAGE_SIZE,
    ordering: 'scheduled_at',
    ...(dateFrom && { date_from: dateFrom }),
    ...(dateTo && { date_to: dateTo }),
    ...(interviewer && { interviewer }),
    ...(status && { status }),
  };
  const query = useQuery({
    queryKey: [KEYS.interviews, 'board', params],
    queryFn: () => interviewsApi.list(params),
    placeholderData: keepPreviousData,
  });

  const ownJobIds = useMemo(() => new Set((myJobs.data?.results ?? []).map((j) => j.id)), [myJobs.data]);
  const permissionsFor = (interview) => {
    const canManage = isHR || ownJobIds.has(interview.job);
    return { canManage, canComplete: canManage || interview.interviewer === user.id };
  };

  const groups = useMemo(() => {
    const byDay = new Map();
    for (const interview of query.data?.results ?? []) {
      const day = businessDate(interview.scheduled_at);
      if (!byDay.has(day)) byDay.set(day, []);
      byDay.get(day).push(interview);
    }
    return [...byDay.entries()];
  }, [query.data]);

  const action = useApiAction(({ name, interview }) => interviewsApi.action(interview.id, name), {
    success: (_, { name }) => CONFIRMS[name].success,
    onSuccess: () => setConfirm(null),
    onError: () => {
      setConfirm(null);
    },
  });

  const count = query.data?.count ?? 0;
  const totalPages = Math.max(1, Math.ceil(count / PAGE_SIZE));
  const dialog = confirm ? CONFIRMS[confirm.name] : null;

  return (
    <>
      <PageHeader
        title="Interview board"
        description={isHR ? 'All interviews, by day (EAT).' : 'Interviews for your jobs and the ones you run, by day (EAT).'}
        breadcrumbs={[{ label: 'Interview board' }]}
        actions={<Button onClick={() => setScheduling(true)}>Schedule interview</Button>}
      />

      <div className="mb-4 flex flex-wrap items-center gap-3 rounded-omni-lg border border-line bg-surface p-4">
        <DateFilter label="From" value={dateFrom} onChange={setDateFrom} />
        <DateFilter label="To" value={dateTo} onChange={setDateTo} min={dateFrom} />
        <FilterSelect
          label="Interviewer"
          value={interviewer}
          onChange={setInterviewer}
          options={(interviewers.data?.results ?? []).map((u) => ({ value: String(u.id), label: u.full_name }))}
        />
        <FilterSelect label="Status" value={status} onChange={setStatus} options={INTERVIEW_STATUS_OPTIONS} />
      </div>

      <div aria-busy={query.isFetching || undefined} className={query.isFetching && !query.isLoading ? 'opacity-60' : undefined}>
        {query.isLoading && (
          <div className="space-y-3" role="status" aria-label="Loading">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-24 animate-pulse rounded-omni border border-line bg-surface" />
            ))}
          </div>
        )}

        {query.isError && (
          <div className="rounded-omni-lg border border-line bg-surface">
            <EmptyState
              icon={AlertIcon}
              title="Could not load interviews"
              description={query.error?.message}
              action={
                <Button variant="secondary" onClick={() => query.refetch()}>
                  Try again
                </Button>
              }
            />
          </div>
        )}

        {query.isSuccess && groups.length === 0 && (
          <div className="rounded-omni-lg border border-line bg-surface">
            <EmptyState
              title="No interviews in this period"
              description="Change the dates or filters, or schedule an interview for a candidate in screening."
            />
          </div>
        )}

        {query.isSuccess &&
          groups.map(([day, interviews]) => (
            <section key={day} className="mb-6" aria-labelledby={`day-${day}`}>
              <h2 id={`day-${day}`} className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
                {formatDayHeading(day)}
                {day === today && <StatusBadge status="today" label="Today" tone="info" />}
                <span className="font-normal text-muted">· {interviews.length}</span>
              </h2>
              <ul className="space-y-2">
                {interviews.map((interview) => (
                  <InterviewCard
                    key={interview.id}
                    interview={interview}
                    permissions={permissionsFor(interview)}
                    now={now}
                    onComplete={setCompleting}
                    onConfirm={setConfirm}
                    onReschedule={setRescheduling}
                  />
                ))}
              </ul>
            </section>
          ))}

        {count > PAGE_SIZE && (
          <nav aria-label="Pagination" className="flex items-center justify-end gap-2 text-sm text-muted">
            <Button
              variant="secondary"
              size="sm"
              aria-label="Previous page"
              disabled={page <= 1}
              onClick={() => setPageState({ key: filterKey, page: page - 1 })}
            >
              <ChevronLeftIcon className="h-4 w-4" />
            </Button>
            <span>
              Page {page} of {totalPages}
            </span>
            <Button
              variant="secondary"
              size="sm"
              aria-label="Next page"
              disabled={page >= totalPages}
              onClick={() => setPageState({ key: filterKey, page: page + 1 })}
            >
              <ChevronRightIcon className="h-4 w-4" />
            </Button>
          </nav>
        )}
      </div>

      <ScheduleInterviewModal open={scheduling} onClose={() => setScheduling(false)} />
      <ScheduleInterviewModal
        key={rescheduling?.id ?? 'none'}
        open={Boolean(rescheduling)}
        interview={rescheduling}
        onClose={() => setRescheduling(null)}
      />
      <CompleteInterviewModal key={completing?.id ?? 'none'} interview={completing} onClose={() => setCompleting(null)} />
      <ConfirmDialog
        open={Boolean(dialog)}
        title={dialog?.title}
        description={
          confirm ? `${confirm.interview.candidate_name} — ${confirm.interview.job_title}. ${dialog.description}` : undefined
        }
        confirmLabel={dialog?.label}
        loading={action.isPending}
        onConfirm={() => action.mutate(confirm)}
        onCancel={() => setConfirm(null)}
      />
    </>
  );
}
