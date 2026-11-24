import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { employeesApi, onboardingApi } from '../api/employees';
import { applicationsApi, interviewsApi, jobsApi, KEYS } from '../api/recruitment';
import { useAuth } from '../auth/AuthProvider';
import { roleLabel } from '../config/roles';
import PageHeader from '../components/ui/PageHeader';
import StatCard from '../components/ui/StatCard';
import StatusBadge from '../components/ui/StatusBadge';
import { useMyEmployee } from '../features/employees/lookups';
import OnboardingProgress from '../features/employees/OnboardingProgress';
import { addDays, businessDate, formatDate } from '../lib/format';

/*
 * Live recruitment tiles (S1). Each is a `count` from a list endpoint with page_size=1; the
 * server scopes by role, so an HM sees only own jobs. Keys start with KEYS.dashboard, so any
 * recruitment action refreshes them (invalidateRecruitment).
 */
const RECRUITMENT_STATS = (isHM) => [
  {
    id: 'open-jobs',
    label: isHM ? 'My open jobs' : 'Open jobs',
    to: '/ats/requisitions',
    fetch: () => jobsApi.list({ status: 'open', page_size: 1 }),
  },
  {
    id: 'pending-jobs',
    label: 'Jobs pending approval',
    tone: 'warning',
    to: '/ats/requisitions',
    fetch: () => jobsApi.list({ status: 'pending_approval', page_size: 1 }),
  },
  {
    id: 'new-applications',
    label: 'New applications (7 days)',
    tone: 'success',
    to: '/ats/pipeline',
    // Today and the 6 days before it, Nairobi dates (D-23 created_from).
    fetch: () => applicationsApi.list({ created_from: addDays(businessDate(), -6), page_size: 1 }),
  },
  {
    id: 'upcoming-interviews',
    label: 'Upcoming interviews',
    to: '/interviews',
    fetch: () => interviewsApi.list({ status: 'scheduled', date_from: businessDate(), page_size: 1 }),
  },
];

/*
 * Per-role tiles. An item with `fetch` is live (count from a list endpoint, keyed under
 * KEYS.dashboard so any action refreshes it); an item with `slice` is a placeholder until then.
 */
const ROLE_STATS = (user) => ({
  HR_ADMIN: [
    {
      id: 'active-employees',
      label: 'Active employees',
      tone: 'success',
      to: '/admin/employees',
      fetch: () => employeesApi.list({ status: 'active', page_size: 1 }),
    },
    {
      id: 'onboarding-employees',
      label: 'Onboarding in progress',
      tone: 'warning',
      to: '/admin/onboarding',
      fetch: () => employeesApi.list({ status: 'onboarding', page_size: 1 }),
    },
    { label: 'Pending leave approvals', slice: 'S3', tone: 'warning' },
    { label: 'Payroll awaiting approval', slice: 'S4', tone: 'warning' },
  ],
  HIRING_MANAGER: [
    {
      id: 'team-onboarding',
      label: 'Team members onboarding',
      tone: 'warning',
      to: '/admin/onboarding',
      fetch: () => employeesApi.list({ status: 'onboarding', manager: user.employee_id ?? -1, page_size: 1 }),
    },
    { label: 'Team leave requests', slice: 'S3', tone: 'warning' },
  ],
  EMPLOYEE: [
    { label: 'Annual leave available', slice: 'S3', tone: 'success' },
    { label: 'Hours this month', slice: 'S3' },
    {
      id: 'my-open-tasks',
      label: 'Onboarding tasks left',
      tone: 'warning',
      to: '/me/onboarding',
      fetch: () => onboardingApi.list({ status: 'open', employee: user.employee_id ?? -1, page_size: 1 }),
    },
    { label: 'Latest payslip', slice: 'S4' },
  ],
  PAYROLL_OFFICER: [
    { label: 'Current period', slice: 'S4' },
    { label: 'Inputs in draft', slice: 'S4', tone: 'warning' },
    { label: 'Employees on payroll', slice: 'S4', tone: 'success' },
    { label: 'Last approved period', slice: 'S4' },
  ],
});

const DESCRIPTIONS = {
  HR_ADMIN: 'Recruitment, people and approvals across the organisation.',
  HIRING_MANAGER: 'Your jobs, candidates, interviews and team.',
  EMPLOYEE: 'Your leave, attendance, onboarding and payslips.',
  PAYROLL_OFFICER: 'Payroll periods, inputs and approvals.',
};

