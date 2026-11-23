import { useAuth } from '../auth/AuthProvider';
import { roleLabel } from '../config/roles';
import PageHeader from '../components/ui/PageHeader';
import StatCard from '../components/ui/StatCard';

// Placeholder tiles per role; real numbers arrive with the slice named in `slice`.
const DASHBOARDS = {
  HR_ADMIN: {
    description: 'Recruitment, people and approvals across the organisation.',
    stats: [
      { label: 'Open requisitions', slice: 'S1' },
      { label: 'Active employees', slice: 'S2', tone: 'success' },
      { label: 'Pending leave approvals', slice: 'S3', tone: 'warning' },
      { label: 'Payroll awaiting approval', slice: 'S4', tone: 'warning' },
    ],
  },
  HIRING_MANAGER: {
    description: 'Your jobs, candidates, interviews and team.',
    stats: [
      { label: 'My open jobs', slice: 'S1' },
      { label: 'Candidates in pipeline', slice: 'S1' },
      { label: 'Upcoming interviews', slice: 'S1', tone: 'success' },
      { label: 'Team leave requests', slice: 'S3', tone: 'warning' },
    ],
  },
  EMPLOYEE: {
    description: 'Your leave, attendance, onboarding and payslips.',
    stats: [
      { label: 'Annual leave available', slice: 'S3', tone: 'success' },
      { label: 'Hours this month', slice: 'S3' },
      { label: 'Onboarding tasks left', slice: 'S2', tone: 'warning' },
      { label: 'Latest payslip', slice: 'S4' },
    ],
  },
  PAYROLL_OFFICER: {
    description: 'Payroll periods, inputs and approvals.',
    stats: [
      { label: 'Current period', slice: 'S4' },
      { label: 'Inputs in draft', slice: 'S4', tone: 'warning' },
      { label: 'Employees on payroll', slice: 'S4', tone: 'success' },
      { label: 'Last approved period', slice: 'S4' },
    ],
  },
};

export default function DashboardPage() {
  const { user } = useAuth();
  const dashboard = DASHBOARDS[user.role] ?? DASHBOARDS.EMPLOYEE;
  const firstName = user.full_name.split(' ')[0] || user.full_name;

  return (
    <>
      <PageHeader
        title={`Welcome, ${firstName}`}
        description={dashboard.description}
        breadcrumbs={[{ label: 'Dashboard' }]}
      />

      <section aria-label="Signed-in user" className="mb-6 rounded-omni-lg border border-line bg-surface p-5">
        <dl className="grid gap-4 sm:grid-cols-3">
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-muted">Name</dt>
            <dd className="mt-1 font-medium text-ink">{user.full_name}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-muted">Role</dt>
            <dd className="mt-1 font-medium text-ink">{roleLabel(user.role)}</dd>
          </div>
          <div className="min-w-0">
            <dt className="text-xs font-medium uppercase tracking-wide text-muted">Email</dt>
            <dd className="mt-1 truncate font-medium text-ink">{user.email}</dd>
          </div>
        </dl>
      </section>

      <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {dashboard.stats.map((stat) => (
          <StatCard key={stat.label} label={stat.label} value="—" tone={stat.tone} hint={`Available in ${stat.slice}`} />
        ))}
      </section>
    </>
  );
}
