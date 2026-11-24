import { Link } from 'react-router-dom';
import Card, { DetailList } from '../../components/ui/Card';
import StatusBadge from '../../components/ui/StatusBadge';
import { roleLabel } from '../../config/roles';
import { formatDate, formatMoney } from '../../lib/format';

/**
 * Profile card. The salary row is shown only when the API sends a value: HR, Payroll and the
 * employee themself get it, a Hiring Manager looking at a team member gets null (D-28).
 * `hiring` (offer link) is only filled for HR and HM.
 */
export default function EmployeeProfileCard({ employee, actions, title = 'Profile' }) {
  const items = [
    { label: 'Employee no', value: <span className="font-mono">{employee.employee_no}</span> },
    { label: 'Email', value: employee.email },
    { label: 'Job title', value: employee.job_title },
    { label: 'Department', value: employee.department_name },
    { label: 'Manager', value: employee.manager_name || '—' },
    { label: 'Role', value: roleLabel(employee.role) },
    { label: 'Hire date', value: formatDate(employee.hire_date) },
    { label: 'Status', value: <StatusBadge status={employee.status} /> },
    ...(employee.base_salary !== null && employee.base_salary !== undefined
      ? [{ label: 'Monthly salary', value: formatMoney(employee.base_salary) }]
      : []),
    { label: 'Phone', value: employee.phone || '—' },
    { label: 'Address', value: employee.address || '—' },
  ];
  if (employee.hiring) {
    items.push({
      label: 'Hired from',
      value: (
        <Link to={`/ats/offers/${employee.hiring.offer}`} className="text-primary hover:underline">
          Offer #{employee.hiring.offer}
        </Link>
      ),
    });
  }

  return (
    <Card title={title} actions={actions}>
      <DetailList className="lg:grid-cols-3" items={items} />
    </Card>
  );
}
