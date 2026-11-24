import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { employeesApi, PEOPLE_KEYS } from '../../api/employees';
import Alert from '../../components/ui/Alert';
import Card, { DetailList } from '../../components/ui/Card';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import OnboardingChecklist from '../../features/employees/OnboardingChecklist';
import { formatDate } from '../../lib/format';

/** One employee's onboarding checklist, grouped by owner (HR / Manager / Employee). */
export default function OnboardingDetailPage() {
  const { id } = useParams();
  const query = useQuery({ queryKey: [PEOPLE_KEYS.employees, id], queryFn: () => employeesApi.get(id) });

  return (
    <QueryState query={query}>
      {(employee) => (
        <>
          <PageHeader
            title={`Onboarding — ${employee.full_name}`}
            description={`${employee.employee_no} · ${employee.job_title}`}
            breadcrumbs={[
              { label: 'HR admin' },
              { label: 'Onboarding', to: '/admin/onboarding' },
              { label: employee.full_name },
            ]}
            actions={<StatusBadge status={employee.status} className="self-center" />}
          />
          <div className="space-y-6">
            {employee.status !== 'onboarding' && (
              <Alert tone="success" title="Onboarding complete">
                {employee.full_name} is {employee.status}.
              </Alert>
            )}
            <Card
              title="Employee"
              actions={
                <Link to={`/admin/employees/${employee.id}`} className="text-sm font-medium text-primary hover:underline">
                  Open profile
                </Link>
              }
            >
              <DetailList
                className="lg:grid-cols-4"
                items={[
                  { label: 'Department', value: employee.department_name },
                  { label: 'Manager', value: employee.manager_name || '—' },
                  { label: 'Hire date', value: formatDate(employee.hire_date) },
                  { label: 'Email', value: employee.email },
                ]}
              />
            </Card>
            <OnboardingChecklist employee={employee} />
          </div>
        </>
      )}
    </QueryState>
  );
}
