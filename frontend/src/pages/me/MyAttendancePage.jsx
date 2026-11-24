import { useState } from 'react';
import { useAuth } from '../../auth/AuthProvider';
import PageHeader from '../../components/ui/PageHeader';
import ClockCard from '../../features/attendance/ClockCard';
import TimesheetView from '../../features/attendance/TimesheetView';
import { useTimesheet } from '../../features/attendance/useTimesheet';
import { currentMonth, useCalendar } from '../../features/leave/lookups';
import { NoEmployeeRecord } from './MyProfilePage';

/** Self-service › Attendance: clock in/out today and my timesheet for a chosen month (F09). */
export default function MyAttendancePage() {
  const { user } = useAuth();
  const [month, setMonth] = useState(currentMonth);
  const sheet = useTimesheet({ month, enabled: user.employee_id != null });
  const calendar = useCalendar();

  return (
    <>
      <PageHeader
        title="My attendance"
        description={
          calendar.data
            ? `Clock in when you start and out when you finish. A working day is ${calendar.data.hours} hours (${calendar.data.workWeekText}).`
            : 'Clock in when you start and out when you finish.'
        }
        breadcrumbs={[{ label: 'Self-service' }, { label: 'Attendance' }]}
      />
      {user.employee_id == null ? (
        <NoEmployeeRecord />
      ) : (
        <>
          <ClockCard className="mb-6" />
          <TimesheetView query={sheet} month={month} onMonthChange={setMonth} />
        </>
      )}
    </>
  );
}
