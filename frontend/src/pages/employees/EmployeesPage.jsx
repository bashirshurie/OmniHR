import { useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { employeesApi, PEOPLE_KEYS } from '../../api/employees';
import { useAuth } from '../../auth/AuthProvider';
import Button from '../../components/ui/Button';
import DataTable from '../../components/ui/DataTable';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import StatusBadge from '../../components/ui/StatusBadge';
import { EMPLOYEE_STATUS_OPTIONS } from '../../features/employees/constants';
import EmployeeFormModal from '../../features/employees/EmployeeFormModal';
import { useManagerOptions } from '../../features/employees/lookups';
import OnboardingProgress from '../../features/employees/OnboardingProgress';
import TempPasswordModal from '../../features/employees/TempPasswordModal';
import { useDepartments } from '../../features/recruitment/lookups';
import { formatDate } from '../../lib/format';

/**
 * HR: every employee (+ Add employee). Payroll: every employee, read-only.
 * Hiring Manager: "My team" — the employees whose manager is me (server scope = team ∪ self).
 */
export default function EmployeesPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const isHR = user.role === 'HR_ADMIN';
  const isHM = user.role === 'HIRING_MANAGER';
  const [status, setStatus] = useState('');
  const [department, setDepartment] = useState('');
  const [manager, setManager] = useState('');
  const [adding, setAdding] = useState(false);
  const handoff = useRef(null);
  const departments = useDepartments();
  const managers = useManagerOptions({ enabled: !isHM });

  // HM without an employee record has no team: -1 matches nobody.
  const params = { status, department, manager: isHM ? (user.employee_id ?? -1) : manager };

  return (
    <>
      <PageHeader
        title={isHM ? 'My team' : 'Employees'}
        description={
          isHR
            ? 'Everyone in the company. Employees are never deleted; they leave through offboarding.'
            : isHM
              ? 'The employees who report to you.'
              : 'Everyone in the company (read-only).'
        }
        breadcrumbs={[{ label: 'HR admin' }, { label: isHM ? 'My team' : 'Employees' }]}
        actions={isHR && <Button onClick={() => setAdding(true)}>Add employee</Button>}
      />
      <DataTable
        caption={isHM ? 'My team' : 'Employees'}
        queryKey={[PEOPLE_KEYS.employees, 'list']}
        fetchPage={employeesApi.list}
        params={params}
        searchPlaceholder="Search name, email or employee no…"
        filters={
          <>
            <FilterSelect
              label="Department"
              value={department}
              onChange={setDepartment}
              options={(departments.data?.results ?? []).map((d) => ({ value: String(d.id), label: d.name }))}
            />
            <FilterSelect label="Status" value={status} onChange={setStatus} options={EMPLOYEE_STATUS_OPTIONS} />
            {!isHM && <FilterSelect label="Manager" value={manager} onChange={setManager} options={managers.data ?? []} />}
          </>
        }
        onRowClick={(row) => navigate(`/admin/employees/${row.id}`)}
        emptyTitle={isHM ? 'No one reports to you yet' : 'No employees yet'}
        emptyDescription={isHR ? 'Add an employee, or accept an offer to hire a candidate.' : undefined}
        emptyAction={isHR ? <Button onClick={() => setAdding(true)}>Add employee</Button> : undefined}
        columns={[
          {
            key: 'full_name',
            header: 'Employee',
            render: (row) => (
              <div className="min-w-0">
                <Link
                  to={`/admin/employees/${row.id}`}
                  onClick={(event) => event.stopPropagation()}
                  className="font-medium text-ink hover:text-primary hover:underline"
                >
                  {row.full_name}
                </Link>
                <p className="truncate text-xs text-muted">{row.email}</p>
              </div>
            ),
          },
          { key: 'employee_no', header: 'No', className: 'whitespace-nowrap font-mono text-xs' },
          { key: 'department_name', header: 'Department', className: 'hidden md:table-cell' },
          { key: 'job_title', header: 'Job title', className: 'hidden lg:table-cell' },
          {
            key: 'manager_name',
            header: 'Manager',
            className: 'hidden xl:table-cell',
            render: (row) => row.manager_name || '—',
          },
          {
            key: 'status',
            header: 'Status',
            render: (row) => (
              <div className="space-y-1.5">
                <StatusBadge status={row.status} />
                {row.status === 'onboarding' && <OnboardingProgress progress={row.onboarding} compact />}
              </div>
            ),
          },
          {
            key: 'hire_date',
            header: 'Hired',
            className: 'hidden sm:table-cell whitespace-nowrap',
            render: (row) => formatDate(row.hire_date),
          },
        ]}
      />
      {adding && (
        <EmployeeFormModal
          onClose={() => setAdding(false)}
          onCreated={(employee, password) => handoff.current?.show({ name: employee.full_name, employee, password })}
        />
      )}
      <TempPasswordModal ref={handoff} />
    </>
  );
}
