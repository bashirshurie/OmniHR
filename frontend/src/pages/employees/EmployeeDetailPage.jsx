import { useState } from 'react';
import { Navigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { employeesApi, PEOPLE_KEYS } from '../../api/employees';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import EditEmployeeModal from '../../features/employees/EditEmployeeModal';
import EmployeeProfileCard from '../../features/employees/EmployeeProfileCard';
import OnboardingChecklist from '../../features/employees/OnboardingChecklist';

/** Roles that have the Employees module (menu, list, "HR admin" breadcrumb). */
const MODULE_ROLES = ['HR_ADMIN', 'HIRING_MANAGER', 'PAYROLL_OFFICER'];

/**
 * Employee profile + onboarding checklist. Open to every role: the server scopes it
 * (HR / Payroll all, HM team ∪ self, others self) and answers 404 out of scope → not-found page.
 * A user without the Employees module who opens their OWN id is sent to /me/profile instead.
 * HR edits the D-29 fields; the employee themself edits phone and address (D-32).
 */
export default function EmployeeDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const [editing, setEditing] = useState(false);
  const canSeeList = MODULE_ROLES.includes(user.role);
  const ownRecord = user.employee_id != null && String(user.employee_id) === id;
  const toMyProfile = !canSeeList && ownRecord;
  const query = useQuery({
    queryKey: [PEOPLE_KEYS.employees, id],
    queryFn: () => employeesApi.get(id),
    enabled: !toMyProfile,
  });
  const isHR = user.role === 'HR_ADMIN';
  const listLabel = user.role === 'HIRING_MANAGER' ? 'My team' : 'Employees';

  if (toMyProfile) return <Navigate to="/me/profile" replace />;

  return (
    <QueryState query={query}>
      {(employee) => {
        const isSelf = employee.user === user.id;
        // Safety net if me.employee_id was stale: own record, no module → My profile.
        if (isSelf && !canSeeList) return <Navigate to="/me/profile" replace />;
        const mode = isHR ? 'hr' : isSelf ? 'self' : null;
        return (
          <>
            <PageHeader
              title={employee.full_name}
              description={`${employee.employee_no} · ${employee.job_title}`}
              breadcrumbs={
                canSeeList
                  ? [{ label: 'HR admin' }, { label: listLabel, to: '/admin/employees' }, { label: employee.full_name }]
                  : [{ label: 'Dashboard', to: '/' }, { label: employee.full_name }]
              }
              actions={
                <>
                  <StatusBadge status={employee.status} className="self-center" />
                  {mode && (
                    <Button variant="secondary" onClick={() => setEditing(true)}>
                      {mode === 'hr' ? 'Edit' : 'Edit contact details'}
                    </Button>
                  )}
                </>
              }
            />
            <div className="space-y-6">
              <EmployeeProfileCard employee={employee} />
              <OnboardingChecklist employee={employee} />
            </div>
            {editing && <EditEmployeeModal employee={employee} mode={mode} onClose={() => setEditing(false)} />}
          </>
        );
      }}
    </QueryState>
  );
}
