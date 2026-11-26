import { Link } from 'react-router-dom';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { REPORT_KEYS, reportsApi } from '../../api/reports';
import Button from '../../components/ui/Button';
import EmptyState from '../../components/ui/EmptyState';
import { AlertIcon } from '../../components/ui/icons';
import StatCard from '../../components/ui/StatCard';
import { formatMoney, humanize } from '../../lib/format';
import { formatMonth } from '../payroll/constants';
import { useDepartments } from '../recruitment/lookups';
import { categoryColors, seriesColor, statusColor } from './chartColors';
import { compactNumber, monthShort } from './chartTheme';
import { BarChartBox, ReportEmpty, ReportSection, ReportSkeleton, ReportTable, TileGrid } from './ReportParts';

const num = (value) => Number(value) || 0;
const fixed1 = (value) => num(value).toFixed(1);
const money = (value) => formatMoney(value);
const moneyAxis = (value) => `$${compactNumber(value)}`;
const pct = (value) => `${num(value).toFixed(1)}%`;

/** Load one report; key under 'reports' so every action refetches it (BR-35: live numbers). */
function useReport(name, params) {
  return useQuery({
    queryKey: [REPORT_KEYS.reports, name, params],
    queryFn: () => reportsApi[name](params),
    placeholderData: keepPreviousData,
  });
}

function ReportQuery({ query, children }) {
  if (query.isLoading) return <ReportSkeleton />;
  if (query.isError) {
    return (
      <div className="rounded-omni-lg border border-line bg-surface">
        <EmptyState
          icon={AlertIcon}
          title={query.error?.status === 403 ? 'You do not have access to this report' : 'Could not load this report'}
          description={query.error?.status === 403 ? undefined : query.error?.message}
          action={
            query.error?.status !== 403 && (
              <Button variant="secondary" onClick={() => query.refetch()}>
                Try again
              </Button>
            )
          }
        />
      </div>
    );
  }
  return <div className={query.isFetching ? 'opacity-70 transition-opacity' : undefined}>{children(query.data)}</div>;
}

function Tile({ label, value, hint, tone, to }) {
  const card = <StatCard label={label} value={value} hint={hint} tone={tone} />;
  return to ? (
    <Link to={to} className="block h-full rounded-omni-lg hover:ring-2 hover:ring-primary/25">
      {card}
    </Link>
  ) : (
    card
  );
}

/* ---------------------------------------------------------------- Overview */

export function OverviewTab({ year }) {
  const query = useReport('summary', { year });
  return (
    <ReportQuery query={query}>
      {(data) => (
        <div className="space-y-6">
          <p className="text-sm text-muted">
            Headline numbers for {year}, computed live. Counts without a year (headcount, pending, in progress) are as of today.
          </p>
          {data.role === 'HR_ADMIN' && <HrOverview data={data} />}
          {data.role === 'HIRING_MANAGER' && <ManagerOverview data={data} />}
          {data.role === 'PAYROLL_OFFICER' && <PayrollOverview data={data} />}
        </div>
      )}
    </ReportQuery>
  );
}

function ReviewTiles({ reviews }) {
  return (
    <>
      <Tile label="Reviews in draft" value={reviews.draft} to="/admin/reviews" />
      <Tile label="Awaiting acknowledgement" value={reviews.awaiting_acknowledgement} tone="warning" to="/admin/reviews" />
      <Tile label="Reviews acknowledged" value={reviews.acknowledged} tone="success" to="/admin/reviews" />
    </>
  );
}

