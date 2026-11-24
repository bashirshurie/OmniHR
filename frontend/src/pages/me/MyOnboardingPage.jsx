import Alert from '../../components/ui/Alert';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import { useMyEmployee } from '../../features/employees/lookups';
import OnboardingChecklist from '../../features/employees/OnboardingChecklist';
import { NoEmployeeRecord } from './MyProfilePage';

/**
 * Self-service › Onboarding: my checklist. I complete my own EMPLOYEE tasks (D-32); HR and my
 * manager complete theirs. The last required task makes me Active (BR-15) — the badge updates
 * because completing a task refetches me/employee/.
 */
export default function MyOnboardingPage() {
  const query = useMyEmployee();

  return (
    <>
      <PageHeader
        title="My onboarding"
        description="Your onboarding checklist. Tasks for HR and your manager are shown so you can follow progress."
        breadcrumbs={[{ label: 'Self-service' }, { label: 'Onboarding' }]}
        actions={query.data && <StatusBadge status={query.data.status} className="self-center" />}
      />
      <QueryState query={query}>
        {(employee) =>
          employee ? (
            <div className="space-y-6">
              {employee.status === 'onboarding' ? (
                <Alert tone="info" title="Welcome! Finish your onboarding">
                  Complete the tasks marked for you. You become Active once every required task is done.
                </Alert>
              ) : (
                <Alert tone="success" title="Onboarding complete">
                  You are {employee.status}. Nothing left to do here.
                </Alert>
              )}
              <OnboardingChecklist employee={employee} title="My checklist" />
            </div>
          ) : (
            <NoEmployeeRecord />
          )
        }
      </QueryState>
    </>
  );
}
