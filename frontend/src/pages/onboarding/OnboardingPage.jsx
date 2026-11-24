import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { employeesApi, PEOPLE_KEYS } from '../../api/employees';
import { useAuth } from '../../auth/AuthProvider';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import OnboardingProgress from '../../features/employees/OnboardingProgress';
import { useDepartments } from '../../features/recruitment/lookups';
import { formatDate } from '../../lib/format';

/** Employees in `onboarding` with their progress. HR: everyone; HM: team (∪ self, server scope). */
export default function OnboardingPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isHM = user.role === 'HIRING_MANAGER';
  const [department, setDepartment] = useState('');
  const departments = useDepartments();

  return (
    <>
      <PageHeader
        title="Onboarding"
        description={
          isHM
            ? 'New team members still onboarding. Complete the manager tasks from their checklist.'
            : 'New employees still onboarding. They become Active when every required task is done.'
        }
        breadcrumbs={[{ label: 'HR admin' }, { label: 'Onboarding' }]}
      />
      <DataTable
        caption="Employees in onboarding"
        queryKey={[PEOPLE_KEYS.employees, 'onboarding']}
        fetchPage={employeesApi.list}
        params={{ status: 'onboarding', department, ordering: 'hire_date' }}
        searchPlaceholder="Search name, email or employee no…"
        filters={
          <FilterSelect
            label="Department"
            value={department}
            onChange={setDepartment}
            options={(departments.data?.results ?? []).map((d) => ({ value: String(d.id), label: d.name }))}
          />
        }
        onRowClick={(row) => navigate(`/admin/onboarding/${row.id}`)}
        emptyTitle="Nobody is onboarding"
        emptyDescription="New hires appear here until their required onboarding tasks are done."
        columns={[
          {
            key: 'full_name',
            header: 'Employee',
            render: (row) => (
              <div className="min-w-0">
                <Link
                  to={`/admin/onboarding/${row.id}`}
                  onClick={(event) => event.stopPropagation()}
                  className="font-medium text-ink hover:text-primary hover:underline"
                >
                  {row.full_name}
                </Link>
                <p className="text-xs text-muted">
                  <span className="font-mono">{row.employee_no}</span> · {row.job_title}
                </p>
              </div>
            ),
          },
          { key: 'department_name', header: 'Department', className: 'hidden md:table-cell' },
          {
            key: 'manager_name',
            header: 'Manager',
            className: 'hidden lg:table-cell',
            render: (row) => row.manager_name || '—',
          },
          {
            key: 'hire_date',
            header: 'Hired',
            className: 'hidden sm:table-cell whitespace-nowrap',
            render: (row) => formatDate(row.hire_date),
          },
          {
            key: 'progress',
            header: 'Progress',
            render: (row) => <OnboardingProgress progress={row.onboarding} compact />,
          },
        ]}
      />
    </>
  );
}
