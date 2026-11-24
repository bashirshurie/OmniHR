import { useState } from 'react';
import Button from '../../components/ui/Button';
import EmptyState from '../../components/ui/EmptyState';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import EditEmployeeModal from '../../features/employees/EditEmployeeModal';
import { EmployeeLatestReview, EmployeeOffboardingBanner } from '../../features/employees/EmployeeLifecycle';
import EmployeeProfileCard from '../../features/employees/EmployeeProfileCard';
import { useMyEmployee } from '../../features/employees/lookups';

export function NoEmployeeRecord() {
  return (
    <div className="rounded-omni-lg border border-line bg-surface">
      <EmptyState
        title="No employee record yet"
        description="Your account is not linked to an employee record. Ask HR if you think this is wrong."
      />
    </div>
  );
}

/** Self-service › My profile: own record (me/employee/); phone and address are editable (D-32). */
export default function MyProfilePage() {
  const query = useMyEmployee();
  const [editing, setEditing] = useState(false);

  return (
    <>
      <PageHeader
        title="My profile"
        description="Your employee record. Ask HR to change your job, department, manager or salary."
        breadcrumbs={[{ label: 'Self-service' }, { label: 'My profile' }]}
        actions={
          query.data && (
            <Button variant="secondary" onClick={() => setEditing(true)}>
              Edit contact details
            </Button>
          )
        }
      />
      <QueryState query={query}>
        {(employee) =>
          employee ? (
            <>
              <EmployeeOffboardingBanner employeeId={employee.id} />
              <div className="space-y-6">
                <EmployeeProfileCard employee={employee} title={employee.full_name} />
                <EmployeeLatestReview employeeId={employee.id} />
              </div>
              {editing && <EditEmployeeModal employee={employee} mode="self" onClose={() => setEditing(false)} />}
            </>
          ) : (
            <NoEmployeeRecord />
          )
        }
      </QueryState>
    </>
  );
}