function HrOverview({ data }) {
  const { employees, recruitment, leave, offboarding, reviews, payroll } = data;
  return (
    <>
      <h2 className="text-base font-semibold text-ink">People</h2>
      <TileGrid>
        <Tile label="Headcount" value={employees.headcount} hint={`${employees.terminated} terminated (not counted)`} to="/admin/employees" />
        <Tile label="Active" value={employees.active} tone="success" to="/admin/employees" />
        <Tile label="Onboarding" value={employees.onboarding} tone="warning" to="/admin/onboarding" />
        <Tile label="Offboarding in progress" value={offboarding.in_progress} tone="warning" to="/admin/offboarding" />
      </TileGrid>
      <h2 className="text-base font-semibold text-ink">Recruitment, leave and payroll</h2>
      <TileGrid>
        <Tile label="Open jobs" value={recruitment.open_jobs} hint={`${recruitment.pending_job_approvals} pending approval`} to="/ats/requisitions" />
        <Tile label={`Applications ${data.year}`} value={recruitment.applications} hint={`${recruitment.hired} hired`} to="/ats/pipeline" />
        <Tile label="Pending leave requests" value={leave.pending_requests} tone="warning" hint={`${leave.on_leave_today} on leave today`} to="/admin/approvals" />
        <Tile label={`Leave days taken ${data.year}`} value={fixed1(leave.days_taken)} />
        <Tile
          label="Latest approved payroll"
          value={payroll.latest_approved_net ? money(payroll.latest_approved_net) : '—'}
          hint={payroll.latest_approved_month ? `Net · ${formatMonth(payroll.latest_approved_month)}` : 'None approved yet'}
          to="/payroll"
        />
        <ReviewTiles reviews={reviews} />
      </TileGrid>
    </>
  );
}

function ManagerOverview({ data }) {
  const { team, recruitment, leave, reviews } = data;
  return (
    <TileGrid>
      <Tile label="Team headcount" value={team.headcount} to="/admin/employees" />
      <Tile label="My open jobs" value={recruitment.open_jobs} to="/ats/requisitions" />
      <Tile label={`Applications ${data.year}`} value={recruitment.applications} hint={`${recruitment.in_pipeline} in pipeline`} to="/ats/pipeline" />
      <Tile label={`Hired ${data.year}`} value={recruitment.hired} tone="success" />
      <Tile label="Team leave pending" value={leave.pending_requests} tone="warning" hint={`${leave.on_leave_today} on leave today`} to="/admin/approvals" />
      <Tile label={`Team leave days ${data.year}`} value={fixed1(leave.days_taken)} />
      <ReviewTiles reviews={reviews} />
    </TileGrid>
  );
}

function PayrollOverview({ data }) {
  const { employees, payroll } = data;
  return (
    <TileGrid>
      <Tile label="Headcount" value={employees.headcount} />
      <Tile
        label="Latest period"
        value={payroll.latest_status ? humanize(payroll.latest_status) : '—'}
        hint={payroll.latest_month ? formatMonth(payroll.latest_month) : 'No period yet'}
        tone="warning"
        to="/payroll"
      />
      <Tile label="Open periods" value={payroll.open_periods} hint="Draft or in review" to="/payroll" />
      <Tile label={`Approved periods ${data.year}`} value={payroll.approved_periods} tone="success" />
      <Tile label={`Gross YTD ${data.year}`} value={money(payroll.ytd_gross)} />
      <Tile label={`Tax withheld YTD ${data.year}`} value={money(payroll.ytd_tax)} />
      <Tile label={`Net YTD ${data.year}`} value={money(payroll.ytd_net)} tone="success" />
    </TileGrid>
  );
}

/* ------------------------------------------------------------- Recruitment */

