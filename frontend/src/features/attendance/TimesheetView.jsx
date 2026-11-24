import { useId } from 'react';
import Button from '../../components/ui/Button';
import EmptyState from '../../components/ui/EmptyState';
import { AlertIcon, ChevronLeftIcon, ChevronRightIcon } from '../../components/ui/icons';
import StatusBadge from '../../components/ui/StatusBadge';
import { cx } from '../../lib/cx';
import { businessDate, formatTime } from '../../lib/format';
import { errorMessage } from '../recruitment/messages';

const dayFmt = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', timeZone: 'UTC' });
const monthFmt = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' });

const DAY_LABELS = {
  present: 'Present',
  incomplete: 'Incomplete',
  on_leave: 'On leave',
  holiday: 'Holiday',
  weekend: 'Weekend',
  absent: 'Absent',
};

const utc = (iso) => {
  const [y, m, d] = iso.split('-').map(Number);
  return Date.UTC(y, m - 1, d || 1);
};

export function shiftMonth(month, delta) {
  const [y, m] = month.split('-').map(Number);
  const date = new Date(Date.UTC(y, m - 1 + delta, 1));
  return date.toISOString().slice(0, 7);
}

const hours = (value) => (value == null ? '—' : Number(value).toFixed(2));

/** Month picker: ‹ [YYYY-MM] › */
export function MonthPicker({ month, onChange, max }) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="text-sm text-muted">
        Month
      </label>
      <Button variant="secondary" size="sm" onClick={() => onChange(shiftMonth(month, -1))} aria-label="Previous month">
        <ChevronLeftIcon className="h-4 w-4" />
      </Button>
      <input
        id={id}
        type="month"
        value={month}
        max={max}
        onChange={(event) => event.target.value && onChange(event.target.value)}
        className="h-10 rounded-omni border border-line bg-surface px-2 text-sm text-ink hover:border-muted"
      />
      <Button
        variant="secondary"
        size="sm"
        onClick={() => onChange(shiftMonth(month, 1))}
        disabled={Boolean(max) && month >= max}
        aria-label="Next month"
      >
        <ChevronRightIcon className="h-4 w-4" />
      </Button>
    </div>
  );
}

function Totals({ totals }) {
  const leave = Object.entries(totals.leave_days ?? {});
  const items = [
    ['Hours worked', hours(totals.hours)],
    ['Overtime', hours(totals.overtime_hours)],
    ['Days present', totals.present_days],
    ['Days absent', totals.absent_days],
    ['Leave days', leave.length ? leave.map(([type, n]) => `${type} ${n}`).join(', ') : '0'],
  ];
  return (
    <dl className="grid grid-cols-2 gap-4 border-b border-line p-4 sm:grid-cols-3 lg:grid-cols-5">
      {items.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-xs font-medium uppercase tracking-wide text-muted">{label}</dt>
          <dd className="mt-1 truncate text-lg font-semibold text-ink">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/**
 * One month of days (D-37) with status colours, times, hours, overtime and totals.
 * `onCorrect(day)` (HR only) adds a Correct button on days that have a record.
 */
export default function TimesheetView({ query, month, onMonthChange, onCorrect, toolbar }) {
  const today = businessDate();
  const sheet = query.data;

  return (
    <div className="rounded-omni-lg border border-line bg-surface">
      <div className="flex flex-col gap-3 border-b border-line p-4 lg:flex-row lg:items-center lg:justify-between">
        <h2 className="text-base font-semibold text-ink">
          {sheet?.employee_name ? `${sheet.employee_name} · ` : ''}
          {monthFmt.format(utc(month))}
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          {toolbar}
          <MonthPicker month={month} onChange={onMonthChange} />
        </div>
      </div>

      {query.isLoading && (
        <div className="space-y-2 p-4" role="status" aria-label="Loading timesheet">
          {Array.from({ length: 6 }, (_, i) => (
            <div key={i} className="h-8 animate-pulse rounded bg-canvas" />
          ))}
        </div>
      )}

      {query.isError && (
        <EmptyState
          icon={AlertIcon}
          title={query.error?.status === 404 ? 'Timesheet not available' : 'Could not load the timesheet'}
          description={errorMessage(query.error)}
          action={
            <Button variant="secondary" size="sm" onClick={() => query.refetch()}>
              Try again
            </Button>
          }
        />
      )}

      {sheet && (
        <div className={cx(query.isFetching && 'opacity-60')}>
          <Totals totals={sheet.totals} />
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <caption className="sr-only">Timesheet days</caption>
              <thead className="bg-canvas text-xs font-semibold uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-4 py-2">Day</th>
                  <th scope="col" className="px-4 py-2">Status</th>
                  <th scope="col" className="px-4 py-2">In</th>
                  <th scope="col" className="px-4 py-2">Out</th>
                  <th scope="col" className="px-4 py-2 text-right">Hours</th>
                  <th scope="col" className="hidden px-4 py-2 text-right sm:table-cell">Overtime</th>
                  <th scope="col" className="hidden px-4 py-2 md:table-cell">Note</th>
                  {onCorrect && (
                    <th scope="col" className="px-4 py-2">
                      <span className="sr-only">Actions</span>
                    </th>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {sheet.days.map((day) => {
                  const off = day.status === 'weekend' || day.status === 'holiday';
                  const note = day.holiday || day.leave_type || (day.attendance_status === 'corrected' ? 'Corrected by HR' : '');
                  return (
                    <tr
                      key={day.date}
                      className={cx(off && 'bg-canvas', day.date === today && 'ring-2 ring-inset ring-primary/40')}
                      aria-current={day.date === today ? 'date' : undefined}
                    >
                      <td className="whitespace-nowrap px-4 py-2 font-medium text-ink">{dayFmt.format(utc(day.date))}</td>
                      <td className="px-4 py-2">
                        {day.status ? (
                          <StatusBadge status={day.status} label={DAY_LABELS[day.status]} />
                        ) : (
                          <span className="text-muted">—</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2 text-ink">{formatTime(day.clock_in)}</td>
                      <td className="whitespace-nowrap px-4 py-2 text-ink">{formatTime(day.clock_out)}</td>
                      <td className="px-4 py-2 text-right tabular-nums text-ink">{hours(day.hours)}</td>
                      <td className="hidden px-4 py-2 text-right tabular-nums sm:table-cell">
                        {Number(day.overtime) > 0 ? (
                          <span className="font-medium text-success">{hours(day.overtime)}</span>
                        ) : (
                          <span className="text-muted">—</span>
                        )}
                      </td>
                      <td className="hidden max-w-[12rem] truncate px-4 py-2 text-muted md:table-cell">{note || ''}</td>
                      {onCorrect && (
                        <td className="px-4 py-2 text-right">
                          {day.attendance_id && !(day.attendance_status === 'open' && day.date >= today) && (
                            <Button variant="secondary" size="sm" onClick={() => onCorrect(day)}>
                              Correct
                            </Button>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
