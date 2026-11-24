import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { employeesApi, onboardingApi } from '../api/employees';
import { balancesApi, leaveRequestsApi, leaveTypesApi, timesheetsApi } from '../api/leave';
import { offboardingsApi } from '../api/offboarding';
import { payslipsApi, periodsApi } from '../api/payroll';
import { reviewsApi } from '../api/performance';
import { applicationsApi, interviewsApi, jobsApi, KEYS } from '../api/recruitment';
import { useAuth } from '../auth/AuthProvider';
import { roleLabel } from '../config/roles';
import PageHeader from '../components/ui/PageHeader';
import StatCard from '../components/ui/StatCard';
import StatusBadge from '../components/ui/StatusBadge';
import { useMyEmployee } from '../features/employees/lookups';
import OnboardingProgress from '../features/employees/OnboardingProgress';
import ClockCard from '../features/attendance/ClockCard';
import { currentMonth, currentYear, formatDays, pickAnnualBalance } from '../features/leave/lookups';
import { formatMonth } from '../features/payroll/constants';
import { addDays, businessDate, formatDate, formatMoney, humanize } from '../lib/format';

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

/** My "annual" balance this year: paid + uses a balance + most annual days (no name matching). */
async function fetchAnnualBalance(employeeId) {
  if (employeeId == null) return null;
  const year = currentYear();
  const [balances, types] = await Promise.all([
    balancesApi.list({ employee: employeeId, year, page_size: 100 }),
    leaveTypesApi.list({ page_size: 100 }),
  ]);
  return pickAnnualBalance(balances.results, types.results);
}

/** Latest payroll period (by month) or null; shared by the Payroll Officer tiles (one request). */
const latestPeriod = () => periodsApi.list({ page_size: 1 }).then((page) => page.results[0] ?? null);
const periodLink = (period) => (period ? `/payroll/${period.id}` : '/payroll');