export function RecruitmentTab({ year, department, isHM }) {
  const query = useReport('recruitment', { year, department: department || undefined });
  return (
    <ReportQuery query={query}>
      {(data) => {
        const { totals } = data;
        if (!data.jobs.length) {
          return (
            <ReportEmpty
              title="No jobs for this selection"
              description={isHM ? 'Jobs you are the hiring manager of appear here.' : 'Create a requisition to start recruiting.'}
            />
          );
        }
        const funnel = data.stages.map((stage) => ({ stage, count: totals[stage] }));
        const columns = [
          { key: 'title', header: 'Job', render: (r) => <Link to={`/ats/requisitions/${r.job}`} className="font-medium text-primary hover:underline">{r.title}</Link> },
          { key: 'department', header: 'Department', className: 'hidden md:table-cell' },
          { key: 'total', header: 'Applications', numeric: true },
          { key: 'interview', header: 'Interview', numeric: true, className: 'hidden sm:table-cell' },
          { key: 'hired', header: 'Hired', numeric: true },
          { key: 'conversion_rate', header: 'Conversion', numeric: true, render: (r) => pct(r.conversion_rate) },
          { key: 'time_to_hire_days', header: 'Time to hire', numeric: true, render: (r) => (r.time_to_hire_days == null ? '—' : `${r.time_to_hire_days} d`) },
        ];
        return (
          <div className="space-y-6">
            <TileGrid>
              <Tile label={`Applications ${year}`} value={totals.total} />
              <Tile label="Hired" value={totals.hired} tone="success" />
              <Tile label="Conversion" value={pct(totals.conversion_rate)} hint="Hired ÷ applications" />
              <Tile
                label="Median time to hire"
                value={totals.time_to_hire_days == null ? '—' : `${totals.time_to_hire_days} days`}
                hint="Application → offer accepted"
              />
            </TileGrid>
            <ReportSection
              title="Hiring funnel"
              about={`Applications received in ${year} by their current stage.${isHM ? ' Your jobs only.' : ''}`}
            >
              {totals.total === 0 ? (
                <p className="text-sm text-muted">No applications in {year} yet.</p>
              ) : (
                <BarChartBox
                  title="Hiring funnel"
                  data={funnel}
                  xKey="stage"
                  xLabel="Stage"
                  xFormat={humanize}
                  series={[{ key: 'count', label: 'Applications' }]}
                  // Open stages share the brand blue; hired / rejected / withdrawn keep their status colour.
                  colorOf={(row) => statusColor(row.stage) ?? seriesColor(0)}
                  layout="vertical"
                  height={300}
                />
              )}
            </ReportSection>
            <ReportSection
              title="Per job"
              about="Applications, hires, conversion and median time to hire for each job."
              csv={{
                filename: `recruitment-${year}.csv`,
                rows: data.jobs,
                columns: [
                  { header: 'Job', value: (r) => r.title },
                  { header: 'Department', value: (r) => r.department },
                  { header: 'Status', value: (r) => r.status },
                  ...data.stages.map((s) => ({ header: humanize(s), value: (r) => r[s] })),
                  { header: 'Applications', value: (r) => r.total },
                  { header: 'Conversion %', value: (r) => r.conversion_rate },
                  { header: 'Time to hire (days)', value: (r) => r.time_to_hire_days ?? '' },
                ],
              }}
            >
              <ReportTable caption="Recruitment per job" rows={data.jobs} rowKey={(r) => r.job} columns={columns} />
            </ReportSection>
          </div>
        );
      }}
    </ReportQuery>
  );
}

/* --------------------------------------------------------------- Headcount */

/** Same department → same colour in every chart: position among all departments by id (D-59). */
function useDepartmentColors() {
  const departments = useDepartments();
  const names = [...(departments.data?.results ?? [])].sort((a, b) => a.id - b.id).map((d) => d.name);
  return categoryColors(names);
}

