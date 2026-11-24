import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { applicationsApi, interviewsApi, jobsApi, KEYS } from '../api/recruitment';
import { useAuth } from '../auth/AuthProvider';
import { roleLabel } from '../config/roles';
import PageHeader from '../components/ui/PageHeader';
import StatCard from '../components/ui/StatCard';
import { addDays, businessDate } from '../lib/format';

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

// Placeholder tiles; real numbers arrive with the slice named in `slice`.
const PLACEHOLDERS = {
  HR_ADMIN: [
    { label: 'Active employees', slice: 'S2', tone: 'success' },
    { label: 'Pending leave approvals', slice: 'S3', tone: 'warning' },
    { label: 'Payroll awaiting approval', slice: 'S4', tone: 'warning' },
  ],
  HIRING_MANAGER: [{ label: 'Team leave requests', slice: 'S3', tone: 'warning' }],
  EMPLOYEE: [
    { label: 'Annual leave available', slice: 'S3', tone: 'success' },
    { label: 'Hours this month', slice: 'S3' },
    { label: 'Onboarding tasks left', slice: 'S2', tone: 'warning' },
    { label: 'Latest payslip', slice: 'S4' },
  ],
  PAYROLL_OFFICER: [
    { label: 'Current period', slice: 'S4' },
    { label: 'Inputs in draft', slice: 'S4', tone: 'warning' },
    { label: 'Employees on payroll', slice: 'S4', tone: 'success' },
    { label: 'Last approved period', slice: 'S4' },
  ],
};

const DESCRIPTIONS = {
  HR_ADMIN: 'Recruitment, people and approvals across the organisation.',
  HIRING_MANAGER: 'Your jobs, candidates, interviews and team.',
  EMPLOYEE: 'Your leave, attendance, onboarding and payslips.',
  PAYROLL_OFFICER: 'Payroll periods, inputs and approvals.',
};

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
  const role = PLACEHOLDERS[user.role] ? user.role : 'EMPLOYEE';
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

      <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {recruiting && RECRUITMENT_STATS(role === 'HIRING_MANAGER').map((stat) => <LiveStat key={stat.id} stat={stat} />)}
        {PLACEHOLDERS[role].map((stat) => (
          <StatCard key={stat.label} label={stat.label} value="—" tone={stat.tone} hint={`Available in ${stat.slice}`} />
        ))}
      </section>
    </>
  );
}
