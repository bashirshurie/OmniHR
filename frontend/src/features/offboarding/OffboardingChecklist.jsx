import { offboardingsApi } from '../../api/offboarding';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import Card from '../../components/ui/Card';
import { CheckCircleIcon } from '../../components/ui/icons';
import { useApiAction } from '../../hooks/useApiAction';
import { cx } from '../../lib/cx';
import { formatDateTime } from '../../lib/format';

/**
 * Who may tick an item (D-48): HR any item; the employee's manager only `manager_items`
 * (handover, equipment). A Hiring Manager only sees offboardings of their team or of themself,
 * so "not my own" means "my team". Payroll Officer and the employee: read-only.
 */
function canTick(user, offboarding, key) {
  if (offboarding.status !== 'initiated') return false;
  if (user.role === 'HR_ADMIN') return true;
  if (user.role === 'HIRING_MANAGER') {
    return offboarding.employee !== user.employee_id && offboarding.manager_items.includes(key);
  }
  return false;
}

export default function OffboardingChecklist({ offboarding }) {
  const { user } = useAuth();
  const items = offboarding.checklist;
  const done = items.filter((item) => item.done).length;
  const complete = useApiAction((key) => offboardingsApi.completeItem(offboarding.id, key), {
    success: (_, key) => `“${items.find((item) => item.key === key)?.title}” marked complete.`,
  });

  return (
    <Card
      title="Checklist"
      actions={
        <span className="text-sm text-muted">
          {done}/{items.length} done
        </span>
      }
    >
      <div
        className="mb-4 h-2 overflow-hidden rounded-full bg-canvas"
        role="progressbar"
        aria-label="Checklist progress"
        aria-valuemin={0}
        aria-valuemax={items.length}
        aria-valuenow={done}
      >
        <div className="h-full rounded-full bg-success" style={{ width: `${(done / items.length) * 100}%` }} />
      </div>
      <ul className="divide-y divide-line">
        {items.map((item) => {
          const allowed = canTick(user, offboarding, item.key);
          return (
            <li key={item.key} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex min-w-0 items-start gap-3">
                <CheckCircleIcon
                  className={cx('mt-0.5 h-5 w-5 shrink-0', item.done ? 'text-success' : 'text-line')}
                  aria-hidden="true"
                />
                <div className="min-w-0">
                  <p className={cx('text-sm font-medium', item.done ? 'text-muted line-through' : 'text-ink')}>
                    {item.title}
                    {offboarding.manager_items.includes(item.key) && (
                      <span className="ml-2 text-xs font-normal text-muted no-underline">HR or manager</span>
                    )}
                  </p>
                  <p className="text-xs text-muted">
                    {item.done ? `Done by ${item.done_by_name ?? '—'} · ${formatDateTime(item.done_at)}` : 'Open'}
                  </p>
                </div>
              </div>
              {!item.done && allowed && (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => complete.mutate(item.key)}
                  loading={complete.isPending && complete.variables === item.key}
                  disabled={complete.isPending}
                >
                  Complete
                </Button>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