export function HeadcountTab({ year, department, isHM }) {
  const query = useReport('headcount', { year, department: department || undefined });
  const departmentColors = useDepartmentColors();
  return (
    <ReportQuery query={query}>
      {(data) => {
        if (!data.headcount && !data.totals.hires && !data.totals.exits && !data.by_status.terminated) {
          return <ReportEmpty title="No employees for this selection" description={isHM ? 'Employees you manage appear here.' : undefined} />;
        }
        return (
          <div className="space-y-6">
            <TileGrid>
              <Tile label="Headcount today" value={data.headcount} hint="Onboarding, active and offboarding" />
              <Tile label={`Hires ${year}`} value={data.totals.hires} tone="success" />
              <Tile label={`Exits ${year}`} value={data.totals.exits} tone="warning" hint="Completed offboardings by last day" />
              <Tile label="Terminated (all time)" value={data.by_status.terminated} />
            </TileGrid>
            <div className="grid gap-6 xl:grid-cols-2">
              <ReportSection title="Headcount by department" about={`Current employees (not terminated)${isHM ? ' in your team' : ''}.`}>
                {data.by_department.length ? (
                  <BarChartBox
                    title="Headcount by department"
                    data={data.by_department}
                    xKey="department"
                    xLabel="Department"
                    series={[{ key: 'total', label: 'Employees' }]}
                    colorOf={(row) => departmentColors.get(row.department)}
                    layout="vertical"
                  />
                ) : (
                  <p className="text-sm text-muted">No current employees.</p>
                )}
              </ReportSection>
              <ReportSection title="Hires and exits per month" about={`Hire dates and completed offboardings in ${year}.`}>
                <BarChartBox
                  title="Hires and exits per month"
                  data={data.months}
                  xKey="month"
                  xLabel="Month"
                  xFormat={monthShort}
                  series={[
                    { key: 'hires', label: 'Hires', color: statusColor('hires') },
                    { key: 'exits', label: 'Exits', color: statusColor('exits') },
                  ]}
                />
              </ReportSection>
            </div>
            <ReportSection
              title="By department and status"
              about="Current employees per department, split by status."
              csv={{
                filename: `headcount-${year}.csv`,
                rows: data.by_department,
                columns: [
                  { header: 'Department', value: (r) => r.department },
                  { header: 'Onboarding', value: (r) => r.onboarding },
                  { header: 'Active', value: (r) => r.active },
                  { header: 'Offboarding', value: (r) => r.offboarding },
                  { header: 'Total', value: (r) => r.total },
                ],
              }}
            >
              <ReportTable
                caption="Headcount by department and status"
                rows={data.by_department}
                rowKey={(r) => r.department}
                columns={[
                  { key: 'department', header: 'Department' },
                  { key: 'onboarding', header: 'Onboarding', numeric: true },
                  { key: 'active', header: 'Active', numeric: true },
                  { key: 'offboarding', header: 'Offboarding', numeric: true },
                  { key: 'total', header: 'Total', numeric: true },
                ]}
                footer={{
                  department: 'Total',
                  onboarding: data.by_status.onboarding,
                  active: data.by_status.active,
                  offboarding: data.by_status.offboarding,
                  total: data.headcount,
                }}
              />
            </ReportSection>
          </div>
        );
      }}
    </ReportQuery>
  );
}

/* ------------------------------------------------------------------- Leave */

export function LeaveTab({ year, department, isHM }) {
  const query = useReport('leave', { year, department: department || undefined });
  const series = [
    { key: 'taken', label: 'Taken (approved)' },
    { key: 'pending', label: 'Pending' },
  ];
  return (
    <ReportQuery query={query}>
      {(data) => {
        const nothing = num(data.totals.taken) === 0 && num(data.totals.pending) === 0;
        return (
          <div className="space-y-6">
            <TileGrid>
              <Tile label={`Days taken ${year}`} value={fixed1(data.totals.taken)} tone="success" />
              <Tile label="Days pending" value={fixed1(data.totals.pending)} tone="warning" to="/admin/approvals" />
            </TileGrid>
            {nothing ? (
              <ReportEmpty
                title={`No leave in ${year}`}
                description={`Approved and pending leave requests${isHM ? ' of your team' : ''} appear here.`}
              />
            ) : (
              <>
                <div className="grid gap-6 xl:grid-cols-2">
                  <ReportSection title="Days by leave type" about="Working days of approved and pending requests per leave type.">
                    <BarChartBox title="Leave days by type" data={data.by_type} xKey="name" xLabel="Leave type" series={series} format={fixed1} axisFormat={compactNumber} layout="vertical" />
                  </ReportSection>
                  <ReportSection title="Days by month" about="Working days falling in each month (a request is split across months).">
                    <BarChartBox title="Leave days by month" data={data.months} xKey="month" xLabel="Month" xFormat={monthShort} series={series} format={fixed1} axisFormat={compactNumber} />
                  </ReportSection>
                </div>
                <ReportSection
                  title="Leave types"
                  about={`Totals per leave type for ${year}.`}
                  csv={{
                    filename: `leave-${year}.csv`,
                    rows: data.by_type,
                    columns: [
                      { header: 'Leave type', value: (r) => r.name },
                      { header: 'Days taken', value: (r) => r.taken },
                      { header: 'Days pending', value: (r) => r.pending },
                    ],
                  }}
                >
                  <ReportTable
                    caption="Leave days by type"
                    rows={data.by_type}
                    rowKey={(r) => r.leave_type}
                    columns={[
                      { key: 'name', header: 'Leave type' },
                      { key: 'taken', header: 'Taken', numeric: true, render: (r) => fixed1(r.taken) },
                      { key: 'pending', header: 'Pending', numeric: true, render: (r) => fixed1(r.pending) },
                    ]}
                    footer={{ name: 'Total', taken: fixed1(data.totals.taken), pending: fixed1(data.totals.pending) }}
                  />
                </ReportSection>
              </>
            )}
          </div>
        );
      }}
    </ReportQuery>
  );
}