/**
 * My own record (every role is an employee, D-32): onboarding → welcome banner with progress;
 * otherwise a short profile summary. Nothing when the user has no Employee record.
 */
function MyEmployeeSummary() {
  const query = useMyEmployee();
  const employee = query.data;
  if (!employee) return null;

  if (employee.status === 'onboarding') {
    return (
      <section
        aria-label="Onboarding"
        className="mb-6 rounded-omni-lg border border-primary/25 bg-primary-50 p-5"
      >
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-base font-semibold text-ink">Welcome! Finish your onboarding</h2>
            <p className="mt-1 text-sm text-muted">
              Complete your tasks; you become Active once every required task is done.
            </p>
          </div>
          <Link
            to="/me/onboarding"
            className="inline-flex h-10 shrink-0 items-center justify-center rounded-omni bg-primary px-4 text-sm font-medium text-white hover:bg-primary-hover"
          >
            Go to my onboarding
          </Link>
        </div>
        <OnboardingProgress progress={employee.onboarding} className="mt-4" />
      </section>
    );
  }

  return (
    <section aria-label="My employee record" className="mb-6 rounded-omni-lg border border-line bg-surface p-5">
      <div className="mb-4 flex items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-ink">My employee record</h2>
        <Link to="/me/profile" className="text-sm font-medium text-primary hover:underline">
          View profile
        </Link>
      </div>
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {[
          ['Employee no', <span className="font-mono">{employee.employee_no}</span>],
          ['Job title', employee.job_title],
          ['Department', employee.department_name],
          ['Manager', employee.manager_name || '—'],
          ['Status', <StatusBadge status={employee.status} />],
        ].map(([label, value]) => (
          <div key={label} className="min-w-0">
            <dt className="text-xs font-medium uppercase tracking-wide text-muted">{label}</dt>
            <dd className="mt-1 truncate text-sm font-medium text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-xs text-muted">Hired {formatDate(employee.hire_date)}</p>
    </section>
  );
}

function LiveStat({ stat }) {
  const query = useQuery({ queryKey: [KEYS.dashboard, stat.id], queryFn: stat.fetch });
  return (
    <Link to={stat.to} className="block rounded-omni-lg hover:ring-2 hover:ring-primary/25">
      <StatCard
        label={stat.label}
        tone={stat.tone}
        loading={query.isLoading}
        value={query.isError ? '—' : (query.data?.count ?? 0)}
        hint={query.isError ? 'Could not load' : undefined}
      />
    </Link>
  );
}

export default function DashboardPage() {
  const { user } = useAuth();
  const stats = ROLE_STATS(user);
  const role = stats[user.role] ? user.role : 'EMPLOYEE';
  const recruiting = role === 'HR_ADMIN' || role === 'HIRING_MANAGER';
  const firstName = user.full_name.split(' ')[0] || user.full_name;

  return (
    <>
      <PageHeader
        title={`Welcome, ${firstName}`}
        description={DESCRIPTIONS[role]}
        breadcrumbs={[{ label: 'Dashboard' }]}
      />

      <section aria-label="Signed-in user" className="mb-6 rounded-omni-lg border border-line bg-surface p-5">
        <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-muted">Name</dt>
            <dd className="mt-1 font-medium text-ink">{user.full_name}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-muted">Role</dt>
            <dd className="mt-1 font-medium text-ink">{roleLabel(user.role)}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-muted">Company</dt>
            <dd className="mt-1 font-medium text-ink">{user.company?.name ?? '—'}</dd>
          </div>
          <div className="min-w-0">
            <dt className="text-xs font-medium uppercase tracking-wide text-muted">Email</dt>
            <dd className="mt-1 truncate font-medium text-ink">{user.email}</dd>
          </div>
        </dl>
      </section>

      <MyEmployeeSummary />

      <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {recruiting && RECRUITMENT_STATS(role === 'HIRING_MANAGER').map((stat) => <LiveStat key={stat.id} stat={stat} />)}
        {stats[role].map((stat) =>
          stat.fetch ? (
            <LiveStat key={stat.id} stat={stat} />
          ) : (
            <StatCard key={stat.label} label={stat.label} value="—" tone={stat.tone} hint={`Available in ${stat.slice}`} />
          ),
        )}
      </section>
    </>
  );
}
