import { useState } from 'react';
import { attendanceApi } from '../../api/leave';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import StatusBadge from '../../components/ui/StatusBadge';
import { useApiAction } from '../../hooks/useApiAction';
import { businessDate, formatDayHeading, formatTime } from '../../lib/format';
import { errorMessage } from '../recruitment/messages';
import { currentMonth, useCalendar } from '../leave/lookups';
import { useTimesheet } from './useTimesheet';

function hoursText(value) {
  return value == null ? '—' : `${Number(value).toFixed(2)} h`;
}

/**
 * Today card: Clock in → Clock out → done (BR-23). Today's row comes from my timesheet, so it
 * also knows a holiday, the weekend or approved leave. The server stays the authority: its
 * refusals (`on_leave`, `already_clocked_in`, …) are shown here in clear words.
 */
export default function ClockCard({ className }) {
  const today = businessDate();
  const sheet = useTimesheet({ month: currentMonth() });
  const calendar = useCalendar();
  const [problem, setProblem] = useState(null);
  const row = sheet.data?.days.find((day) => day.date === today);

  const onError = (error) => {
    setProblem(errorMessage(error));
    return true;
  };
  const clockIn = useApiAction(attendanceApi.clockIn, {
    success: (record) => `Clocked in at ${formatTime(record.clock_in)}.`,
    onSuccess: () => setProblem(null),
    onError,
  });
  const clockOut = useApiAction(attendanceApi.clockOut, {
    success: (record) => `Clocked out at ${formatTime(record.clock_out)} — ${hoursText(record.hours)} today.`,
    onSuccess: () => setProblem(null),
    onError,
  });

  const isOpen = row?.attendance_status === 'open';
  const isDone = Boolean(row?.clock_out);
  const busy = clockIn.isPending || clockOut.isPending;

  let state;
  if (isDone) state = `In ${formatTime(row.clock_in)} · out ${formatTime(row.clock_out)} · ${hoursText(row.hours)}`;
  else if (isOpen) state = `Clocked in at ${formatTime(row.clock_in)}. Remember to clock out.`;
  else state = 'You have not clocked in today.';

  const notice =
    !row?.attendance_id &&
    ({
      on_leave: `You are on approved leave today (${row?.leave_type ?? 'leave'}).`,
      holiday: `Today is a public holiday (${row?.holiday ?? 'holiday'}).`,
      weekend: calendar.data ? `Today is the weekend (${calendar.data.weekendText}).` : 'Today is the weekend.',
    }[row?.status] ??
      null);

  return (
    <section
      aria-label="Today's attendance"
      className={`rounded-omni-lg border border-line bg-surface p-5 ${className ?? ''}`}
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wide text-muted">Today · {formatDayHeading(today)}</p>
          {sheet.isLoading ? (
            <div className="mt-2 h-5 w-56 animate-pulse rounded bg-canvas" role="status" aria-label="Loading" />
          ) : sheet.isError ? (
            <p className="mt-1 text-sm text-danger">{errorMessage(sheet.error)}</p>
          ) : (
            <p className="mt-1 flex flex-wrap items-center gap-2 font-medium text-ink">
              {row?.attendance_status && <StatusBadge status={row.attendance_status} />}
              <span>{state}</span>
            </p>
          )}
          {notice && <p className="mt-1 text-sm text-muted">{notice}</p>}
        </div>
        {!sheet.isError && !isDone && (
          <div className="flex shrink-0 gap-2">
            {isOpen ? (
              <Button onClick={() => clockOut.mutate()} loading={clockOut.isPending} disabled={busy || sheet.isLoading}>
                Clock out
              </Button>
            ) : (
              <Button onClick={() => clockIn.mutate()} loading={clockIn.isPending} disabled={busy || sheet.isLoading}>
                Clock in
              </Button>
            )}
          </div>
        )}
      </div>
      {problem && (
        <Alert tone="warning" className="mt-4">
          {problem}
        </Alert>
      )}
    </section>
  );
}
