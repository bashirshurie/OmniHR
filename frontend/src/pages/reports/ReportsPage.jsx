import { useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '../../auth/AuthProvider';
import FilterSelect from '../../components/ui/FilterSelect';
import PageHeader from '../../components/ui/PageHeader';
import { useDepartments } from '../../features/recruitment/lookups';
import {
  AttendanceTab,
  HeadcountTab,
  LeaveTab,
  OverviewTab,
  PayrollTab,
  RecruitmentTab,
} from '../../features/reports/ReportTabs';
import { businessDate } from '../../lib/format';
import { cx } from '../../lib/cx';

const { HR, HM, PAY } = { HR: 'HR_ADMIN', HM: 'HIRING_MANAGER', PAY: 'PAYROLL_OFFICER' };

/** Tabs per role (D-47). `department` = the tab takes a department filter. */
const TABS = [
  { id: 'overview', label: 'Overview', roles: [HR, HM, PAY], Component: OverviewTab },
  { id: 'recruitment', label: 'Recruitment', roles: [HR, HM], Component: RecruitmentTab, department: true },
  { id: 'headcount', label: 'Headcount', roles: [HR, HM], Component: HeadcountTab, department: true },
  { id: 'leave', label: 'Leave', roles: [HR, HM], Component: LeaveTab, department: true },
  { id: 'attendance', label: 'Attendance', roles: [HR, HM], Component: AttendanceTab, department: true },
  { id: 'payroll', label: 'Payroll', roles: [HR, PAY], Component: PayrollTab },
];

/**
 * Reports (X02): live numbers (BR-35) in tabs, with a year filter and — where it applies — a
 * department filter. Tab, year and department live in the URL so a view can be shared.
 * HR all tabs; HM own jobs / team (no payroll); Payroll Officer overview + payroll; Employee none.
 */
export default function ReportsPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const tabRefs = useRef({});
  const tabs = TABS.filter((tab) => tab.roles.includes(user.role));
  const thisYear = Number(businessDate().slice(0, 4));
  const years = Array.from({ length: 5 }, (_, i) => thisYear - i);

  const active = tabs.find((tab) => tab.id === params.get('tab')) ?? tabs[0];
  const yearParam = Number(params.get('year'));
  const year = years.includes(yearParam) ? yearParam : thisYear;
  const department = active.department ? (params.get('department') ?? '') : '';
  const isHM = user.role === HM;
  const departments = useDepartments();

  function update(changes) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value === '' || value == null) next.delete(key);
      else next.set(key, String(value));
    }
    setParams(next, { replace: true });
  }

  /** Arrow keys move between tabs (WAI-ARIA tabs pattern). */
  function onTabKey(event, index) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const next = tabs[(index + step + tabs.length) % tabs.length];
    update({ tab: next.id });
    tabRefs.current[next.id]?.focus();
  }

  const ActiveTab = active.Component;

  return (
    <>
      <PageHeader
        title="Reports"
        description={
          isHM
            ? 'Live numbers for your jobs and your team.'
            : user.role === PAY
              ? 'Live payroll numbers from approved periods.'
              : 'Live numbers across the organisation, computed from the data on every visit.'
        }
        breadcrumbs={[{ label: 'Reports' }]}
      />

      <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div role="tablist" aria-label="Report" className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1">
          {tabs.map((tab, index) => {
            const selected = tab.id === active.id;
            return (
              <button
                key={tab.id}
                ref={(el) => {
                  tabRefs.current[tab.id] = el;
                }}
                type="button"
                role="tab"
                id={`report-tab-${tab.id}`}
                aria-selected={selected}
                aria-controls="report-panel"
                tabIndex={selected ? 0 : -1}
                onClick={() => update({ tab: tab.id })}
                onKeyDown={(event) => onTabKey(event, index)}
                className={cx(
                  'h-10 shrink-0 rounded-omni px-4 text-sm font-medium',
                  selected ? 'bg-primary text-white' : 'border border-line bg-surface text-ink hover:bg-canvas',
                )}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <FilterSelect
            label="Year"
            // '' = the current year (default, kept out of the URL).
            value={year === thisYear ? '' : String(year)}
            onChange={(value) => update({ year: value })}
            options={years.slice(1).map((y) => ({ value: String(y), label: String(y) }))}
            allLabel={String(thisYear)}
          />
          {active.department && (
            <FilterSelect
              label="Department"
              value={department}
              onChange={(value) => update({ department: value })}
              allLabel="All departments"
              options={(departments.data?.results ?? []).map((d) => ({ value: String(d.id), label: d.name }))}
            />
          )}
        </div>
      </div>

      <section id="report-panel" role="tabpanel" aria-labelledby={`report-tab-${active.id}`}>
        <ActiveTab year={year} department={department} isHM={isHM} />
      </section>
    </>
  );
}
