import { useState } from 'react';
import { useAuth } from '../../auth/AuthProvider';
import EmptyState from '../../components/ui/EmptyState';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import { useManagerOptions } from '../../features/employees/lookups';
import CorrectAttendanceModal from '../../features/attendance/CorrectAttendanceModal';
import TimesheetView from '../../features/attendance/TimesheetView';
import { useTimesheet } from '../../features/attendance/useTimesheet';
import { currentMonth } from '../../features/leave/lookups';

/**
 * HR admin › Team timesheets: HR and Payroll see everyone, HM their team (server scope; 404
 * outside). Only HR corrects a day (BR-24); Payroll and HM read.
 */
export default function TimesheetsPage() {
  const { user } = useAuth();
  const isHR = user.role === 'HR_ADMIN';
  const isHM = user.role === 'HIRING_MANAGER';
  const [employee, setEmployee] = useState('');
  const [month, setMonth] = useState(currentMonth);
  const [correcting, setCorrecting] = useState(null);
  const people = useManagerOptions();
  const sheet = useTimesheet({ month, employee: employee || undefined, enabled: Boolean(employee) });
  const options = people.data ?? [];
  const selected = options.find((option) => option.value === employee);

  const picker = (
    <FilterSelect label="Employee" value={employee} onChange={setEmployee} options={options} allLabel="Choose…" />
  );

  return (
    <>
      <PageHeader
        title="Team timesheets"
        description={
          isHR
            ? 'Any employee’s month. Correct a day’s times with a reason; every correction is audited.'
            : isHM
              ? 'Your team’s attendance (read-only).'
              : 'Everyone’s attendance (read-only).'
        }
        breadcrumbs={[{ label: 'HR admin' }, { label: 'Timesheets' }]}
      />
      {employee ? (
        <TimesheetView
          query={sheet}
          month={month}
          onMonthChange={setMonth}
          toolbar={picker}
          onCorrect={isHR ? setCorrecting : undefined}
        />
      ) : (
        <div className="rounded-omni-lg border border-line bg-surface">
          <div className="border-b border-line p-4">{picker}</div>
          <EmptyState
            title="Choose an employee"
            description={
              people.isSuccess && options.length === 0
                ? 'There is nobody in your scope yet.'
                : 'Pick an employee to see their timesheet for a month.'
            }
          />
        </div>
      )}
      {correcting && (
        <CorrectAttendanceModal
          day={correcting}
          employeeName={sheet.data?.employee_name ?? selected?.label}
          onClose={() => setCorrecting(null)}
        />
      )}
    </>
  );
}
