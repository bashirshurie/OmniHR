import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { onboardingApi, PEOPLE_KEYS } from '../../api/employees';
import Button from '../../components/ui/Button';
import Card from '../../components/ui/Card';
import StatusBadge from '../../components/ui/StatusBadge';
import { CheckCircleIcon } from '../../components/ui/icons';
import ReasonModal from '../recruitment/ReasonModal';
import { useApiAction } from '../../hooks/useApiAction';
import { cx } from '../../lib/cx';
import { businessDate, formatDate, formatDateTime } from '../../lib/format';
import { OWNER_GROUPS } from './constants';
import OnboardingProgress from './OnboardingProgress';

function TaskRow({ task, today, onComplete, completing, onReopen }) {
  const overdue = !task.is_done && task.due_date < today;
  return (
    <li
      className={cx(
        'flex flex-col gap-3 rounded-omni border px-4 py-3 sm:flex-row sm:items-center sm:justify-between',
        overdue ? 'border-danger/40 bg-danger/5' : 'border-line',
      )}
    >
      <div className="flex min-w-0 items-start gap-3">
        <span
          className={cx(
            'mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full',
            task.is_done ? 'text-success' : 'border-2 border-line',
          )}
          aria-hidden="true"
        >
          {task.is_done && <CheckCircleIcon className="h-5 w-5" />}
        </span>
        <div className="min-w-0">
          <p className={cx('font-medium text-ink', task.is_done && 'text-muted line-through')}>
            {task.title}
            <span className="sr-only">{task.is_done ? ' (done)' : ' (open)'}</span>
          </p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
            {task.is_done ? (
              <span>
                Done {formatDateTime(task.completed_at)}
                {task.completed_by_name && ` by ${task.completed_by_name}`}
              </span>
            ) : (
              <span className={cx(overdue && 'font-semibold text-danger')}>
                {overdue ? 'Overdue — was due ' : 'Due '}
                {formatDate(task.due_date)}
              </span>
            )}
            {!task.required && <StatusBadge status="optional" label="Optional" tone="neutral" />}
          </p>
        </div>
      </div>
      {task.can_complete && (
        <Button size="sm" onClick={() => onComplete(task)} loading={completing} className="self-start sm:self-auto">
          Complete
        </Button>
      )}
      {task.can_reopen && (
        <Button size="sm" variant="secondary" onClick={() => onReopen(task)} className="self-start sm:self-auto">
          Reopen
        </Button>
      )}
    </li>
  );
}

/**
 * Onboarding checklist of one employee, grouped by owner (HR / Manager / Employee).
 * The Complete button follows the server's `can_complete`; the server stays the authority (403 → toast).
 * Completing refetches the employee too, so the status badge turns Active without a reload (BR-15).
 * HR can re-open a completed task with a reason (D-58, `can_reopen` from the server); the employee's
 * status does not change, only the progress.
 */
export default function OnboardingChecklist({ employee, title = 'Onboarding checklist' }) {
  const today = businessDate();
  const query = useQuery({
    queryKey: [PEOPLE_KEYS.onboardingTasks, 'employee', employee.id],
    queryFn: () => onboardingApi.list({ employee: employee.id, page_size: 100 }),
  });

  const complete = useApiAction((task) => onboardingApi.complete(task.id), {
    success: (task) =>
      task.employee_status === 'active' && employee.status === 'onboarding'
        ? `Onboarding complete — ${task.employee_name} is now Active.`
        : `“${task.title}” completed.`,
  });

  const [reopening, setReopening] = useState(null);
  // A re-opened required task (D-58) puts an active employee's onboarding back in progress.
  const progress = employee.onboarding;
  const inProgress =
    employee.status === 'onboarding' ||
    (employee.status === 'active' && progress && progress.required_done < progress.required_total);
  const tasks = query.data?.results ?? [];

  return (
    <Card
      title={title}
      actions={inProgress ? <StatusBadge status="onboarding" label="In progress" /> : null}
    >
      <OnboardingProgress progress={employee.onboarding} />

      {query.isLoading && (
        <div className="mt-5 space-y-2" role="status" aria-label="Loading tasks">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-14 animate-pulse rounded-omni bg-canvas" />
          ))}
        </div>
      )}
      {query.isError && (
        <div className="mt-5 flex items-center justify-between gap-3 text-sm text-danger">
          <span>Could not load the checklist.</span>
          <Button size="sm" variant="secondary" onClick={() => query.refetch()}>
            Try again
          </Button>
        </div>
      )}
      {query.isSuccess && tasks.length === 0 && (
        <p className="mt-5 text-sm text-muted">No onboarding tasks for this employee.</p>
      )}

      {query.isSuccess && tasks.length > 0 && (
        <div className="mt-5 space-y-5">
          {OWNER_GROUPS.map((group) => {
            const groupTasks = tasks.filter((task) => task.owner_role === group.role);
            if (groupTasks.length === 0) return null;
            const done = groupTasks.filter((task) => task.is_done).length;
            return (
              <section key={group.role} aria-label={`${group.label} tasks`}>
                <h3 className="mb-2 flex items-center justify-between text-sm font-semibold text-ink">
                  <span>{group.label}</span>
                  <span className="text-xs font-normal text-muted">
                    {done}/{groupTasks.length} done
                  </span>
                </h3>
                <ul className="space-y-2">
                  {groupTasks.map((task) => (
                    <TaskRow
                      key={task.id}
                      task={task}
                      today={today}
                      onComplete={(t) => complete.mutate(t)}
                      completing={complete.isPending && complete.variables?.id === task.id}
                      onReopen={setReopening}
                    />
                  ))}
                </ul>
              </section>
            );
          })}
        </div>
      )}
      <ReasonModal
        key={reopening?.id ?? 'none'}
        open={Boolean(reopening)}
        onClose={() => setReopening(null)}
        title="Reopen this task?"
        description={
          reopening
            ? `“${reopening.title}” goes back to open and the onboarding progress drops. The employee's status does not change. The reason is kept in the audit log.`
            : undefined
        }
        label="Reason"
        confirmLabel="Reopen task"
        minLength={5}
        maxLength={500}
        success={(task) => `“${task.title}” reopened.`}
        action={(reason) => onboardingApi.reopen(reopening.id, reason)}
      />
    </Card>
  );
}
