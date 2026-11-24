import { useState } from 'react';
import { Navigate, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { employeesApi, PEOPLE_KEYS } from '../../api/employees';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import EditEmployeeModal from '../../features/employees/EditEmployeeModal';
import { EmployeeLatestReview, EmployeeOffboardingBanner } from '../../features/employees/EmployeeLifecycle';
import EmployeeProfileCard from '../../features/employees/EmployeeProfileCard';
import OnboardingChecklist from '../../features/employees/OnboardingChecklist';
import { OFFBOARDABLE } from '../../features/offboarding/constants';
import StartOffboardingModal from '../../features/offboarding/StartOffboardingModal';

/** Roles that have the Employees module (menu, list, "HR admin" breadcrumb). */
const MODULE_ROLES = ['HR_ADMIN', 'HIRING_MANAGER', 'PAYROLL_OFFICER'];
/** Roles that write reviews and start offboardings (D-48, D-49). */
const PEOPLE_MANAGERS = ['HR_ADMIN', 'HIRING_MANAGER'];

/**
 * Employee profile + onboarding checklist. Open to every role: the server scopes it
 * (HR / Payroll all, HM team ∪ self, others self) and answers 404 out of scope → not-found page.
 * A user without the Employees module who opens their OWN id is sent to /me/profile instead.
 * HR edits the D-29 fields; the employee themself edits phone and address (D-32).
 * S5: offboarding banner, latest review, "Start offboarding" (HR, or the manager for their team,
 * D-48) and "New review". A terminated employee stays viewable with a Terminated badge.
 */
export default function EmployeeDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const [offboarding, setOffboarding] = useState(false);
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
        // HR anyone; a Hiring Manager only the employees they manage; never oneself (D-48, D-49).
        const managesThem =
          !isSelf && (isHR || (user.role === 'HIRING_MANAGER' && employee.manager === user.employee_id));
        const canOffboard = managesThem && OFFBOARDABLE.includes(employee.status);
        const canReview = managesThem && employee.status !== 'terminated';
        const showReview = PEOPLE_MANAGERS.includes(user.role) || isSelf;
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
                  {canReview && (
                    <Button variant="secondary" onClick={() => navigate(`/admin/reviews/new?employee=${employee.id}`)}>
                      New review
                    </Button>
                  )}
                  {canOffboard && (
                    <Button variant="danger" onClick={() => setOffboarding(true)}>
                      Start offboarding
                    </Button>
                  )}
                </>
              }
            />
            <EmployeeOffboardingBanner employeeId={employee.id} linkToDetail={canSeeList} />
            <div className="space-y-6">
              <EmployeeProfileCard employee={employee} />
              {showReview && <EmployeeLatestReview employeeId={employee.id} />}
              <OnboardingChecklist employee={employee} />
            </div>
            {editing && <EditEmployeeModal employee={employee} mode={mode} onClose={() => setEditing(false)} />}
            {offboarding && (
              <StartOffboardingModal open employee={employee} onClose={() => setOffboarding(false)} />
            )}
          </>
        );
      }}
    </QueryState>
  );
}