/*
 * Per-role tiles. An item with `fetch` is live (keyed under KEYS.dashboard so any action
 * refreshes it); it shows `value(data)` or, by default, the list `count`. Tiles with the same
 * `queryId` share one request; `to` may be a function of the data.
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
    {
      id: 'pending-leave',
      label: 'Pending leave approvals',
      tone: 'warning',
      to: '/admin/approvals',
      // Not my own requests: nobody approves their own (BR-20, D-39).
      fetch: () => leaveRequestsApi.list({ status: 'pending', exclude_self: true, page_size: 1 }),
    },
    {
      id: 'payroll-awaiting',
      label: 'Payroll awaiting approval',
      tone: 'warning',
      to: '/payroll',
      hint: (page) => (page?.count ? 'Submitted by Payroll, waiting for you' : 'Nothing to approve'),
      fetch: () => periodsApi.list({ status: 'in_review', page_size: 1 }),
    },
    {
      id: 'offboarding-in-progress',
      label: 'Offboarding in progress',
      tone: 'warning',
      to: '/admin/offboarding',
      fetch: () => offboardingsApi.list({ status: 'initiated', page_size: 1 }),
    },
    {
      id: 'reviews-awaiting',
      label: 'Reviews awaiting acknowledgement',
      to: '/admin/reviews',
      hint: () => 'Submitted, not yet acknowledged',
      fetch: () => reviewsApi.list({ status: 'submitted', mine: false, page_size: 1 }),
    },
  ],
  HIRING_MANAGER: [
    {
      id: 'team-onboarding',
      label: 'Team members onboarding',
      tone: 'warning',
      to: '/admin/onboarding',
      fetch: () => employeesApi.list({ status: 'onboarding', manager: user.employee_id ?? -1, page_size: 1 }),
    },
    {
      id: 'team-leave',
      label: 'Team leave requests',
      tone: 'warning',
      to: '/admin/approvals',
      hint: () => 'Pending your decision',
      fetch: () => leaveRequestsApi.list({ status: 'pending', exclude_self: true, page_size: 1 }),
    },
    {
      id: 'team-review-drafts',
      label: 'Review drafts to finish',
      to: '/admin/reviews',
      hint: () => 'Drafts are not visible to the employee',
      fetch: () => reviewsApi.list({ status: 'draft', mine: false, page_size: 1 }),
    },
    {
      id: 'team-offboarding',
      label: 'Team offboarding',
      tone: 'warning',
      to: '/admin/offboarding',
      fetch: () => offboardingsApi.list({ status: 'initiated', page_size: 1 }),
    },
  ],
  EMPLOYEE: [
    {
      id: 'annual-leave',
      label: 'Annual leave available',
      tone: 'success',
      to: '/me/leave',
      fetch: () => fetchAnnualBalance(user.employee_id),
      value: (balance) => (balance ? `${formatDays(balance.available)} days` : '—'),
      hint: (balance) => (balance ? `${balance.leave_type_name} ${balance.year}` : 'No balance this year'),
    },
    {
      id: 'hours-month',
      label: 'Hours this month',
      to: '/me/attendance',
      fetch: () => (user.employee_id == null ? null : timesheetsApi.get({ month: currentMonth() })),
      value: (sheet) => (sheet ? Number(sheet.totals.hours).toFixed(1) : '—'),
      hint: (sheet) =>
        sheet ? `${sheet.totals.present_days} days present · ${Number(sheet.totals.overtime_hours).toFixed(1)} h overtime` : undefined,
    },
    {
      id: 'my-open-tasks',
      label: 'Onboarding tasks left',
      tone: 'warning',
      to: '/me/onboarding',
      fetch: () => onboardingApi.list({ status: 'open', employee: user.employee_id ?? -1, page_size: 1 }),
    },
    {
      id: 'latest-payslip',
      label: 'Latest payslip',
      tone: 'success',
      to: (slip) => (slip ? `/payslips/${slip.id}` : '/me/payslips'),
      fetch: () =>
        user.employee_id == null
          ? null
          : payslipsApi.list({ employee: user.employee_id, page_size: 1 }).then((page) => page.results[0] ?? null),
      value: (slip) => (slip ? formatMoney(slip.net) : '—'),
      hint: (slip) => (slip ? `Net pay · ${formatMonth(slip.period_month)} · View` : 'No payslip yet'),
    },
    {
      id: 'reviews-to-acknowledge',
      label: 'Reviews to acknowledge',
      tone: 'warning',
      to: '/me/reviews',
      fetch: () => reviewsApi.list({ mine: true, status: 'submitted', page_size: 1 }),
      hint: (page) => (page?.count ? 'Read and acknowledge your review' : 'Nothing to acknowledge'),
    },
  ],
  PAYROLL_OFFICER: [
    {
      id: 'current-period',
      queryId: 'latest-period',
      label: 'Current period',
      tone: 'warning',
      to: periodLink,
      fetch: latestPeriod,
      value: (period) => (period ? humanize(period.status) : '—'),
      hint: (period) => (period ? formatMonth(period.month) : 'No period yet — generate one'),
    },
    {
      id: 'current-total-net',
      queryId: 'latest-period',
      label: 'Total net',
      to: periodLink,
      fetch: latestPeriod,
      value: (period) => (period ? formatMoney(period.total_net) : '—'),
      hint: (period) => (period ? `${formatMonth(period.month)} · gross ${formatMoney(period.total_gross)}` : undefined),
    },
    {
      id: 'current-employees',
      queryId: 'latest-period',
      label: 'Employees on payroll',
      tone: 'success',
      to: periodLink,
      fetch: latestPeriod,
      value: (period) => (period ? period.input_count : '—'),
      hint: (period) => (period ? formatMonth(period.month) : undefined),
    },
    {
      id: 'last-approved',
      label: 'Last approved period',
      to: periodLink,
      fetch: () => periodsApi.list({ status: 'approved', page_size: 1 }).then((page) => page.results[0] ?? null),
      value: (period) => (period ? formatMonth(period.month) : '—'),
      hint: (period) => (period ? `Net ${formatMoney(period.total_net)} · locked` : 'None yet'),
    },
  ],
});

const DESCRIPTIONS = {
  HR_ADMIN: 'Recruitment, people and approvals across the organisation.',
  HIRING_MANAGER: 'Your jobs, candidates, interviews and team.',
  EMPLOYEE: 'Your leave, attendance, onboarding, payslips and reviews.',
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
  const query = useQuery({
    queryKey: [KEYS.dashboard, stat.queryId ?? stat.id],
    queryFn: async () => (await stat.fetch()) ?? null,
  });
  const value = stat.value ? stat.value(query.data) : (query.data?.count ?? 0);
  const to = typeof stat.to === 'function' ? stat.to(query.data ?? null) : stat.to;
  return (
    <Link to={to} className="block h-full rounded-omni-lg hover:ring-2 hover:ring-primary/25">
      <StatCard
        label={stat.label}
        tone={stat.tone}
        loading={query.isLoading}
        value={query.isError ? '—' : value}
        hint={query.isError ? 'Could not load' : query.isSuccess ? stat.hint?.(query.data) : undefined}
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

      {user.employee_id != null && <ClockCard className="mb-6" />}

      <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {recruiting && RECRUITMENT_STATS(role === 'HIRING_MANAGER').map((stat) => <LiveStat key={stat.id} stat={stat} />)}
        {stats[role].map((stat) => (
          <LiveStat key={stat.id} stat={stat} />
        ))}
      </section>
    </>
  );
}