/* -------------------------------------------------------------- Attendance */

export function AttendanceTab({ year, department, isHM }) {
  const query = useReport('attendance', { year, department: department || undefined });
  return (
    <ReportQuery query={query}>
      {(data) => {
        const nothing = num(data.totals.hours) === 0 && data.totals.absent_days === 0;
        if (nothing) {
          return <ReportEmpty title={`No attendance in ${year}`} description={`Clock-ins${isHM ? ' of your team' : ''} appear here.`} />;
        }
        return (
          <div className="space-y-6">
            <TileGrid>
              <Tile label={`Hours worked ${year}`} value={compactNumber(data.totals.hours)} hint={`${fixed1(data.totals.hours)} h`} />
              <Tile label="Overtime hours" value={fixed1(data.totals.overtime_hours)} tone="warning" hint="Above 8 h a day" />
              <Tile label="Absent days" value={data.totals.absent_days} tone="danger" hint="Working days without clock-in or leave" />
            </TileGrid>
            <div className="grid gap-6 xl:grid-cols-2">
              <ReportSection title="Hours and overtime per month" about="Total hours worked and the overtime part, per month (months still to come are empty).">
                <BarChartBox
                  title="Hours and overtime per month"
                  data={data.months}
                  xKey="month"
                  xLabel="Month"
                  xFormat={monthShort}
                  series={[
                    { key: 'hours', label: 'Hours' },
                    { key: 'overtime_hours', label: 'Overtime hours' },
                  ]}
                  format={fixed1}
                  axisFormat={compactNumber}
                />
              </ReportSection>
              <ReportSection title="Absent days per month" about="Working days with no attendance and no approved leave, inside each employment period.">
                <BarChartBox
                  title="Absent days per month"
                  data={data.months}
                  xKey="month"
                  xLabel="Month"
                  xFormat={monthShort}
                  series={[{ key: 'absent_days', label: 'Absent days' }]}
                />
              </ReportSection>
            </div>
            <ReportSection
              title="By department"
              about={`Totals per department for ${year}.`}
              csv={{
                filename: `attendance-${year}.csv`,
                rows: data.by_department,
                columns: [
                  { header: 'Department', value: (r) => r.department },
                  { header: 'Hours', value: (r) => r.hours },
                  { header: 'Overtime hours', value: (r) => r.overtime_hours },
                  { header: 'Absent days', value: (r) => r.absent_days },
                ],
              }}
            >
              <ReportTable
                caption="Attendance by department"
                rows={data.by_department}
                rowKey={(r) => r.department}
                columns={[
                  { key: 'department', header: 'Department' },
                  { key: 'hours', header: 'Hours', numeric: true, render: (r) => fixed1(r.hours) },
                  { key: 'overtime_hours', header: 'Overtime', numeric: true, render: (r) => fixed1(r.overtime_hours) },
                  { key: 'absent_days', header: 'Absent days', numeric: true },
                ]}
                footer={{
                  department: 'Total',
                  hours: fixed1(data.totals.hours),
                  overtime_hours: fixed1(data.totals.overtime_hours),
                  absent_days: data.totals.absent_days,
                }}
              />
            </ReportSection>
          </div>
        );
      }}
    </ReportQuery>
  );
}

/* ----------------------------------------------------------------- Payroll */

export function PayrollTab({ year }) {
  const query = useReport('payroll', { year });
  return (
    <ReportQuery query={query}>
      {(data) => {
        if (!data.months.length) {
          return (
            <ReportEmpty
              title={`No approved payroll in ${year}`}
              description="Only approved (locked) periods count. Approve a period to see it here."
            />
          );
        }
        const { months } = data;
        return (
          <div className="space-y-6">
            <TileGrid>
              <Tile label={`Gross YTD ${year}`} value={money(data.ytd.gross)} hint={`${data.ytd.months} approved month(s)`} />
              <Tile label="Tax withheld YTD" value={money(data.ytd.tax)} tone="warning" />
              <Tile label="Net YTD" value={money(data.ytd.net)} tone="success" />
              <Tile label="Employees paid" value={data.employees.length} hint={`In ${year}`} />
            </TileGrid>
            <div className="grid gap-6 xl:grid-cols-2">
              <ReportSection title="Gross and net per month" about="Approved periods only.">
                <BarChartBox
                  title="Gross and net pay per month"
                  data={months}
                  xKey="month"
                  xLabel="Month"
                  xFormat={monthShort}
                  series={[
                    { key: 'gross', label: 'Gross' },
                    { key: 'net', label: 'Net' },
                  ]}
                  format={money}
                  axisFormat={moneyAxis}
                />
              </ReportSection>
              <ReportSection title="Tax withheld per month" about="PAYE withheld in each approved period.">
                <BarChartBox
                  title="Tax withheld per month"
                  data={months}
                  xKey="month"
                  xLabel="Month"
                  xFormat={monthShort}
                  series={[{ key: 'tax', label: 'Tax withheld' }]}
                  format={money}
                  axisFormat={moneyAxis}
                />
              </ReportSection>
            </div>
            <ReportSection
              title="Per employee, year to date"
              about="From the approved payslips (names as on the latest payslip)."
              csv={{
                filename: `payroll-ytd-${year}.csv`,
                rows: data.employees,
                columns: [
                  { header: 'Employee no', value: (r) => r.employee_no },
                  { header: 'Employee', value: (r) => r.employee_name },
                  { header: 'Department', value: (r) => r.department_name },
                  { header: 'Months', value: (r) => r.months },
                  { header: 'Gross', value: (r) => r.gross },
                  { header: 'Tax', value: (r) => r.tax },
                  { header: 'Net', value: (r) => r.net },
                ],
              }}
            >
              <ReportTable
                caption="Payroll per employee, year to date"
                rows={data.employees}
                rowKey={(r) => r.employee}
                columns={[
                  { key: 'employee_name', header: 'Employee', render: (r) => (
                    <div>
                      <p className="font-medium">{r.employee_name}</p>
                      <p className="font-mono text-xs text-muted">{r.employee_no}</p>
                    </div>
                  ) },
                  { key: 'department_name', header: 'Department', className: 'hidden md:table-cell' },
                  { key: 'months', header: 'Months', numeric: true, className: 'hidden sm:table-cell' },
                  { key: 'gross', header: 'Gross', numeric: true, render: (r) => money(r.gross) },
                  { key: 'tax', header: 'Tax', numeric: true, render: (r) => money(r.tax) },
                  { key: 'net', header: 'Net', numeric: true, render: (r) => money(r.net) },
                ]}
                footer={{
                  employee_name: 'Total',
                  gross: money(data.ytd.gross),
                  tax: money(data.ytd.tax),
                  net: money(data.ytd.net),
                }}
              />
            </ReportSection>
          </div>
        );
      }}
    </ReportQuery>
  );
}
